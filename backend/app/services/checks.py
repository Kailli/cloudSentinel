import ssl
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import HealthCheckConfig, HealthCheckResult, Resource
from app.services.destinations import approved_address
from app.services.incidents import evaluate_check


@dataclass
class Outcome:
    healthy: bool
    reason: str
    latency_ms: float = 0
    status_code: int | None = None
    certificate_days: float | None = None


def probe(target: str, config: HealthCheckConfig, transport=None) -> Outcome:
    try:
        address = approved_address(target)
    except ValueError:
        return Outcome(False, "destination_not_approved")

    origin = httpx.URL(target)
    pinned = origin.copy_with(host=address)
    started = monotonic()
    try:
        with (
            httpx.Client(
                timeout=config.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=transport,
            ) as client,
            client.stream(
                "GET",
                pinned,
                headers={"Host": origin.netloc.decode()},
                extensions={"sni_hostname": origin.host},
            ) as response,
        ):
            latency = (monotonic() - started) * 1000
            cert_days = None
            stream = response.extensions.get("network_stream")
            peer = stream.get_extra_info("ssl_object") if stream else None
            cert = peer.getpeercert() if peer else None
            if cert and cert.get("notAfter"):
                cert_days = (
                    ssl.cert_time_to_seconds(cert["notAfter"])
                    - datetime.now(UTC).timestamp()
                ) / 86400
            reason = "healthy"
            if response.status_code != config.expected_status:
                reason = "unexpected_status"
            elif latency > config.latency_limit_ms:
                reason = "high_latency"
            return Outcome(
                reason == "healthy", reason, latency, response.status_code, cert_days
            )
    except httpx.TimeoutException:
        return Outcome(False, "timeout", (monotonic() - started) * 1000)
    except httpx.RequestError:
        return Outcome(False, "connection_failure", (monotonic() - started) * 1000)


def latest_result(db: Session, resource_id: int) -> HealthCheckResult | None:
    return db.scalar(
        select(HealthCheckResult)
        .where(HealthCheckResult.resource_id == resource_id)
        .order_by(HealthCheckResult.checked_at.desc(), HealthCheckResult.id.desc())
        .limit(1)
    )


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def run_check(
    db: Session, resource_id: int, job_key: str, force: bool = False
) -> HealthCheckResult | None:
    resource = db.scalar(
        select(Resource)
        .where(Resource.id == resource_id)
        .with_for_update(skip_locked=True)
    )
    if not resource or not resource.enabled or not resource.target:
        return None
    if db.scalar(
        select(HealthCheckResult.id).where(HealthCheckResult.job_key == job_key)
    ):
        return None
    last = latest_result(db, resource.id)
    now = datetime.now(UTC)
    if (
        last
        and not force
        and now - aware(last.checked_at) < timedelta(seconds=resource.interval_seconds)
    ):
        return None
    policy = db.get(HealthCheckConfig, resource.id)
    outcome = probe(resource.target, policy)
    result = HealthCheckResult(
        resource_id=resource.id,
        job_key=job_key,
        checked_at=datetime.now(UTC),
        healthy=outcome.healthy,
        status_code=outcome.status_code,
        latency_ms=outcome.latency_ms,
        certificate_days=outcome.certificate_days,
        reason=outcome.reason,
    )
    db.add(result)
    evaluate_check(db, resource, result, policy)
    db.commit()
    return result

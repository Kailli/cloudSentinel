from datetime import UTC, datetime
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Query
from kombu.exceptions import OperationalError as BrokerError
from sqlalchemy import select

from app.api.auth import Editor, Principal
from app.core.database import Database
from app.models import (
    AgentRegistration,
    AuditLog,
    HealthCheckConfig,
    HealthCheckResult,
    Observation,
    Resource,
)
from app.repositories.resources import require_resource, visible
from app.schemas.monitoring import HealthResult, Metrics, MetricSnapshot, ServiceStatus
from app.services.anomalies import record_anomaly
from app.services.checks import latest_result
from app.services.incidents import alert_policy, evaluate, evaluate_metrics
from app.workers.tasks import check

router = APIRouter(tags=["Monitoring"])


@router.get("/resources/{resource_id}/health", response_model=HealthResult | None)
def latest(resource_id: int, db: Database, user: Principal) -> HealthCheckResult | None:
    require_resource(db, user, resource_id)
    return latest_result(db, resource_id)


@router.get("/health-checks", response_model=list[HealthResult])
def history(
    db: Database,
    user: Principal,
    resource_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[HealthCheckResult]:
    resources = visible(user).with_only_columns(Resource.id)
    query = select(HealthCheckResult).where(
        HealthCheckResult.resource_id.in_(resources)
    )
    if resource_id:
        require_resource(db, user, resource_id)
        query = query.where(HealthCheckResult.resource_id == resource_id)
    return list(
        db.scalars(
            query.order_by(HealthCheckResult.id.desc()).limit(limit).offset(offset)
        )
    )


@router.post("/resources/{resource_id}/checks", status_code=202)
def queue_check(resource_id: int, db: Database, user: Editor) -> dict[str, str]:
    resource = require_resource(db, user, resource_id)
    if not resource.enabled or resource.target is None:
        raise HTTPException(409, "Resource has no enabled HTTP check")
    try:
        task = check.apply_async((resource.id, True), expires=45, retry=False)
    except BrokerError as exc:
        raise HTTPException(503, "Worker queue unavailable") from exc
    return {"job_id": task.id}


@router.post("/resources/{resource_id}/agent-token", status_code=201)
def register_agent(resource_id: int, db: Database, user: Editor) -> dict[str, str]:
    resource = require_resource(db, user, resource_id)
    if (
        resource.kind not in {"linux", "ec2", "postgres", "container"}
        or resource.simulated
    ):
        raise HTTPException(
            409, "Agent credentials require an enrolled host, database, or container"
        )
    token = token_urlsafe(32)
    db.merge(
        AgentRegistration(
            resource_id=resource.id, token_hash=sha256(token.encode()).hexdigest()
        )
    )
    db.add(
        AuditLog(actor_id=user.id, action="agent.rotate_token", entity_id=resource.id)
    )
    db.commit()
    return {"token": token}


def authorized_agent(db: Database, resource_id: int, token: str | None) -> Resource:
    resource = db.scalar(
        select(Resource).where(Resource.id == resource_id).with_for_update()
    )
    registration = db.get(AgentRegistration, resource_id)
    if (
        not token
        or registration is None
        or resource is None
        or not resource.enabled
        or not compare_digest(
            sha256(token.encode()).hexdigest(), registration.token_hash
        )
    ):
        raise HTTPException(401, "Invalid agent credentials")
    return resource


@router.post("/agents/{resource_id}/telemetry", status_code=204)
def ingest(
    resource_id: int,
    data: Metrics,
    db: Database,
    token: Annotated[str | None, Header(alias="X-Agent-Token", max_length=120)] = None,
) -> None:
    resource = authorized_agent(db, resource_id, token)
    if resource.kind not in {"linux", "ec2"}:
        raise HTTPException(409, "This resource accepts service status reports")
    evaluate_metrics(db, resource, data.model_dump())
    record_anomaly(db, resource.id, data.model_dump())
    db.merge(
        Observation(
            resource_id=resource_id,
            observed_at=datetime.now(UTC),
            metrics=data.model_dump(),
        )
    )
    db.commit()


@router.post("/agents/{resource_id}/service-status", status_code=204)
def service_status(
    resource_id: int,
    data: ServiceStatus,
    db: Database,
    token: Annotated[str | None, Header(alias="X-Agent-Token", max_length=120)] = None,
) -> None:
    resource = authorized_agent(db, resource_id, token)
    rules = {"postgres": "database_failure", "container": "container_outage"}
    rule = rules.get(resource.kind)
    if rule is None:
        raise HTTPException(409, "This resource accepts host telemetry")
    db.add(
        HealthCheckResult(
            resource_id=resource.id,
            job_key=uuid4().hex,
            checked_at=datetime.now(UTC),
            healthy=data.healthy,
            latency_ms=data.latency_ms,
            reason="healthy" if data.healthy else rule,
        )
    )
    evaluate(
        db,
        resource,
        rule,
        not data.healthy,
        data.model_dump(),
        db.get(HealthCheckConfig, resource.id),
        alert_policy(db, resource.id),
    )
    db.commit()


@router.get("/resources/{resource_id}/metrics", response_model=MetricSnapshot | None)
def metrics(resource_id: int, db: Database, user: Principal) -> Observation | None:
    require_resource(db, user, resource_id)
    return db.get(Observation, resource_id)

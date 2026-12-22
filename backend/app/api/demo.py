from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.auth import Editor, Principal
from app.core.config import settings
from app.core.database import Database
from app.models import (
    AuditLog,
    HealthCheckConfig,
    HealthCheckResult,
    Observation,
    Resource,
    User,
)
from app.services.anomalies import record_anomaly
from app.services.incidents import (
    alert_policy,
    evaluate,
    evaluate_check,
    evaluate_metrics,
)

router = APIRouter(prefix="/demo", tags=["Isolated incident simulator"])

SCENARIOS = {
    "cpu": ("High CPU", "linux", "cpu_percent", 98),
    "memory": ("Increasing memory", "linux", "memory_percent", 97),
    "disk": ("Low disk space", "linux", "disk_percent", 98),
    "http-502": ("HTTP 502", "http", "unexpected_status", 502),
    "timeout": ("API timeout", "api", "timeout", None),
    "database": ("Database connection failure", "postgres", "database_failure", None),
    "container": ("Container outage", "container", "container_outage", None),
    "heartbeat": ("Missing heartbeat", "linux", "missing_heartbeat", None),
}

SAMPLE = {
    "cpu_percent": 28,
    "memory_percent": 48,
    "disk_percent": 61,
    "disk_free_bytes": 20 * 1024**3,
    "disk_read_bytes": 2048,
    "disk_write_bytes": 4096,
    "network_sent_bytes": 1024,
    "network_received_bytes": 2048,
    "uptime_seconds": 900,
    "load_average": 0.4,
    "process_count": 32,
}


@router.get("/scenarios")
def scenarios(user: Principal) -> list[dict]:
    if not settings().demo_enabled:
        return []
    return [{"id": key, "name": record[0]} for key, record in SCENARIOS.items()]


def apply(db: Database, user: Editor, scenario_id: str, healthy: bool) -> dict:
    if not settings().demo_enabled or scenario_id not in SCENARIOS:
        raise HTTPException(404, "Demo scenario unavailable")
    label, kind, rule, number = SCENARIOS[scenario_id]
    name = f"Demo / {label}"
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    resource = db.scalar(
        select(Resource)
        .where(
            Resource.owner_id == user.id,
            Resource.simulated.is_(True),
            Resource.name == name,
        )
        .with_for_update()
    )
    if resource is None:
        if healthy:
            raise HTTPException(409, "Start this scenario before requesting recovery")
        resource = Resource(
            owner_id=user.id,
            name=name,
            kind=kind,
            environment="development",
            enabled=True,
            simulated=True,
            interval_seconds=30,
        )
        db.add(resource)
        db.flush()
        config = HealthCheckConfig(
            resource_id=resource.id, failure_threshold=2, recovery_threshold=2
        )
        db.add(config)
        db.flush()
    else:
        config = db.get(HealthCheckConfig, resource.id)
    policy = alert_policy(db, resource.id)
    repeat = config.recovery_threshold if healthy else config.failure_threshold
    for index in range(repeat):
        if kind in {"http", "api"}:
            result = HealthCheckResult(
                resource_id=resource.id,
                job_key=uuid4().hex,
                checked_at=datetime.now(UTC),
                healthy=healthy,
                status_code=200 if healthy else number,
                latency_ms=68 if healthy else (3000 if rule == "timeout" else 120),
                reason="healthy" if healthy else rule,
            )
            db.add(result)
            evaluate_check(db, resource, result, config)
        elif rule in SAMPLE:
            metrics = SAMPLE.copy()
            if not healthy:
                metrics[rule] = (
                    number - (repeat - index - 1)
                    if rule == "memory_percent"
                    else number
                )
                if rule == "disk_percent":
                    metrics["disk_free_bytes"] = 128 * 1024**2
            db.merge(
                Observation(
                    resource_id=resource.id,
                    observed_at=datetime.now(UTC),
                    metrics=metrics,
                )
            )
            evaluate_metrics(db, resource, metrics)
            record_anomaly(db, resource.id, metrics)
        else:
            evaluate(
                db,
                resource,
                rule,
                not healthy,
                {"source": "synthetic", "healthy": healthy},
                config,
                policy,
            )
    db.add(
        AuditLog(
            actor_id=user.id,
            action="demo.recover" if healthy else "demo.start",
            entity_id=resource.id,
        )
    )
    db.commit()
    return {"resource_id": resource.id, "simulated": True, "recovered": healthy}


@router.post("/scenarios/{scenario_id}/start")
def start(scenario_id: str, db: Database, user: Editor) -> dict:
    return apply(db, user, scenario_id, False)


@router.post("/scenarios/{scenario_id}/stop")
def stop(scenario_id: str, db: Database, user: Editor) -> dict:
    return apply(db, user, scenario_id, True)

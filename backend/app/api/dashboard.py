from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import case, func, select

from app.api.auth import Principal
from app.api.incidents import visible_incidents
from app.core.database import Database
from app.models import HealthCheckResult, Incident, Observation, Resource
from app.repositories.resources import visible
from app.services.incidents import ACTIVE

router = APIRouter(tags=["Dashboard and reports"])


@router.get("/dashboard/overview")
def overview(db: Database, user: Principal) -> dict:
    resources = visible(user).with_only_columns(Resource.id)
    count = db.scalar(select(func.count()).select_from(resources.subquery())) or 0
    ranked = (
        select(
            HealthCheckResult.healthy,
            func.row_number()
            .over(
                partition_by=HealthCheckResult.resource_id,
                order_by=HealthCheckResult.id.desc(),
            )
            .label("rank"),
        )
        .where(HealthCheckResult.resource_id.in_(resources))
        .subquery()
    )
    statuses = dict(
        db.execute(
            select(ranked.c.healthy, func.count())
            .where(ranked.c.rank == 1)
            .group_by(ranked.c.healthy)
        ).all()
    )
    observed = db.scalar(
        select(func.count())
        .select_from(Observation)
        .where(Observation.resource_id.in_(resources))
    )
    active = visible_incidents(user).where(Incident.state.in_(ACTIVE))
    incidents = db.scalar(select(func.count()).select_from(active.subquery()))
    return {
        "resources": count,
        "http_healthy": statuses.get(True, 0),
        "http_unhealthy": statuses.get(False, 0),
        "reporting_agents": observed,
        "active_incidents": incidents,
    }


@router.get("/reports/availability")
def availability(
    db: Database,
    user: Principal,
    hours: Annotated[int, Query(ge=1, le=168)] = 24,
) -> dict:
    resources = visible(user).with_only_columns(Resource.id)
    since = datetime.now(UTC) - timedelta(hours=hours)
    checked, healthy = db.execute(
        select(
            func.count(),
            func.sum(case((HealthCheckResult.healthy.is_(True), 1), else_=0)),
        ).where(
            HealthCheckResult.resource_id.in_(resources),
            HealthCheckResult.checked_at >= since,
        )
    ).one()
    return {
        "hours": hours,
        "checks": checked,
        "successful": healthy or 0,
        "availability_percent": round(100 * healthy / checked, 2) if checked else None,
    }


@router.get("/reports/incidents")
def incident_report(db: Database, user: Principal) -> dict:
    rows = visible_incidents(user).subquery()
    counts = db.execute(select(rows.c.severity, func.count()).group_by(rows.c.severity))
    return {"by_severity": dict(counts.all())}

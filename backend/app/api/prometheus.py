from fastapi import APIRouter
from fastapi.responses import Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Gauge,
    generate_latest,
)
from sqlalchemy import func, select

from app.core.database import Database
from app.models import HealthCheckResult, Incident, Resource
from app.services.incidents import ACTIVE

router = APIRouter(include_in_schema=False)


@router.get("/metrics")
def scrape(db: Database) -> Response:
    registry = CollectorRegistry()
    labels = ("resource_id", "simulated")
    available = Gauge(
        "cloudsentinel_http_available",
        "Recent HTTP availability",
        labels,
        registry=registry,
    )
    latency = Gauge(
        "cloudsentinel_http_latency_seconds",
        "Recent HTTP latency",
        labels,
        registry=registry,
    )
    active = Gauge(
        "cloudsentinel_incidents_active", "Unresolved incidents", registry=registry
    )
    ranked = select(
        HealthCheckResult.resource_id,
        HealthCheckResult.healthy,
        HealthCheckResult.latency_ms,
        func.row_number()
        .over(
            partition_by=HealthCheckResult.resource_id,
            order_by=HealthCheckResult.id.desc(),
        )
        .label("rank"),
    ).subquery()
    rows = db.execute(
        select(ranked, Resource.simulated)
        .join(Resource, Resource.id == ranked.c.resource_id)
        .where(ranked.c.rank == 1, Resource.enabled.is_(True))
    )
    for row in rows:
        key = (str(row.resource_id), str(row.simulated).lower())
        available.labels(*key).set(int(row.healthy))
        latency.labels(*key).set(row.latency_ms / 1000)
    active.set(
        db.scalar(
            select(func.count()).select_from(Incident).where(Incident.state.in_(ACTIVE))
        )
        or 0
    )
    return Response(
        generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST}
    )

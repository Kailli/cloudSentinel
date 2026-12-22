from datetime import UTC, datetime, timedelta
from os import getenv

from celery import Celery
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models import (
    AgentRegistration,
    HealthCheckConfig,
    HealthCheckResult,
    Notification,
    Observation,
    Resource,
)
from app.services.checks import aware, run_check
from app.services.incidents import alert_policy, evaluate
from app.services.notifications import attempt

queue = Celery("cloudsentinel", broker=getenv("REDIS_URL", "redis://127.0.0.1:6379/0"))
queue.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "dispatch-checks": {"task": "cloudsentinel.dispatch", "schedule": 15.0}
    },
)


@queue.task(
    bind=True,
    name="cloudsentinel.check",
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_backoff_max=20,
    max_retries=2,
    soft_time_limit=15,
    time_limit=20,
)
def check(self, resource_id: int, force: bool = False) -> None:
    with Session(engine()) as db:
        run_check(db, resource_id, self.request.id, force)


@queue.task(name="cloudsentinel.dispatch", soft_time_limit=20, time_limit=25)
def dispatch() -> None:
    now = datetime.now(UTC)
    last_check = (
        select(
            HealthCheckResult.resource_id,
            func.max(HealthCheckResult.checked_at).label("checked"),
        )
        .group_by(HealthCheckResult.resource_id)
        .subquery()
    )
    with Session(engine()) as db:
        rows = db.execute(
            select(Resource.id, Resource.interval_seconds, last_check.c.checked)
            .outerjoin(last_check, last_check.c.resource_id == Resource.id)
            .where(Resource.enabled.is_(True), Resource.target.is_not(None))
            .order_by(last_check.c.checked.asc().nulls_first(), Resource.id)
            .limit(500)
        ).all()
    for resource_id, interval, previous in rows:
        if previous is None or now - aware(previous) >= timedelta(seconds=interval):
            check.apply_async((resource_id,), expires=45)


@queue.task(name="cloudsentinel.heartbeats", soft_time_limit=20, time_limit=25)
def heartbeats() -> None:
    now = datetime.now(UTC)
    with Session(engine()) as db:
        resources = db.scalars(
            select(Resource)
            .join(AgentRegistration)
            .join(Observation)
            .where(Resource.enabled.is_(True))
            .order_by(Observation.observed_at)
            .limit(500)
            .with_for_update(skip_locked=True, of=Resource)
        ).all()
        for resource in resources:
            snapshot = db.get(Observation, resource.id)
            policy = alert_policy(db, resource.id)
            stale = (now - aware(snapshot.observed_at)).total_seconds()
            if stale >= policy.heartbeat_seconds:
                evaluate(
                    db,
                    resource,
                    "missing_heartbeat",
                    True,
                    {"seconds_since_heartbeat": round(stale)},
                    db.get(HealthCheckConfig, resource.id),
                    policy,
                )
        db.commit()


@queue.task(name="cloudsentinel.dispatch_alerts", soft_time_limit=15, time_limit=20)
def dispatch_alerts() -> None:
    with Session(engine()) as db:
        ids = list(
            db.scalars(
                select(Notification.id)
                .where(
                    Notification.status.in_(("pending", "retry")),
                    Notification.next_attempt_at <= datetime.now(UTC),
                )
                .order_by(Notification.next_attempt_at)
                .limit(100)
            )
        )
    for notification_id in ids:
        notify.apply_async((notification_id,), expires=45)


@queue.task(name="cloudsentinel.notify", soft_time_limit=15, time_limit=20)
def notify(notification_id: int) -> None:
    with Session(engine()) as db:
        attempt(db, notification_id)

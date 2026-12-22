import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AnomalyEvent
from ml_engine.inference import score

log = logging.getLogger(__name__)


def record_anomaly(db: Session, resource_id: int, metrics: dict) -> None:
    config = settings()
    if config.model_path is None:
        return
    try:
        version, value, threshold = score(
            config.model_path, metrics, config.model_threshold
        )
    except (ImportError, ValueError, KeyError, OSError, AttributeError, TypeError):
        log.warning("Experimental anomaly model could not score a sample")
        return
    if value < threshold:
        return
    now = datetime.now(UTC)
    recent = db.scalar(
        select(AnomalyEvent.id)
        .where(
            AnomalyEvent.resource_id == resource_id,
            AnomalyEvent.model_version == version,
            AnomalyEvent.observed_at >= now - timedelta(minutes=5),
        )
        .limit(1)
    )
    if recent is None:
        db.add(
            AnomalyEvent(
                resource_id=resource_id,
                model_version=version,
                score=value,
                threshold=threshold,
                metrics=metrics,
                observed_at=now,
            )
        )

from fastapi import APIRouter
from sqlalchemy import select

from app.api.auth import Principal
from app.core.config import settings
from app.core.database import Database
from app.models import AnomalyEvent, Resource
from app.repositories.resources import visible

router = APIRouter(tags=["Experimental anomaly detection"])


@router.get("/anomalies")
def anomalies(db: Database, user: Principal):
    ids = visible(user).with_only_columns(Resource.id)
    rows = db.scalars(
        select(AnomalyEvent)
        .where(AnomalyEvent.resource_id.in_(ids))
        .order_by(AnomalyEvent.id.desc())
        .limit(100)
    )
    return [
        {
            "id": item.id,
            "resource_id": item.resource_id,
            "model_version": item.model_version,
            "score": item.score,
            "threshold": item.threshold,
            "observed_at": item.observed_at,
        }
        for item in rows
    ]


@router.get("/models")
def models(user: Principal) -> dict[str, str]:
    path = settings().model_path
    return {
        "status": "configured" if path and path.is_file() else "disabled",
        "evaluation_source": "synthetic",
    }

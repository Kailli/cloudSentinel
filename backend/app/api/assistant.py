from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.auth import Principal
from app.api.incidents import require_incident
from app.core.database import Database
from app.services.assistant import explain

router = APIRouter(tags=["Incident assistant"])


class AssistantRequest(BaseModel):
    incident_id: int = Field(gt=0)


@router.post("/assistant/chat")
def assistant(data: AssistantRequest, db: Database, user: Principal) -> dict:
    return explain(require_incident(db, user, data.incident_id))

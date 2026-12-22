from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.api.auth import Editor, Principal
from app.core.database import Database
from app.models import (
    AlertPolicy,
    AuditLog,
    Incident,
    IncidentEvent,
    Notification,
    Resource,
)
from app.repositories.resources import require_resource, visible
from app.schemas.incidents import (
    AlertPolicyInput,
    AlertPolicyView,
    IncidentDetail,
    IncidentNote,
    IncidentView,
    NotificationView,
)
from app.services.incidents import ACTIVE, event, transition

router = APIRouter(tags=["Incidents and alerts"])


def visible_incidents(user):
    resources = visible(user).with_only_columns(Resource.id)
    return select(Incident).where(Incident.resource_id.in_(resources))


def require_incident(db, user, incident_id, lock=False):
    query = visible_incidents(user).where(Incident.id == incident_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    value = db.scalar(query)
    if value is None:
        raise HTTPException(404, "Incident not found")
    return value


@router.get("/incidents", response_model=list[IncidentView])
def list_incidents(
    db: Database,
    user: Principal,
    active: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 40,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    query = visible_incidents(user)
    if active:
        query = query.where(Incident.state.in_(ACTIVE))
    return db.scalars(
        query.order_by(Incident.id.desc()).limit(limit).offset(offset)
    ).all()


@router.get("/incidents/{incident_id}", response_model=IncidentDetail)
def incident_detail(incident_id: int, db: Database, user: Principal):
    incident = require_incident(db, user, incident_id)
    events = db.scalars(
        select(IncidentEvent)
        .where(IncidentEvent.incident_id == incident.id)
        .order_by(IncidentEvent.id.desc())
        .limit(100)
    ).all()
    return {"incident": incident, "events": events}


@router.post("/incidents/{incident_id}/{action}", response_model=IncidentView)
def update_incident(
    incident_id: int,
    action: Literal["acknowledge", "investigate", "resolve", "close", "note"],
    db: Database,
    user: Editor,
    data: IncidentNote | None = None,
):
    incident = require_incident(db, user, incident_id)
    db.scalar(
        select(Resource.id).where(Resource.id == incident.resource_id).with_for_update()
    )
    incident = require_incident(db, user, incident_id, lock=True)
    note = data.note.strip() if data and data.note else None
    if action == "note":
        if not note:
            raise HTTPException(422, "Enter a note")
        event(db, incident, "note", user.id, note)
    else:
        states = {
            "acknowledge": "ACKNOWLEDGED",
            "investigate": "INVESTIGATING",
            "resolve": "RESOLVED",
            "close": "CLOSED",
        }
        try:
            transition(db, incident, states[action], user.id, note)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
    db.add(
        AuditLog(actor_id=user.id, action=f"incident.{action}", entity_id=incident.id)
    )
    db.commit()
    return incident


@router.get("/alert-policies", response_model=list[AlertPolicyView])
def policies(db: Database, user: Principal):
    resources = visible(user).with_only_columns(Resource.id)
    return db.scalars(
        select(AlertPolicy)
        .where(AlertPolicy.resource_id.in_(resources))
        .order_by(AlertPolicy.resource_id)
        .limit(100)
    ).all()


@router.post("/alert-policies", response_model=AlertPolicyView)
def set_policy(data: AlertPolicyInput, db: Database, user: Editor):
    require_resource(db, user, data.resource_id)
    db.scalar(
        select(Resource.id).where(Resource.id == data.resource_id).with_for_update()
    )
    policy = db.merge(AlertPolicy(**data.model_dump()))
    db.add(
        AuditLog(
            actor_id=user.id, action="alert_policy.upsert", entity_id=data.resource_id
        )
    )
    db.commit()
    return policy


@router.get("/notifications", response_model=list[NotificationView])
def notifications(
    db: Database,
    user: Principal,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    incidents = visible_incidents(user).with_only_columns(Incident.id)
    return db.scalars(
        select(Notification)
        .where(Notification.incident_id.in_(incidents))
        .order_by(Notification.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

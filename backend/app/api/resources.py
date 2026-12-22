from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.auth import Editor, Principal
from app.core.database import Database
from app.models import AuditLog, HealthCheckConfig, Resource
from app.repositories.resources import require_resource, visible
from app.schemas import ResourceCreate, ResourcePage, ResourceUpdate, ResourceView
from app.services.destinations import DEMO_TARGETS, HTTP_KINDS, approved_address

router = APIRouter(prefix="/resources", tags=["Resources"])


@router.get("", response_model=ResourcePage)
def resources(
    db: Database,
    user: Principal,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    query = visible(user)
    return {
        "items": db.scalars(
            query.order_by(Resource.id).limit(limit).offset(offset)
        ).all(),
        "total": db.scalar(select(func.count()).select_from(query.subquery())),
    }


@router.post("", status_code=201, response_model=ResourceView)
def register(data: ResourceCreate, db: Database, user: Editor) -> Resource:
    if data.name.casefold().startswith("demo /"):
        raise HTTPException(
            422, "The Demo / prefix is reserved for simulated resources"
        )
    if data.kind in HTTP_KINDS:
        try:
            approved_address(data.target or "")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    elif data.target is not None:
        raise HTTPException(422, "Agent resources do not accept an outbound URL")

    model = Resource(
        owner_id=user.id,
        simulated=data.target in DEMO_TARGETS,
        **data.model_dump(exclude={"policy"}),
    )
    try:
        with db.begin_nested():
            db.add(model)
            db.flush()
            db.add(HealthCheckConfig(resource_id=model.id, **data.policy.model_dump()))
            db.add(
                AuditLog(
                    actor_id=user.id, action="resource.register", entity_id=model.id
                )
            )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A resource with this name already exists") from exc
    return model


@router.get("/{resource_id}", response_model=ResourceView)
def detail(resource_id: int, db: Database, user: Principal) -> Resource:
    return require_resource(db, user, resource_id)


@router.patch("/{resource_id}", response_model=ResourceView)
def update(
    resource_id: int, data: ResourceUpdate, db: Database, user: Editor
) -> Resource:
    resource = require_resource(db, user, resource_id)
    if data.name and (resource.simulated or data.name.casefold().startswith("demo /")):
        raise HTTPException(422, "Simulation resource names are managed by the demo")
    for key, value in data.model_dump(exclude_none=True, exclude={"policy"}).items():
        setattr(resource, key, value)
    if data.policy:
        policy = db.get(HealthCheckConfig, resource.id)
        for key, value in data.policy.model_dump().items():
            setattr(policy, key, value)
    db.add(AuditLog(actor_id=user.id, action="resource.update", entity_id=resource.id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A resource with this name already exists") from exc
    return resource

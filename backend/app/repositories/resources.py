from fastapi import HTTPException
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import Resource, User


def visible(user: User) -> Select:
    query = select(Resource)
    if user.role != "admin":
        query = query.where(Resource.owner_id == user.id)
    return query


def require_resource(db: Session, user: User, resource_id: int) -> Resource:
    resource = db.scalar(visible(user).where(Resource.id == resource_id))
    if resource is None:
        raise HTTPException(404, "Resource not found")
    return resource

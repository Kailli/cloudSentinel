from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class IncidentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    resource_id: int
    rule: str
    state: str
    severity: str
    evidence: dict
    first_seen: datetime
    last_seen: datetime
    resolved_at: datetime | None
    assignee_id: int | None


class EventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    action: str
    actor_id: int | None
    detail: str | None
    created_at: datetime


class IncidentDetail(BaseModel):
    incident: IncidentView
    events: list[EventView]


class IncidentNote(BaseModel):
    note: str | None = Field(default=None, min_length=1, max_length=500)


class AlertPolicyInput(BaseModel):
    resource_id: int
    cpu_percent: float = Field(default=90, ge=1, le=100)
    memory_percent: float = Field(default=92, ge=1, le=100)
    disk_percent: float = Field(default=90, ge=1, le=100)
    certificate_days: float = Field(default=14, ge=1, le=365)
    heartbeat_seconds: int = Field(default=120, ge=30, le=86400)
    cooldown_seconds: int = Field(default=300, ge=0, le=86400)
    maintenance_until: AwareDatetime | None = None
    remote_minimum: Literal["INFO", "WARNING", "CRITICAL"] = "WARNING"


class AlertPolicyView(AlertPolicyInput):
    maintenance_until: datetime | None = None
    model_config = ConfigDict(from_attributes=True)


class NotificationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    incident_id: int
    kind: str
    severity: str
    channel: str
    status: str
    attempts: int
    created_at: datetime

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Role(Base):
    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(24), primary_key=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(ForeignKey("roles.name"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Resource(Base):
    __tablename__ = "monitored_resources"
    __table_args__ = (
        UniqueConstraint("owner_id", "name", "environment"),
        CheckConstraint("interval_seconds >= 15", name="ck_resource_interval"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(24))
    environment: Mapped[str] = mapped_column(String(16))
    target: Mapped[str | None] = mapped_column(String(512))
    interval_seconds: Mapped[int] = mapped_column(default=60)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class HealthCheckConfig(Base):
    __tablename__ = "health_check_configs"
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_resources.id"), primary_key=True
    )
    expected_status: Mapped[int] = mapped_column(default=200)
    timeout_seconds: Mapped[float] = mapped_column(default=3.0)
    latency_limit_ms: Mapped[int] = mapped_column(default=1000)
    failure_threshold: Mapped[int] = mapped_column(default=3)
    recovery_threshold: Mapped[int] = mapped_column(default=2)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class HealthCheckResult(Base):
    __tablename__ = "health_check_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_resources.id"), index=True
    )
    job_key: Mapped[str] = mapped_column(String(64), unique=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    healthy: Mapped[bool] = mapped_column(Boolean)
    status_code: Mapped[int | None] = mapped_column()
    latency_ms: Mapped[float] = mapped_column()
    certificate_days: Mapped[float | None] = mapped_column()
    reason: Mapped[str] = mapped_column(String(40))


class AgentRegistration(Base):
    __tablename__ = "agent_registrations"
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_resources.id"), primary_key=True
    )
    token_hash: Mapped[str] = mapped_column(String(64))


class Observation(Base):
    __tablename__ = "latest_observations"
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_resources.id"), primary_key=True
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    metrics: Mapped[dict] = mapped_column(JSON)


class AlertPolicy(Base):
    __tablename__ = "alert_policies"
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_resources.id"), primary_key=True
    )
    cpu_percent: Mapped[float] = mapped_column(default=90)
    memory_percent: Mapped[float] = mapped_column(default=92)
    disk_percent: Mapped[float] = mapped_column(default=90)
    certificate_days: Mapped[float] = mapped_column(default=14)
    heartbeat_seconds: Mapped[int] = mapped_column(default=120)
    cooldown_seconds: Mapped[int] = mapped_column(default=300)
    maintenance_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    remote_minimum: Mapped[str] = mapped_column(
        String(16), default="WARNING", server_default="WARNING"
    )


class RuleState(Base):
    __tablename__ = "rule_states"
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_resources.id"), primary_key=True
    )
    rule: Mapped[str] = mapped_column(String(40), primary_key=True)
    failures: Mapped[int] = mapped_column(default=0)
    recoveries: Mapped[int] = mapped_column(default=0)


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_resources.id"), index=True
    )
    active_key: Mapped[str | None] = mapped_column(String(128), unique=True)
    rule: Mapped[str] = mapped_column(String(40))
    state: Mapped[str] = mapped_column(String(20), index=True)
    severity: Mapped[str] = mapped_column(String(16))
    evidence: Mapped[dict] = mapped_column(JSON)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class IncidentEvent(Base):
    __tablename__ = "incident_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Notification(Base):
    __tablename__ = "notification_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    severity: Mapped[str] = mapped_column(String(16))
    channel: Mapped[str] = mapped_column(String(24), default="local")
    status: Mapped[str] = mapped_column(String(24), default="recorded")
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AnomalyEvent(Base):
    __tablename__ = "anomaly_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("monitored_resources.id"), index=True
    )
    model_version: Mapped[str] = mapped_column(String(64))
    score: Mapped[float] = mapped_column()
    threshold: Mapped[float] = mapped_column()
    metrics: Mapped[dict] = mapped_column(JSON)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

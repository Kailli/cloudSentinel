from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AlertPolicy,
    HealthCheckConfig,
    HealthCheckResult,
    Incident,
    IncidentEvent,
    Notification,
    Resource,
    RuleState,
)
from app.services.notifications import record_notification

ACTIVE = {"OPEN", "ACKNOWLEDGED", "INVESTIGATING"}
TRANSITIONS = {
    "OPEN": {"ACKNOWLEDGED", "RESOLVED"},
    "ACKNOWLEDGED": {"INVESTIGATING", "RESOLVED"},
    "INVESTIGATING": {"RESOLVED"},
    "RESOLVED": {"CLOSED"},
    "CLOSED": set(),
}


def alert_policy(db: Session, resource_id: int) -> AlertPolicy:
    policy = db.get(AlertPolicy, resource_id)
    if policy is None:
        policy = AlertPolicy(resource_id=resource_id)
        db.add(policy)
        db.flush()
    return policy


def event(
    db: Session,
    incident: Incident,
    action: str,
    actor_id: int | None = None,
    detail: str | None = None,
) -> None:
    db.add(
        IncidentEvent(
            incident_id=incident.id, actor_id=actor_id, action=action, detail=detail
        )
    )


def transition(
    db: Session,
    incident: Incident,
    state: str,
    actor_id: int | None = None,
    note: str | None = None,
) -> None:
    if state not in TRANSITIONS[incident.state]:
        raise ValueError(f"Cannot move {incident.state} to {state}")
    incident.state = state
    if state == "ACKNOWLEDGED":
        incident.assignee_id = actor_id
    if state == "RESOLVED":
        incident.resolved_at = datetime.now(UTC)
        incident.active_key = None
        record_notification(
            db, incident, "recovery" if actor_id is None else "resolved"
        )
        counters = db.get(RuleState, (incident.resource_id, incident.rule))
        if counters:
            counters.failures = counters.recoveries = 0
    event(db, incident, state.lower(), actor_id, note)


def evaluate(
    db: Session,
    resource: Resource,
    rule: str,
    failed: bool,
    evidence: dict,
    config: HealthCheckConfig,
    policy: AlertPolicy,
) -> Incident | None:
    counters = db.get(RuleState, (resource.id, rule))
    if not counters:
        counters = RuleState(
            resource_id=resource.id, rule=rule, failures=0, recoveries=0
        )
        db.add(counters)
    counters.failures = (
        min(counters.failures + 1, config.failure_threshold * 2) if failed else 0
    )
    counters.recoveries = (
        0 if failed else min(counters.recoveries + 1, config.recovery_threshold)
    )

    key = f"{resource.id}:{rule}"
    incident = db.scalar(select(Incident).where(Incident.active_key == key))
    now = datetime.now(UTC)
    if not failed:
        if incident and counters.recoveries >= config.recovery_threshold:
            transition(db, incident, "RESOLVED")
        return incident

    severity = (
        "CRITICAL" if counters.failures >= config.failure_threshold * 2 else "WARNING"
    )
    if incident is None and counters.failures >= config.failure_threshold:
        incident = Incident(
            resource_id=resource.id,
            active_key=key,
            rule=rule,
            state="OPEN",
            severity=severity,
            evidence=evidence,
            first_seen=now,
            last_seen=now,
        )
        db.add(incident)
        db.flush()
        event(db, incident, "opened")
        record_notification(db, incident, "open")
    elif incident:
        incident.last_seen = now
        incident.evidence = evidence
        if incident.severity != severity and severity == "CRITICAL":
            incident.severity = severity
            event(db, incident, "escalated")
        if incident.severity == "CRITICAL":
            previous = db.scalar(
                select(Notification)
                .where(
                    Notification.incident_id == incident.id,
                    Notification.channel == "local",
                )
                .order_by(Notification.id.desc())
                .limit(1)
            )
            if previous and previous.severity != "CRITICAL":
                timestamp = previous.created_at
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=UTC)
                if (now - timestamp).total_seconds() >= policy.cooldown_seconds:
                    record_notification(db, incident, "escalation")
    return incident


def evaluate_check(
    db: Session,
    resource: Resource,
    result: HealthCheckResult,
    config: HealthCheckConfig,
) -> None:
    policy = alert_policy(db, resource.id)
    evidence = {
        "status_code": result.status_code,
        "latency_ms": round(result.latency_ms, 2),
        "reason": result.reason,
    }
    if result.reason != "destination_not_approved":
        unavailable = result.reason in {
            "unexpected_status",
            "timeout",
            "connection_failure",
        }
        evaluate(
            db, resource, "http_availability", unavailable, evidence, config, policy
        )
        if not unavailable:
            evaluate(
                db,
                resource,
                "http_latency",
                result.reason == "high_latency",
                evidence,
                config,
                policy,
            )
    if result.certificate_days is not None:
        evaluate(
            db,
            resource,
            "certificate_expiry",
            result.certificate_days < policy.certificate_days,
            {
                "days_remaining": result.certificate_days,
                "limit_days": policy.certificate_days,
            },
            config,
            policy,
        )


def evaluate_metrics(db: Session, resource: Resource, values: dict) -> None:
    config = db.get(HealthCheckConfig, resource.id)
    policy = alert_policy(db, resource.id)
    for name in ("cpu_percent", "memory_percent", "disk_percent"):
        number = values[name]
        limit = getattr(policy, name)
        evaluate(
            db,
            resource,
            name,
            number >= limit,
            {"value": number, "threshold": limit},
            config,
            policy,
        )
    evaluate(
        db, resource, "missing_heartbeat", False, {"agent": "reporting"}, config, policy
    )

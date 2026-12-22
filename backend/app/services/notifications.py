import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import AlertPolicy, Incident, Notification, Resource
from app.services.destinations import DEMO_TARGETS, approved_address

SEVERITY = {"INFO": 0, "WARNING": 1, "CRITICAL": 2}
MAX_ATTEMPTS = 4


def record_notification(db: Session, incident: Incident, kind: str) -> None:
    policy = db.get(AlertPolicy, incident.resource_id)
    now = datetime.now(UTC)
    maintenance = bool(
        policy
        and policy.maintenance_until
        and policy.maintenance_until.replace(
            tzinfo=policy.maintenance_until.tzinfo or UTC
        )
        > now
    )
    if maintenance:
        db.add(
            Notification(
                incident_id=incident.id,
                kind=kind,
                severity=incident.severity,
                status="suppressed",
            )
        )
        return
    db.add(Notification(incident_id=incident.id, kind=kind, severity=incident.severity))
    resource = db.get(Resource, incident.resource_id)
    if resource.simulated or (
        policy and SEVERITY[incident.severity] < SEVERITY[policy.remote_minimum]
    ):
        return

    config = settings()
    channels = {
        "telegram": config.telegram_bot_token and config.telegram_chat_id,
        "email": config.smtp_host and config.smtp_to and config.smtp_from,
        "webhook": config.webhook_url,
    }
    for channel, enabled in channels.items():
        if enabled:
            db.add(
                Notification(
                    incident_id=incident.id,
                    kind=kind,
                    severity=incident.severity,
                    channel=channel,
                    status="pending",
                    next_attempt_at=now,
                )
            )


def deliver(notification: Notification, message: str) -> None:
    config = settings()
    if notification.channel == "email":
        if not (config.smtp_host and config.smtp_from and config.smtp_to):
            raise ValueError("Email transport unavailable")
        outgoing = EmailMessage()
        outgoing["From"] = config.smtp_from
        outgoing["To"] = config.smtp_to
        outgoing["Subject"] = "CloudSentinel incident notification"
        outgoing["Message-ID"] = (
            f"<cloudsentinel-notification-{notification.id}@cloudsentinel.local>"
        )
        outgoing.set_content(message)
        with smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=5) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if config.smtp_username and config.smtp_password:
                smtp.login(
                    config.smtp_username, config.smtp_password.get_secret_value()
                )
            smtp.send_message(outgoing)
        return

    with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
        if (
            notification.channel == "telegram"
            and config.telegram_bot_token
            and config.telegram_chat_id
        ):
            token = config.telegram_bot_token.get_secret_value()
            if not token or any(
                char
                not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:_-"
                for char in token
            ):
                raise ValueError("Invalid Telegram configuration")
            response = client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": config.telegram_chat_id, "text": message},
            )
        elif notification.channel == "webhook" and config.webhook_url:
            url = httpx.URL(config.webhook_url)
            if url.scheme != "https" or config.webhook_url in DEMO_TARGETS:
                raise ValueError("Webhook requires an approved public HTTPS URL")
            address = approved_address(config.webhook_url)
            response = client.post(
                url.copy_with(host=address),
                headers={
                    "Host": url.netloc.decode(),
                    "Idempotency-Key": f"cloudsentinel-{notification.id}",
                },
                extensions={"sni_hostname": url.host},
                json={
                    "message": message,
                    "incident_id": notification.incident_id,
                    "kind": notification.kind,
                    "severity": notification.severity,
                },
            )
        else:
            raise ValueError("Transport unavailable")
        response.raise_for_status()


def attempt(db: Session, notification_id: int) -> None:
    now = datetime.now(UTC)
    row = db.scalar(
        select(Notification)
        .where(
            Notification.id == notification_id,
            Notification.status.in_(("pending", "retry")),
            Notification.next_attempt_at <= now,
        )
        .with_for_update(skip_locked=True)
    )
    if row is None:
        return
    incident = db.get(Incident, row.incident_id)
    resource = db.get(Resource, incident.resource_id)
    row.attempts += 1
    try:
        deliver(
            row,
            f"{row.severity} {row.kind}: {incident.rule} on {resource.name} (incident {incident.id})",
        )
    except (httpx.HTTPError, smtplib.SMTPException, ValueError, OSError):
        row.status = "failed" if row.attempts >= MAX_ATTEMPTS else "retry"
        row.next_attempt_at = now + timedelta(seconds=15 * 2 ** (row.attempts - 1))
    else:
        row.status = "sent"
        row.next_attempt_at = None
    db.commit()

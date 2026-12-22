from contextlib import closing
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import httpx
from sqlalchemy import select
from test_monitoring import METRICS

from app.core.config import settings
from app.core.database import session
from app.main import app
from app.models import Notification
from app.services import notifications


def test_notification_failure_retries_and_success_is_idempotent(
    client, bearer, monkeypatch
):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "demo-room")

    settings.cache_clear()
    auth = bearer()
    result = client.post(
        "/api/v1/resources",
        headers=auth,
        json={"name": "Mail test", "kind": "linux", "policy": {"failure_threshold": 1}},
    )
    resource_id = result.json()["id"]
    agent = client.post(
        f"/api/v1/resources/{resource_id}/agent-token", headers=auth
    ).json()["token"]
    response = client.post(
        f"/api/v1/agents/{resource_id}/telemetry",
        headers={"X-Agent-Token": agent},
        json={**METRICS, "cpu_percent": 99},
    )
    assert response.status_code == 204
    mock = Mock(side_effect=[httpx.ConnectError("fixture failure"), None])
    monkeypatch.setattr(notifications, "deliver", mock)

    with closing(app.dependency_overrides[session]()) as sessions:
        db = next(sessions)
        row = db.scalar(select(Notification).where(Notification.channel == "telegram"))
        notification_id = row.id
        notifications.attempt(db, notification_id)
        assert row.status == "retry" and row.attempts == 1
        notifications.attempt(db, notification_id)
        assert mock.call_count == 1
        row.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
        notifications.attempt(db, notification_id)
        assert row.status == "sent" and row.attempts == 2
        notifications.attempt(db, notification_id)
        assert mock.call_count == 2

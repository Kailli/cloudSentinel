import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.destinations import approved_address

TARGET = "https://status.example.test/health"


def test_login_profile_and_refresh(client: TestClient, credentials) -> None:
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "test-admin", "password": "incorrect"},
        ).status_code
        == 401
    )
    tokens = credentials("test-admin")
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    assert client.get("/api/v1/auth/me", headers=headers).json()["role"] == "admin"
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]}
        ).status_code
        == 401
    )


def test_register_list_edit_and_scope(client: TestClient, bearer) -> None:
    operator = bearer()
    data = {"name": "Health API", "kind": "api", "target": TARGET}
    registered = client.post("/api/v1/resources", json=data, headers=operator)
    assert registered.status_code == 201
    resource_id = registered.json()["id"]
    assert (
        client.post("/api/v1/resources", json=data, headers=operator).status_code == 409
    )
    assert (
        client.get("/api/v1/resources?limit=1", headers=operator).json()["total"] == 1
    )
    viewer = bearer("test-viewer")
    assert (
        client.get(f"/api/v1/resources/{resource_id}", headers=viewer).status_code
        == 404
    )
    assert (
        client.post("/api/v1/resources", json=data, headers=viewer).status_code == 403
    )
    admin = bearer("test-admin")
    assert (
        client.patch(
            f"/api/v1/resources/{resource_id}", json={"enabled": False}, headers=admin
        ).json()["enabled"]
        is False
    )


@pytest.mark.parametrize(
    "target",
    [
        "http://127.0.0.1/health",
        "http://169.254.169.254/latest/meta-data",
        "file:///etc/passwd",
        "https://user@status.example.test/health",
        "https://status.example.test/health?token=extra",
        "https://another.example.test/health",
    ],
)
def test_registration_rejects_unapproved_urls(
    client: TestClient, bearer, target: str
) -> None:
    data = {"name": "Rejected destination", "kind": "http", "target": target}
    assert (
        client.post("/api/v1/resources", json=data, headers=bearer()).status_code == 422
    )


def test_allowlist_does_not_override_address_validation(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setenv(
        "APPROVED_TARGETS", '{"https://status.example.test/health":"127.0.0.1"}'
    )
    settings.cache_clear()
    with pytest.raises(ValueError, match="public unicast"):
        approved_address(TARGET)

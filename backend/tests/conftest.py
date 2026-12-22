from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import session
from app.main import app
from app.models import Base, Role, User
from app.services.auth import hasher

PASSWORD = "cloudsentinel-test-password"
TARGET = "https://status.example.test/health"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("JWT_SECRET", "test-key-cloudsentinel-longer-than-32-bytes")
    monkeypatch.setenv(
        "APPROVED_TARGETS", '{"https://status.example.test/health":"93.184.216.34"}'
    )
    settings.cache_clear()
    db_engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(db_engine)
    hashed = hasher.hash(PASSWORD)
    with Session(db_engine) as db:
        db.add_all(Role(name=role) for role in ("admin", "operator", "viewer"))
        db.flush()
        db.add_all(
            [
                User(username="test-admin", password_hash=hashed, role="admin"),
                User(username="test-operator", password_hash=hashed, role="operator"),
                User(username="test-viewer", password_hash=hashed, role="viewer"),
            ]
        )
        db.commit()

    def test_session() -> Iterator[Session]:
        with Session(db_engine) as db:
            yield db

    app.dependency_overrides[session] = test_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(session)
        settings.cache_clear()
        db_engine.dispose()


@pytest.fixture
def credentials(client: TestClient):
    def log_in(username: str = "test-operator") -> dict[str, str]:
        response = client.post(
            "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
        )
        assert response.status_code == 200
        return response.json()

    return log_in


@pytest.fixture
def bearer(credentials):
    def headers(username: str = "test-operator") -> dict[str, str]:
        return {"Authorization": "Bearer " + credentials(username)["access_token"]}

    return headers

import pytest
from starlette.websockets import WebSocketDisconnect

from app.api import live


def test_socket_rejects_invalid_origin(client):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/v1/live"):
        pass


def test_socket_accepts_same_origin_and_returns_scoped_data(client, monkeypatch):
    monkeypatch.setattr(
        live, "snapshot", lambda token: {"resources": 2} if token == "fixture" else None
    )
    with client.websocket_connect(
        "/api/v1/live", headers={"Origin": "http://localhost:8090"}
    ) as socket:
        socket.send_json({"access_token": "fixture"})
        assert socket.receive_json() == {"resources": 2}

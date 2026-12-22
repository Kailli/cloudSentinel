from app.core.config import settings


def test_demo_uses_scoped_deduplicated_incidents_and_recovery(
    client, bearer, monkeypatch
):
    monkeypatch.setenv("DEMO_ENABLED", "true")
    settings.cache_clear()
    operator = bearer()
    viewer = bearer("test-viewer")
    assert (
        client.post("/api/v1/demo/scenarios/http-502/start", headers=viewer).status_code
        == 403
    )
    for _ in range(2):
        result = client.post("/api/v1/demo/scenarios/http-502/start", headers=operator)
        assert result.status_code == 200 and result.json()["simulated"] is True
    incidents = client.get("/api/v1/incidents?active=true", headers=operator).json()
    assert len(incidents) == 1
    incident_id = incidents[0]["id"]
    assert (
        client.post(
            "/api/v1/assistant/chat", headers=viewer, json={"incident_id": incident_id}
        ).status_code
        == 404
    )
    assistant = client.post(
        "/api/v1/assistant/chat", headers=operator, json={"incident_id": incident_id}
    )
    assert assistant.status_code == 200
    assert (
        client.post(
            "/api/v1/demo/scenarios/http-502/stop", headers=operator
        ).status_code
        == 200
    )
    assert client.get("/api/v1/incidents?active=true", headers=operator).json() == []

from test_monitoring import METRICS


def test_agents_create_one_incident_acknowledge_and_recover(client, bearer):
    headers = bearer()
    response = client.post(
        "/api/v1/resources",
        json={
            "name": "Test node",
            "kind": "linux",
            "policy": {"failure_threshold": 2, "recovery_threshold": 2},
        },
        headers=headers,
    )
    resource = response.json()["id"]
    token = client.post(
        f"/api/v1/resources/{resource}/agent-token", headers=headers
    ).json()["token"]
    path = f"/api/v1/agents/{resource}/telemetry"
    auth = {"X-Agent-Token": token}
    for _ in range(5):
        assert (
            client.post(
                path, headers=auth, json={**METRICS, "cpu_percent": 99}
            ).status_code
            == 204
        )

    incidents = client.get("/api/v1/incidents", headers=headers).json()
    assert len(incidents) == 1
    assert incidents[0]["severity"] == "CRITICAL"
    incident_id = incidents[0]["id"]
    assert len(client.get("/api/v1/notifications", headers=headers).json()) == 1
    assert (
        client.post(
            f"/api/v1/incidents/{incident_id}/investigate", headers=headers
        ).status_code
        == 409
    )
    ack = client.post(
        f"/api/v1/incidents/{incident_id}/acknowledge",
        json={"note": "Review started"},
        headers=headers,
    )
    assert ack.json()["state"] == "ACKNOWLEDGED"
    for _ in range(2):
        assert client.post(path, headers=auth, json=METRICS).status_code == 204
    detail = client.get(f"/api/v1/incidents/{incident_id}", headers=headers).json()
    assert detail["incident"]["state"] == "RESOLVED"
    assert detail["events"][0]["action"] == "resolved"
    assert len(client.get("/api/v1/notifications", headers=headers).json()) == 2

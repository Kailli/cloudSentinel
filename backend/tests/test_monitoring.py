import httpx
import pytest

from app.models import HealthCheckConfig
from app.services.checks import probe

TARGET = "https://status.example.test/health"
METRICS = {
    "cpu_percent": 25,
    "memory_percent": 30,
    "disk_percent": 40,
    "disk_free_bytes": 1024,
    "disk_read_bytes": 0,
    "disk_write_bytes": 0,
    "network_sent_bytes": 0,
    "network_received_bytes": 0,
    "uptime_seconds": 200,
    "load_average": 0.6,
    "process_count": 4,
}


def config():
    return HealthCheckConfig(
        expected_status=200, timeout_seconds=1, latency_limit_ms=1000
    )


@pytest.mark.parametrize(
    ("status", "reason"),
    [(200, "healthy"), (502, "unexpected_status"), (302, "unexpected_status")],
)
def test_http_probe_uses_pinned_address_and_never_follows_redirect(
    client, status, reason
):
    def server(request):
        assert request.url.host == "93.184.216.34"
        assert request.headers["Host"] == "status.example.test"
        assert request.extensions["sni_hostname"] == "status.example.test"
        return httpx.Response(status, headers={"Location": "http://127.0.0.1/"})

    assert probe(TARGET, config(), httpx.MockTransport(server)).reason == reason


def test_timeout_is_recorded(client):
    def server(request):
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    assert probe(TARGET, config(), httpx.MockTransport(server)).reason == "timeout"


def test_agent_requires_token_and_validates_metrics(client, bearer):
    headers = bearer()
    resource = client.post(
        "/api/v1/resources", json={"name": "Host", "kind": "linux"}, headers=headers
    ).json()
    token = client.post(
        f"/api/v1/resources/{resource['id']}/agent-token", headers=headers
    ).json()["token"]
    path = f"/api/v1/agents/{resource['id']}/telemetry"
    assert client.post(path, json=METRICS).status_code == 401
    auth = {"X-Agent-Token": token}
    assert (
        client.post(
            path, json={**METRICS, "cpu_percent": 110}, headers=auth
        ).status_code
        == 422
    )
    assert client.post(path, json=METRICS, headers=auth).status_code == 204
    snapshot = client.get(
        f"/api/v1/resources/{resource['id']}/metrics", headers=headers
    )
    assert snapshot.json()["metrics"]["cpu_percent"] == 25


def test_authenticated_database_status_creates_an_incident(client, bearer):
    operator = bearer()
    registered = client.post(
        "/api/v1/resources",
        json={"name": "DB", "kind": "postgres", "policy": {"failure_threshold": 1}},
        headers=operator,
    )
    resource_id = registered.json()["id"]
    token = client.post(
        f"/api/v1/resources/{resource_id}/agent-token", headers=operator
    ).json()["token"]
    status = client.post(
        f"/api/v1/agents/{resource_id}/service-status",
        headers={"X-Agent-Token": token},
        json={"healthy": False, "latency_ms": 490},
    )
    assert status.status_code == 204
    assert (
        client.get("/api/v1/incidents", headers=operator).json()[0]["rule"]
        == "database_failure"
    )

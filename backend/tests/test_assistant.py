import httpx

from app.core.config import settings
from app.models import Incident
from app.services import assistant


def test_assistant_provider_failure_preserves_verified_evidence(client, monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://localhost:11434")
    settings.cache_clear()

    def offline(self, *args, **kwargs):
        raise httpx.ConnectError("local model unavailable")

    monkeypatch.setattr(httpx.Client, "post", offline)
    result = assistant.explain(
        Incident(
            rule="http_availability",
            state="OPEN",
            severity="WARNING",
            evidence={"status_code": 502},
        )
    )
    assert result["provider"] == "Deterministic incident summary"
    assert "Status code: 502" in result["sections"][0]["items"]

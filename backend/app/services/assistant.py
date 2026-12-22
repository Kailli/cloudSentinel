import json
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.models import Incident

GUIDANCE = {
    "http_availability": [
        "Compare failure timestamps with application and reverse-proxy logs.",
        "Check whether recent deploys or upstream dependency failures match the timing.",
    ],
    "http_latency": [
        "Compare measured response times with the configured latency budget.",
        "Check upstream request timings and resource saturation during the same window.",
    ],
    "cpu_percent": [
        "Compare CPU utilization and system load during the incident window.",
        "Review recent workload changes and authorized host telemetry.",
    ],
    "memory_percent": [
        "Compare memory usage with workload changes and application logs."
    ],
    "disk_percent": ["Review disk usage by filesystem and recent storage growth."],
    "certificate_expiry": [
        "Verify the certificate chain and review the renewal schedule."
    ],
    "missing_heartbeat": [
        "Check the enrolled agent status and its last successful delivery."
    ],
    "database_failure": [
        "Review authorized database availability checks and connection logs."
    ],
    "container_outage": [
        "Review observations for the affected container and its dependencies."
    ],
}


class Ordering(BaseModel):
    order: list[int] = Field(min_length=1, max_length=8)


def model_order(rule: str, evidence: dict, guidance: list[str]) -> list[str] | None:
    config = settings()
    if not config.ollama_url:
        return None
    try:
        origin = urlsplit(config.ollama_url)
        if (
            origin.scheme != "http"
            or origin.hostname not in {"localhost", "127.0.0.1", "ollama"}
            or origin.username
            or origin.password
            or origin.query
            or origin.fragment
            or origin.path not in {"", "/"}
        ):
            return None
        with httpx.Client(timeout=4, follow_redirects=False, trust_env=False) as client:
            response = client.post(
                config.ollama_url.rstrip("/") + "/api/generate",
                json={
                    "model": config.ollama_model,
                    "stream": False,
                    "format": Ordering.model_json_schema(),
                    "options": {"temperature": 0, "num_predict": 80},
                    "prompt": json.dumps(
                        {
                            "instruction": "Return the zero-based indexes of these suggested investigations, in priority order. Use every index once.",
                            "rule": rule,
                            "evidence": evidence,
                            "investigations": guidance,
                        }
                    ),
                },
            )
            response.raise_for_status()
            parsed = Ordering.model_validate_json(response.json()["response"])
        if sorted(parsed.order) == list(range(len(guidance))):
            return [guidance[index] for index in parsed.order]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, ValidationError):
        return None
    return None


def explain(incident: Incident) -> dict:
    direct = [
        f"Rule: {incident.rule.replace('_', ' ')}",
        f"State: {incident.state} · severity: {incident.severity}",
        *[
            f"{key.replace('_', ' ').capitalize()}: {value}"
            for key, value in incident.evidence.items()
            if value is not None and isinstance(value, (str, int, float, bool))
        ],
    ]
    guidance = GUIDANCE.get(
        incident.rule, ["Review the recorded event evidence and recent changes."]
    )
    prioritized = model_order(incident.rule, incident.evidence, guidance)
    return {
        "provider": "Local Qwen prioritized suggestions"
        if prioritized
        else "Deterministic incident summary",
        "sections": [
            {"heading": "Confirmed observations", "items": direct},
            {
                "heading": "Possible explanations",
                "items": [
                    "Use the observations to test possible causes during investigation."
                ],
            },
            {
                "heading": "Missing evidence",
                "items": [
                    "A causal link needs supporting logs, change history, or dependency observations."
                ],
            },
            {"heading": "Suggested investigations", "items": prioritized or guidance},
        ],
    }

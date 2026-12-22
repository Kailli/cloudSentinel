from ipaddress import ip_address
from urllib.parse import urlsplit

from app.core.config import settings

HTTP_KINDS = {"http", "api", "certificate"}
DEMO_TARGETS = {
    f"http://cloudsentinel-demo:8090{path}"
    for path in ("/health", "/fault/502", "/fault/503", "/fault/timeout")
}


def approved_address(target: str) -> str:
    """Look up an enrolled URL's operator-configured address without using DNS."""
    try:
        parts = urlsplit(target)
        port = parts.port
    except ValueError as exc:
        raise ValueError("Invalid endpoint URL") from exc
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or port == 0
        or "?" in target
        or "#" in target
        or "\\" in target
        or any(char.isspace() or ord(char) < 32 for char in target)
    ):
        raise ValueError(
            "Expected an HTTP(S) URL without credentials, query, or fragment"
        )
    pinned = settings().approved_targets.get(target)
    if pinned is None:
        raise ValueError("Endpoint is missing from the server-approved target list")
    if (
        settings().demo_enabled
        and target in DEMO_TARGETS
        and pinned == "cloudsentinel-demo"
    ):
        return pinned
    try:
        address = ip_address(pinned)
    except ValueError as exc:
        raise ValueError("Approved targets must have a pinned IP address") from exc
    if not address.is_global or address.is_multicast or address.is_reserved:
        raise ValueError("Approved public targets require a public unicast address")
    return str(address)

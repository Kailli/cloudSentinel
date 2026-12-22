"""Run a PostgreSQL read-only probe or a loopback container health check."""

import argparse
import logging
import os
import time
from time import monotonic

import httpx
import psycopg

LOGGER = logging.getLogger("cloudsentinel.service_agent")


def database_healthy(dsn: str) -> bool:
    with psycopg.connect(
        dsn,
        connect_timeout=3,
        options="-c statement_timeout=3000 -c default_transaction_read_only=on",
    ) as db:
        return db.execute("SELECT 1").fetchone() == (1,)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", required=True)
    parser.add_argument("--resource", required=True, type=int)
    parser.add_argument("--kind", required=True, choices=["postgres", "container"])
    parser.add_argument("--health-url")
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.interval < 5:
        parser.error("Use a collection interval of at least five seconds")
    origin = httpx.URL(args.api)
    if origin.scheme != "https" and origin.host not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        parser.error("Use HTTPS for a remote API")
    token = os.environ.get("CLOUDSENTINEL_AGENT_TOKEN")
    if not token:
        parser.error("Set CLOUDSENTINEL_AGENT_TOKEN")
    dsn = os.environ.get("CLOUDSENTINEL_PROBE_DSN")
    if args.kind == "postgres" and not dsn:
        parser.error("Set CLOUDSENTINEL_PROBE_DSN to a read-only monitoring account")
    if args.kind == "container":
        target = httpx.URL(args.health_url or "")
        if target.scheme not in {"http", "https"} or target.host not in {
            "127.0.0.1",
            "::1",
        }:
            parser.error("Container checks require an explicit loopback IP health URL")
    logging.basicConfig(level=logging.INFO)
    with httpx.Client(timeout=4, trust_env=False, follow_redirects=False) as client:
        try:
            while True:
                started = monotonic()
                try:
                    healthy = (
                        database_healthy(dsn)
                        if args.kind == "postgres"
                        else client.get(target).is_success
                    )
                except (psycopg.Error, httpx.HTTPError):
                    healthy = False
                elapsed = min(60000, (monotonic() - started) * 1000)
                try:
                    response = client.post(
                        f"{args.api.rstrip('/')}/api/v1/agents/{args.resource}/service-status",
                        headers={"X-Agent-Token": token},
                        json={"healthy": healthy, "latency_ms": elapsed},
                    )
                    response.raise_for_status()
                except httpx.HTTPError:
                    LOGGER.warning("Service status delivery failed")
                    if args.once:
                        raise SystemExit(1) from None
                if args.once:
                    return
                time.sleep(args.interval)
        except KeyboardInterrupt:
            LOGGER.info("Service probe stopped")


if __name__ == "__main__":
    main()

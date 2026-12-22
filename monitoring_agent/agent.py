"""Collect read-only host aggregates; push a snapshot and expose Prometheus gauges."""

import argparse
import logging
import os
import time

import httpx
import psutil
from prometheus_client import Gauge, start_http_server

LOGGER = logging.getLogger("cloudsentinel.agent")


def collect(path: str) -> dict:
    disk = psutil.disk_usage(path)
    io = psutil.disk_io_counters()
    net = psutil.net_io_counters()
    return {
        "cpu_percent": psutil.cpu_percent(interval=1),
        "memory_percent": psutil.virtual_memory().percent,
        "disk_percent": disk.percent,
        "disk_free_bytes": disk.free,
        "disk_read_bytes": io.read_bytes if io else 0,
        "disk_write_bytes": io.write_bytes if io else 0,
        "network_sent_bytes": net.bytes_sent,
        "network_received_bytes": net.bytes_recv,
        "uptime_seconds": max(0, time.time() - psutil.boot_time()),
        "load_average": psutil.getloadavg()[0],
        "process_count": len(psutil.pids()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", required=True)
    parser.add_argument("--resource", type=int, required=True)
    parser.add_argument("--disk", default="/")
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--export-port", type=int, default=9108)
    parser.add_argument("--export-bind", default="127.0.0.1")
    args = parser.parse_args()
    if args.interval < 5:
        parser.error("Use a collection interval of at least five seconds")
    token = os.environ.get("CLOUDSENTINEL_AGENT_TOKEN")
    if not token:
        parser.error("Set CLOUDSENTINEL_AGENT_TOKEN")
    origin = httpx.URL(args.api)
    if origin.scheme != "https" and origin.host not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        parser.error("Use HTTPS for a remote API")
    logging.basicConfig(level=logging.INFO)
    gauges = {
        key: Gauge(f"cloudsentinel_host_{key}", f"Host {key}")
        for key in collect(args.disk)
    }
    start_http_server(args.export_port, addr=args.export_bind)
    with httpx.Client(timeout=5, trust_env=False, follow_redirects=False) as client:
        try:
            while True:
                values = collect(args.disk)
                for name, value in values.items():
                    gauges[name].set(value)
                try:
                    response = client.post(
                        f"{args.api.rstrip('/')}/api/v1/agents/{args.resource}/telemetry",
                        headers={"X-Agent-Token": token},
                        json=values,
                    )
                    response.raise_for_status()
                except httpx.HTTPError:
                    LOGGER.warning("Telemetry delivery failed")
                time.sleep(args.interval)
        except KeyboardInterrupt:
            LOGGER.info("Agent stopped")


if __name__ == "__main__":
    main()

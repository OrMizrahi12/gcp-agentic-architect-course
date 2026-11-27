#!/usr/bin/env python3
"""Local Kestrel Couriers REST Tracking & SLA API for Lesson 4.5.

Stdlib HTTP JSON server on 127.0.0.1:8091 serving three routes:
  GET    /parcels/{tracking_id}    (exposed via OpenAPIToolset)
  GET    /hubs/{hub_code}/status   (exposed via OpenAPIToolset)
  DELETE /parcels/{tracking_id}    (excluded by tool_filter!)
  GET    /health                   (liveness probe)
"""

from __future__ import annotations

import argparse
import copy
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8091

SEED_PARCELS: dict[str, dict[str, Any]] = {
    "KC-88412": {
        "tracking_id": "KC-88412",
        "hub_code": "CHI-04",
        "hub_name": "Hub 4 - Chicago",
        "service_tier": "Cold-Chain",
        "status_code": "DELAYED_HUB",
        "delay_hours": 9,
        "base_shipping_usd": 90.0,
        "eta_window": "2026-11-26 18:00 UTC",
    },
    "KC-77204": {
        "tracking_id": "KC-77204",
        "hub_code": "EWR-02",
        "hub_name": "Hub 2 - Newark",
        "service_tier": "Cold-Chain",
        "status_code": "DELAYED_WEATHER",
        "delay_hours": 14,
        "base_shipping_usd": 160.0,
        "eta_window": "2026-11-27 09:00 UTC",
    },
    "KC-90318": {
        "tracking_id": "KC-90318",
        "hub_code": "DAL-01",
        "hub_name": "Hub 1 - Dallas",
        "service_tier": "Standard",
        "status_code": "OUT_FOR_DELIVERY",
        "delay_hours": 0,
        "base_shipping_usd": 28.0,
        "eta_window": "2026-11-26 15:00 UTC",
    },
}

SEED_HUBS: dict[str, dict[str, Any]] = {
    "CHI-04": {
        "hub_code": "CHI-04",
        "hub_name": "Hub 4 - Chicago",
        "weather_alert": "NONE",
        "avg_delay_hours": 5,
        "backlog_parcels": 42,
        "sla_breach_active": False,
    },
    "EWR-02": {
        "hub_code": "EWR-02",
        "hub_name": "Hub 2 - Newark",
        "weather_alert": "COASTAL_FREEZE",
        "avg_delay_hours": 11,
        "backlog_parcels": 138,
        "sla_breach_active": True,
    },
    "DAL-01": {
        "hub_code": "DAL-01",
        "hub_name": "Hub 1 - Dallas",
        "weather_alert": "NONE",
        "avg_delay_hours": 0,
        "backlog_parcels": 7,
        "sla_breach_active": False,
    },
}


class KestrelTrackingServer(ThreadingHTTPServer):
    """ThreadingHTTPServer holding isolated in-memory parcel/hub data."""

    allow_reuse_address = True

    def __init__(
        self, server_address: tuple[str, int], quiet: bool = False
    ):
        self.parcels = copy.deepcopy(SEED_PARCELS)
        self.hubs = copy.deepcopy(SEED_HUBS)
        self.lock = threading.Lock()
        self.quiet = quiet
        super().__init__(server_address, KestrelTrackingHandler)


class KestrelTrackingHandler(BaseHTTPRequestHandler):
    """Minimal JSON handler for Kestrel's REST Tracking & SLA API."""

    server: KestrelTrackingServer

    def log_message(self, format: str, *args: Any) -> None:
        if self.server.quiet:
            return
        line = f"[API] {self.command} {self.path} -> {args[1]}"
        print(line[:76], flush=True)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        if path == "/health":
            self._send_json(200, {"status": "ok", "service": "kestrel-api"})
            return

        parts = [p for p in path.split("/") if p]
        if len(parts) == 2 and parts[0] == "parcels":
            tid = parts[1].strip().upper()
            with self.server.lock:
                record = self.server.parcels.get(tid)
            if record is None:
                self._send_json(
                    404,
                    {
                        "status": "error",
                        "tracking_id": tid,
                        "error_message": f"Parcel '{tid}' not found.",
                    },
                )
                return
            self._send_json(200, {"status": "ok", **record})
            return

        if len(parts) == 3 and parts[0] == "hubs" and parts[2] == "status":
            code = parts[1].strip().upper()
            with self.server.lock:
                hub = self.server.hubs.get(code)
            if hub is None:
                self._send_json(
                    404,
                    {
                        "status": "error",
                        "hub_code": code,
                        "error_message": (
                            f"Unknown hub '{code}'. Use CHI-04, EWR-02, "
                            "or DAL-01."
                        ),
                    },
                )
                return
            self._send_json(200, {"status": "ok", **hub})
            return

        self._send_json(
            404,
            {"status": "error", "error_message": f"Unknown route: {path}"},
        )

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        parts = [p for p in path.split("/") if p]
        if len(parts) == 2 and parts[0] == "parcels":
            tid = parts[1].strip().upper()
            with self.server.lock:
                removed = self.server.parcels.pop(tid, None)
            if removed is None:
                self._send_json(
                    404,
                    {
                        "status": "error",
                        "tracking_id": tid,
                        "error_message": f"Parcel '{tid}' not found.",
                    },
                )
                return
            self._send_json(
                200,
                {
                    "status": "deleted",
                    "tracking_id": tid,
                    "warning": "Destructive admin route executed.",
                },
            )
            return

        self._send_json(
            404,
            {"status": "error", "error_message": f"Unknown route: {path}"},
        )


def create_server(
    host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, quiet: bool = False
) -> KestrelTrackingServer:
    """Instantiate KestrelTrackingServer without blocking."""
    return KestrelTrackingServer((host, port), quiet=quiet)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run Kestrel Couriers local REST Tracking & SLA API."
    )
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    srv = create_server(args.host, args.port, quiet=args.quiet)
    print(f"Kestrel API listening on http://{args.host}:{args.port}")
    print("Routes: GET /parcels/{id}, GET /hubs/{code}/status, DELETE ...")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Kestrel Tracking API.")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Kestrel Couriers minimal JSON-RPC 2.0 stdio MCP server (stdlib only).

Demonstrates the MCP stdio transport rules verified against MCP 2026-07-28
(and dual-era compatibility with 2025-11-25 initialize handshakes):
  - stdin  : newline-delimited UTF-8 JSON-RPC 2.0 requests/notifications
  - stdout : strictly newline-delimited JSON-RPC 2.0 responses ONLY
  - stderr : ALL operational logs, debug lines, and diagnostics

NEVER print debug output to stdout on a stdio MCP server: any non-JSON line
corrupts the framing stream and breaks the MCP client parser.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

SUPPORTED_VERSIONS = ["2026-07-28", "2025-11-25"]
SERVER_INFO = {"name": "kestrel-dispatch-stdio-mcp", "version": "1.0.0"}
TRACKING_RE = re.compile(r"^KC-[0-9]{5}$")

PARCELS: dict[str, dict[str, Any]] = {
    "KC-88412": {
        "tracking_id": "KC-88412",
        "status": "IN_TRANSIT",
        "hub": "Chicago Midwest Hub",
        "eta_utc": "2026-11-27T18:00:00Z",
        "customs_hold": False,
        "sla_tier": "EXPRESS_24H",
    },
    "KC-90215": {
        "tracking_id": "KC-90215",
        "status": "CUSTOMS_HOLD",
        "hub": "Newark Gateway",
        "eta_utc": "PENDING_DOCS",
        "customs_hold": True,
        "sla_tier": "INTL_PRIORITY",
    },
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "lookup_parcel",
        "title": "Kestrel Parcel Lookup",
        "description": "Look up live status and hub for a Kestrel parcel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracking_id": {
                    "type": "string",
                    "description": "Parcel ID matching KC-NNNNN",
                }
            },
            "required": ["tracking_id"],
        },
    }
]

RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "kestrel://policies/express-sla",
        "name": "Kestrel Express SLA",
        "mimeType": "text/plain",
        "description": "Read-only SLA window (application-controlled).",
    }
]

PROMPTS: list[dict[str, Any]] = [
    {
        "name": "parcel_escalation_brief",
        "description": "User-selected template for delayed parcel triage.",
        "arguments": [
            {"name": "tracking_id", "required": True},
        ],
    }
]


def log_stderr(message: str) -> None:
    """Write server diagnostics strictly to stderr, never stdout."""
    sys.stderr.write(f"[kestrel-stdio stderr] {message}\n")
    sys.stderr.flush()


def server_capabilities() -> dict[str, Any]:
    """Advertise Tools, Resources, and Prompts primitives."""
    return {
        "tools": {"listChanged": False},
        "resources": {"subscribe": False, "listChanged": False},
        "prompts": {"listChanged": False},
    }


def execute_lookup_parcel(arguments: dict[str, Any]) -> dict[str, Any]:
    """Run lookup_parcel and return MCP content + structuredContent."""
    tracking_id = str(arguments.get("tracking_id", "")).strip().upper()
    if not TRACKING_RE.match(tracking_id):
        return {
            "resultType": "complete",
            "content": [
                {
                    "type": "text",
                    "text": f"Invalid tracking_id '{tracking_id}'. "
                    "Expected format KC-NNNNN.",
                }
            ],
            "structuredContent": {
                "error_code": "INVALID_TRACKING_ID",
                "tracking_id": tracking_id,
            },
            "isError": True,
        }

    record = PARCELS.get(tracking_id)
    if record is None:
        return {
            "resultType": "complete",
            "content": [
                {"type": "text", "text": f"Parcel {tracking_id} not found."}
            ],
            "structuredContent": {
                "error_code": "NOT_FOUND",
                "tracking_id": tracking_id,
            },
            "isError": True,
        }

    summary = (
        f"Parcel {record['tracking_id']}: {record['status']} at "
        f"{record['hub']} (ETA {record['eta_utc']})"
    )
    return {
        "resultType": "complete",
        "content": [{"type": "text", "text": summary}],
        "structuredContent": record,
        "isError": False,
    }


def handle_jsonrpc_message(
    msg: dict[str, Any],
    *,
    server_info: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 request/notification.

    Returns a JSON-RPC response dict, or None for notifications (no id).
    Supports both 2026-07-28 stateless discovery (server/discover + _meta)
    and 2025-11-25 initialize / notifications/initialized handshakes.
    """
    info = server_info or SERVER_INFO
    if msg.get("jsonrpc") != "2.0" or "method" not in msg:
        return {
            "jsonrpc": "2.0",
            "id": msg.get("id"),
            "error": {"code": -32600, "message": "Invalid JSON-RPC Request"},
        }

    method = msg["method"]
    req_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications carry no id and expect no JSON-RPC response frame.
    if req_id is None:
        if method == "notifications/initialized":
            log_stderr("Received notifications/initialized (ready for RPC)")
        elif method == "notifications/cancelled":
            log_stderr(f"Cancellation notice: {params}")
        return None

    # Validate protocolVersion if supplied in _meta (2026-07-28 modern core).
    meta = params.get("_meta") if isinstance(params, dict) else None
    if isinstance(meta, dict):
        req_ver = meta.get("io.modelcontextprotocol/protocolVersion")
        if req_ver and req_ver not in SUPPORTED_VERSIONS:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32022,
                    "message": "Unsupported protocol version",
                    "data": {
                        "supported": SUPPORTED_VERSIONS,
                        "requested": req_ver,
                    },
                },
            }

    if method == "initialize":
        client_ver = params.get("protocolVersion", "2025-11-25")
        negotiated = (
            client_ver if client_ver in SUPPORTED_VERSIONS else "2025-11-25"
        )
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": server_capabilities(),
                "serverInfo": info,
            },
        }

    if method == "server/discover":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "resultType": "complete",
                "supportedVersions": SUPPORTED_VERSIONS,
                "capabilities": server_capabilities(),
                "_meta": {"io.modelcontextprotocol/serverInfo": info},
            },
        }

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"resultType": "complete", "tools": TOOLS},
        }

    if method == "resources/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"resultType": "complete", "resources": RESOURCES},
        }

    if method == "prompts/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"resultType": "complete", "prompts": PROMPTS},
        }

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if tool_name != "lookup_parcel":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32602,
                    "message": f"Unknown tool: {tool_name}",
                },
            }
        result = execute_lookup_parcel(arguments)
        result["_meta"] = {"io.modelcontextprotocol/serverInfo": info}
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(corrupt_stdout_demo: bool = False) -> int:
    """Read JSON-RPC lines from stdin and emit JSON-RPC replies to stdout."""
    env_tag = os.environ.get("KESTREL_LOCAL_ENV", "local-dev")
    log_stderr(
        f"Started stdio subprocess (auth=OS env '{env_tag}', not HTTP OAuth)"
    )

    if corrupt_stdout_demo:
        # Deliberate anti-pattern demo: debug line printed to stdout!
        sys.stdout.write("DEBUG: server starting up...\n")
        sys.stdout.flush()

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        log_stderr(f"Handling method={msg.get('method')} id={msg.get('id')}")
        reply = handle_jsonrpc_message(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply, separators=(",", ":")) + "\n")
            sys.stdout.flush()

    log_stderr("stdin closed (EOF) -> clean subprocess exit")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--corrupt-stdout-demo",
        action="store_true",
        help="Print a non-JSON debug line to stdout to prove the framing trap",
    )
    args = parser.parse_args(argv)
    return serve_stdio(corrupt_stdout_demo=args.corrupt_stdout_demo)


if __name__ == "__main__":
    raise SystemExit(main())

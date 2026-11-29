#!/usr/bin/env python3
"""Kestrel Couriers local stdio MCP server (Module 3, Lesson 3.2).

Zero-dependency JSON-RPC 2.0 MCP server over newline-delimited stdin/stdout.
Exposes three tools against Kestrel's legacy parcel ledger:
  - lookup_parcel      (read-only, promoted to eager in workspace config)
  - check_sla_risk     (read-only, lazy-loaded by default)
  - purge_test_ledger  (destructive fixture reset, hidden via disabledTools)

All diagnostics write strictly to stderr so stdout stays valid JSON-RPC 2.0.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# Reuse sibling tracking_service.py from Lesson 3.1 when present.
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

try:
    import tracking_service  # type: ignore
except ImportError:
    tracking_service = None

_FALLBACK_LEDGER: dict[str, dict] = {
    "KSL-1042": {
        "tracking_id": "KSL-1042",
        "status": "delivered",
        "last_hub": "DEN-HUB-01",
        "declared_value_usd": 42.0,
        "history": ["label_created@ORD-HUB-02", "delivered@DEN-HUB-01"],
    },
    "KSL-2088": {
        "tracking_id": "KSL-2088",
        "status": "exception",
        "last_hub": "LAX-HUB-04",
        "declared_value_usd": 125.0,
        "history": ["label_created@SFO-HUB-01", "exception@LAX-HUB-04"],
    },
    "KSL-3105": {
        "tracking_id": "KSL-3105",
        "status": "in_transit",
        "last_hub": "DAL-HUB-02",
        "declared_value_usd": 68.5,
        "history": ["label_created@ATL-HUB-01", "in_transit@DAL-HUB-02"],
    },
}

SERVER_INFO = {"name": "kestrel-tracker", "version": "1.0.0"}
SERVER_INSTRUCTIONS = (
    "Use lookup_parcel to inspect Kestrel legacy parcel state and "
    "check_sla_risk to classify SLA escalation priority."
)

TOOLS = [
    {
        "name": "lookup_parcel",
        "description": "Look up a Kestrel parcel record by tracking ID (e.g. KSL-2088).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracking_id": {
                    "type": "string",
                    "description": "Parcel tracking identifier such as KSL-2088.",
                }
            },
            "required": ["tracking_id"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
    },
    {
        "name": "check_sla_risk",
        "description": "Evaluate Kestrel SLA escalation risk for a parcel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracking_id": {
                    "type": "string",
                    "description": "Parcel tracking identifier such as KSL-2088.",
                }
            },
            "required": ["tracking_id"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
    },
    {
        "name": "purge_test_ledger",
        "description": "Destructively clear in-memory test fixtures (filter out for agents).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "confirm": {
                    "type": "boolean",
                    "description": "Must be true to purge the fixture ledger.",
                }
            },
            "required": ["confirm"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
    },
]


def _get_parcel(tracking_id: str) -> dict | None:
    if tracking_service is not None:
        return tracking_service.lookup_parcel(tracking_id)
    key = tracking_id.strip().upper()
    rec = _FALLBACK_LEDGER.get(key)
    return {**rec, "history": list(rec["history"])} if rec else None


def _call_tool(name: str, args: dict) -> tuple[dict, bool]:
    env_label = os.environ.get("KESTREL_ENV", "local")
    if name == "lookup_parcel":
        tid = str(args.get("tracking_id", "")).strip()
        parcel = _get_parcel(tid)
        if parcel is None:
            return {"error": f"Parcel not found: {tid}", "env": env_label}, True
        return {"env": env_label, "parcel": parcel}, False

    if name == "check_sla_risk":
        tid = str(args.get("tracking_id", "")).strip()
        parcel = _get_parcel(tid)
        if parcel is None:
            return {"error": f"Parcel not found: {tid}", "env": env_label}, True
        status = parcel["status"]
        value = float(parcel["declared_value_usd"])
        reasons: list[str] = []
        if status == "exception":
            reasons.append("active_hub_exception")
        if value >= 100.0:
            reasons.append("high_declared_value_usd>=100")
        if reasons:
            risk, action = "HIGH", "Escalate to Kestrel hub supervisor within 2 hours."
        elif status == "in_transit":
            risk, action = "WATCH", "Monitor next hub scan."
        else:
            risk, action = "CLEAR", "No SLA action required."
        return {
            "env": env_label,
            "tracking_id": parcel["tracking_id"],
            "status": status,
            "last_hub": parcel["last_hub"],
            "declared_value_usd": value,
            "sla_risk": risk,
            "reasons": reasons,
            "recommended_action": action,
        }, False

    if name == "purge_test_ledger":
        if args.get("confirm") is not True:
            return {"error": "Refusing purge without confirm=true"}, True
        target = tracking_service.PARCEL_LEDGER if tracking_service else _FALLBACK_LEDGER
        cleared = len(target)
        target.clear()
        return {"purged_count": cleared, "env": env_label}, False

    return {"error": f"Unknown tool: {name}"}, True


def _write(message: dict) -> None:
    sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def handle_request(req: dict) -> dict | None:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "initialize":
        proto = params.get("protocolVersion") or "2025-06-18"
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": SERVER_INSTRUCTIONS,
            },
        }
    if method.startswith("notifications/"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        payload, is_err = _call_tool(params.get("name", ""), params.get("arguments") or {})
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(payload)}],
                "isError": is_err,
            },
        }
    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stderr.write(f"[kestrel-tracker] invalid JSON: {exc}\n")
            continue
        resp = handle_request(req)
        if resp is not None:
            _write(resp)


if __name__ == "__main__":
    main()

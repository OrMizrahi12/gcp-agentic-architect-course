#!/usr/bin/env python3
"""Lesson 5.6: Inspect Google Cloud managed MCP catalogs, tool_filter, and live queries.

Every output line is constrained to <= 76 characters so terminal demos stay
legible at 22 pt on a 1920x1080 capture frame.

Examples:
  python3 inspect_mcp_tools.py --offline-test
  python3 inspect_mcp_tools.py --compare
  python3 inspect_mcp_tools.py --query --project "$PROJECT_ID"
  python3 inspect_mcp_tools.py --check-iam
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

# Ensure sibling package kestrel_mcp_agent is importable from any working dir.
THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from kestrel_mcp_agent.agent import (  # noqa: E402
    BIGQUERY_MCP_URL,
    CLOUDSQL_READONLY_MCP_URL,
    DEFAULT_PROJECT_ID,
    READONLY_BQ_TOOLS,
    DynamicGcpTokenProvider,
)

CLOUDSQL_FULL_MCP_URL = "https://sqladmin.googleapis.com/mcp"
MCP_PROTOCOL_VERSION = "2026-07-28"
MAX_LINE_WIDTH = 76

# Verified live snapshots from 2026-11-26 for deterministic --offline-test runs.
OFFLINE_BIGQUERY_TOOLS: list[dict[str, Any]] = [
    {"name": "list_dataset_ids", "readOnly": True},
    {"name": "get_dataset_info", "readOnly": True},
    {"name": "list_table_ids", "readOnly": True},
    {"name": "get_table_info", "readOnly": True},
    {"name": "execute_sql_readonly", "readOnly": True},
    {"name": "execute_sql", "readOnly": False},
    {"name": "get_query_results", "readOnly": True},
    {"name": "cancel_job", "readOnly": False},
    {"name": "get_job", "readOnly": True},
]

OFFLINE_CLOUDSQL_FULL_TOOLS: list[str] = [
    "list_instances", "get_instance", "create_instance", "execute_sql",
    "execute_sql_readonly", "get_operation", "create_user", "update_user",
    "clone_instance", "update_instance", "list_users", "create_backup",
    "restore_backup", "import_data", "postgres_upgrade_precheck",
]

OFFLINE_CLOUDSQL_RO_TOOLS: list[str] = [
    "list_instances", "get_instance", "execute_sql_readonly",
    "get_operation", "list_users", "postgres_upgrade_precheck",
]

OFFLINE_DELAY_ROWS: list[dict[str, Any]] = [
    {"hub": "BOS-HUB", "parcels": 3, "avg_delay_h": 4.0, "max_delay_h": 6},
    {"hub": "ORD-HUB", "parcels": 2, "avg_delay_h": 7.5, "max_delay_h": 12},
    {"hub": "DEN-HUB", "parcels": 1, "avg_delay_h": 5.0, "max_delay_h": 5},
]


def apply_tool_filter(
    tools: list[dict[str, Any]], allowlist: list[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split discovered tools into (kept, blocked) using an explicit allowlist."""
    allowed = set(allowlist)
    kept = [t for t in tools if t["name"] in allowed]
    blocked = [t for t in tools if t["name"] not in allowed]
    return kept, blocked


def evaluate_dual_gate_iam(
    roles: set[str], *, is_google_cloud_mcp: bool = True
) -> dict[str, Any]:
    """Evaluate Google Cloud MCP Dual-Gate IAM requirements for BigQuery read-only."""
    if not is_google_cloud_mcp:
        return {
            "allowed": True,
            "gate1_mcp_tool_user": "N/A (non-Cloud Google MCP)",
            "gate2_service_data": "API key / OAuth scope",
            "diagnosis": "Non-Cloud MCP servers do not use roles/mcp.toolUser.",
        }

    has_mcp = "roles/mcp.toolUser" in roles
    has_job = "roles/bigquery.jobUser" in roles
    has_viewer = "roles/bigquery.dataViewer" in roles
    has_editor = "roles/bigquery.dataEditor" in roles

    if not has_mcp:
        diag = "403 Gate 1: missing roles/mcp.toolUser (mcp.tools.call)"
    elif not (has_job and has_viewer):
        missing = [
            r for r, ok in (
                ("bigquery.jobUser", has_job),
                ("bigquery.dataViewer", has_viewer),
            )
            if not ok
        ]
        diag = f"403 Gate 2: missing {', '.join(missing)}"
    elif has_editor:
        diag = "WARN over-privileged: remove roles/bigquery.dataEditor"
    else:
        diag = "PASS: Dual-Gate least-privilege read-only satisfied"

    return {
        "allowed": has_mcp and has_job and has_viewer,
        "least_privilege": has_mcp and has_job and has_viewer and not has_editor,
        "gate1_mcp_tool_user": has_mcp,
        "gate2_bigquery_job_user": has_job,
        "gate2_bigquery_data_viewer": has_viewer,
        "has_excess_data_editor": has_editor,
        "diagnosis": diag,
    }


def mcp_post(
    url: str,
    method: str,
    params: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: float = 20.0,
) -> dict[str, Any]:
    """Send a stateless MCP 2026-07-28 JSON-RPC 2.0 POST request."""
    merged_params = dict(params)
    merged_params.setdefault(
        "_meta", {"io.modelcontextprotocol/protocolVersion": MCP_PROTOCOL_VERSION}
    )
    payload = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": merged_params}
    ).encode("utf-8")
    req_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
        "Mcp-Method": method,
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=payload, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    return json.loads(raw)


def fetch_tools_live(url: str) -> list[dict[str, Any]]:
    """Call unauthenticated tools/list on a Google Cloud remote MCP endpoint."""
    data = mcp_post(url, "tools/list", {})
    raw_tools = data.get("result", {}).get("tools", [])
    return [
        {
            "name": t["name"],
            "readOnly": bool(t.get("annotations", {}).get("readOnlyHint", False)),
        }
        for t in raw_tools
    ]


def format_compare_lines(
    bq_tools: list[dict[str, Any]],
    sql_full_count: int,
    sql_ro_tools: list[str],
) -> list[str]:
    """Render <= 76-char comparison table of BEFORE vs AFTER scoping."""
    kept, blocked = apply_tool_filter(bq_tools, READONLY_BQ_TOOLS)
    lines = [
        "=" * 74,
        "BIGQUERY MCP TOOL CATALOG: BEFORE vs AFTER ADK tool_filter",
        f"Endpoint: {BIGQUERY_MCP_URL}",
        "-" * 74,
        f"BEFORE (unfiltered): {len(bq_tools)} tools exposed to the model",
    ]
    for t in bq_tools:
        tag = "RO" if t["readOnly"] else "RW!"
        status = "ALLOW" if t in kept else "BLOCK"
        lines.append(f"  [{status:5s}] {t['name']:<24s} ({tag})")
    lines.extend(
        [
            "-" * 74,
            f"AFTER  (tool_filter): {len(kept)} allowed, {len(blocked)} blocked",
            "Blocked write/cancel tools: execute_sql, cancel_job",
            "=" * 74,
            "CLOUD SQL SERVER-SIDE TOOLSET URL (trimmed before ADK sees it)",
            f"  /mcp          : {sql_full_count:2d} tools (includes create/delete/write)",
            f"  /mcp/readonly : {len(sql_ro_tools):2d} tools ({', '.join(sql_ro_tools[:2])}...)",
            "=" * 74,
        ]
    )
    return lines


def format_delay_rows(rows: list[dict[str, Any]], project_id: str, mode: str) -> list[str]:
    """Render <= 76-char Kestrel parcel delay summary table."""
    lines = [
        f"KESTREL DELAY SUMMARY via execute_sql_readonly ({mode})",
        f"Project: {project_id}  Dataset: kestrel_ops.parcel_delays",
        "-" * 74,
        f"{'HUB':<12s} {'PARCELS':>8s} {'AVG_DELAY_H':>13s} {'MAX_DELAY_H':>13s}",
        "-" * 74,
    ]
    for row in rows:
        lines.append(
            f"{str(row['hub']):<12s} {int(row['parcels']):>8d} "
            f"{float(row['avg_delay_h']):>13.1f} {int(row['max_delay_h']):>13d}"
        )
    lines.append("-" * 74)
    return lines


def format_iam_matrix() -> list[str]:
    """Render <= 76-char Dual-Gate IAM check summary."""
    scenarios = [
        ("Only roles/mcp.toolUser", {"roles/mcp.toolUser"}),
        (
            "Only BigQuery roles",
            {"roles/bigquery.jobUser", "roles/bigquery.dataViewer"},
        ),
        (
            "Dual-Gate least privilege",
            {
                "roles/mcp.toolUser",
                "roles/bigquery.jobUser",
                "roles/bigquery.dataViewer",
            },
        ),
    ]
    lines = [
        "=" * 74,
        "DUAL-GATE IAM CHECK FOR GOOGLE CLOUD MANAGED MCP SERVERS",
        "-" * 74,
    ]
    for label, role_set in scenarios:
        res = evaluate_dual_gate_iam(role_set)
        verdict = "PASS" if res["least_privilege"] else "FAIL"
        lines.append(f"[{verdict}] {label}")
        lines.append(f"  -> {res['diagnosis']}")
    lines.append("=" * 74)
    return lines


def _normalize_bq_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize BigQuery MCP `schema.fields` + `rows[].f[].v` or flat dict rows."""
    raw_rows = payload.get("rows")
    if not isinstance(raw_rows, list):
        return []
    fields = [
        f["name"]
        for f in payload.get("schema", {}).get("fields", [])
        if isinstance(f, dict) and "name" in f
    ]
    normalized: list[dict[str, Any]] = []
    for row in raw_rows:
        if isinstance(row, dict) and isinstance(row.get("f"), list) and fields:
            values = [
                cell.get("v") if isinstance(cell, dict) else cell
                for cell in row["f"]
            ]
            normalized.append(dict(zip(fields, values)))
        elif isinstance(row, dict):
            normalized.append(row)
    return normalized


def parse_bq_mcp_rows(response: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract hub summary rows from BigQuery MCP execute_sql_readonly JSON-RPC reply."""
    result = response.get("result", {})
    if "structuredContent" in result and isinstance(result["structuredContent"], dict):
        rows = _normalize_bq_rows(result["structuredContent"])
        if rows:
            return rows
    for item in result.get("content", []):
        if item.get("type") == "text":
            try:
                parsed = json.loads(item["text"])
                if isinstance(parsed, list):
                    return parsed
                if isinstance(parsed, dict):
                    rows = _normalize_bq_rows(parsed)
                    if rows:
                        return rows
            except json.JSONDecodeError:
                continue
    return []


def run_live_query(project_id: str) -> list[dict[str, Any]]:
    """Run Kestrel delay aggregation through BigQuery MCP execute_sql_readonly."""
    provider = DynamicGcpTokenProvider(project_id=project_id)
    headers = provider.get_headers()
    sql = (
        f"SELECT hub, COUNT(*) AS parcels, "
        f"ROUND(AVG(delay_hours), 1) AS avg_delay_h, "
        f"MAX(delay_hours) AS max_delay_h "
        f"FROM `{project_id}.kestrel_ops.parcel_delays` "
        f"GROUP BY hub ORDER BY max_delay_h DESC"
    )
    resp = mcp_post(
        BIGQUERY_MCP_URL,
        "tools/call",
        {
            "name": "execute_sql_readonly",
            "arguments": {"projectId": project_id, "query": sql},
        },
        headers=headers,
        timeout=30.0,
    )
    if "error" in resp:
        raise RuntimeError(f"MCP error: {resp['error']}")
    return parse_bq_mcp_rows(resp)


def _write_receipt(filename: str, payload: dict[str, Any]) -> None:
    receipt_dir = os.environ.get("L56_RECEIPT_DIR", "").strip()
    if not receipt_dir:
        return
    dest = Path(receipt_dir)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / filename).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def emit(lines: list[str]) -> None:
    for line in lines:
        if len(line) > MAX_LINE_WIDTH:
            raise AssertionError(f"Line exceeds {MAX_LINE_WIDTH} chars: {line!r}")
        print(line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=DEFAULT_PROJECT_ID)
    parser.add_argument("--compare", action="store_true", help="Compare live tool catalogs")
    parser.add_argument("--query", action="store_true", help="Run live BigQuery MCP query")
    parser.add_argument("--check-iam", action="store_true", help="Print Dual-Gate IAM table")
    parser.add_argument(
        "--offline-test",
        action="store_true",
        help="Run deterministic offline verification with captured live snapshots",
    )
    args = parser.parse_args(argv)

    if args.offline_test:
        emit(
            format_compare_lines(
                OFFLINE_BIGQUERY_TOOLS,
                len(OFFLINE_CLOUDSQL_FULL_TOOLS),
                OFFLINE_CLOUDSQL_RO_TOOLS,
            )
        )
        emit(format_iam_matrix())
        emit(format_delay_rows(OFFLINE_DELAY_ROWS, args.project, "offline-fixture"))
        return 0

    did_any = False
    if args.compare:
        did_any = True
        bq_tools = fetch_tools_live(BIGQUERY_MCP_URL)
        sql_full = fetch_tools_live(CLOUDSQL_FULL_MCP_URL)
        sql_ro = fetch_tools_live(CLOUDSQL_READONLY_MCP_URL)
        kept, blocked = apply_tool_filter(bq_tools, READONLY_BQ_TOOLS)
        _write_receipt(
            "live-compare.json",
            {
                "bigquery_url": BIGQUERY_MCP_URL,
                "bigquery_tool_count": len(bq_tools),
                "bigquery_tools": bq_tools,
                "bigquery_allowed": [t["name"] for t in kept],
                "bigquery_blocked": [t["name"] for t in blocked],
                "cloudsql_full_url": CLOUDSQL_FULL_MCP_URL,
                "cloudsql_full_count": len(sql_full),
                "cloudsql_readonly_url": CLOUDSQL_READONLY_MCP_URL,
                "cloudsql_readonly_tools": [t["name"] for t in sql_ro],
            },
        )
        emit(format_compare_lines(bq_tools, len(sql_full), [t["name"] for t in sql_ro]))

    if args.check_iam:
        did_any = True
        _write_receipt(
            "live-iam-check.json",
            {
                "project_id": args.project,
                "only_mcp": evaluate_dual_gate_iam({"roles/mcp.toolUser"}),
                "only_bq": evaluate_dual_gate_iam(
                    {"roles/bigquery.jobUser", "roles/bigquery.dataViewer"}
                ),
                "dual_gate_least_privilege": evaluate_dual_gate_iam(
                    {
                        "roles/mcp.toolUser",
                        "roles/bigquery.jobUser",
                        "roles/bigquery.dataViewer",
                    }
                ),
            },
        )
        emit(format_iam_matrix())

    if args.query:
        did_any = True
        try:
            rows = run_live_query(args.project)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:160]
            print(f"HTTP {exc.code} from BigQuery MCP: {body}", file=sys.stderr)
            return 1
        _write_receipt(
            "live-query.json",
            {
                "project_id": args.project,
                "endpoint": BIGQUERY_MCP_URL,
                "tool": "execute_sql_readonly",
                "dataset": "kestrel_ops.parcel_delays",
                "rows": rows,
            },
        )
        emit(format_delay_rows(rows, args.project, "live-mcp"))

    if not did_any:
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

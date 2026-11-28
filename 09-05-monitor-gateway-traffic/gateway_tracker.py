#!/usr/bin/env python3
"""Kestrel Couriers — Agent Gateway Traffic & Multi-Hop Trace Tracker.

Reconstructs a 4-hop multi-agent incident from correlated Cloud Logging
and Cloud Trace data under one shared W3C trace_id, attributes verified
SPIFFE agent identities + delegated end users per hop, isolates blocked
shadow-MCP calls, and prints copy-pasteable forensic filter queries.

Zero cloud spend ($0.00/hr idle). Stdlib Python 3 only.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

DEFAULT_DATA = Path(__file__).with_name("sample_gateway_events.json")
TRACEPARENT_RE = re.compile(
    r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$"
)
BAR = "=" * 74
RULE = "-" * 74


def load_dataset(path: Path | str = DEFAULT_DATA) -> dict[str, Any]:
    """Load correlated gateway logs, spans, and metrics JSON."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_traceparent(header: str) -> dict[str, str]:
    """Parse a W3C traceparent header (00-TRACE_ID-SPAN_ID-FLAGS)."""
    match = TRACEPARENT_RE.match(header or "")
    if not match:
        raise ValueError(f"Invalid W3C traceparent header: {header!r}")
    return {
        "version": "00",
        "trace_id": match.group(1),
        "span_id": match.group(2),
        "trace_flags": match.group(3),
    }


def _short_spiffe(spiffe_id: str | None) -> str:
    if not spiffe_id:
        return "end-user (OIDC)"
    if "/reasoningEngines/" in spiffe_id:
        tail = spiffe_id.split("/reasoningEngines/", 1)[1]
        return f"spiffe://.../reasoningEngines/{tail}"
    return spiffe_id


def reconstruct_hop_chain(data: dict[str, Any]) -> dict[str, Any]:
    """Verify W3C trace_id continuity and parent-child span DAG."""
    expected_trace = data["trace_id"]
    spans = data["cloud_trace_spans"]
    span_index = {s["spanId"]: s for s in spans}
    orphans: list[str] = []
    hops_out: list[dict[str, Any]] = []

    for span in spans:
        parent = span.get("parentSpanId")
        if parent is not None and parent not in span_index:
            orphans.append(span["spanId"])

    for entry in sorted(data["gateway_logs"], key=lambda e: e["hop"]):
        tp = parse_traceparent(entry["traceparent"])
        trace_ok = tp["trace_id"] == expected_trace
        parent_id = entry.get("parentSpanId")
        parent_linked = parent_id is None or parent_id in span_index
        if not parent_linked:
            orphans.append(entry["spanId"])
        info = entry["jsonPayload"]["agentGatewayInfo"]
        hops_out.append(
            {
                "hop": entry["hop"],
                "path_type": entry["path_type"],
                "gateway": entry["resource"]["labels"]["gateway_name"],
                "span_id": entry["spanId"],
                "parent_span_id": parent_id,
                "trace_id": tp["trace_id"],
                "trace_flags": tp["trace_flags"],
                "trace_match": trace_ok,
                "parent_linked": parent_linked,
                "caller": (
                    info.get("callerAgentName") or info.get("endUser")
                ),
                "destination": info["destinationName"],
                "operation": info["operation"],
                "status": entry["httpRequest"]["status"],
                "decision": info["policyDecision"],
            }
        )

    sdk_spans = [s for s in spans if s["layer"] == "AGENT_SDK"]
    gw_spans = [s for s in spans if s["layer"] == "GATEWAY"]
    ma_spans = [s for s in spans if s["layer"] == "MODEL_ARMOR"]

    all_linked = (
        len(orphans) == 0
        and all(h["trace_match"] and h["parent_linked"] for h in hops_out)
    )
    return {
        "trace_id": expected_trace,
        "connected": all_linked,
        "orphan_spans": orphans,
        "hop_count": len(hops_out),
        "gateway_span_count": len(gw_spans),
        "sdk_span_count": len(sdk_spans),
        "model_armor_span_count": len(ma_spans),
        "hops": hops_out,
    }


def attribute_identities(data: dict[str, Any]) -> dict[str, Any]:
    """Answer who called what tool on whose behalf across all 4 hops."""
    records: list[dict[str, Any]] = []
    dual_hops: list[dict[str, Any]] = []
    blocked_hops: list[dict[str, Any]] = []

    for entry in sorted(data["gateway_logs"], key=lambda e: e["hop"]):
        payload = entry["jsonPayload"]
        info = payload["agentGatewayInfo"]
        mcp = payload.get("mcpInfo") or {}
        ma = payload["serviceExtensionsInfo"]["modelArmor"]
        iap = payload["serviceExtensionsInfo"]["iap"]
        rec = {
            "hop": entry["hop"],
            "path_type": entry["path_type"],
            "caller_agent": info.get("callerAgentName"),
            "caller_spiffe_id": info.get("callerSpiffeId"),
            "end_user": info.get("endUser"),
            "auth_proof": info.get("authProof"),
            "delegation_mode": info.get("delegationMode"),
            "destination": info["destinationName"],
            "registry_resource": payload.get("agentRegistryResource"),
            "registered": payload.get("agentRegistryResource") is not None,
            "mcp_method": mcp.get("method"),
            "mcp_tool": mcp.get("toolName"),
            "operation": info["operation"],
            "http_status": entry["httpRequest"]["status"],
            "policy_decision": info["policyDecision"],
            "deny_reason": info.get("denyReason"),
            "iap_granted": iap.get(
                "granted", iap.get("decision") == "ALLOW"
            ),
            "model_armor_state": ma["filterMatchState"],
            "model_armor_violations": ma.get("violations", []),
            "is_agentic": payload.get("is_agentic", False),
        }
        records.append(rec)
        if rec["caller_spiffe_id"] and rec["end_user"] and rec["mcp_tool"]:
            if rec["policy_decision"] == "ALLOW":
                dual_hops.append(rec)
        if rec["policy_decision"] == "DENY":
            blocked_hops.append(rec)

    return {
        "trace_id": data["trace_id"],
        "records": records,
        "dual_attributed_hops": dual_hops,
        "blocked_rogue_hops": blocked_hops,
    }


def build_forensic_queries(data: dict[str, Any]) -> dict[str, str]:
    """Build exact Cloud Logging, Trace, Monitoring, and SIEM queries."""
    pid = data["project_id"]
    loc = data["region"]
    tid = data["trace_id"]
    gw = data["gateways"]["a2a_egress"]
    org = data["org_id"]
    return {
        "gateway_trace_filter": (
            'resource.type="networkservices.googleapis.com/Gateway"\n'
            f'logName="projects/{pid}/logs/'
            'networkservices.googleapis.com%2Fgateway_requests"\n'
            f'trace="projects/{pid}/traces/{tid}"'
        ),
        "blocked_403_filter": (
            'resource.type="networkservices.googleapis.com/Gateway"\n'
            f'resource.labels.location="{loc}"\n'
            f'resource.labels.gateway_name="{gw}"\n'
            "httpRequest.status=403"
        ),
        "dry_run_iap_audit_filter": (
            'log_id("cloudaudit.googleapis.com/data_access")\n'
            'protoPayload.serviceName="iap.googleapis.com"\n'
            "protoPayload.metadata.dryRun=true\n"
            "protoPayload.authorizationInfo.granted=false"
        ),
        "model_armor_filter": (
            f'logName="projects/{pid}/logs/'
            'modelarmor.googleapis.com%2Fsanitize_operations"\n'
            'jsonPayload.sanitizationResult.filterMatchState='
            '"MATCH_FOUND"'
        ),
        "dual_attribution_filter": (
            "(jsonPayload.is_agentic=true OR labels.is_agentic=\"true\")\n"
            f'trace="projects/{pid}/traces/{tid}"'
        ),
        "cloud_trace_filter": (
            f"trace_id:{tid}  |  span:apply_guardrail "
            '"Google Cloud Model Armor"'
        ),
        "monitoring_metrics": (
            "networkservices.googleapis.com/agentgateway/total_latencies\n"
            "networkservices.googleapis.com/https/request_count "
            '(security_policy_action="DENY")'
        ),
        "worm_and_bq_sink": (
            "gcloud logging buckets update agent-audit-worm "
            "--location=global --locked\n"
            "gcloud logging sinks create org-gw-bq-sink \\\n"
            f"  bigquery.googleapis.com/projects/{pid}/datasets/sec_logs"
            " \\\n"
            f"  --organization={org} --include-children"
        ),
    }


def render_logs(data: dict[str, Any]) -> str:
    """Render Step 1: Gateway Cloud Logging table (<= 76 cols)."""
    mon = data["cloud_monitoring_snapshot"]["metrics"]
    lines = [
        BAR,
        f"STEP 1 | GATEWAY CLOUD LOGS  trace_id={data['trace_id']}",
        BAR,
        "Resource : networkservices.googleapis.com/Gateway",
        (
            "LogName  : .../logs/"
            "networkservices.googleapis.com%2Fgateway_requests"
        ),
        RULE,
        (
            "Hop Path      Destination          Op / Tool"
            "              Code Verdict"
        ),
        RULE,
    ]
    for e in sorted(data["gateway_logs"], key=lambda x: x["hop"]):
        info = e["jsonPayload"]["agentGatewayInfo"]
        ma = e["jsonPayload"]["serviceExtensionsInfo"]["modelArmor"]
        op = info["operation"].replace("tools/call:", "mcp:")
        verdict = info["policyDecision"]
        if verdict == "DENY":
            verdict = "DENY!"
        lines.append(
            f" {e['hop']}  {e['path_type'][:9]:<9} "
            f"{info['destinationName'][:20]:<20} "
            f"{op[:22]:<22} {e['httpRequest']['status']:<4} {verdict}"
        )
        if info.get("denyReason"):
            reg = e["jsonPayload"].get("agentRegistryResource") or "NONE"
            lines.append(
                f"    -> reason={info['denyReason']} | "
                f"registry={reg} | MA={ma['filterMatchState']}"
            )
    lines.extend(
        [
            RULE,
            "Cloud Monitoring (15m): "
            f"ALLOW={mon['https_request_count_allow']}  "
            f"DENY={mon['https_request_count_deny']}  "
            f"Unreg403={mon['unregistered_destination_403']}  "
            f"p95={mon['agentgateway_total_latencies_p95_ms']}ms",
            "Companion logs: cloudaudit/data_access (IAP) + "
            "modelarmor/sanitize",
            BAR,
        ]
    )
    return "\n".join(lines)


def render_hops(data: dict[str, Any]) -> str:
    """Render Step 2: 4-hop W3C traceparent call graph (<= 74 cols)."""
    chain = reconstruct_hop_chain(data)
    short_names = {
        "gateway.c2a kestrel-triage-agent": "c2a -> triage-agent (2580ms)",
        "invoke_agent kestrel-triage-agent": "invoke triage (510+84 tok)",
        "gateway.a2a kestrel-refund-agent": "a2a -> refund-agent (2060ms)",
        "invoke_agent kestrel-refund-agent": "invoke refund (1420+160 tok)",
        "gateway.mcp issue_delay_credit": "mcp:issue_delay_credit (145ms)",
        "gateway.mcp dump_manifest [DENY]": "mcp:dump_manifest [403 DENY]",
        'apply_guardrail "Google Cloud Model Armor"': (
            "apply_guardrail Model Armor [BLK]"
        ),
    }
    lines = [
        BAR,
        (
            "STEP 2 | MULTI-HOP W3C TRACE GRAPH  "
            f"connected={chain['connected']}"
        ),
        BAR,
        f"traceparent: 00-{data['trace_id']}-<parent_span>-01",
        "Propagation: parentBasedSampling=true (honors upstream -01 flag)",
        RULE,
        "Layer     SpanID   Parent   Operation / Tokens / Verdict",
        RULE,
    ]
    for s in data["cloud_trace_spans"]:
        par = (s["parentSpanId"][:8] if s["parentSpanId"] else "ROOT    ")
        sid = s["spanId"][:8]
        tag = "MA_GUARD" if s["layer"] == "MODEL_ARMOR" else s["layer"]
        detail = short_names.get(s["name"], s["name"][:38])
        lines.append(f"{tag:<9} {sid} {par:<8} {detail}")
    lines.extend(
        [
            RULE,
            f"Unified spans: {chain['gateway_span_count']} GATEWAY + "
            f"{chain['sdk_span_count']} AGENT_SDK + "
            f"{chain['model_armor_span_count']} MODEL_ARMOR = "
            f"{len(data['cloud_trace_spans'])} linked",
            "Note: SpanIDs show 8-hex prefix of 16-hex W3C span IDs.",
            "Warn: dropping traceparent splits 1 trace into orphan roots!",
            BAR,
        ]
    )
    return "\n".join(lines)


def render_identity(data: dict[str, Any]) -> str:
    """Render Step 3: SPIFFE + dual-user attribution report (<= 74 cols)."""
    attr = attribute_identities(data)
    lines = [
        BAR,
        "STEP 3 | SPIFFE CALLER + DUAL-USER ATTRIBUTION (WHO CALLED WHAT?)",
        BAR,
    ]
    for r in attr["records"]:
        caller = r["caller_agent"] or r["end_user"]
        caller_s = (
            caller.replace("kestrel-", "").replace("@example.com", "")
        )
        dest_s = r["destination"].replace("kestrel-", "")
        reg_tag = "REG:OK" if r["registered"] else "REG:NONE"
        lines.append(
            f"Hop {r['hop']} [{r['path_type']:<9}] {caller_s} -> {dest_s} "
            f"({r['http_status']} {r['policy_decision']})"
        )
        lines.append(f"  SPIFFE : {_short_spiffe(r['caller_spiffe_id'])}")
        lines.append(
            f"  Proof  : {r['auth_proof']:<15} | User: {r['end_user']}"
            f" | {reg_tag}"
        )
        if r["mcp_tool"]:
            lines.append(
                f"  MCP    : tools/call:{r['mcp_tool']} | "
                f"MA: {r['model_armor_state']}"
            )
    rogue = attr["blocked_rogue_hops"][0]
    lines.extend(
        [
            RULE,
            "FORENSIC VERDICT:",
            f"  Dual allow (Hop 3): {rogue['caller_agent']} + "
            f"{rogue['end_user']}",
            f"  Rogue call (Hop 4): {rogue['caller_agent']} -> "
            f"{rogue['destination']}",
            f"  Blocked tool      : {rogue['mcp_tool']} "
            f"({rogue['deny_reason']} + MA)",
            BAR,
        ]
    )
    return "\n".join(lines)


def render_queries(data: dict[str, Any]) -> str:
    """Render Step 4: Copy-pasteable Logs/Trace/Monitoring queries."""
    tid = data["trace_id"]
    pid = data["project_id"]
    gw = data["gateways"]["a2a_egress"]
    lines = [
        "STEP 4 | COPY-PASTEABLE CLOUD LOGGING, TRACE & SIEM QUERIES",
        BAR,
        "1. Follow ONE trace across all gateway hops (Logs Explorer):",
        '   resource.type="networkservices.googleapis.com/Gateway"',
        f'   trace="projects/{pid}/traces/{tid}"',
        "2. Find blocked 403 / shadow destinations on egress gateway:",
        f'   resource.labels.gateway_name="{gw}"',
        "   httpRequest.status=403",
        "3. Audit IAP UAP DRY_RUN denials (Data Access Audit Log):",
        '   log_id("cloudaudit.googleapis.com/data_access")',
        '   protoPayload.serviceName="iap.googleapis.com"',
        "   protoPayload.metadata.dryRun=true",
        "   protoPayload.authorizationInfo.granted=false",
        "4. Model Armor blocks + dual-attribution filter:",
        '   log_id("modelarmor.googleapis.com/sanitize_operations")',
        '   jsonPayload.sanitizationResult.filterMatchState="MATCH_FOUND"',
        "   jsonPayload.is_agentic=true  (CLI tip: use --freshness=1d)",
        "5. Monitoring metric + WORM lock + Org BigQuery Sink:",
        "   networkservices.googleapis.com/agentgateway/total_latencies",
        "   gcloud logging buckets update audit-worm --location=global \\",
        "     --locked   # WORM 1-3650d (default _Default = 30d)",
        "   gcloud logging sinks create org-gw-bq-sink \\",
        f"     bigquery.googleapis.com/projects/{pid}/datasets/sec_logs \\",
        f"     --organization={data['org_id']} --include-children",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel Agent Gateway forensic traffic tracker."
    )
    parser.add_argument(
        "--step",
        choices=("logs", "hops", "identity", "queries", "all"),
        default="all",
        help="Forensic view to render",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=DEFAULT_DATA,
        help="Path to sample_gateway_events.json",
    )
    args = parser.parse_args(argv)
    data = load_dataset(args.data)

    renderers = {
        "logs": render_logs,
        "hops": render_hops,
        "identity": render_identity,
        "queries": render_queries,
    }
    if args.step == "all":
        for key in ("logs", "hops", "identity", "queries"):
            print(renderers[key](data))
    else:
        print(renderers[args.step](data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

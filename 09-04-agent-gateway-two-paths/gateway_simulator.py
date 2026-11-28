#!/usr/bin/env python3
"""Kestrel Dispatch — Agent Gateway Two-Path & Dry-Run->Enforce Simulator.

Runnable 100% stdlib CLI verifying Google Cloud Agent Gateway mechanics
(checked 2026-11-26):
  - Path 1: Client-to-Agent (inbound/ingress, CLIENT_TO_AGENT)
  - Path 2: Agent-to-Anywhere (outbound/egress, AGENT_TO_ANYWHERE)
  - Agent Registry catalog linkage vs Agent Gateway runtime enforcement
  - Dry-Run (iamEnforcementMode: "DRY_RUN") -> Active Enforcement transition
  - Agent Runtime binding revision-archival guard (trafficSplitAlwaysLatest)
  - Look-alike network product eliminations (Cloud Armor, SWP, Mesh, API GW)

Every stdout line is strictly <= 76 columns for 22 pt terminal legibility.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from typing import Any

PROJECT_ID = "kestrel-paa-lab"
REGION = "us-central1"
REGISTRY_URI = (
    f"//agentregistry.googleapis.com/projects/{PROJECT_ID}"
    f"/locations/{REGION}"
)
AGENT_PRINCIPAL = (
    "principal://agents.global.org-123456.system.id.goog/"
    "resources/aiplatform/projects/99887766/locations/us-central1/"
    "reasoningEngines/kestrel-dispatch"
)

# Exact hostnames required for Agent Runtime platform operations (no wildcards)
ESSENTIAL_PLATFORM_HOSTS: frozenset[str] = frozenset(
    {
        "agentregistry.googleapis.com",
        "logging.googleapis.com",
        "logging.mtls.googleapis.com",
        "telemetry.googleapis.com",
        "telemetry.mtls.googleapis.com",
        "cloudtrace.googleapis.com",
        "monitoring.googleapis.com",
        "us-central1-aiplatform.googleapis.com",
        "us-central1-aiplatform.mtls.googleapis.com",
    }
)


@dataclass(frozen=True)
class RegistryEntry:
    resource_id: str
    resource_type: str  # MCP_SERVER | AGENT | ENDPOINT
    host: str
    urn: str
    uap_allowed: bool


@dataclass(frozen=True)
class GatewayDecision:
    path: str
    mode: str  # DRY_RUN | ENFORCED | INGRESS
    caller: str
    destination: str
    tool: str
    registered: bool
    http_status: int
    verdict: str
    audit_log: str
    reason: str


def default_kestrel_registry(include_customs: bool = False) -> dict[str, RegistryEntry]:
    """Return Kestrel's regional Agent Registry entries (max 5,000/gateway)."""
    entries = {
        "tracking.kestrel.internal": RegistryEntry(
            resource_id=f"projects/{PROJECT_ID}/locations/{REGION}/mcpServers/kestrel-tracking-mcp",
            resource_type="MCP_SERVER",
            host="tracking.kestrel.internal",
            urn=(
                "urn:agent:kestrel-paa-lab:us-central1:kestrel-tracking-mcp"
            ),
            uap_allowed=True,
        ),
        "refunds.kestrel.internal": RegistryEntry(
            resource_id=f"projects/{PROJECT_ID}/locations/{REGION}/mcpServers/kestrel-refunds-mcp",
            resource_type="MCP_SERVER",
            host="refunds.kestrel.internal",
            urn="urn:agent:kestrel-paa-lab:us-central1:kestrel-refunds-mcp",
            uap_allowed=True,
        ),
    }
    if include_customs:
        entries["customs.kestrel.internal"] = RegistryEntry(
            resource_id=f"projects/{PROJECT_ID}/locations/{REGION}/mcpServers/kestrel-customs-mcp",
            resource_type="MCP_SERVER",
            host="customs.kestrel.internal",
            urn="urn:agent:kestrel-paa-lab:us-central1:kestrel-customs-mcp",
            uap_allowed=True,
        )
    return entries


def validate_hostname_rule(pattern: str) -> bool:
    """Agent Gateway hostname matching is exact; wildcards are unsupported."""
    return bool(pattern) and "*" not in pattern and " " not in pattern


def check_runtime_binding_change(
    *,
    identity_type: str,
    traffic_split_always_latest: bool,
    prior_revisions: int,
) -> dict[str, Any]:
    """Enforce Agent Runtime gateway binding preconditions (2026-11-26 docs)."""
    if identity_type != "AGENT_IDENTITY":
        return {
            "allowed": False,
            "code": "INVALID_ARGUMENT",
            "archived_revisions": 0,
            "reason": "agentGatewayConfig requires identity_type=AGENT_IDENTITY",
        }
    if not traffic_split_always_latest:
        return {
            "allowed": False,
            "code": "FAILED_PRECONDITION",
            "archived_revisions": 0,
            "reason": "Switch to trafficSplitAlwaysLatest before binding change",
        }
    return {
        "allowed": True,
        "code": "OK",
        "archived_revisions": prior_revisions,
        "reason": f"Binding updated; {prior_revisions} prior revs archived",
    }


def evaluate_inbound_client_to_agent(
    *,
    caller: str,
    method: str,
    prompt_flagged_by_model_armor: bool = False,
) -> GatewayDecision:
    """Evaluate Path 1: Client-to-Agent (CLIENT_TO_AGENT ingress)."""
    if method not in ("query", "streamQuery"):
        return GatewayDecision(
            path="CLIENT_TO_AGENT",
            mode="INGRESS",
            caller=caller,
            destination="kestrel-dispatch",
            tool=method,
            registered=False,
            http_status=200,
            verdict="UNGOVERNED_METHOD",
            audit_log="bypass: ingress governs query/streamQuery only",
            reason="Apply Model Armor directly for asyncQuery",
        )
    if prompt_flagged_by_model_armor:
        return GatewayDecision(
            path="CLIENT_TO_AGENT",
            mode="INGRESS",
            caller=caller,
            destination="kestrel-dispatch",
            tool=method,
            registered=False,
            http_status=400,
            verdict="BLOCKED_BY_MODEL_ARMOR",
            audit_log="modelarmor.googleapis.com/sanitize_operations",
            reason="Prompt injection blocked at ingress CONTENT_AUTHZ",
        )
    return GatewayDecision(
        path="CLIENT_TO_AGENT",
        mode="INGRESS",
        caller=caller,
        destination="kestrel-dispatch",
        tool=method,
        registered=False,
        http_status=200,
        verdict="ALLOWED_INGRESS",
        audit_log="cloudtrace + modelarmor CLEAN (no Registry needed)",
        reason="Client auth + Model Armor CLEAN -> forwarded to Runtime",
    )


def evaluate_outbound_agent_to_anywhere(
    *,
    destination_host: str,
    mcp_tool: str,
    registry: dict[str, RegistryEntry],
    enforcement_mode: str,  # "DRY_RUN" or "ENFORCED"
    essential_allowlisted: bool = True,
) -> GatewayDecision:
    """Evaluate Path 2: Agent-to-Anywhere (AGENT_TO_ANYWHERE egress)."""
    if enforcement_mode not in ("DRY_RUN", "ENFORCED"):
        raise ValueError(f"Unsupported mode: {enforcement_mode}")

    # Check registered MCP servers & endpoints first
    entry = registry.get(destination_host)
    if entry is not None and entry.uap_allowed:
        return GatewayDecision(
            path="AGENT_TO_ANYWHERE",
            mode=enforcement_mode,
            caller="kestrel-dispatch (SPIFFE mTLS+DPoP)",
            destination=destination_host,
            tool=mcp_tool,
            registered=True,
            http_status=200,
            verdict="ALLOWED",
            audit_log="granted=true (iap.resources.egressViaIAP)",
            reason="Registered in Agent Registry + UAP ALLOW matched",
        )

    # Check exact-matched essential Google Cloud platform endpoints
    if destination_host in ESSENTIAL_PLATFORM_HOSTS:
        if essential_allowlisted:
            return GatewayDecision(
                path="AGENT_TO_ANYWHERE",
                mode=enforcement_mode,
                caller="kestrel-dispatch (SPIFFE mTLS+DPoP)",
                destination=destination_host,
                tool=mcp_tool,
                registered=True,
                http_status=200,
                verdict="ALLOWED",
                audit_log="granted=true (essential platform allowlist)",
                reason="Exact platform hostname allowlisted in UAP",
            )
        if enforcement_mode == "ENFORCED":
            return GatewayDecision(
                path="AGENT_TO_ANYWHERE",
                mode=enforcement_mode,
                caller="kestrel-dispatch (SPIFFE mTLS+DPoP)",
                destination=destination_host,
                tool=mcp_tool,
                registered=False,
                http_status=498,
                verdict="498_PLATFORM_BLOCKED",
                audit_log="granted=false (missing essential platform API!)",
                reason="498 error: essential API not allowlisted before enforce",
            )

    # Unregistered destination (e.g., shadow MCP server or missed internal tool)
    if enforcement_mode == "DRY_RUN":
        return GatewayDecision(
            path="AGENT_TO_ANYWHERE",
            mode="DRY_RUN",
            caller="kestrel-dispatch (SPIFFE mTLS+DPoP)",
            destination=destination_host,
            tool=mcp_tool,
            registered=False,
            http_status=200,
            verdict="WOULD_DENY (DRY_RUN)",
            audit_log="cloudaudit/data_access: dryRun=true granted=false",
            reason="Unregistered host: passed live, logged violation",
        )
    return GatewayDecision(
        path="AGENT_TO_ANYWHERE",
        mode="ENFORCED",
        caller="kestrel-dispatch (SPIFFE mTLS+DPoP)",
        destination=destination_host,
        tool=mcp_tool,
        registered=False,
        http_status=403,
        verdict="DENIED_BY_AGENT_GATEWAY",
        audit_log="cloudaudit/data_access: dryRun=false granted=false",
        reason="Default-deny blocked unregistered shadow MCP server",
    )


LOOKALIKES: tuple[dict[str, str], ...] = (
    {
        "product": "Cloud Armor",
        "scope": "L3-L7 DDoS & OWASP WAF on ALB",
        "fails_because": "No outbound egress, no Registry, no MCP/A2A",
    },
    {
        "product": "Secure Web Proxy",
        "scope": "Outbound URL/host HTTP proxy",
        "fails_because": "Standalone has no Registry/MCP/Model Armor*",
    },
    {
        "product": "Cloud Service Mesh",
        "scope": "L7 mTLS pod/VM microservice mesh",
        "fails_because": "No Agent Registry, no MCP tool RBAC/UAP",
    },
    {
        "product": "API Gateway",
        "scope": "OpenAPI 2.0 REST frontend proxy",
        "fails_because": "Inbound REST only; no egress/MCP/A2A/UAP",
    },
)


def render_paths() -> list[str]:
    in_ok = evaluate_inbound_client_to_agent(
        caller="kestrel-web-portal", method="streamQuery"
    )
    reg = default_kestrel_registry()
    out_ok = evaluate_outbound_agent_to_anywhere(
        destination_host="tracking.kestrel.internal",
        mcp_tool="get_parcel",
        registry=reg,
        enforcement_mode="ENFORCED",
    )
    rev_fail = check_runtime_binding_change(
        identity_type="AGENT_IDENTITY",
        traffic_split_always_latest=False,
        prior_revisions=3,
    )
    rev_ok = check_runtime_binding_change(
        identity_type="AGENT_IDENTITY",
        traffic_split_always_latest=True,
        prior_revisions=3,
    )
    return [
        "=== STEP 1: AGENT GATEWAY — THE TWO TRAFFIC PATHS ===",
        "API: networkservices.googleapis.com (agentGateways)",
        "",
        "[PATH 1] Client-to-Agent (governedAccessPath: CLIENT_TO_AGENT)",
        f"  Caller   : {in_ok.caller} -> {in_ok.destination} ({in_ok.tool})",
        f"  Verdict  : HTTP {in_ok.http_status} {in_ok.verdict}",
        "  Rules    : Same project+region; NO Registry; NO default-deny;",
        "             1 optional CONTENT_AUTHZ (Model Armor); Runtime/GKE/Run",
        "",
        "[PATH 2] Agent-to-Anywhere (governedAccessPath: AGENT_TO_ANYWHERE)",
        f"  Caller   : {out_ok.caller}",
        f"  Target   : {out_ok.destination} (MCP tools/call: {out_ok.tool})",
        f"  Verdict  : HTTP {out_ok.http_status} {out_ok.verdict} (Registry + UAP)",
        "  Rules    : Default-deny; links 1 regional Registry; cross-proj OK;",
        "             Gemini Enterprise supports Agent-to-Anywhere ONLY.",
        "",
        "[RUNTIME BINDING GUARD]",
        f"  Manual split active -> {rev_fail['code']}: needs AlwaysLatest",
        f"  AlwaysLatest active -> {rev_ok['code']}: {rev_ok['reason']}",
    ]


def render_registry() -> list[str]:
    reg = default_kestrel_registry()
    lines = [
        "=== STEP 2: AGENT REGISTRY (CATALOG) vs GATEWAY (ENFORCER) ===",
        "Registry URI (regional, 1 per gateway, up to 5,000 resources):",
        f"  //agentregistry.googleapis.com/projects/{PROJECT_ID}",
        f"    /locations/{REGION}",
        "Billing  : Registry $0.00 Always | Gateway $0.085 / 15k egress calls",
        "",
        "Registered Approved Destinations (exact hostnames, no wildcards):",
    ]
    for host, item in reg.items():
        lines.append(f"  [APPROVED] {host:<27} | {item.resource_type}")
    lines.extend(
        [
            "  [UNREGIST] shadow-refunds.example.com  | NOT IN REGISTRY!",
            "",
            "Identity Rule (Exam Trap):",
            "  Catalog URN : urn:agent:kestrel-paa-lab:... (inventory ONLY)",
            "  IAM Principal: principal://agents.global.org-... (UAP/PAB auth)",
            "  Hostnames   : Exact match only (*.googleapis.com NOT supported!)",
        ]
    )
    return lines


def render_dryrun() -> list[str]:
    reg = default_kestrel_registry(include_customs=False)
    c1 = evaluate_outbound_agent_to_anywhere(
        destination_host="tracking.kestrel.internal",
        mcp_tool="get_parcel",
        registry=reg,
        enforcement_mode="DRY_RUN",
    )
    c2 = evaluate_outbound_agent_to_anywhere(
        destination_host="customs.kestrel.internal",
        mcp_tool="check_tariff",
        registry=reg,
        enforcement_mode="DRY_RUN",
    )
    c3 = evaluate_outbound_agent_to_anywhere(
        destination_host="shadow-refunds.example.com",
        mcp_tool="issue_credit",
        registry=reg,
        enforcement_mode="DRY_RUN",
    )
    return [
        "=== STEP 3: DRY-RUN MODE (iamEnforcementMode: \"DRY_RUN\") ===",
        "Extension: kestrel-iap | iapPolicyVersion: V2 | failOpen: false",
        "Log ID   : cloudaudit.googleapis.com/data_access (service: iap)",
        "",
        f"1) {c1.destination:<26} ({c1.tool})",
        f"   -> HTTP {c1.http_status} {c1.verdict} | {c1.audit_log}",
        f"2) {c2.destination:<26} ({c2.tool}) [missed legit tool]",
        f"   -> HTTP {c2.http_status} {c2.verdict}",
        f"   -> Log: {c2.audit_log}",
        f"3) {c3.destination:<26} ({c3.tool}) [SHADOW MCP SERVER]",
        f"   -> HTTP {c3.http_status} {c3.verdict}",
        f"   -> Log: {c3.audit_log}",
        "",
        "Action before flip: register customs.kestrel.internal + UAP rule;",
        "keep shadow-refunds.example.com UNREGISTERED so Enforce blocks it!",
    ]


def render_enforce() -> list[str]:
    reg = default_kestrel_registry(include_customs=True)
    c1 = evaluate_outbound_agent_to_anywhere(
        destination_host="tracking.kestrel.internal",
        mcp_tool="get_parcel",
        registry=reg,
        enforcement_mode="ENFORCED",
    )
    c2 = evaluate_outbound_agent_to_anywhere(
        destination_host="customs.kestrel.internal",
        mcp_tool="check_tariff",
        registry=reg,
        enforcement_mode="ENFORCED",
    )
    c3 = evaluate_outbound_agent_to_anywhere(
        destination_host="shadow-refunds.example.com",
        mcp_tool="issue_credit",
        registry=reg,
        enforcement_mode="ENFORCED",
    )
    return [
        "=== STEP 4: ACTIVE ENFORCEMENT (iamEnforcementMode REMOVED) ===",
        "CLI/API  : Omit iamEnforcementMode from kestrel-iap metadata",
        "Console  : Access Authorization -> Enforce policies",
        "",
        f"1) {c1.destination:<26} ({c1.tool})",
        f"   -> HTTP {c1.http_status} {c1.verdict} (Registered + UAP ALLOW)",
        f"2) {c2.destination:<26} ({c2.tool})",
        f"   -> HTTP {c2.http_status} {c2.verdict} (Registered after Dry-Run)",
        f"3) {c3.destination:<26} ({c3.tool}) [SHADOW MCP SERVER]",
        f"   -> HTTP {c3.http_status} {c3.verdict}",
        f"   -> Log: {c3.audit_log}",
        "",
        "RESULT: Registered Kestrel MCP flows cleanly; shadow MCP server",
        "        hard-blocked with HTTP 403 and ZERO agent code changes!",
    ]


def render_lookalikes() -> list[str]:
    lines = [
        "=== STEP 5: LOOK-ALIKE NETWORK PRODUCTS ELIMINATION ===",
        "Product            | Built For                       | Fails Because",
        "-" * 74,
    ]
    for item in LOOKALIKES:
        lines.append(
            f"{item['product']:<18} | {item['scope']:<31} | see below"
        )
        lines.append(f"  -> Why wrong: {item['fails_because']}")
    lines.extend(
        [
            "-" * 74,
            "*Nuance: GKE & Cloud Run self-managed Agent Gateway composes SWP",
            " under the hood via Service Extensions (IAP + Model Armor).",
            " Standalone SWP alone lacks Agent Registry + MCP tool governance.",
        ]
    )
    return lines


def run_step(step: str) -> list[str]:
    dispatch = {
        "paths": render_paths,
        "registry": render_registry,
        "dryrun": render_dryrun,
        "enforce": render_enforce,
        "lookalikes": render_lookalikes,
    }
    if step == "all":
        out: list[str] = []
        for key in ("paths", "registry", "dryrun", "enforce", "lookalikes"):
            if out:
                out.append("")
            out.extend(dispatch[key]())
        return out
    return dispatch[step]()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--step",
        choices=("paths", "registry", "dryrun", "enforce", "lookalikes", "all"),
        default="all",
        help="Simulation step to run.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON decisions for automated checks.",
    )
    args = parser.parse_args(argv)

    if args.json:
        reg_before = default_kestrel_registry(include_customs=False)
        reg_after = default_kestrel_registry(include_customs=True)
        payload = {
            "project": PROJECT_ID,
            "region": REGION,
            "registry_uri": REGISTRY_URI,
            "inbound_ok": asdict(
                evaluate_inbound_client_to_agent(
                    caller="kestrel-web-portal", method="streamQuery"
                )
            ),
            "dryrun_shadow": asdict(
                evaluate_outbound_agent_to_anywhere(
                    destination_host="shadow-refunds.example.com",
                    mcp_tool="issue_credit",
                    registry=reg_before,
                    enforcement_mode="DRY_RUN",
                )
            ),
            "enforce_registered": asdict(
                evaluate_outbound_agent_to_anywhere(
                    destination_host="tracking.kestrel.internal",
                    mcp_tool="get_parcel",
                    registry=reg_after,
                    enforcement_mode="ENFORCED",
                )
            ),
            "enforce_shadow": asdict(
                evaluate_outbound_agent_to_anywhere(
                    destination_host="shadow-refunds.example.com",
                    mcp_tool="issue_credit",
                    registry=reg_after,
                    enforcement_mode="ENFORCED",
                )
            ),
            "lookalikes": list(LOOKALIKES),
        }
        print(json.dumps(payload, indent=2))
        return 0

    for line in run_step(args.step):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

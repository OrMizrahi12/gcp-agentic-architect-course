#!/usr/bin/env python3
"""Kestrel Dispatch — Identity Propagation & Secure Data Access Lab.

Demonstrates Exam Section 5.2 controls locally ($0.00/hr idle):
  1. Delegated Token Exchange (RFC 8693 + RFC 8707 + 3LO) vs banned
     raw Token Passthrough (401 INVALID_AUDIENCE).
  2. BigQuery Row-Level Security (SESSION_USER()) isolating Alice vs
     Bob, contrasted against a shared 2LO service account leak.
  3. Dual-Attribution Cloud Audit Log validation (protoPayload naming
     BOTH initiating human user and acting Agent Identity SPIFFE ID).
  4. Permission Intersection: User ACL ∩ Tool Registered Scope ∩ PAB
     blocking an admin write via a read-only registered tool (403).
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
REGISTRY_PATH = LAB_DIR / "tool_scope_registry.json"
SQL_PATH = LAB_DIR / "bigquery_rls_policy.sql"

FRONTEND_AUD = "kestrel-dispatch-frontend"
TRACE_ID = "9c41a8e27f034b19a6d2e5c8104f7b22"
SHARED_SA = "kestrel-shared-sa@example.org"

# Simulated BigQuery table: kestrel-paa-lab.kestrel_ops.shipments
SHIPMENTS_TABLE: tuple[dict[str, Any], ...] = (
    {
        "parcel_id": "KST-4491",
        "region": "eu-west1",
        "owner_email": "alice@example.com",
        "status": "DELAYED_CUSTOMS",
        "customs_tax_id": "EU-VAT-9914",
    },
    {
        "parcel_id": "KST-4498",
        "region": "eu-west1",
        "owner_email": "alice@example.com",
        "status": "OUT_FOR_DELIVERY",
        "customs_tax_id": "EU-VAT-9927",
    },
    {
        "parcel_id": "KST-9012",
        "region": "us-gov",
        "owner_email": "bob@example.com",
        "status": "RESTRICTED_HOLD",
        "customs_tax_id": "US-GOV-8801",
    },
    {
        "parcel_id": "KST-9019",
        "region": "us-gov",
        "owner_email": "bob@example.com",
        "status": "IN_TRANSIT_SECURE",
        "customs_tax_id": "US-GOV-8844",
    },
)

USER_ACLS: dict[str, dict[str, Any]] = {
    "alice@example.com": {
        "roles": ["roles/bigquery.dataViewer", "roles/mcp.toolUser"],
        "allowed_ops": ["GET", "SELECT"],
        "fine_grained_reader": False,
    },
    "bob@example.com": {
        "roles": ["roles/bigquery.dataViewer", "roles/mcp.toolUser"],
        "allowed_ops": ["GET", "SELECT"],
        "fine_grained_reader": True,
    },
    "admin@example.com": {
        "roles": ["roles/bigquery.dataEditor", "roles/mcp.toolUser"],
        "allowed_ops": ["GET", "SELECT", "UPDATE", "DELETE"],
        "fine_grained_reader": True,
    },
}

OP_TO_REQUIRED_SCOPE: dict[str, str] = {
    "GET": "kestrel.parcels.read",
    "SELECT": "bigquery.readonly",
    "UPDATE": "bigquery.write",
    "DELETE": "bigquery.write",
}


@dataclass(frozen=True)
class AccessToken:
    sub: str
    act: str | None
    aud: str
    scopes: tuple[str, ...]
    token_kind: str


def build_agent_identities(reg: dict[str, Any]) -> tuple[str, str]:
    """Return canonical (spiffe_id, iam_audit_principal) for the agent."""
    td = reg["trust_domain"]
    svc = reg["agent_service"]
    proj = reg["project_id"]
    loc = reg["region"]
    aid = reg["agent_id"]
    path = (
        f"{td}/resources/{svc}/projects/{proj}/"
        f"locations/{loc}/reasoningEngines/{aid}"
    )
    return f"spiffe://{path}", f"principal://{path}"


def load_registry(path: Path = REGISTRY_PATH) -> dict[str, Any]:
    reg = json.loads(path.read_text(encoding="utf-8"))
    spiffe_id, audit_principal = build_agent_identities(reg)
    reg["agent_spiffe_id"] = spiffe_id
    reg["agent_audit_principal"] = audit_principal
    proj = reg["project_id"]
    loc = reg["region"]
    for tool in reg["tools"].values():
        pid = tool["auth_provider_id"]
        tool["auth_provider"] = (
            f"projects/{proj}/locations/{loc}/authProviders/{pid}"
        )
    return reg


def exchange_delegated_token(
    user_token: AccessToken,
    tool_name: str,
    registry: dict[str, Any],
) -> AccessToken:
    """RFC 8693 + RFC 8707 delegated token exchange via Auth Manager."""
    tool = registry["tools"][tool_name]
    return AccessToken(
        sub=user_token.sub,
        act=registry["agent_spiffe_id"],
        aud=tool["rfc8707_audience"],
        scopes=tuple(tool["registered_scopes"]),
        token_kind="RFC8693_DELEGATED_3LO",
    )


def call_parcel_api(
    token: AccessToken,
    parcel_id: str,
    registry: dict[str, Any],
) -> dict[str, Any]:
    """Validate RFC 8707 audience, registered scope, and row ownership."""
    tool = registry["tools"]["lookup_parcel"]
    expected_aud = tool["rfc8707_audience"]
    if token.aud != expected_aud:
        return {
            "http_status": 401,
            "error": "INVALID_AUDIENCE",
            "reason": "TOKEN_PASSTHROUGH_BLOCKED",
            "expected_aud": expected_aud,
            "received_aud": token.aud,
        }
    if "kestrel.parcels.read" not in token.scopes:
        return {
            "http_status": 403,
            "error": "INSUFFICIENT_SCOPE",
            "reason": "MISSING_REGISTERED_SCOPE",
        }
    for row in SHIPMENTS_TABLE:
        if row["parcel_id"] == parcel_id:
            if row["owner_email"] != token.sub:
                return {
                    "http_status": 403,
                    "error": "FORBIDDEN",
                    "reason": "OWNER_ACL_MISMATCH",
                }
            return {
                "http_status": 200,
                "status": "OK",
                "parcel_id": row["parcel_id"],
                "region": row["region"],
                "owner_email": row["owner_email"],
                "sub": token.sub,
                "act": token.act,
                "aud": token.aud,
                "scope": " ".join(token.scopes),
            }
    return {"http_status": 404, "error": "NOT_FOUND"}


def query_shipments_rls(
    session_user: str,
    *,
    use_shared_sa: bool = False,
) -> dict[str, Any]:
    """Simulate BigQuery RLS FILTER USING (owner_email = SESSION_USER())."""
    if use_shared_sa:
        rows = list(SHIPMENTS_TABLE)
        return {
            "session_user": SHARED_SA,
            "mode": "SHARED_2LO_SA",
            "rows": rows,
            "eu_west_count": sum(
                1 for r in rows if r["region"] == "eu-west1"
            ),
            "us_gov_count": sum(
                1 for r in rows if r["region"] == "us-gov"
            ),
            "cross_tenant_leak": True,
        }

    acl = USER_ACLS.get(session_user, {})
    allow_tax_col = bool(acl.get("fine_grained_reader", False))
    visible: list[dict[str, Any]] = []
    for row in SHIPMENTS_TABLE:
        if row["owner_email"] == session_user:
            item = dict(row)
            if not allow_tax_col:
                item["customs_tax_id"] = "[MASKED:CLS_TAG]"
            visible.append(item)

    expected_region = (
        "eu-west1"
        if session_user == "alice@example.com"
        else "us-gov"
        if session_user == "bob@example.com"
        else None
    )
    leaked = sum(
        1
        for r in visible
        if expected_region is not None and r["region"] != expected_region
    )
    return {
        "session_user": session_user,
        "mode": "DELEGATED_3LO_RLS",
        "rows": visible,
        "row_count": len(visible),
        "leaked_other_region": leaked,
        "cross_tenant_leak": leaked > 0,
    }


def build_dual_attribution_audit_log(
    user_email: str,
    tool_name: str,
    registry: dict[str, Any],
    *,
    shared_sa_mode: bool = False,
) -> dict[str, Any]:
    """Construct realistic Cloud Audit Log protoPayload entry."""
    tool = registry["tools"][tool_name]
    log_name = (
        "projects/kestrel-paa-lab/logs/"
        "cloudaudit.googleapis.com%2Fdata_access"
    )
    if shared_sa_mode:
        return {
            "logName": log_name,
            "labels": {"is_agentic": "false"},
            "trace": f"projects/kestrel-paa-lab/traces/{TRACE_ID}",
            "protoPayload": {
                "@type": "type.googleapis.com/google.cloud.audit.AuditLog",
                "serviceName": "bigquery.googleapis.com",
                "methodName": "google.cloud.bigquery.v2.JobService.Query",
                "authenticationInfo": {
                    "principalEmail": SHARED_SA,
                    "principalSubject": f"serviceAccount:{SHARED_SA}",
                },
                "metadata": {
                    "tool": tool_name,
                    "scope": "bigquery.full",
                },
            },
        }

    return {
        "logName": log_name,
        "labels": {"is_agentic": "true"},
        "trace": f"projects/kestrel-paa-lab/traces/{TRACE_ID}",
        "protoPayload": {
            "@type": "type.googleapis.com/google.cloud.audit.AuditLog",
            "serviceName": "bigquery.googleapis.com/mcp",
            "methodName": "google.cloud.bigquery.v2.JobService.Query",
            "authenticationInfo": {
                "principalEmail": user_email,
                "principalSubject": f"user:{user_email}",
                "oauthInfo": {"oauthClientId": tool["oauth_client_id"]},
                "serviceDelegationHistory": {
                    "originalPrincipal": f"user:{user_email}",
                    "serviceMetadata": [
                        {
                            "serviceDomain": "aiplatform.googleapis.com",
                            "principalSubject": (
                                registry["agent_audit_principal"]
                            ),
                        }
                    ],
                },
            },
            "callerAgent": {},
            "metadata": {
                "tool": tool_name,
                "scope": tool["registered_scopes"][0],
                "agent_spiffe": registry["agent_spiffe_id"],
                "trace_id": TRACE_ID,
            },
        },
    }


def validate_audit_attribution(entry: dict[str, Any]) -> dict[str, Any]:
    """Verify BOTH initiating human user AND acting agent SPIFFE ID."""
    pp = entry.get("protoPayload", {})
    auth = pp.get("authenticationInfo", {})
    deleg = auth.get("serviceDelegationHistory", {})
    svc_meta = deleg.get("serviceMetadata", [])
    meta = pp.get("metadata", {})

    principal_email = str(auth.get("principalEmail", ""))
    principal_subject = str(auth.get("principalSubject", ""))
    is_sa = (
        principal_email == SHARED_SA
        or principal_email.endswith(".gserviceaccount.com")
        or principal_subject.startswith("serviceAccount:")
    )
    has_human_user = bool(principal_email) and not is_sa
    agent_principal = (
        svc_meta[0].get("principalSubject", "") if svc_meta else ""
    )
    has_agent_identity = (
        "callerAgent" in pp
        and agent_principal.startswith("principal://agents.global.")
        and str(meta.get("agent_spiffe", "")).startswith("spiffe://")
    )
    is_agentic = entry.get("labels", {}).get("is_agentic") == "true"

    passed = has_human_user and has_agent_identity and is_agentic
    verdict = (
        "PASS: DUAL ATTRIBUTION" if passed else "FAIL: AUDIT_BLIND_SPOT"
    )
    return {
        "valid_dual_attribution": passed,
        "verdict": verdict,
        "user": principal_email if has_human_user else "MISSING_HUMAN_USER",
        "agent_principal": agent_principal or "MISSING_AGENT_ID",
        "is_agentic": is_agentic,
        "tool": meta.get("tool", ""),
        "scope": meta.get("scope", ""),
        "trace_id": meta.get("trace_id", ""),
    }


def evaluate_permission_intersection(
    user_email: str,
    tool_name: str,
    operation: str,
    target_project: str,
    registry: dict[str, Any],
) -> dict[str, Any]:
    """Enforce Effective = User ACL ∩ Tool Registered Scope ∩ Agent PAB."""
    user_acl = USER_ACLS.get(user_email)
    tool = registry["tools"][tool_name]
    pab_projects = set(registry["pab_eligible_projects"])
    req_scope = OP_TO_REQUIRED_SCOPE[operation]

    user_allows = bool(user_acl and operation in user_acl["allowed_ops"])
    tool_scopes = set(tool["registered_scopes"])
    tool_allows = (
        operation in tool["allowed_operations"] and req_scope in tool_scopes
    )
    pab_allows = target_project in pab_projects

    if not pab_allows:
        return {
            "http_status": 403,
            "decision": "DENY",
            "code": "PAB_DENIED",
            "user_allows": user_allows,
            "tool_allows": tool_allows,
            "pab_allows": False,
            "effective": "BLOCKED (outside PAB boundary)",
        }
    if not user_allows:
        return {
            "http_status": 403,
            "decision": "DENY",
            "code": "USER_ACL_DENIED",
            "user_allows": False,
            "tool_allows": tool_allows,
            "pab_allows": True,
            "effective": "BLOCKED (user lacks permission)",
        }
    if not tool_allows:
        return {
            "http_status": 403,
            "decision": "DENY",
            "code": "INSUFFICIENT_SCOPE",
            "required_scope": req_scope,
            "granted_scopes": sorted(tool_scopes),
            "user_allows": True,
            "tool_allows": False,
            "pab_allows": True,
            "effective": "BLOCKED (tool scope cap)",
        }
    return {
        "http_status": 200,
        "decision": "ALLOW",
        "code": "OK",
        "required_scope": req_scope,
        "granted_scopes": sorted(tool_scopes),
        "user_allows": True,
        "tool_allows": True,
        "pab_allows": True,
        "effective": f"ALLOWED ({req_scope})",
    }


def render_propagate(registry: dict[str, Any]) -> str:
    fe_tok = AccessToken(
        sub="alice@example.com",
        act=None,
        aud=FRONTEND_AUD,
        scopes=("chat.invoke",),
        token_kind="FRONTEND_INGRESS",
    )
    del_tok = exchange_delegated_token(fe_tok, "lookup_parcel", registry)
    ok_res = call_parcel_api(del_tok, "KST-4491", registry)
    bad_res = call_parcel_api(fe_tok, "KST-4491", registry)

    ok_line = (
        f"    Result: HTTP {ok_res['http_status']} {ok_res['status']} | "
        f"parcel={ok_res['parcel_id']} ({ok_res['region']})"
    )
    bad_aud = f"    aud   : {bad_res['received_aud']}"
    exp_aud = f"    want  : {bad_res['expected_aud']} (mismatch!)"
    bad_line = (
        f"    Result: HTTP {bad_res['http_status']} {bad_res['error']} "
        f"({bad_res['reason']})"
    )
    lines = [
        "=== STEP 1: DELEGATED TOKEN EXCHANGE vs TOKEN PASSTHROUGH ===",
        "Tool     : lookup_parcel (RFC 8693 + RFC 8707 + 3LO Auth Manager)",
        f"Ingress  : sub={fe_tok.sub} | aud={fe_tok.aud}",
        "-" * 74,
        "[A] Valid Delegated Exchange (Auth Manager 3LO -> Parcels API):",
        f"    sub   : {del_tok.sub}",
        "    act   : spiffe://.../reasoningEngines/kestrel-dispatch",
        f"    aud   : {del_tok.aud}   (RFC 8707 pinned)",
        f"    scope : {' '.join(del_tok.scopes)}",
        ok_line,
        "-" * 74,
        "[B] Raw Token Passthrough (BANNED by MCP Spec & RFC 8707):",
        bad_aud,
        exp_aud,
        bad_line,
        "-" * 74,
        "Rule: Exchange tokens per audience; never forward raw JWTs.",
    ]
    return "\n".join(lines)


def render_rls() -> str:
    alice = query_shipments_rls("alice@example.com")
    bob = query_shipments_rls("bob@example.com")
    shared = query_shipments_rls(
        "alice@example.com", use_shared_sa=True
    )

    a_ids = ", ".join(r["parcel_id"] for r in alice["rows"])
    a_tax = alice["rows"][0]["customs_tax_id"]
    b_ids = ", ".join(r["parcel_id"] for r in bob["rows"])
    b_tax = bob["rows"][0]["customs_tax_id"]
    sh_summary = (
        f"    Rows returned : {len(shared['rows'])} "
        f"({shared['eu_west_count']} EU-West + "
        f"{shared['us_gov_count']} US-Gov) -> LEAK!"
    )

    lines = [
        "=== STEP 2: BIGQUERY ROW-LEVEL ISOLATION (ALICE vs BOB) ===",
        "Policy   : FILTER USING (owner_email = SESSION_USER())",
        "Table    : kestrel-paa-lab.kestrel_ops.shipments (4 rows total)",
        "-" * 74,
        f"[1] Propagated Alice | SESSION_USER() = {alice['session_user']}",
        f"    Rows returned : {alice['row_count']} ({a_ids}) [eu-west1]",
        f"    US-Gov leaked : {alice['leaked_other_region']} (ZERO LEAK)",
        f"    CLS tax_id    : {a_tax} (no Fine-Grained Reader)",
        "-" * 74,
        f"[2] Propagated Bob   | SESSION_USER() = {bob['session_user']}",
        f"    Rows returned : {bob['row_count']} ({b_ids}) [us-gov]",
        f"    EU-West leaked: {bob['leaked_other_region']} (ZERO LEAK)",
        f"    CLS tax_id    : {b_tax} (Fine-Grained Reader OK)",
        "-" * 74,
        "[3] Anti-Pattern: Shared 2LO Service Account (NO user context)",
        f"    SESSION_USER  : {shared['session_user']} (2LO SA)",
        sh_summary,
        "-" * 74,
        "Same boundary: Agent Search acl_info + MCP Toolbox authServices.",
    ]
    return "\n".join(lines)


def render_audit(registry: dict[str, Any]) -> str:
    good_log = build_dual_attribution_audit_log(
        "alice@example.com", "query_shipping_bq", registry
    )
    good_val = validate_audit_attribution(good_log)
    bad_log = build_dual_attribution_audit_log(
        "alice@example.com",
        "query_shipping_bq",
        registry,
        shared_sa_mode=True,
    )
    bad_val = validate_audit_attribution(bad_log)

    pp = good_log["protoPayload"]
    auth = pp["authenticationInfo"]
    ts_line = (
        f"    tool / scope     : {good_val['tool']} | {good_val['scope']}"
    )
    log_hdr = (
        "LogName  : cloudaudit.googleapis.com/data_access"
        " | is_agentic=true"
    )
    ag_line = (
        "    agentPrincipal   : "
        "principal://agents.global.../kestrel-dispatch"
    )
    lines = [
        "=== STEP 3: DUAL-ATTRIBUTION CLOUD AUDIT LOG INSPECTION ===",
        log_hdr,
        f"Service  : {pp['serviceName']}",
        "-" * 74,
        "[A] Propagated 3LO + Agent Identity (protoPayload excerpt):",
        f"    principalEmail   : {auth['principalEmail']}",
        f"    originalPrincipal: user:{auth['principalEmail']}",
        ag_line,
        "    callerAgent      : {} (present) | oauthClient: kestrel-bq-3lo",
        ts_line,
        f"    trace_id         : {good_val['trace_id']}",
        f"    Validator        : {good_val['verdict']}",
        "-" * 74,
        "[B] Shared 2LO Service Account Entry (Single Identity Only):",
        f"    principalEmail   : {SHARED_SA} (2LO SA)",
        "    originalPrincipal: NONE | callerAgent: ABSENT",
        f"    Validator        : {bad_val['verdict']} (user unknown!)",
        "-" * 74,
        "Opt-in: Enable DATA_READ on mcp.googleapis.com (non-BQ services).",
        "Access: Data Access logs require roles/logging.privateLogViewer.",
    ]
    return "\n".join(lines)


def render_scope(registry: dict[str, Any]) -> str:
    read_res = evaluate_permission_intersection(
        "admin@example.com",
        "query_shipping_bq",
        "SELECT",
        "kestrel-paa-lab",
        registry,
    )
    del_res = evaluate_permission_intersection(
        "admin@example.com",
        "query_shipping_bq",
        "DELETE",
        "kestrel-paa-lab",
        registry,
    )
    pab_res = evaluate_permission_intersection(
        "admin@example.com",
        "query_shipping_bq",
        "SELECT",
        "external-partner-prod",
        registry,
    )

    r_line = (
        f"    Result: HTTP {read_res['http_status']} "
        f"{read_res['decision']} -> {read_res['effective']}"
    )
    d_line = (
        f"    Result: HTTP {del_res['http_status']} {del_res['code']} "
        f"-> {del_res['effective']}"
    )
    p_line = (
        f"    Result: HTTP {pab_res['http_status']} {pab_res['code']} "
        f"-> {pab_res['effective']}"
    )
    caller_hdr = (
        "Caller   : admin@example.com (roles/bigquery.dataEditor)"
    )
    lines = [
        "=== STEP 4: PERMISSION INTERSECTION & REGISTERED-SCOPE CAP ===",
        "Formula  : Effective = User ACL ∩ Tool Registered Scope ∩ PAB",
        caller_hdr,
        "Tool     : query_shipping_bq (registered: bigquery.readonly ONLY)",
        "-" * 74,
        "[1] SELECT shipments on kestrel-paa-lab:",
        "    User=ALLOW | Tool=ALLOW (readonly) | PAB=ALLOW",
        r_line,
        "-" * 74,
        "[2] DELETE shipments on kestrel-paa-lab (admin has write role!):",
        "    User=ALLOW | Tool=DENY (needs bigquery.write) | PAB=ALLOW",
        d_line,
        "-" * 74,
        "[3] SELECT shipments on external-partner-prod (outside PAB):",
        "    User=ALLOW | Tool=ALLOW | PAB=DENY (unlisted project)",
        p_line,
        "-" * 74,
        "Takeaway: A tool never exceeds its registered scope or agent PAB.",
    ]
    return "\n".join(lines)


def render_hero_summary(registry: dict[str, Any]) -> str:
    """One-screen summary combining RLS, dual audit & scope intersection."""
    alice = query_shipments_rls("alice@example.com")
    a_ids = ", ".join(r["parcel_id"] for r in alice["rows"])
    good_log = build_dual_attribution_audit_log(
        "alice@example.com", "query_shipping_bq", registry
    )
    good_val = validate_audit_attribution(good_log)
    del_res = evaluate_permission_intersection(
        "admin@example.com",
        "query_shipping_bq",
        "DELETE",
        "kestrel-paa-lab",
        registry,
    )
    fe_tok = AccessToken(
        sub="alice@example.com",
        act=None,
        aud=FRONTEND_AUD,
        scopes=("chat.invoke",),
        token_kind="FRONTEND_INGRESS",
    )
    bad_pt = call_parcel_api(fe_tok, "KST-4491", registry)
    lines = [
        "=== KESTREL IDENTITY PROPAGATION: VERIFIED END-TO-END RESULT ===",
        "Formula  : Effective = User ACL ∩ Tool Registered Scope ∩ PAB",
        "-" * 74,
        f"[RLS]   Alice query -> {alice['row_count']} rows ({a_ids}) "
        f"| US-Gov leaked: {alice['leaked_other_region']}",
        f"[AUDIT] User : {good_val['user']} | is_agentic=true",
        "        Agent: principal://agents.global.../kestrel-dispatch",
        f"        Check: {good_val['verdict']} (trace {TRACE_ID[:8]}...)",
        f"[SCOPE] Admin DELETE via bigquery.readonly -> "
        f"HTTP {del_res['http_status']} {del_res['code']}",
        f"[RFC87] Raw Token Passthrough -> "
        f"HTTP {bad_pt['http_status']} {bad_pt['error']}",
        "-" * 74,
        "Status: 4/4 controls verified | Idle cloud cost: $0.00/hr",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel Dispatch identity propagation lab CLI."
    )
    parser.add_argument(
        "--step",
        choices=("propagate", "rls", "audit", "scope", "all"),
        default="all",
        help="Lab step to execute.",
    )
    args = parser.parse_args(argv)
    registry = load_registry()

    if args.step == "propagate":
        print(render_propagate(registry))
    elif args.step == "rls":
        print(render_rls())
    elif args.step == "audit":
        print(render_audit(registry))
    elif args.step == "scope":
        print(render_scope(registry))
    else:
        blocks = (
            render_propagate(registry),
            render_rls(),
            render_audit(registry),
            render_scope(registry),
            render_hero_summary(registry),
        )
        print("\n\n".join(blocks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

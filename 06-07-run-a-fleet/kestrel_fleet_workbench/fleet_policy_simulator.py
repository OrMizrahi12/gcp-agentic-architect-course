#!/usr/bin/env python3
"""Kestrel Couriers Multi-Team Fleet Policy Simulator (Lesson L6.7).

Stdlib-only Python 3.12 CLI simulating cross-team agent calls across:
  1. Agent Registry (catalog discovery, regional vs global scope)
  2. Agent Runtime (execution isolation, A2A HTTP+JSON, Cloud Run MCP)
  3. Agent Identity (1-to-1 SPIFFE principal, mTLS/X.509, token type)
  4. Agent Policies (PAB -> IAM Deny -> IAM Allow -> Org Policy / Gateway)

Every screen fits <= 76 columns and <= 24 rows (0 wraps at 22 pt terminal).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import sys

MAX_COLS = 76
MAX_ROWS = 24
ORG_ID = "112233445566"

DISPATCH_PROJECT = "proj-kestrel-dispatch"
DISPATCH_NUM = "100100100101"
CLAIMS_PROJECT = "proj-kestrel-claims"
CLAIMS_NUM = "200200200202"
CUSTOMS_PROJECT = "proj-kestrel-customs"
CUSTOMS_NUM = "300300300303"
FINANCE_PROJECT = "proj-kestrel-finance"
FINANCE_NUM = "900900900909"


def agent_principal(project_num: str, engine_id: str) -> str:
    """Build an org-scoped Agent Identity IAM principal URI."""
    return (
        f"principal://agents.global.org-{ORG_ID}.system.id.goog/"
        f"resources/aiplatform/projects/{project_num}/"
        f"locations/us-central1/reasoningEngines/{engine_id}"
    )


DISPATCH_V1 = agent_principal(DISPATCH_NUM, "re-dispatch-01")
DISPATCH_V2 = agent_principal(DISPATCH_NUM, "re-dispatch-02")
CLAIMS_V1 = agent_principal(CLAIMS_NUM, "re-claims-09")

DISPATCH_PAB_SET = (
    f"//agents.global.org-{ORG_ID}.system.id.goog/"
    f"attribute.container/projects/{DISPATCH_NUM}"
)


@dataclass(frozen=True)
class FleetCallRequest:
    """One simulated cross-team call in the Kestrel Couriers fleet."""

    scenario_id: int
    slug: str
    title: str
    caller_team: str
    caller_principal: str
    caller_has_registry_viewer: bool
    registry_query_location: str
    target_team: str
    target_project: str
    target_resource: str
    target_runtime: str  # "agent_runtime_a2a" | "cloud_run_mcp" | "gcp_mcp" | "gcs_bucket"
    target_registered_location: str
    token_type: str  # "oauth2_access" | "oidc_id"
    required_permission: str
    tool_is_read_only: bool
    requested_model: str
    org_present: bool = True
    gateway_mode: str = "DRY_RUN"


@dataclass(frozen=True)
class LayerCheck:
    """Result of one governance pillar or policy gate."""

    layer: str
    status: str  # "PASS" | "BLOCK" | "SKIP"
    code: str
    detail: str


@dataclass(frozen=True)
class FleetEvaluation:
    """Full 4-pillar verdict produced by the deterministic policy engine."""

    http_status: int
    verdict: str
    blocking_layer: str
    checks: tuple[LayerCheck, ...]
    remediation: str


# Default Kestrel Couriers Fleet Governance State
PAB_ELIGIBLE_PROJECTS: dict[str, frozenset[str]] = {
    DISPATCH_PAB_SET: frozenset(
        {DISPATCH_PROJECT, CLAIMS_PROJECT, CUSTOMS_PROJECT}
    ),
}

# Resource-level IAM Allow bindings: (target_resource, principal) -> perms
IAM_ALLOW_BINDINGS: dict[tuple[str, str], frozenset[str]] = {
    (
        "reasoningEngines/re-claims-09",
        DISPATCH_V1,
    ): frozenset(
        {"aiplatform.reasoningEngines.query", "aiplatform.reasoningEngines.get"}
    ),
    (
        "services/customs-mcp-kestrel",
        CLAIMS_V1,
    ): frozenset({"run.routes.invoke"}),
    # Intentional misconfiguration on Finance bucket to prove PAB precedence!
    (
        "buckets/kestrel-finance-payroll",
        DISPATCH_V1,
    ): frozenset({"storage.objects.get"}),
    # Overbroad BigQuery + MCP allow on Claims to prove IAM Deny precedence!
    (
        "projects/proj-kestrel-claims/mcp/bigquery",
        CLAIMS_V1,
    ): frozenset({"mcp.tools.call", "bigquery.jobs.create"}),
}

# IAM Deny rules: blocks non-read-only MCP tool calls across fleet
IAM_DENY_BLOCK_NON_RO_MCP = True

# Organization Policy allowlist (constraints/vertexai.allowedModels)
ORG_ALLOWED_MODELS: frozenset[str] = frozenset(
    {
        "publishers/google/models/gemini-3.8-flash:predict",
        "publishers/google/models/gemini-3.5-flash:predict",
    }
)


def expected_token_for(target_runtime: str) -> str:
    """Return the required credential type for the target runtime."""
    if target_runtime == "cloud_run_mcp":
        return "oidc_id"
    return "oauth2_access"


def evaluate_fleet_call(
    req: FleetCallRequest,
    *,
    pab_map: dict[str, frozenset[str]] | None = None,
    allow_map: dict[tuple[str, str], frozenset[str]] | None = None,
    deny_non_ro_mcp: bool = IAM_DENY_BLOCK_NON_RO_MCP,
    allowed_models: frozenset[str] = ORG_ALLOWED_MODELS,
) -> FleetEvaluation:
    """Evaluate a cross-team request across all 4 fleet governance pillars."""
    pab = PAB_ELIGIBLE_PROJECTS if pab_map is None else pab_map
    allows = IAM_ALLOW_BINDINGS if allow_map is None else allow_map
    checks: list[LayerCheck] = []

    # Pillar 1: Agent Registry discovery (never grants invoke!)
    if not req.caller_has_registry_viewer:
        checks.append(
            LayerCheck(
                "1.Registry",
                "BLOCK",
                "403_NO_VIEWER",
                "Missing roles/agentregistry.viewer for lookup.",
            )
        )
        return FleetEvaluation(
            403,
            "DENIED_REGISTRY_LOOKUP",
            "1.Registry",
            tuple(checks),
            "Grant roles/agentregistry.viewer (discovery only).",
        )
    if req.registry_query_location != req.target_registered_location:
        checks.append(
            LayerCheck(
                "1.Registry",
                "BLOCK",
                "404_SCOPE",
                f"Queried {req.registry_query_location}; "
                f"entry lives in {req.target_registered_location}.",
            )
        )
        return FleetEvaluation(
            404,
            "NOT_FOUND_REGIONAL_VS_GLOBAL",
            "1.Registry",
            tuple(checks),
            "Query global scope for Google Cloud MCP servers.",
        )
    checks.append(
        LayerCheck(
            "1.Registry",
            "PASS",
            "RESOLVED",
            f"Found in {req.target_registered_location} ($0.00); "
            "viewer != invoke.",
        )
    )

    # Pillar 2: Runtime + Token Type (OAuth2 access vs Cloud Run OIDC ID)
    needed_token = expected_token_for(req.target_runtime)
    if req.token_type != needed_token:
        checks.append(
            LayerCheck(
                "2.Runtime ",
                "BLOCK",
                "401_TOKEN",
                f"Sent {req.token_type}; {req.target_runtime} needs "
                f"{needed_token}.",
            )
        )
        return FleetEvaluation(
            401,
            "UNAUTHENTICATED_WRONG_TOKEN",
            "2.Runtime",
            tuple(checks),
            "Send OIDC ID token (aud=service URL) to Cloud Run.",
        )
    checks.append(
        LayerCheck(
            "2.Runtime ",
            "PASS",
            "ISOLATED",
            f"{req.target_runtime}; VPC-SC+CMEK; {req.token_type}.",
        )
    )

    # Pillar 3: Agent Identity attestation (SPIFFE 1-to-1 principal)
    if req.caller_principal.startswith("urn:agent:"):
        checks.append(
            LayerCheck(
                "3.Identity",
                "BLOCK",
                "403_URN_IAM",
                "Registry URN is catalog-only, not an IAM principal.",
            )
        )
        return FleetEvaluation(
            403,
            "INVALID_URN_AS_IAM_PRINCIPAL",
            "3.Identity",
            tuple(checks),
            "Bind SPIFFE principal://agents.global.org-..., not urn.",
        )
    short_id = req.caller_principal.rsplit("/", 1)[-1]
    checks.append(
        LayerCheck(
            "3.Identity",
            "PASS",
            "ATTESTED",
            f"SPIFFE {short_id} (24h X.509 mTLS, no keys).",
        )
    )

    # Pillar 4A: Stage 1 Policy — Principal Access Boundary (Org-level!)
    if req.org_present and f"/projects/{DISPATCH_NUM}/" in req.caller_principal:
        eligible = pab.get(DISPATCH_PAB_SET)
        if eligible is not None and req.target_project not in eligible:
            checks.append(
                LayerCheck(
                    "4a.PAB    ",
                    "BLOCK",
                    "403_PAB",
                    f"{req.target_project} outside pab-kestrel-ops-fleet.",
                )
            )
            return FleetEvaluation(
                403,
                "BLOCKED_BY_PAB_DESPITE_ALLOW",
                "4a.PAB",
                tuple(checks),
                "Expected! Org PAB blocks out-of-boundary Allow grants.",
            )
    pab_note = (
        "Eligible in pab-kestrel-ops-fleet (Org PAB)."
        if req.org_present
        else "No Org: PAB unavailable (org required!)."
    )
    checks.append(LayerCheck("4a.PAB    ", "PASS", "ELIGIBLE", pab_note))

    # Pillar 4B: Stage 2 Policy — IAM Deny (always overrides Allow!)
    if (
        deny_non_ro_mcp
        and req.required_permission == "mcp.tools.call"
        and not req.tool_is_read_only
    ):
        checks.append(
            LayerCheck(
                "4b.Deny   ",
                "BLOCK",
                "403_DENY",
                "tool.isReadOnly==false blocked on mcp.tools.call.",
            )
        )
        return FleetEvaluation(
            403,
            "BLOCKED_BY_IAM_DENY",
            "4b.Deny",
            tuple(checks),
            "IAM Deny overrides Allow; call execute_sql_readonly.",
        )
    checks.append(
        LayerCheck(
            "4b.Deny   ",
            "PASS",
            "NO_DENY",
            "No matching IAM Deny rule on requested action.",
        )
    )

    # Pillar 4C: Stage 3 Policy — Resource-level IAM Allow
    granted = allows.get((req.target_resource, req.caller_principal), frozenset())
    if req.required_permission not in granted:
        if req.caller_principal == DISPATCH_V2:
            msg = "re-dispatch-02 unbound (redeploy rotated principal!)."
            verdict = "DENIED_AFTER_REDEPLOY_ROTATION"
            fix = "Update in-place (PATCH) or rebind new ID + clean old."
        else:
            msg = f"Missing {req.required_permission} (viewer != invoke)."
            verdict = "DENIED_MISSING_RESOURCE_ALLOW"
            fix = f"Bind {req.required_permission} on target resource only."
        checks.append(LayerCheck("4c.Allow  ", "BLOCK", "403_ALLOW", msg))
        return FleetEvaluation(403, verdict, "4c.Allow", tuple(checks), fix)
    checks.append(
        LayerCheck(
            "4c.Allow  ",
            "PASS",
            "GRANTED",
            f"Allow matched {req.required_permission}.",
        )
    )

    # Pillar 4D: Layer 4 — Org Policy (allowedModels) + Gateway telemetry
    if req.requested_model not in allowed_models:
        checks.append(
            LayerCheck(
                "4d.OrgPol ",
                "BLOCK",
                "403_MODEL",
                "Model not in constraints/vertexai.allowedModels.",
            )
        )
        return FleetEvaluation(
            403,
            "BLOCKED_BY_ORG_POLICY_MODEL",
            "4d.OrgPol",
            tuple(checks),
            "Use approved model or update vertexai.allowedModels.",
        )
    checks.append(
        LayerCheck(
            "4d.OrgPol ",
            "PASS",
            "COMPLIANT",
            f"allowedModels OK; Gateway {req.gateway_mode} + audit.",
        )
    )
    return FleetEvaluation(
        200,
        "ALLOWED_END_TO_END",
        "NONE",
        tuple(checks),
        "Clean cross-team call across all 4 governance pillars.",
    )


SCENARIOS: tuple[FleetCallRequest, ...] = (
    FleetCallRequest(
        scenario_id=1,
        slug="healthy-fleet",
        title="Healthy 3-Team Hop: Dispatch -> Claims A2A -> Customs",
        caller_team="Dispatch",
        caller_principal=DISPATCH_V1,
        caller_has_registry_viewer=True,
        registry_query_location="us-central1",
        target_team="Claims",
        target_project=CLAIMS_PROJECT,
        target_resource="reasoningEngines/re-claims-09",
        target_runtime="agent_runtime_a2a",
        target_registered_location="us-central1",
        token_type="oauth2_access",
        required_permission="aiplatform.reasoningEngines.query",
        tool_is_read_only=True,
        requested_model="publishers/google/models/gemini-3.8-flash:predict",
    ),
    FleetCallRequest(
        scenario_id=2,
        slug="pab-blocks-allow",
        title="PAB Hard-Blocks Misconfigured Finance IAM Allow",
        caller_team="Dispatch",
        caller_principal=DISPATCH_V1,
        caller_has_registry_viewer=True,
        registry_query_location="us-central1",
        target_team="Finance",
        target_project=FINANCE_PROJECT,
        target_resource="buckets/kestrel-finance-payroll",
        target_runtime="gcs_bucket",
        target_registered_location="us-central1",
        token_type="oauth2_access",
        required_permission="storage.objects.get",
        tool_is_read_only=True,
        requested_model="publishers/google/models/gemini-3.8-flash:predict",
    ),
    FleetCallRequest(
        scenario_id=3,
        slug="redeploy-403",
        title="403 After Delete+Redeploy Rotates Agent Identity",
        caller_team="Dispatch",
        caller_principal=DISPATCH_V2,
        caller_has_registry_viewer=True,
        registry_query_location="us-central1",
        target_team="Claims",
        target_project=CLAIMS_PROJECT,
        target_resource="reasoningEngines/re-claims-09",
        target_runtime="agent_runtime_a2a",
        target_registered_location="us-central1",
        token_type="oauth2_access",
        required_permission="aiplatform.reasoningEngines.query",
        tool_is_read_only=True,
        requested_model="publishers/google/models/gemini-3.8-flash:predict",
    ),
    FleetCallRequest(
        scenario_id=4,
        slug="viewer-not-invoke",
        title="403 Despite roles/agentregistry.viewer on Customs MCP",
        caller_team="Dispatch",
        caller_principal=DISPATCH_V1,
        caller_has_registry_viewer=True,
        registry_query_location="us-central1",
        target_team="Customs",
        target_project=CUSTOMS_PROJECT,
        target_resource="services/customs-mcp-kestrel",
        target_runtime="cloud_run_mcp",
        target_registered_location="us-central1",
        token_type="oidc_id",
        required_permission="run.routes.invoke",
        tool_is_read_only=True,
        requested_model="publishers/google/models/gemini-3.8-flash:predict",
    ),
    FleetCallRequest(
        scenario_id=5,
        slug="deny-beats-allow",
        title="IAM Deny Blocks Write MCP Call Despite Overbroad Allow",
        caller_team="Claims",
        caller_principal=CLAIMS_V1,
        caller_has_registry_viewer=True,
        registry_query_location="global",
        target_team="BQ MCP",
        target_project=CLAIMS_PROJECT,
        target_resource="projects/proj-kestrel-claims/mcp/bigquery",
        target_runtime="gcp_mcp",
        target_registered_location="global",
        token_type="oauth2_access",
        required_permission="mcp.tools.call",
        tool_is_read_only=False,
        requested_model="publishers/google/models/gemini-3.8-flash:predict",
    ),
)

# Second hop of Scenario 1 (Claims -> Customs Cloud Run MCP with OIDC)
CUSTOMS_HOP_REQ = FleetCallRequest(
    scenario_id=101,
    slug="claims-to-customs-oidc",
    title="Hop 2: Claims -> Customs Cloud Run MCP (OIDC ID Token)",
    caller_team="Claims",
    caller_principal=CLAIMS_V1,
    caller_has_registry_viewer=True,
    registry_query_location="us-central1",
    target_team="Customs",
    target_project=CUSTOMS_PROJECT,
    target_resource="services/customs-mcp-kestrel",
    target_runtime="cloud_run_mcp",
    target_registered_location="us-central1",
    token_type="oidc_id",
    required_permission="run.routes.invoke",
    tool_is_read_only=True,
    requested_model="publishers/google/models/gemini-3.8-flash:predict",
)

# Extra diagnostic requests evaluated by the same engine
DIAG_REQUESTS: dict[str, FleetCallRequest] = {
    "404-global": FleetCallRequest(
        scenario_id=201,
        slug="404-global",
        title="404 NOT_FOUND: Regional vs global Registry for GCP MCP",
        caller_team="Claims",
        caller_principal=CLAIMS_V1,
        caller_has_registry_viewer=True,
        registry_query_location="us-central1",
        target_team="BQ MCP",
        target_project=CLAIMS_PROJECT,
        target_resource="projects/proj-kestrel-claims/mcp/bigquery",
        target_runtime="gcp_mcp",
        target_registered_location="global",
        token_type="oauth2_access",
        required_permission="mcp.tools.call",
        tool_is_read_only=True,
        requested_model="publishers/google/models/gemini-3.8-flash:predict",
    ),
    "403-redeploy": SCENARIOS[2],
    "403-viewer": SCENARIOS[3],
    "403-pab": SCENARIOS[1],
    "401-oidc": FleetCallRequest(
        scenario_id=205,
        slug="401-oidc",
        title="401 UNAUTHENTICATED: OAuth2 Access Token Sent to Cloud Run",
        caller_team="Claims",
        caller_principal=CLAIMS_V1,
        caller_has_registry_viewer=True,
        registry_query_location="us-central1",
        target_team="Customs",
        target_project=CUSTOMS_PROJECT,
        target_resource="services/customs-mcp-kestrel",
        target_runtime="cloud_run_mcp",
        target_registered_location="us-central1",
        token_type="oauth2_access",
        required_permission="run.routes.invoke",
        tool_is_read_only=True,
        requested_model="publishers/google/models/gemini-3.8-flash:predict",
    ),
}


def render_topology() -> str:
    """Render Kestrel's 3-team fleet + 4-pillar governance overview."""
    lines = [
        "KESTREL COURIERS MULTI-TEAM FLEET ARCHITECTURE (EXAM SECTION 3.3)",
        "=" * 74,
        "TEAM / PROJECT          RUNTIME & PROTOCOL       IDENTITY / BOUNDARY",
        "-" * 74,
        "Dispatch (ops-dispatch) Agent Runtime (ADK)      re-dispatch-01 (SPIFFE)",
        "Claims   (ops-claims)   Agent Runtime A2A 1.0    re-claims-09 (HTTP+JSON)",
        "Customs  (ops-customs)  Cloud Run private MCP    OIDC ID token (aud=URL)",
        "Finance  (ops-finance)  Payroll GCS bucket       OUTSIDE Org PAB!",
        "Platform (governance)   Registry + PAB + Policies + Agent Gateway (Prev)",
        "-" * 74,
        "4 GOVERNANCE PILLARS (HOW EVERY CROSS-TEAM CALL EXECUTES):",
        "  1. Runtime  : VPC-SC, regional CMEK, autoscale, auto-register card",
        "  2. Identity : 1-to-1 SPIFFE principal://, 24h X.509 mTLS, audit logs",
        "  3. Registry : $0.00 Always catalog; viewer = discover ONLY (no invoke)",
        "  4. Policies : [Stage 1] Org PAB -> [Stage 2] IAM Deny",
        "                -> [Stage 3] Resource IAM Allow -> [Stage 4] Org Policy",
        "-" * 74,
        "AGENT GATEWAY (PREVIEW -> MOD 9): Ingress/Egress, UAP, Model Armor, Logs",
        "ORG POLICIES: vertexai.allowedModels + allowedPartnerModelFeatures",
    ]
    return "\n".join(lines)


def render_hero_trace() -> str:
    """Render live 3-team fleet call trace + PAB block verdict on one screen."""
    hop1 = evaluate_fleet_call(SCENARIOS[0])
    hop2 = evaluate_fleet_call(CUSTOMS_HOP_REQ)
    pab_blk = evaluate_fleet_call(SCENARIOS[1])
    lines = [
        "KESTREL FLEET LIVE CALL TRACE: 3-TEAM HEALTHY PATH vs PAB BLOCK",
        "=" * 74,
        f"PATH A: Dispatch -> Claims (A2A) -> Customs (Cloud Run MCP)  [{hop1.http_status}/{hop2.http_status} OK]",
        "  [PASS] 1.Registry : Claims (us-central1) + Customs resolved ($0.00)",
        "  [PASS] 2.Runtime  : A2A HTTP+JSON (OAuth2) -> Cloud Run MCP (OIDC)",
        "  [PASS] 3.Identity : re-dispatch-01 & re-claims-09 (24h X.509 mTLS)",
        "  [PASS] 4.Policies : PAB OK -> Deny OK -> Resource Allow -> Model OK",
        "-" * 74,
        f"PATH B: Dispatch -> Finance Payroll Bucket (IAM Allow=YES!)  [{pab_blk.http_status} BLOCK]",
        "  [PASS] 1.Registry : Finance bucket target located",
        "  [PASS] 3.Identity : re-dispatch-01 attested (has storage.objects.get!)",
        "  [STOP] 4a.Org PAB : pab-kestrel-ops-fleet -> 403 PAB_INELIGIBLE!",
        "  RULE : Org PAB evaluates BEFORE Allow; misconfigured grants fail shut.",
        "-" * 74,
        "POLICY PRECEDENCE: 1.Org PAB -> 2.IAM Deny -> 3.Resource Allow -> 4.Org",
        "TRY NEXT: trace-call --scenario 1..5 | diagnose | scenarios | traps",
    ]
    return "\n".join(lines)


def render_scenario_trace(req: FleetCallRequest) -> str:
    """Render one scenario's 4-pillar trace from the live policy engine."""
    ev = evaluate_fleet_call(req)
    tag = "PASS" if ev.http_status == 200 else "STOP"
    lines = [
        f"SCENARIO {req.scenario_id}: {req.title}",
        "=" * 74,
        f"CALLER  : {req.caller_team} ({req.caller_principal.rsplit('/', 1)[-1]})",
        f"TARGET  : {req.target_team} -> {req.target_resource} ({req.target_runtime})",
        f"REQUEST : perm={req.required_permission}  token={req.token_type}",
        f"CONTEXT : reg_loc={req.registry_query_location}  "
        f"readOnly={req.tool_is_read_only}  org={req.org_present}",
        "-" * 74,
    ]
    for chk in ev.checks:
        mark = "[PASS]" if chk.status == "PASS" else "[STOP]"
        lines.append(f"  {mark} {chk.layer}: {chk.detail}")
    lines.extend(
        [
            "-" * 74,
            f"VERDICT : [{tag}] HTTP {ev.http_status} {ev.verdict}",
            f"GATE    : {ev.blocking_layer}",
            f"ACTION  : {ev.remediation}",
        ]
    )
    if req.scenario_id == 1:
        hop2 = evaluate_fleet_call(CUSTOMS_HOP_REQ)
        lines.append(
            f"HOP 2   : Claims -> Customs Cloud Run MCP (OIDC) => "
            f"HTTP {hop2.http_status} OK"
        )
    elif req.scenario_id == 5:
        org_req = FleetCallRequest(
            scenario_id=501,
            slug="org-model-block",
            title="Org Policy allowedModels check",
            caller_team="Claims",
            caller_principal=CLAIMS_V1,
            caller_has_registry_viewer=True,
            registry_query_location="global",
            target_team="BQ MCP",
            target_project=CLAIMS_PROJECT,
            target_resource="projects/proj-kestrel-claims/mcp/bigquery",
            target_runtime="gcp_mcp",
            target_registered_location="global",
            token_type="oauth2_access",
            required_permission="mcp.tools.call",
            tool_is_read_only=True,
            requested_model="publishers/partner/models/unapproved-x:predict",
        )
        ev2 = evaluate_fleet_call(org_req)
        lines.append(
            f"NOTE    : tools/list still shows writes; OrgPolicy model => "
            f"{ev2.http_status} BLOCK"
        )
    return "\n".join(lines)


def render_scenarios_table() -> str:
    """Render all 5 multi-team exam scenarios in one compact table."""
    short_verdicts = {
        "ALLOWED_END_TO_END": "ALLOWED_END_TO_END",
        "BLOCKED_BY_PAB_DESPITE_ALLOW": "PAB_BEATS_IAM_ALLOW",
        "DENIED_AFTER_REDEPLOY_ROTATION": "REDEPLOY_ID_ROTATED",
        "DENIED_MISSING_RESOURCE_ALLOW": "VIEWER_IS_NOT_INVOKE",
        "BLOCKED_BY_IAM_DENY": "IAM_DENY_BEATS_ALLOW",
    }
    lines = [
        "KESTREL FLEET: 5 MULTI-TEAM EXAM & FAILURE SCENARIOS",
        "=" * 74,
        "ID  SCENARIO              GATE       HTTP  VERDICT",
        "-" * 74,
    ]
    for req in SCENARIOS:
        ev = evaluate_fleet_call(req)
        short_name = req.slug.ljust(20)
        gate = ev.blocking_layer.ljust(9)
        v_str = short_verdicts.get(ev.verdict, ev.verdict[:24])
        lines.append(
            f"S{req.scenario_id}  {short_name}  {gate}  {ev.http_status}   {v_str}"
        )
    lines.extend(
        [
            "-" * 74,
            "S1: Dispatch->Claims(A2A)->Customs(MCP) proves full 4-pillar pass.",
            "S2: Org PAB beats accidental Finance IAM Allow (blast-radius cap).",
            "S3: Delete+redeploy rotates SPIFFE ID -> 403 until rebound.",
            "S4: roles/agentregistry.viewer finds Customs but never invokes it.",
            "S5: IAM Deny beats overbroad Allow + Org Policy blocks rogue LLM.",
            "-" * 74,
            "RUN ONE: python3 fleet_policy_simulator.py trace-call --scenario 2",
        ]
    )
    return "\n".join(lines)


def render_diagnose(code: str | None) -> str:
    """Render the 4-layer troubleshooting matrix or one diagnostic card."""
    if code is None:
        lines = [
            "CROSS-TEAM FLEET TROUBLESHOOTING MATRIX (4-LAYER DIAGNOSTIC ORDER)",
            "=" * 74,
            "ORDER: 1.Registry -> 2.Runtime/Token -> 3.Identity -> 4.Policy Gates",
            "-" * 74,
            "ERROR        LAYER        ROOT CAUSE                  EXACT FIX",
            "-" * 74,
            "404-global   1.Registry   GCP MCP queried regionally  Query global",
            "401-oidc     2.Runtime    OAuth2 sent to Cloud Run    Use OIDC aud=",
            "403-redeploy 3.Identity   Delete+redeploy new ID      PATCH/rebind",
            "403-viewer   4c.Allow     registry.viewer != invoke   Bind invoker",
            "403-pab      4a.Org PAB   Target outside Org PAB      Add to PAB",
            "-" * 74,
            "ALSO CHECK:",
            " - 403 on MCP write despite Allow? -> Stage 2 IAM Deny (isReadOnly)",
            " - 403 on model call?              -> vertexai.allowedModels OrgPol",
            " - Missing org?                    -> Agent Identity works (proj-);",
            "                                      Org PAB requires Organization!",
            "-" * 74,
            "DETAIL: python3 fleet_policy_simulator.py diagnose --code 401-oidc",
        ]
        return "\n".join(lines)

    if code not in DIAG_REQUESTS:
        valid = ", ".join(sorted(DIAG_REQUESTS))
        raise ValueError(f"Unknown diagnostic code {code!r}. Choose: {valid}")
    return render_scenario_trace(DIAG_REQUESTS[code])


def render_traps() -> str:
    """Render the 5 named Section 3.3 & 5.1 fleet governance exam traps."""
    lines = [
        "FIVE NAMED FLEET GOVERNANCE EXAM TRAPS (SECTIONS 3.3 & 5.1)",
        "=" * 74,
        "TRAP 1: Treating roles/agentregistry.viewer as invoke access",
        "  -> Viewer only discovers endpoints; URN IDs are NEVER IAM principals.",
        "TRAP 2: Assuming project IAM Allow overrides PAB or IAM Deny",
        "  -> Order is PAB -> IAM Deny -> IAM Allow; both ceilings beat Allow.",
        "TRAP 3: Enforcing Principal Access Boundary without an Organization",
        "  -> Agent Identity works orgless (proj-), but PAB is Org-level ONLY.",
        "TRAP 4: Debugging a 403 after redeploy without checking ID rotation",
        "  -> Delete+redeploy mints a new SPIFFE ID & orphans old IAM bindings.",
        "TRAP 5: Sending OAuth2 access tokens to Cloud Run or regional GCP MCP",
        "  -> Cloud Run needs OIDC ID token (aud=URL, else 401); GCP MCP=global.",
        "-" * 74,
        "ARCHITECT RULE: Resource-level IAM Allow + Org-level PAB ceiling +",
        "  IAM Deny on destructive tools + Registry lookup = zero blast radius.",
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Kestrel Couriers multi-team fleet policy simulator."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("topology", help="Show 3-team fleet & 4 governance pillars.")

    p_trace = sub.add_parser(
        "trace-call", help="Trace healthy 3-team path + PAB block or scenario."
    )
    p_trace.add_argument(
        "--scenario",
        type=int,
        choices=[1, 2, 3, 4, 5],
        default=None,
        help="Run detailed 4-pillar trace for scenario 1..5.",
    )

    p_diag = sub.add_parser(
        "diagnose", help="Show 4-layer troubleshooting matrix or single code."
    )
    p_diag.add_argument(
        "--code",
        choices=sorted(DIAG_REQUESTS.keys()),
        default=None,
        help="Inspect one failure mode.",
    )

    p_scen = sub.add_parser("scenarios", help="List or trace all 5 scenarios.")
    p_scen.add_argument(
        "--id",
        type=int,
        choices=[1, 2, 3, 4, 5],
        default=None,
        help="Inspect scenario 1..5 in detail.",
    )

    sub.add_parser("traps", help="Show 5 named Section 3.3 & 5.1 exam traps.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = build_parser().parse_args(argv)
    if args.command == "topology":
        print(render_topology())
    elif args.command == "trace-call":
        if args.scenario is None:
            print(render_hero_trace())
        else:
            print(render_scenario_trace(SCENARIOS[args.scenario - 1]))
    elif args.command == "diagnose":
        print(render_diagnose(args.code))
    elif args.command == "scenarios":
        if args.id is None:
            print(render_scenarios_table())
        else:
            print(render_scenario_trace(SCENARIOS[args.id - 1]))
    elif args.command == "traps":
        print(render_traps())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

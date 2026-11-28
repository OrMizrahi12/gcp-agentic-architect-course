#!/usr/bin/env python3
"""Kestrel Dispatch 4-Layer PAB + Agent Identity Evaluation Workbench.

Evaluates 6 Kestrel Dispatch agent requests against the real Google Cloud
IAM v3 PAB schema (pab_policy.json) and 4-layer enforcement stack:
  1. Principal Access Boundary (PAB) - org-level principal resource cap
  2. IAM Deny - resource-attached permission override
  3. IAM Allow - resource-attached permission grant (ONLY granting layer)
  4. VPC Service Controls - independent network & data perimeter

Usage:
  python3 pab_eval_lab.py --step identity
  python3 pab_eval_lab.py --step policy
  python3 pab_eval_lab.py --step evaluate [--case 1..6]
  python3 pab_eval_lab.py --step matrix
  python3 pab_eval_lab.py --step all
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DEFAULT_POLICY_PATH = HERE / "pab_policy.json"

ORG_ID = "361934874045"
REGION = "us-central1"

PROJ_LAB_ID = "kestrel-paa-lab"
PROJ_LAB_NUM = "100100200300"

PROJ_CAT_ID = "kestrel-shared-catalog"
PROJ_CAT_NUM = "100100200400"

PROJ_FIN_ID = "kestrel-hr-finance-prod"
PROJ_FIN_NUM = "100100200999"

AGENT_DISPATCH = "re-kestrel-dispatch-01"
AGENT_REFUND_NEW = "re-kestrel-refund-02"


def single_agent_uri(
    agent_id: str,
    project_num: str = PROJ_LAB_NUM,
    org_id: str | None = ORG_ID,
    region: str = REGION,
) -> str:
    """Return canonical IAM principal:// URI for one Agent Runtime agent."""
    td = (
        f"agents.global.org-{org_id}.system.id.goog"
        if org_id
        else f"agents.global.proj-{project_num}.system.id.goog"
    )
    return (
        f"principal://{td}/resources/aiplatform/projects/{project_num}"
        f"/locations/{region}/reasoningEngines/{agent_id}"
    )


def normalize_effective_identity(effective_identity: str) -> str:
    """Prepend principal:// because spec.effectiveIdentity omits it."""
    val = effective_identity.strip()
    if val.startswith("principal://"):
        return val
    return f"principal://{val}"


def iam_project_agents_set(
    project_num: str = PROJ_LAB_NUM,
    org_id: str | None = ORG_ID,
) -> str:
    """Return IAM Allow/Deny principalSet:// URI for all project agents."""
    td = (
        f"agents.global.org-{org_id}.system.id.goog"
        if org_id
        else f"agents.global.proj-{project_num}.system.id.goog"
    )
    return (
        f"principalSet://{td}/attribute.platformContainer"
        f"/aiplatform/projects/{project_num}"
    )


def pab_project_agents_target(
    project_num: str = PROJ_LAB_NUM,
    org_id: str = ORG_ID,
) -> str:
    """Return PAB --target-principal-set URI (requires an Organization)."""
    if not org_id or not org_id.isdigit():
        raise ValueError("PAB target requires a numeric Organization ID")
    td = f"agents.global.org-{org_id}.system.id.goog"
    return f"//{td}/attribute.container/projects/{project_num}"


def validate_pab_target(target_uri: str) -> bool:
    """PAB binds ONLY to supported principal sets, never one agent URI."""
    if target_uri.startswith("principal://"):
        return False
    if target_uri.startswith("principalSet://"):
        return False
    if "/reasoningEngines/" in target_uri:
        return False
    return (
        target_uri.startswith("//agents.global.")
        and "/attribute.container/projects/" in target_uri
    )


def load_pab_policy(path: Path = DEFAULT_POLICY_PATH) -> dict[str, Any]:
    """Load and validate a Google Cloud IAM v3 PAB policy JSON file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    disp = data.get("displayName", "")
    if not disp or len(disp) > 63:
        raise ValueError("displayName must be 1..63 characters")
    details = data.get("details") or {}
    ver = str(details.get("enforcementVersion", ""))
    if ver not in {"1", "2", "3", "4", "latest"}:
        raise ValueError(f"Unsupported enforcementVersion: {ver!r}")
    rules = details.get("rules") or []
    if not rules or len(rules) > 500:
        raise ValueError("details.rules must contain 1..500 rules")
    total_res = 0
    for rule in rules:
        if rule.get("effect") != "ALLOW":
            raise ValueError("PAB rule effect must be 'ALLOW'")
        desc = rule.get("description", "")
        if len(desc) > 256:
            raise ValueError("Rule description exceeds 256 characters")
        res = rule.get("resources") or []
        if not res:
            raise ValueError("Each PAB rule must list >= 1 resource")
        for r in res:
            if not r.startswith("//cloudresourcemanager.googleapis.com/"):
                raise ValueError(f"Invalid Resource Manager URI: {r}")
        total_res += len(res)
    if total_res > 500:
        raise ValueError("PAB policy exceeds 500 total resources")
    return data


@dataclass(frozen=True)
class AccessRequest:
    case_id: int
    title: str
    agent_id: str
    agent_project_num: str
    target_project_id: str
    target_project_num: str
    permission: str
    iam_allow: bool
    allow_note: str
    iam_deny: bool
    deny_note: str
    in_vpc_sc: bool
    vpc_note: str
    auto_inherited: bool = False
    exam_point: str = ""


@dataclass(frozen=True)
class EvalResult:
    request: AccessRequest
    pab_matched_binding: bool
    pab_eligible: bool
    pab_pass: bool
    deny_pass: bool
    allow_pass: bool
    vpc_pass: bool
    decision: str
    verdict_code: str
    reason: str


def build_kestrel_cases() -> list[AccessRequest]:
    """Return the 6 canonical Kestrel Dispatch 4-layer evaluation cases."""
    return [
        AccessRequest(
            case_id=1,
            title="Approved lab read (all 4 layers pass)",
            agent_id=AGENT_DISPATCH,
            agent_project_num=PROJ_LAB_NUM,
            target_project_id=PROJ_LAB_ID,
            target_project_num=PROJ_LAB_NUM,
            permission="storage.objects.get",
            iam_allow=True,
            allow_note="roles/storage.objectViewer on lab bucket",
            iam_deny=False,
            deny_note="no matching IAM Deny rule",
            in_vpc_sc=True,
            vpc_note="inside Kestrel VPC-SC perimeter",
            exam_point="Access succeeds ONLY when ALL 4 layers permit.",
        ),
        AccessRequest(
            case_id=2,
            title="Accidental Finance Allow (outside PAB)",
            agent_id=AGENT_DISPATCH,
            agent_project_num=PROJ_LAB_NUM,
            target_project_id=PROJ_FIN_ID,
            target_project_num=PROJ_FIN_NUM,
            permission="storage.objects.get",
            iam_allow=True,
            allow_note="ACCIDENTAL roles/storage.objectViewer on Finance",
            iam_deny=False,
            deny_note="no IAM Deny on Finance bucket",
            in_vpc_sc=True,
            vpc_note="same corp perimeter",
            exam_point="PAB caps eligibility and blocks even with Allow.",
        ),
        AccessRequest(
            case_id=3,
            title="In-PAB shared catalog with NO Allow",
            agent_id=AGENT_DISPATCH,
            agent_project_num=PROJ_LAB_NUM,
            target_project_id=PROJ_CAT_ID,
            target_project_num=PROJ_CAT_NUM,
            permission="storage.objects.get",
            iam_allow=False,
            allow_note="NO IAM Allow role granted on catalog project",
            iam_deny=False,
            deny_note="no IAM Deny rule",
            in_vpc_sc=True,
            vpc_note="inside Kestrel VPC-SC perimeter",
            exam_point="PAB NEVER grants permissions; Allow is required.",
        ),
        AccessRequest(
            case_id=4,
            title="Explicit IAM Deny on objects.delete",
            agent_id=AGENT_DISPATCH,
            agent_project_num=PROJ_LAB_NUM,
            target_project_id=PROJ_LAB_ID,
            target_project_num=PROJ_LAB_NUM,
            permission="storage.objects.delete",
            iam_allow=True,
            allow_note="roles/storage.objectAdmin on lab project",
            iam_deny=True,
            deny_note="IAM Deny blocks storage.googleapis.com/objects.del",
            in_vpc_sc=True,
            vpc_note="inside Kestrel VPC-SC perimeter",
            exam_point="IAM Deny always overrides IAM Allow on a resource.",
        ),
        AccessRequest(
            case_id=5,
            title="Caller outside VPC-SC perimeter",
            agent_id=AGENT_DISPATCH,
            agent_project_num=PROJ_LAB_NUM,
            target_project_id=PROJ_LAB_ID,
            target_project_num=PROJ_LAB_NUM,
            permission="storage.objects.get",
            iam_allow=True,
            allow_note="roles/storage.objectViewer on lab bucket",
            iam_deny=False,
            deny_note="no matching IAM Deny rule",
            in_vpc_sc=False,
            vpc_note="untrusted external network (outside VPC-SC)",
            exam_point="VPC-SC blocks untrusted network origin beyond IAM.",
        ),
        AccessRequest(
            case_id=6,
            title="New agent deployed tomorrow -> Finance",
            agent_id=AGENT_REFUND_NEW,
            agent_project_num=PROJ_LAB_NUM,
            target_project_id=PROJ_FIN_ID,
            target_project_num=PROJ_FIN_NUM,
            permission="storage.objects.get",
            iam_allow=True,
            allow_note="ACCIDENTAL roles/storage.objectViewer on Finance",
            iam_deny=False,
            deny_note="no IAM Deny rule",
            in_vpc_sc=True,
            vpc_note="same corp perimeter",
            auto_inherited=True,
            exam_point="Project agent principalSet covers future agents.",
        ),
    ]


def evaluate_request(
    req: AccessRequest,
    policy: dict[str, Any],
    bound_target_pset: str,
) -> EvalResult:
    """Evaluate one request across PAB -> Deny -> Allow -> VPC-SC."""
    expected_pset = pab_project_agents_target(req.agent_project_num, ORG_ID)
    pab_matched = bound_target_pset == expected_pset

    target_crm = (
        f"//cloudresourcemanager.googleapis.com/projects/"
        f"{req.target_project_num}"
    )
    eligible_resources: set[str] = set()
    for rule in policy["details"]["rules"]:
        if rule.get("effect") == "ALLOW":
            eligible_resources.update(rule.get("resources", []))

    pab_eligible = (not pab_matched) or (target_crm in eligible_resources)
    pab_pass = pab_eligible
    deny_pass = not req.iam_deny
    allow_pass = req.iam_allow
    vpc_pass = req.in_vpc_sc

    if not pab_pass:
        code = (
            "DENY (BLOCKED BY PAB - AUTO-INHERITED)"
            if req.auto_inherited
            else "DENY (BLOCKED BY PAB)"
        )
        reason = (
            f"{req.target_project_id} ({req.target_project_num}) "
            f"outside PAB"
        )
        return EvalResult(
            req, pab_matched, pab_eligible, False, deny_pass, allow_pass,
            vpc_pass, "DENY", code, reason,
        )
    if not deny_pass:
        return EvalResult(
            req, pab_matched, pab_eligible, True, False, allow_pass,
            vpc_pass, "DENY", "DENY (IAM DENY OVERRIDES ALLOW)",
            f"IAM Deny blocks {req.permission} even with Allow role",
        )
    if not allow_pass:
        return EvalResult(
            req, pab_matched, pab_eligible, True, True, False,
            vpc_pass, "DENY", "DENY (NO ALLOW - PAB DOES NOT GRANT)",
            "In-PAB eligibility alone never grants permissions",
        )
    if not vpc_pass:
        return EvalResult(
            req, pab_matched, pab_eligible, True, True, True,
            False, "DENY", "DENY (VPC-SC PERIMETER)",
            "Caller network sits outside protected VPC-SC perimeter",
        )
    return EvalResult(
        req, pab_matched, pab_eligible, True, True, True,
        True, "ALLOW", "ALLOW",
        "All 4 active layers permit this request",
    )


def evaluate_all_cases(
    policy_path: Path = DEFAULT_POLICY_PATH,
) -> list[EvalResult]:
    """Load pab_policy.json and evaluate all 6 Kestrel Dispatch cases."""
    policy = load_pab_policy(policy_path)
    target = pab_project_agents_target(PROJ_LAB_NUM, ORG_ID)
    return [
        evaluate_request(c, policy, target) for c in build_kestrel_cases()
    ]


SEP = "-" * 67


def render_identity() -> str:
    """Render Step 1: Agent Identity vs SA + URI formats (<=76 cols)."""
    eff = single_agent_uri(AGENT_DISPATCH).removeprefix("principal://")
    norm = normalize_effective_identity(eff)
    assert norm.startswith("principal://")
    lines = [
        "=== STEP 1: AGENT IDENTITY vs SERVICE ACCOUNT & URIs ===",
        "Dimension     | Agent Identity (SPIFFE)  | Service Account",
        "--------------+--------------------------+-----------------------",
        "Scope         | 1-to-1 per agent         | Shared across apps",
        "Credentials   | 24h X.509 mTLS+DPoP (CAA)| Static keys / bearer",
        "Impersonation | Blocked by design        | Allowed (blast radius)",
        "Audit Logs    | Agent SPIFFE + 3LO user  | Generic SA email only",
        "Orgless?      | YES (proj-NUM domain)    | YES (project-scoped)",
        "PAB Target    | Project agent pset ONLY  | Project/folder/org+CEL",
        SEP,
        "EXACT URIs (Org ID=361934874045, Project Num=100100200300):",
        "1. Single Agent (Allow/Deny ONLY - NOT directly PAB-bindable):",
        "   principal://agents.global.org-361934874045.system.id.goog/",
        "     resources/aiplatform/projects/100100200300/",
        "    locations/us-central1/reasoningEngines/re-kestrel-dispatch-01",
        "   Gotcha: spec.effectiveIdentity omits 'principal://' -> prepend",
        "   Orgless domain: agents.global.proj-100100200300.system.id.goog",
        "2. All Project Agents (IAM Allow/Deny principalSet://):",
        "   principalSet://agents.global.org-361934874045.system.id.goog/",
        "     attribute.platformContainer/aiplatform/projects/100100200300",
        "3. All Project Agents (PAB --target-principal-set, Org REQUIRED):",
        "   //agents.global.org-361934874045.system.id.goog/",
        "     attribute.container/projects/100100200300",
    ]
    return "\n".join(lines)


def render_policy(policy_path: Path = DEFAULT_POLICY_PATH) -> str:
    """Render Step 2: Loaded PAB policy, binding & roles (<=76 cols)."""
    pol = load_pab_policy(policy_path)
    det = pol["details"]
    rule = det["rules"][0]
    crm = "//cloudresourcemanager.googleapis.com/projects"
    fin_uri = f"{crm}/{PROJ_FIN_NUM}"
    cel_note = "principal.type=='iam.googleapis.com/AgentPoolIdentity'"
    lines = [
        "=== STEP 2: KESTREL PAB POLICY & PROJECT AGENT BINDING ===",
        f"Policy File : {policy_path.name} (IAM v3 schema VALID)",
        f"Display Name: {pol['displayName']}",
        "Parent      : organizations/361934874045/locations/global",
        "Resource    : .../principalAccessBoundaryPolicies/",
        "              kestrel-dispatch-agent-pab",
        f"Enf Version : {det['enforcementVersion']} "
        "(pinned; avoid 'latest' surprise blocks)",
        f"Rule Effect : {rule['effect']} (ONLY valid PAB rule effect)",
        "Eligible Resources (included in boundary):",
        f"  + {rule['resources'][0]}",
        f"    ({PROJ_LAB_ID})",
        f"  + {rule['resources'][1]}",
        f"    ({PROJ_CAT_ID})",
        "Excluded (hard-blocked by PAB even if Allow exists):",
        f"  - {fin_uri}",
        f"    ({PROJ_FIN_ID})",
        "Binding     : --project=kestrel-paa-lab --location=global",
        "Target PSet : //agents.global.org-361934874045.system.id.goog/",
        "              attribute.container/projects/100100200300",
        f"CEL Attrs   : {cel_note}",
        "IAM Roles   : roles/iam.principalAccessBoundaryAdmin (org create)",
        "              roles/iam.principalAccessBoundaryUser (org bind)",
        "              roles/resourcemanager.projectIamAdmin (proj bind)",
    ]
    return "\n".join(lines)


def render_evaluate_summary(results: list[EvalResult]) -> str:
    """Render all 6 Kestrel evaluation outcomes in one compact table."""
    lines = [
        "=== STEP 3: 4-LAYER EVALUATION SCOREBOARD (6 KESTREL CASES) ===",
        "Policy: kestrel-dispatch-agent-pab (ver=4) -> lab + catalog ONLY",
        "Target: ALL agents in kestrel-paa-lab (100100200300)",
        SEP,
        "# | Agent -> Target    | PAB | Deny| Alw | VPC | Verdict",
        "--+--------------------+-----+-----+-----+-----+-----------------",
    ]
    short_tgt = {
        PROJ_LAB_ID: "lab",
        PROJ_CAT_ID: "catalog",
        PROJ_FIN_ID: "FINANCE",
    }
    short_verdict = {
        "ALLOW": "ALLOW",
        "DENY (BLOCKED BY PAB)": "DENY: PAB BLOCK",
        "DENY (NO ALLOW - PAB DOES NOT GRANT)": "DENY: NO ALLOW",
        "DENY (IAM DENY OVERRIDES ALLOW)": "DENY: IAM DENY",
        "DENY (VPC-SC PERIMETER)": "DENY: VPC-SC",
        "DENY (BLOCKED BY PAB - AUTO-INHERITED)": "DENY: PAB (AUTO)",
    }
    for r in results:
        is_disp = r.request.agent_id == AGENT_DISPATCH
        ag = "disp-01" if is_disp else "rfnd-02*"
        tg = short_tgt[r.request.target_project_id]
        p = "OK " if r.pab_pass else "BLK"
        d = "OK " if r.deny_pass else "BLK"
        a = "YES" if r.allow_pass else "NO "
        v = "OK " if r.vpc_pass else "BLK"
        verd = short_verdict[r.verdict_code]
        lines.append(
            f"{r.request.case_id} | {ag:8s}->{tg:8s} | {p} | {d} | {a} "
            f"| {v} | {verd}"
        )
    lines.extend([
        SEP,
        "*Case 6 (rfnd-02): new agent deployed tomorrow in same project;",
        " inherits project agent principalSet PAB with ZERO manual bind!",
        "Rule: Access succeeds ONLY when PAB + Deny + Allow + VPC-SC pass.",
    ])
    return "\n".join(lines)


def render_single_case(res: EvalResult) -> str:
    """Render one detailed 4-layer gate trace (<=18 rows, <=76 cols)."""
    req = res.request
    p_st = "PASS (in boundary)" if res.pab_pass else "BLOCK (outside PAB!)"
    d_st = "PASS (no deny)" if res.deny_pass else "BLOCK (IAM Deny!)"
    a_st = "PASS (role bound)" if res.allow_pass else "BLOCK (no Allow!)"
    v_st = "PASS (in perim)" if res.vpc_pass else "BLOCK (outside VPC-SC!)"
    lines = [
        f"=== CASE {req.case_id} TRACE: {req.title} ===",
        f"Agent      : {req.agent_id} (proj {req.agent_project_num})",
        f"Target     : {req.target_project_id} ({req.target_project_num})",
        f"Permission : {req.permission}",
        SEP,
        f"Gate 1 [PAB]      : {p_st}",
        f"  PAB binding     : project agent principalSet (matched=YES)",
        f"Gate 2 [IAM Deny] : {d_st}",
        f"  Detail          : {req.deny_note}",
        f"Gate 3 [IAM Allow]: {a_st}",
        f"  Detail          : {req.allow_note}",
        f"Gate 4 [VPC-SC]   : {v_st}",
        f"  Detail          : {req.vpc_note}",
        SEP,
        f"VERDICT    : {res.verdict_code}",
        f"WHY        : {res.reason}",
        f"EXAM RULE  : {req.exam_point}",
    ]
    return "\n".join(lines)


def render_matrix() -> str:
    """Render Step 4: 4-way stack comparison + Exam Section 5.1 traps."""
    lines = [
        "=== STEP 4: 4-LAYER STACK & EXAM SECTION 5.1 TRAPS ===",
        "Layer  | Attaches To    | Grants?| Blocks What         | Org Req?",
        "-------+----------------+--------+---------------------+---------",
        "1.PAB  | Principal set  | NEVER  | Out-of-list res.    | YES(Org)",
        "2.Deny | Resource (tree)| NEVER  | Specific permissions| No",
        "3.Allow| Resource (tree)| YES    | Default deny if none| No",
        "4.VPCSC| Service perim. | NEVER  | Untrusted net/egress| YES(Org)",
        SEP,
        "PAB Limits : 1000/org, 500 rules/res per policy, 10 PABs/pset.",
        "Semantics  : Additive union of PABs; fail-closed; effect=ALLOW.",
        "Google Res : Add org 433637338589 if agents read public datasets.",
        SEP,
        "4 NAMED EXAM SECTION 5.1 TRAPS:",
        "TRAP 1: Thinking PAB grants access without an IAM Allow policy.",
        "        -> PAB caps eligibility ONLY; Case 3 still fails DENY.",
        "TRAP 2: Reusing a shared Service Account across Kestrel agents.",
        "        -> Shared keys & blast radius; use per-agent SPIFFE ID.",
        "TRAP 3: Confusing PAB (principal resource cap) with VPC-SC",
        "        (network/data perimeter) or IAM Deny (permission block).",
        "TRAP 4: Assuming PAB works orgless or binds to one agent URI.",
        "        -> Agent Identity works orgless; PAB needs Org + pset.",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel Dispatch 4-layer PAB + Agent Identity lab."
    )
    parser.add_argument(
        "--step",
        choices=("identity", "policy", "evaluate", "matrix", "all"),
        default="evaluate",
        help="Workbench step to print.",
    )
    parser.add_argument(
        "--case",
        type=int,
        choices=(1, 2, 3, 4, 5, 6),
        default=None,
        help="Show 4-gate trace for one case (with --step evaluate).",
    )
    parser.add_argument(
        "--policy",
        type=Path,
        default=DEFAULT_POLICY_PATH,
        help="Path to PAB policy JSON file.",
    )
    args = parser.parse_args(argv)

    results = evaluate_all_cases(args.policy)

    if args.step == "identity":
        print(render_identity())
    elif args.step == "policy":
        print(render_policy(args.policy))
    elif args.step == "evaluate":
        if args.case is not None:
            print(render_single_case(results[args.case - 1]))
        else:
            print(render_evaluate_summary(results))
    elif args.step == "matrix":
        print(render_matrix())
    elif args.step == "all":
        print(render_identity())
        print()
        print(render_policy(args.policy))
        print()
        print(render_evaluate_summary(results))
        print()
        print(render_matrix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Kestrel Couriers Workflow Builder simulator (Lesson L2.3, Section 1.1).

Zero-dependency stdlib Python CLI simulating Gemini Enterprise Workflow
Builder triggers, flow control (Filter/Loop/Condition), HITL Approval and
Request info pauses (Needs Review), Search For Data vs Add Or Update Data
action guardrails, MCP server steps, and Existing ADK/A2A agent steps.

Usage:
  python3 wb_workflow_sim.py --step <triggers|flow|approval|integrate|traps>
  python3 wb_workflow_sim.py --step all
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SPEC_PATH = Path(__file__).resolve().parent / (
    "kestrel_refund_workflow_spec.json"
)
MAX_AUTO_USD = 50.0


@dataclass(frozen=True)
class ClaimRecord:
    claim_id: str
    issue_id: str
    tracking_id: str
    amount_usd: float
    delay_hours: int
    hs_code: str | None


SAMPLE_CLAIMS: tuple[ClaimRecord, ...] = (
    ClaimRecord("CLM-201", "KSL-4180", "KC-88410", 35.0, 30, "HS-6109.10"),
    ClaimRecord("CLM-202", "KSL-4192", "KC-88495", 140.0, 42, None),
    ClaimRecord("CLM-203", "KSL-4199", "KC-88511", 25.0, 8, "HS-4901.99"),
)

ORCHESTRATION_SELECTOR: tuple[tuple[str, str, str], ...] = (
    (
        "Workflow Builder",
        "Internal employee flows",
        "GE app; 100 nodes, HITL, MCP/A2A",
    ),
    (
        "CX Agent Studio",
        "External customer bots",
        "Pages/routes, callbacks, voice",
    ),
    (
        "App Integration",
        "System-to-system iPaaS",
        "SaaS sync, map, 31d Suspend",
    ),
    (
        "Cloud Workflows",
        "Serverless GCP/HTTP API",
        "YAML/JSON, regional, 1yr wait",
    ),
    (
        "ADK Graph Code",
        "Custom pro-code agents",
        "Parallel fan-out, VPC, deep tree",
    ),
)

MODULE2_TRAPS: tuple[tuple[str, str, str], ...] = (
    (
        "Trap 1",
        "Search vs Write",
        "Search=per-action; Write=connector + review + dep",
    ),
    (
        "Trap 2",
        "Pages & routes",
        "CX Agent Studio flows (L2.4/L2.5), NOT WB",
    ),
    (
        "Trap 3",
        "Tool selector",
        "WB=staff; AppInt=iPaaS; WF=HTTP; ADK=pro-code",
    ),
)


def load_spec(path: Path = SPEC_PATH) -> dict[str, Any]:
    """Load the Kestrel Workflow Builder JSON blueprint."""
    return json.loads(path.read_text(encoding="utf-8"))


def count_spec_nodes(spec: dict[str, Any]) -> int:
    """Count total workflow nodes (trigger + steps + nested branches)."""
    total = 1  # active trigger node

    def _walk(steps: list[dict[str, Any]]) -> int:
        n = 0
        for st in steps:
            n += 1
            if "nested_steps" in st:
                n += _walk(st["nested_steps"])
            if "branches" in st:
                for br_steps in st["branches"].values():
                    n += _walk(br_steps)
        return n

    return total + _walk(spec["steps"])


def dispatch_trigger(
    spec: dict[str, Any], trigger_kind: str, payload: dict[str, Any]
) -> dict[str, Any]:
    """Simulate dispatching Manual, Schedule, or Event workflow triggers."""
    triggers = spec["triggers"]
    if trigger_kind not in triggers:
        raise ValueError(f"Unknown trigger kind: {trigger_kind}")
    cfg = triggers[trigger_kind]

    if trigger_kind == "manual":
        batch = payload.get("claim_batch_id", "").strip()
        if not batch:
            raise ValueError("Manual trigger requires claim_batch_id")
        return {
            "trigger": "Manual",
            "launch": cfg["launch_syntax"],
            "batch_id": batch,
            "runs_menu": cfg["runs_visibility"],
            "note": "On-demand chat launch with validated input fields",
        }
    if trigger_kind == "schedule":
        return {
            "trigger": "Schedule",
            "cron": f"{cfg['cron']} ({cfg['time_zone']})",
            "location": cfg["location_support"],
            "cred_days": cfg["credential_validity_days"],
            "runs_menu": cfg["runs_visibility"],
            "note": "Multi-region only; 14d cred refresh; <=5m lag",
        }
    # event trigger
    label = payload.get("label", "")
    project = payload.get("project", "")
    matched = project == "KSL" and label == "delay-claim"
    return {
        "trigger": "Event (App event)",
        "connector": cfg["connector"],
        "filter_match": matched,
        "runs_menu": cfg["runs_visibility"],
        "note": "Polling <=10m lag; no auto-retry on error",
    }


def execute_connector_write(
    *,
    issue_key: str,
    search_for_data: bool,
    add_or_update_data: bool,
    approved: bool,
    amount_usd: float,
) -> dict[str, Any]:
    """Enforce Workflow Builder write rules and Search dependency."""
    if not add_or_update_data:
        return {
            "status": "BLOCKED_WRITE_DISABLED",
            "writes": 0,
            "error": "Add Or Update Data toggle is OFF",
        }
    if amount_usd > MAX_AUTO_USD and not approved:
        return {
            "status": "PAUSED_NEEDS_REVIEW",
            "writes": 0,
            "error": "Approval step required before mutative write",
        }
    if not search_for_data:
        return {
            "status": "ERROR",
            "writes": 0,
            "error": "ENTITY_NOT_FOUND (Search For Data disabled)",
        }
    return {
        "status": "COMPLETED",
        "writes": 1,
        "resolved_issue_id": issue_key,
        "error": None,
    }


def run_flow_batch(
    claims: tuple[ClaimRecord, ...] = SAMPLE_CLAIMS,
) -> list[dict[str, Any]]:
    """Run Filter (>=24h) -> Loop -> Search -> Condition (<= $50)."""
    results: list[dict[str, Any]] = []
    for clm in claims:
        if clm.delay_hours < 24:
            results.append(
                {
                    "claim_id": clm.claim_id,
                    "tracking_id": clm.tracking_id,
                    "amount_usd": clm.amount_usd,
                    "stage": "FILTERED_OUT",
                    "status": "SKIPPED",
                    "writes": 0,
                    "reason": f"delay {clm.delay_hours}h < 24h",
                }
            )
            continue

        if clm.amount_usd <= MAX_AUTO_USD:
            res = execute_connector_write(
                issue_key=clm.issue_id,
                search_for_data=True,
                add_or_update_data=True,
                approved=True,
                amount_usd=clm.amount_usd,
            )
            results.append(
                {
                    "claim_id": clm.claim_id,
                    "tracking_id": clm.tracking_id,
                    "amount_usd": clm.amount_usd,
                    "stage": "AUTO_PATH (<= $50)",
                    "status": res["status"],
                    "writes": res["writes"],
                    "reason": f"Search->{clm.issue_id} + Write",
                }
            )
        else:
            results.append(
                {
                    "claim_id": clm.claim_id,
                    "tracking_id": clm.tracking_id,
                    "amount_usd": clm.amount_usd,
                    "stage": "HITL_APPROVAL (> $50)",
                    "status": "Needs Review",
                    "writes": 0,
                    "reason": "Paused in Agents -> Runs",
                }
            )
    return results


def resume_approval_run(
    claim: ClaimRecord,
    *,
    approved: bool,
    reviewer: str,
    cost_center: str | None = None,
    search_for_data: bool = True,
) -> dict[str, Any]:
    """Resume a paused Needs Review run with Approve or Reject decision."""
    if not approved:
        return {
            "claim_id": claim.claim_id,
            "reviewer": reviewer,
            "decision": "REJECTED",
            "status": "COMPLETED_NO_WRITE",
            "writes": 0,
            "cost_center": None,
            "error": None,
        }
    if not cost_center:
        return {
            "claim_id": claim.claim_id,
            "reviewer": reviewer,
            "decision": "APPROVED_WAITING_INFO",
            "status": "Needs Review",
            "writes": 0,
            "cost_center": None,
            "error": "Request info step awaiting cost_center",
        }
    write_res = execute_connector_write(
        issue_key=claim.issue_id,
        search_for_data=search_for_data,
        add_or_update_data=True,
        approved=True,
        amount_usd=claim.amount_usd,
    )
    return {
        "claim_id": claim.claim_id,
        "reviewer": reviewer,
        "decision": "APPROVED",
        "status": write_res["status"],
        "writes": write_res["writes"],
        "cost_center": cost_center,
        "resolved_issue_id": write_res.get("resolved_issue_id"),
        "error": write_res["error"],
    }


def call_mcp_delay_proof(tracking_id: str) -> dict[str, Any]:
    """Simulate deterministic MCP server step: kestrel-carrier-mcp."""
    proofs = {
        "KC-88410": {"delay_code": "WX-ORD-30H", "verified": True},
        "KC-88495": {"delay_code": "HUB-MEM-42H", "verified": True},
    }
    proof = proofs.get(
        tracking_id, {"delay_code": "UNKNOWN", "verified": False}
    )
    return {
        "step_mode": "Deterministic MCP step",
        "server": "kestrel-carrier-mcp",
        "tool": "fetch_delay_proof",
        "tracking_id": tracking_id,
        **proof,
    }


def call_existing_customs_agent(
    *,
    task_id: str,
    explicit_prompt_vars: dict[str, Any],
    clarifying_reply: str | None = None,
) -> dict[str, Any]:
    """Simulate Existing ADK/A2A agent step (context isolated + pause)."""
    # Context isolation: embedded agent sees ONLY explicit_prompt_vars.
    hs_code = clarifying_reply or explicit_prompt_vars.get("hs_code")
    tracking_id = explicit_prompt_vars.get("tracking_id", "UNKNOWN")
    if not hs_code:
        return {
            "agent": "kestrel_customs_policy_a2a",
            "task_id": task_id,
            "signal": "A2A input-required / ADK RequestInput",
            "workflow_status": "Needs Review",
            "question": f"Provide HS tariff code for {tracking_id}?",
            "visible_vars": sorted(explicit_prompt_vars.keys()),
            "verdict": None,
        }
    return {
        "agent": "kestrel_customs_policy_a2a",
        "task_id": task_id,
        "signal": "completed",
        "workflow_status": "RESUMED_OK",
        "question": None,
        "visible_vars": sorted(explicit_prompt_vars.keys()),
        "verdict": f"ELIGIBLE_NO_DUTY_HOLD ({hs_code})",
    }


def select_orchestrator(scenario: str) -> str:
    """Deterministic Exam Section 1.1 orchestration selector."""
    low = scenario.lower()
    cx_keys = ("page", "route", "customer", "voice", "ccaa")
    if any(k in low for k in cx_keys):
        return "CX Agent Studio"
    ipaas_keys = ("ipaas", "schema map", "salesforce sync")
    if any(k in low for k in ipaas_keys):
        return "App Integration"
    wf_keys = ("yaml", "http api", "regional gcp", "1 year")
    if any(k in low for k in wf_keys):
        return "Cloud Workflows"
    adk_keys = ("parallel", "vpc", "custom code", "deep tree")
    if any(k in low for k in adk_keys):
        return "ADK Graph Code"
    return "Workflow Builder"


def _banner(title: str) -> None:
    print("=" * 74)
    print(title)
    print("=" * 74)


def show_triggers(spec: dict[str, Any]) -> None:
    _banner("STEP 1: WORKFLOW BUILDER TRIGGERS (3 MODES)")
    m = dispatch_trigger(spec, "manual", {"claim_batch_id": "BATCH-1126"})
    s = dispatch_trigger(spec, "schedule", {})
    e = dispatch_trigger(
        spec, "event", {"project": "KSL", "label": "delay-claim"}
    )
    print(f"1. MANUAL   : {m['launch']} | batch={m['batch_id']}")
    print(f"              Runs -> {m['runs_menu']}")
    print(f"2. SCHEDULE : {s['cron']} | {s['location']}")
    print(f"              14d cred refresh | <=5m lag | {s['runs_menu']}")
    ev_conn = e["connector"]
    ev_match = e["filter_match"]
    print(f"3. EVENT    : {ev_conn} App event | match={ev_match}")
    print(f"              Polling <=10m | no auto-retry | {e['runs_menu']}")
    nodes = count_spec_nodes(spec)
    cap = spec["limits_verified"]["max_nodes_per_flow"]
    print("-" * 74)
    print(
        f"Nodes: {nodes}/{cap} max | Manual-only in UI: HITL/Event/Filter"
    )


def show_flow() -> None:
    _banner("STEP 2: FILTER + FOR-EACH LOOP + IF/ELSE BRANCHING")
    hdr = (
        f"{'CLAIM':<8} {'AMOUNT':>7}  "
        f"{'BRANCH / STAGE':<22} {'STATUS':<13}"
    )
    print(f"{hdr} WR")
    print("-" * 74)
    for r in run_flow_batch():
        amt = f"${r['amount_usd']:.0f}"
        print(
            f"{r['claim_id']:<8} {amt:>7}  {r['stage']:<22} "
            f"{r['status']:<13} {r['writes']}"
        )
    print("-" * 74)
    print("CLM-201 ($35)  : Auto-resolved via Search + Write (writes=1)")
    print("CLM-202 ($140) : Paused at Approval -> Needs Review (writes=0)")
    print("CLM-203 ($25)  : Filtered out before loop (8h delay < 24h)")


def show_approval() -> None:
    _banner("STEP 3: HITL APPROVAL + REQUEST INFO + SEARCH DEPENDENCY")
    clm = SAMPLE_CLAIMS[1]  # CLM-202 ($140)
    rej = resume_approval_run(
        clm, approved=False, reviewer="ops-mgr@kestrel.example"
    )
    wait_info = resume_approval_run(
        clm, approved=True, reviewer="ops-mgr@kestrel.example"
    )
    ok = resume_approval_run(
        clm,
        approved=True,
        reviewer="ops-mgr@kestrel.example",
        cost_center="CC-OPS-14",
        search_for_data=True,
    )
    bad = resume_approval_run(
        clm,
        approved=True,
        reviewer="ops-mgr@kestrel.example",
        cost_center="CC-OPS-14",
        search_for_data=False,
    )
    print(f"Path A REJECT   : {rej['status']} | writes={rej['writes']}")
    print(
        f"Path B APPROVE  : paused on Request info -> {wait_info['status']}"
    )
    res_id = ok["resolved_issue_id"]
    print(
        f"Path B RESUME   : cc={ok['cost_center']} -> "
        f"{res_id} | {ok['status']} (writes={ok['writes']})"
    )
    print("-" * 74)
    print("TRAP DEMO (Add Or Update Data = ON, Search For Data = OFF):")
    print(f"  Result -> {bad['status']}: {bad['error']}")


def show_integrate() -> None:
    _banner("STEP 4: MCP SERVER STEP + EXISTING ADK/A2A AGENT STEP")
    mcp = call_mcp_delay_proof("KC-88495")
    print(f"1. MCP Step (deterministic): {mcp['server']}:{mcp['tool']}")
    print(f"   tracking={mcp['tracking_id']} -> code={mcp['delay_code']}")
    print("   vs dynamic Gemini Agent Tools & Integrations (Authorize)")
    print("-" * 74)
    vars_only = {
        "tracking_id": "KC-88495",
        "delay_code": mcp["delay_code"],
        "hs_code": None,
    }
    p1 = call_existing_customs_agent(
        task_id="tsk-402", explicit_prompt_vars=vars_only
    )
    p2 = call_existing_customs_agent(
        task_id="tsk-402",
        explicit_prompt_vars=vars_only,
        clarifying_reply="HS-8504.40",
    )
    print(f"2. Existing Agent (A2A/ADK): {p1['agent']} (latest live ver)")
    print(f"   Context isolated vars : {p1['visible_vars']}")
    print(f"   Pass 1 -> {p1['signal']} | {p1['workflow_status']}")
    print(f"   Prompt -> {p1['question']}")
    print(
        f"   Pass 2 ({p2['task_id']}) -> {p2['workflow_status']} | "
        f"{p2['verdict']}"
    )
    print("   OAuth note: user OAuth needs auth first, then a fresh run.")


def show_traps() -> None:
    _banner("STEP 5: 4-WAY ORCHESTRATION SELECTOR & MODULE 2 TRAPS")
    print(f"{'TOOL':<17} {'BEST FOR':<24} KEY SIGNAL")
    print("-" * 74)
    for tool, best, sig in ORCHESTRATION_SELECTOR:
        print(f"{tool:<17} {best:<24} {sig}")
    print("-" * 74)
    for tag, name, rule in MODULE2_TRAPS:
        print(f"{tag} | {name:<15} | {rule}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel Workflow Builder simulator (Lesson L2.3)"
    )
    parser.add_argument(
        "--step",
        choices=(
            "triggers",
            "flow",
            "approval",
            "integrate",
            "traps",
            "all",
        ),
        default="all",
    )
    parser.add_argument("--spec", type=Path, default=SPEC_PATH)
    args = parser.parse_args(argv)
    spec = load_spec(args.spec)

    if args.step in ("triggers", "all"):
        show_triggers(spec)
    if args.step in ("flow", "all"):
        show_flow()
    if args.step in ("approval", "all"):
        show_approval()
    if args.step in ("integrate", "all"):
        show_integrate()
    if args.step in ("traps", "all"):
        show_traps()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

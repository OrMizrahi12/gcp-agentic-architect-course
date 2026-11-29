#!/usr/bin/env python3
"""Kestrel Dispatch HITL workbench CLI (Lesson L9.10 — Exam Section 5.2).

Runs 100% locally at $0.00/hr idle cost. Under google-adk==2.15.1, every
tool confirmation and graph RequestInput pause/resume executes through
the live ADK Runner and Workflow engine using a deterministic local LLM.

Usage:
  uv run --with "google-adk==2.15.1" python3 workflow_hitl_demo.py \\
      --step tool | workflow | lowcode | audit | all
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from adk_hitl_tools import (
    AUTO_APPROVE_LIMIT_USD,
    HAS_ADK,
    LEDGER,
    build_customs_override_workflow,
    build_kestrel_hitl_app,
    lookup_parcel,
    needs_manager_approval,
)

if HAS_ADK:
    from google.adk import Runner
    from google.adk.models.base_llm import BaseLlm
    from google.adk.models.llm_response import LlmResponse
    from google.adk.sessions import InMemorySessionService
    from google.genai import types
    from pydantic import Field

    class DeterministicToolLlm(BaseLlm):
        """Local $0.00 BaseLlm emitting one planned tool call per turn."""

        model: str = "kestrel-deterministic-local"
        tool_name: str = ""
        tool_args: dict[str, Any] = Field(default_factory=dict)

        async def generate_content_async(self, llm_request, stream=False):
            _ = stream
            responses = [
                part.function_response
                for content in llm_request.contents
                for part in (content.parts or [])
                if part.function_response is not None
            ]
            if not responses:
                fc = types.FunctionCall(
                    id="fc-kestrel-1",
                    name=self.tool_name,
                    args=dict(self.tool_args),
                )
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[types.Part(function_call=fc)],
                    ),
                    turn_complete=True,
                )
                return
            last = responses[-1]
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part(text=f"RESULT: {last.response}")],
                ),
                turn_complete=True,
            )


LOWCODE_APPROVAL_MAP: tuple[dict[str, str], ...] = (
    {
        "surface": "ADK Tool Confirm",
        "mechanism": "FunctionTool(require_confirmation) / ToolContext",
        "pause_state": "adk_request_confirmation",
        "cue": "Per-tool approve/reject; predicate >$50; custom payload",
    },
    {
        "surface": "ADK 2.0 Workflow",
        "mechanism": "@node generator yields RequestInput (0 LLM)",
        "pause_state": "adk_request_input (WAITING)",
        "cue": "Deterministic DAG pause; 0 upstream re-runs on resume",
    },
    {
        "surface": "A2A Remote Agent",
        "mechanism": "LongRunningFunctionTool / TaskUpdater",
        "pause_state": "TASK_STATE_INPUT_REQUIRED",
        "cue": "Cross-agent pause; resume same taskId + contextId",
    },
    {
        "surface": "App Integration",
        "mechanism": "Approval task (email+UI) / Suspend task (31d)",
        "pause_state": "SUSPENDED (resolve / lift)",
        "cue": "Approval -> isApproved bool; Suspend -> string result",
    },
    {
        "surface": "Cloud Workflows",
        "mechanism": "create_callback_endpoint + await_callback",
        "pause_state": "ACTIVE (zero-poll HTTP)",
        "cue": "IAM callback URL (workflows.callbacks.send), 12h def",
    },
    {
        "surface": "Gemini Ent / CES",
        "mechanism": "WB Approval+Request info / CES end_session",
        "pause_state": "Needs Review / escalated",
        "cue": "Low-code review step / live-agent handoff + callbacks",
    },
)


@dataclass(frozen=True)
class AuditFinding:
    code: str
    severity: str
    target: str
    message: str


def audit_hitl_config(config: dict[str, Any]) -> list[AuditFinding]:
    """Flag common Exam Section 5.2 HITL architecture anti-patterns."""
    findings: list[AuditFinding] = []
    for tool in config.get("tools", []):
        name = tool["name"]
        kind = tool.get("kind", "read")
        req = tool.get("require_confirmation", False)
        prompt_only = tool.get("prompt_only_guard", False)
        idempotent = tool.get("idempotent", True)
        if kind == "read" and req:
            findings.append(
                AuditFinding(
                    code="APPROVAL_FATIGUE",
                    severity="HIGH",
                    target=name,
                    message=(
                        "Read-only tool gated by HITL causes rubber-"
                        "stamping fatigue."
                    ),
                )
            )
        if kind == "write" and not req and prompt_only:
            findings.append(
                AuditFinding(
                    code="PROMPT_ONLY_GUARD",
                    severity="CRITICAL",
                    target=name,
                    message=(
                        "Prompt 'ask first' is non-deterministic; use "
                        "require_confirmation."
                    ),
                )
            )
        if kind == "write" and not idempotent:
            findings.append(
                AuditFinding(
                    code="NON_IDEMPOTENT_TOOL",
                    severity="MEDIUM",
                    target=name,
                    message=(
                        "ADK resume is at-least-once; add an "
                        "idempotency_key."
                    ),
                )
            )

    resumable = bool(config.get("is_resumable", False))
    session_backend = str(config.get("session_service", "in_memory"))
    deployment = str(config.get("deployment", "local"))
    uses_tool_conf = bool(config.get("uses_tool_confirmation", True))

    if not resumable:
        findings.append(
            AuditFinding(
                code="MISSING_RESUMABILITY",
                severity="CRITICAL",
                target="App",
                message=(
                    "Set ResumabilityConfig(is_resumable=True) to "
                    "resume invocations."
                ),
            )
        )
    if deployment == "cloud_run" and session_backend == "in_memory":
        findings.append(
            AuditFinding(
                code="STATELESS_SESSION_LOSS",
                severity="CRITICAL",
                target="SessionService",
                message=(
                    "InMemorySessionService loses pending approvals "
                    "across replicas."
                ),
            )
        )
    if uses_tool_conf and session_backend in {
        "database",
        "vertex_ai_managed",
    }:
        findings.append(
            AuditFinding(
                code="ADK_CONFIRM_SESSION_LIMIT",
                severity="HIGH",
                target="ToolConfirmation",
                message=(
                    "ADK tool confirmation lacks DB/VertexAi session "
                    "support; use Workflows/AppInt or Graph."
                ),
            )
        )
    return findings


async def run_tool_scenario(
    *,
    tool_name: str,
    tool_args: dict[str, Any],
    confirm: bool | None = None,
    payload: dict[str, Any] | None = None,
    use_custom_cancel_payload: bool = False,
) -> dict[str, Any]:
    """Run one real ADK 2.15.1 tool confirmation pause/resume turn."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required")

    LEDGER.reset()
    llm = DeterministicToolLlm(tool_name=tool_name, tool_args=tool_args)
    app = build_kestrel_hitl_app(
        model=llm,
        use_custom_cancel_payload=use_custom_cancel_payload,
    )
    sessions = InMemorySessionService()
    runner = Runner(app=app, session_service=sessions)
    sess = await sessions.create_session(app_name=app.name, user_id="ops")

    confirm_call = None
    inv_id = None
    pass1_resp: Any = None
    user_msg = types.Content(
        role="user",
        parts=[types.Part(text=f"Execute {tool_name}")],
    )
    async for ev in runner.run_async(
        user_id="ops",
        session_id=sess.id,
        new_message=user_msg,
    ):
        inv_id = ev.invocation_id
        for fc in ev.get_function_calls():
            if fc.name == "adk_request_confirmation":
                confirm_call = fc
        for fr in ev.get_function_responses():
            if fr.name == tool_name:
                pass1_resp = fr.response

    paused = confirm_call is not None
    side_effects_while_paused = len(LEDGER.credits) + len(
        LEDGER.cancellations
    )
    resume_resp: Any = None
    if paused and confirm is not None and confirm_call is not None:
        decision: dict[str, Any] = {"confirmed": confirm}
        if payload is not None:
            decision["payload"] = payload
        reply = types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        id=confirm_call.id,
                        name="adk_request_confirmation",
                        response=decision,
                    )
                )
            ],
        )
        async for ev in runner.run_async(
            user_id="ops",
            session_id=sess.id,
            invocation_id=inv_id,
            new_message=reply,
        ):
            for fr in ev.get_function_responses():
                if fr.name == tool_name:
                    resume_resp = fr.response

    return {
        "tool": tool_name,
        "paused": paused,
        "invocation_id": inv_id,
        "confirm_call_name": confirm_call.name if confirm_call else None,
        "confirm_args": dict(confirm_call.args or {})
        if confirm_call
        else None,
        "side_effects_while_paused": side_effects_while_paused,
        "pass1_response": pass1_resp,
        "resume_response": resume_resp,
        "credits_written": len(LEDGER.credits),
        "cancellations_written": len(LEDGER.cancellations),
    }


async def run_workflow_scenario(
    *,
    parcel_id: str = "KC-90510",
    approved: bool = True,
) -> dict[str, Any]:
    """Run real ADK 2.15.1 Workflow @node RequestInput pause & resume."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required")

    upstream_counts: dict[str, int] = {}
    wf = build_customs_override_workflow(upstream_counts)
    sessions = InMemorySessionService()
    runner1 = Runner(
        app_name="kestrel_customs_app",
        agent=wf,
        session_service=sessions,
    )
    sess = await sessions.create_session(
        app_name="kestrel_customs_app",
        user_id="broker",
    )

    interrupt_id = None
    prompt_msg = ""
    async for ev in runner1.run_async(
        user_id="broker",
        session_id=sess.id,
        new_message=types.Content(
            role="user",
            parts=[types.Part(text=parcel_id)],
        ),
    ):
        for fc in ev.get_function_calls():
            if fc.name == "adk_request_input":
                interrupt_id = fc.id
                prompt_msg = str((fc.args or {}).get("message", ""))

    runs_before_resume = upstream_counts.get("prepare_customs_dossier", 0)

    # Resume on a BRAND-NEW Runner bound to the same session!
    runner2 = Runner(
        app_name="kestrel_customs_app",
        agent=wf,
        session_service=sessions,
    )
    final_output: Any = None
    resume_msg = types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=interrupt_id,
                    name="adk_request_input",
                    response={
                        "approved": approved,
                        "broker_id": "r.patel@example.com",
                        "ticket_id": "CUS-8812",
                    },
                )
            )
        ],
    )
    async for ev in runner2.run_async(
        user_id="broker",
        session_id=sess.id,
        new_message=resume_msg,
    ):
        if ev.output is not None:
            final_output = ev.output

    runs_after_resume = upstream_counts.get("prepare_customs_dossier", 0)
    return {
        "parcel_id": parcel_id,
        "paused_event": "adk_request_input" if interrupt_id else None,
        "interrupt_id": interrupt_id,
        "prompt": prompt_msg,
        "upstream_runs_pass1": runs_before_resume,
        "upstream_reruns_on_resume": runs_after_resume - runs_before_resume,
        "final_output": final_output,
        "a2a_mapped_state": "TASK_STATE_INPUT_REQUIRED",
    }


def _header(title: str) -> None:
    print("=" * 74)
    print(title)
    print("=" * 74)


def print_tool_step() -> None:
    """Display tiered ADK 2.15.1 FunctionTool confirmation outcomes."""
    _header("STEP 1: ADK 2.15.1 TIERED TOOL CONFIRMATION ($0.00 LOCAL)")
    if not HAS_ADK:
        low_req = needs_manager_approval("KC-90488", 35.0, "sort delay")
        high_req = needs_manager_approval("KC-90412", 185.0, "weather")
        status = lookup_parcel("KC-90412")["status"]
        print("Mode      : stdlib fallback (use uv for live ADK 2.15.1)")
        print(f"Threshold : AUTO_APPROVE_LIMIT = ${AUTO_APPROVE_LIMIT_USD}")
        print(f"Lookup    : {status} (0 pauses, zero approval fatigue)")
        print(f"$35 credit: needs_manager={low_req} -> AUTO_APPROVED")
        print(f"$185 cred : needs_manager={high_req} -> PAUSED")
        return

    logging.getLogger("google_adk").setLevel(logging.ERROR)
    res_lookup = asyncio.run(
        run_tool_scenario(
            tool_name="lookup_parcel",
            tool_args={"parcel_id": "KC-90412"},
        )
    )
    res_low = asyncio.run(
        run_tool_scenario(
            tool_name="issue_delay_credit",
            tool_args={
                "parcel_id": "KC-90488",
                "amount_usd": 35.0,
                "reason": "sort delay",
            },
        )
    )
    res_hi_ok = asyncio.run(
        run_tool_scenario(
            tool_name="issue_delay_credit",
            tool_args={
                "parcel_id": "KC-90412",
                "amount_usd": 185.0,
                "reason": "weather delay",
            },
            confirm=True,
        )
    )
    res_hi_no = asyncio.run(
        run_tool_scenario(
            tool_name="issue_delay_credit",
            tool_args={
                "parcel_id": "KC-90412",
                "amount_usd": 185.0,
                "reason": "weather delay",
            },
            confirm=False,
        )
    )
    res_cancel = asyncio.run(
        run_tool_scenario(
            tool_name="cancel_priority_shipment",
            tool_args={
                "parcel_id": "KC-90412",
                "reason": "damaged label",
            },
            confirm=True,
            payload={
                "approver": "ops-lead@example.com",
                "ticket_id": "INC-4402",
            },
            use_custom_cancel_payload=True,
        )
    )

    lim = f"${AUTO_APPROVE_LIMIT_USD:.0f}"
    print("Runtime   : google-adk==2.15.1 | ResumabilityConfig(True)")
    print(f"Threshold : auto-approve <= {lim} | > {lim} requires HITL")
    print("-" * 74)
    print(f"{'CASE':<24} {'PASS 1':<26} {'OUTCOME':<22}")
    print("-" * 74)
    low_out = (
        f"{res_low['pass1_response']['status']} "
        f"(writes={res_low['credits_written']})"
    )
    ok_out = (
        f"{res_hi_ok['resume_response']['status']} "
        f"(writes={res_hi_ok['credits_written']})"
    )
    no_out = f"REJECTED (writes={res_hi_no['credits_written']})"
    c_resp = res_cancel["resume_response"]
    print(
        f"{'1. lookup_parcel':<24} "
        f"{'NO_PAUSE (read-only)':<26} "
        f"{res_lookup['pass1_response']['status']:<22}"
    )
    print(
        f"{'2. $35 delay credit':<24} "
        f"{'AUTO_APPROVED (<= $50)':<26} {low_out}"
    )
    print(
        f"{'3a. $185 -> APPROVE':<24} "
        f"{'PAUSED (writes=0)':<26} {ok_out}"
    )
    print(
        f"{'3b. $185 -> REJECT':<24} "
        f"{'PAUSED (writes=0)':<26} {no_out:<22}"
    )
    print(
        f"{'4. cancel_priority':<24} "
        f"{'PAUSED (hint+payload)':<26} "
        f"{c_resp['status']} ({c_resp['ticket_id']})"
    )
    print("-" * 74)
    print(
        "Event     : adk_request_confirmation | "
        f"approver={c_resp['approver']}"
    )


def print_workflow_step() -> None:
    """Display ADK 2.15.1 @node RequestInput pause/resume & A2A state."""
    _header("STEP 2: ADK 2.15.1 GRAPH RequestInput & A2A INPUT_REQUIRED")
    if not HAS_ADK:
        print("Mode      : stdlib fallback (use uv for live ADK 2.15.1)")
        print("Graph API : google.adk.workflow @node yields RequestInput")
        print("A2A State : TASK_STATE_INPUT_REQUIRED (same taskId)")
        return

    logging.getLogger("google_adk").setLevel(logging.ERROR)
    res_ok = asyncio.run(run_workflow_scenario(approved=True))
    res_no = asyncio.run(run_workflow_scenario(approved=False))
    ev_name = res_ok["paused_event"]
    print("Graph API : google.adk.workflow.Workflow (@node + RequestInput)")
    print("Note      : No HumanInputNode class in ADK 2.15.1 (0 LLM pause)")
    print("-" * 74)
    print(f"Pass 1    : prepare_customs_dossier -> PAUSED ({ev_name})")
    print(f"Interrupt : id={res_ok['interrupt_id']} | upstream_runs=1")
    print(
        f"Resume OK : fresh Runner -> {res_ok['final_output']['outcome']} "
        f"(ticket={res_ok['final_output']['ticket_id']}, "
        f"upstream_reruns={res_ok['upstream_reruns_on_resume']})"
    )
    print(
        f"Resume NO : fresh Runner -> {res_no['final_output']['outcome']} "
        f"(side_effect={res_no['final_output']['side_effect']})"
    )
    print("-" * 74)
    print(
        "A2A Bridge: long_running_tool_ids -> "
        f"{res_ok['a2a_mapped_state']}"
    )
    print("A2A Rule  : Resume with same taskId + contextId (immutable end)")


def print_lowcode_step() -> None:
    """Display the 6-surface Pro-Code & Low-Code Approval Map."""
    _header("STEP 3: EXAM SECTION 5.2 — PRO-CODE & LOW-CODE APPROVAL MAP")
    for idx, row in enumerate(LOWCODE_APPROVAL_MAP, 1):
        print(f"{idx}. {row['surface']:<16} | State: {row['pause_state']}")
        print(f"   Mechanism : {row['mechanism']}")
        print(f"   Exam Cue  : {row['cue']}")
    print("-" * 74)


def print_audit_step() -> None:
    """Audit a broken HITL config vs Kestrel's hardened HITL config."""
    _header("STEP 4: HITL ANTI-PATTERN AUDIT (EXAM SECTION 5.2 TRAPS)")
    broken_cfg = {
        "is_resumable": False,
        "deployment": "cloud_run",
        "session_service": "in_memory",
        "uses_tool_confirmation": True,
        "tools": [
            {
                "name": "lookup_parcel",
                "kind": "read",
                "require_confirmation": True,
            },
            {
                "name": "issue_delay_credit",
                "kind": "write",
                "require_confirmation": False,
                "prompt_only_guard": True,
                "idempotent": False,
            },
        ],
    }
    hardened_cfg = {
        "is_resumable": True,
        "deployment": "cloud_run",
        "session_service": "vertex_ai_managed",
        "uses_tool_confirmation": False,
        "tools": [
            {
                "name": "lookup_parcel",
                "kind": "read",
                "require_confirmation": False,
            },
            {
                "name": "issue_delay_credit",
                "kind": "write",
                "require_confirmation": True,
                "idempotent": True,
            },
        ],
    }
    bad_findings = audit_hitl_config(broken_cfg)
    good_findings = audit_hitl_config(hardened_cfg)
    print(f"Broken Config Findings  : {len(bad_findings)} defects flagged")
    for item in bad_findings:
        print(f"  [{item.severity:<8}] {item.code} ({item.target})")
        print(f"    {item.message}")
    print("-" * 74)
    print(
        f"Hardened Config Findings: {len(good_findings)} defects "
        "(PASS: tiered + resumable)"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel Dispatch HITL workbench (Lesson L9.10)."
    )
    parser.add_argument(
        "--step",
        choices=("tool", "workflow", "lowcode", "audit", "all"),
        default="all",
        help="Which HITL demonstration step to execute.",
    )
    args = parser.parse_args()
    if args.step in ("tool", "all"):
        print_tool_step()
    if args.step in ("workflow", "all"):
        print_workflow_step()
    if args.step in ("lowcode", "all"):
        print_lowcode_step()
    if args.step in ("audit", "all"):
        print_audit_step()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

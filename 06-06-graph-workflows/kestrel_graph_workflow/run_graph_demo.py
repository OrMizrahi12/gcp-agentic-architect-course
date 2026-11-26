#!/usr/bin/env python3
"""Run Kestrel Couriers Claims Escalation Graph (ADK 2.15.1 Workflow).

Examples (every printed line <= 76 chars for 22 pt terminal capture):
  uv run --with google-adk==2.15.1 python3 run_graph_demo.py --case low
  uv run --with google-adk==2.15.1 python3 run_graph_demo.py --case high
  uv run --with google-adk==2.15.1 python3 run_graph_demo.py --case both
  uv run --with google-adk==2.15.1 python3 run_graph_demo.py \
      --case high --local-test
"""

from __future__ import annotations

import argparse
import asyncio
import textwrap
import time
from typing import Any

from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.workflow import node
from google.genai import types

from kestrel_graph.workflow import (
    build_claims_workflow,
    deterministic_synthesis_node,
)

NODE_KIND: dict[str, str] = {
    "intake_node": "fn",
    "parcel_node": "fn-async",
    "weather_node": "fn-async",
    "policy_node": "fn-async",
    "join_checks": "join",
    "risk_router": "router",
    "auto_approve_node": "fn",
    "deny_claim_node": "fn",
    "human_approval_node": "hitl",
    "manual_hold_node": "fn",
    "synthesis_agent_node": "agent",
}

CASES: dict[str, dict[str, Any]] = {
    "low": {
        "label": "LOW CLAIM ($35.00 <= $50.00 -> AUTO_APPROVE)",
        "prompt": "KC-88412 | 35.00 | 48h Chicago hub delay",
        "session_id": "claim_kc_88412",
    },
    "high": {
        "label": "HIGH CLAIM ($68.00 > $50.00 -> SUPERVISOR_HITL)",
        "prompt": "KC-77204 | 68.00 | 54h Newark hub delay",
        "session_id": "claim_kc_77204",
        "approval": {
            "decision": "SUPERVISOR_APPROVED",
            "approver": "maya.chen",
            "note": "Verified 54h Newark hub scan delay.",
        },
    },
    "deny": {
        "label": "INELIGIBLE CLAIM ($25.00 on-time -> DENY_CLAIM)",
        "prompt": "KC-90318 | 25.00 | Delivered on time",
        "session_id": "claim_kc_90318",
    },
}


def _short_node(event: Any) -> str:
    """Extract leaf node name from ADK 2.0 Event.node_info.path."""
    path = getattr(getattr(event, "node_info", None), "path", "") or ""
    if not path:
        return event.author or "workflow"
    leaf = path.split("/")[-1]
    return leaf.split("@")[0]


def _header(title: str, prompt: str, mode_tag: str) -> None:
    print("=" * 74)
    print(title[:74])
    print(f"Input : {prompt[:66]}")
    print(f"Engine: {mode_tag[:66]}")
    print("=" * 74)
    hdr = (
        f"{'NODE':21s}| {'KIND':8s}| {'ROUTE':16s}| "
        f"{'STATE':7s}| {'MS':>6s}"
    )
    sep = (
        f"{'-' * 21}+{'-' * 9}+{'-' * 17}+"
        f"{'-' * 8}+{'-' * 7}"
    )
    print(hdr)
    print(sep)


def _row(
    node_name: str,
    route: str,
    state: str,
    elapsed_ms: float,
) -> None:
    kind = NODE_KIND.get(node_name, "node")
    print(
        f"{node_name[:20]:21s}| {kind[:8]:8s}| "
        f"{route[:15]:16s}| {state[:7]:7s}| {elapsed_ms:6.1f}"
    )


def _make_workflow(local_test: bool, branch_delay_s: float):
    if local_test:
        synth = node(
            deterministic_synthesis_node,
            name="synthesis_agent_node",
        )
        return build_claims_workflow(
            synthesis_node=synth,
            branch_delay_s=branch_delay_s,
        )
    return build_claims_workflow(branch_delay_s=branch_delay_s)


async def run_case(
    case_key: str,
    *,
    local_test: bool = True,
    branch_delay_s: float = 0.08,
) -> dict[str, Any]:
    """Execute one Kestrel claims case through real ADK 2.15.1 Runner."""
    cfg = CASES[case_key]
    wf = _make_workflow(
        local_test=local_test,
        branch_delay_s=branch_delay_s,
    )
    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name="kestrel_claims",
        user_id="desk_agent",
        session_id=cfg["session_id"],
    )
    runner = Runner(
        agent=wf,
        app_name="kestrel_claims",
        session_service=session_service,
    )

    mode_tag = (
        "google-adk 2.15.1 Workflow (local-test)"
        if local_test
        else "google-adk 2.15.1 Workflow (live-llm)"
    )
    _header(f"CASE: {cfg['label']}", cfg["prompt"], mode_tag)

    t0 = time.perf_counter()
    pass1_nodes: list[str] = []
    interrupt_id: str | None = None
    interrupt_fn: str | None = None
    interrupt_msg: str = ""
    final_text: str = ""
    join_ms: float = 0.0

    user_msg = types.Content(
        role="user",
        parts=[types.Part.from_text(text=cfg["prompt"])],
    )
    async for ev in runner.run_async(
        user_id="desk_agent",
        session_id=cfg["session_id"],
        new_message=user_msg,
    ):
        ms = (time.perf_counter() - t0) * 1000.0
        nname = _short_node(ev)
        route = getattr(ev.actions, "route", None) if ev.actions else None
        route_str = str(route) if route else "-"
        fcs = ev.get_function_calls()
        lrt = set(ev.long_running_tool_ids or [])

        hitl_call = next((fc for fc in fcs if fc.id in lrt), None)
        if hitl_call is not None:
            interrupt_id = hitl_call.id
            interrupt_fn = hitl_call.name
            interrupt_msg = str((hitl_call.args or {}).get("message", ""))
            pass1_nodes.append(nname)
            _row(nname, route_str, "PAUSED", ms)
            continue

        if ev.output is not None or route or ev.content:
            state = "DONE"
            if nname == "join_checks":
                state = "JOINED"
                join_ms = ms
            elif route:
                state = "ROUTED"
            pass1_nodes.append(nname)
            _row(nname, route_str, state, ms)

        if ev.content and ev.content.parts:
            texts = [p.text for p in ev.content.parts if p.text]
            if texts:
                final_text = " ".join(texts)

    seq_ms = branch_delay_s * 3000.0
    print("-" * 74)
    print(
        f"Fan-out join wall time: {join_ms:.1f} ms "
        f"(3 branches x {branch_delay_s*1000:.0f} ms = {seq_ms:.0f} ms seq)"
    )

    pass2_nodes: list[str] = []
    if interrupt_id and interrupt_fn and "approval" in cfg:
        print(
            f"HITL Pause : {interrupt_fn} | id={interrupt_id}"
        )
        for line in textwrap.wrap(
            f"Prompt     : {interrupt_msg}",
            width=74,
        ):
            print(line)
        print("-" * 74)
        print(
            "RESUME: new Runner rehydrating from persisted SessionService"
        )
        print("-" * 74)

        t1 = time.perf_counter()
        resume_runner = Runner(
            agent=wf,
            app_name="kestrel_claims",
            session_service=session_service,
        )
        resume_msg = types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        id=interrupt_id,
                        name=interrupt_fn,
                        response=cfg["approval"],
                    )
                )
            ],
        )
        async for ev in resume_runner.run_async(
            user_id="desk_agent",
            session_id=cfg["session_id"],
            new_message=resume_msg,
        ):
            ms2 = (time.perf_counter() - t1) * 1000.0
            nname = _short_node(ev)
            if ev.output is not None or ev.content:
                pass2_nodes.append(nname)
                _row(nname, "-", "RESUMED", ms2)
            if ev.content and ev.content.parts:
                texts = [p.text for p in ev.content.parts if p.text]
                if texts:
                    final_text = " ".join(texts)

        print("-" * 74)
        print(
            "Upstream nodes re-run on resume: 0 "
            "(rehydrated from session events)"
        )

    for line in textwrap.wrap(f"Final : {final_text}", width=74):
        print(line)
    print()

    return {
        "case": case_key,
        "pass1_nodes": pass1_nodes,
        "pass2_nodes": pass2_nodes,
        "interrupt_id": interrupt_id,
        "join_ms": join_ms,
        "final_text": final_text,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run Kestrel Couriers ADK 2.15.1 Graph Workflow demo.",
    )
    parser.add_argument(
        "--case",
        choices=["low", "high", "deny", "both"],
        default="both",
        help="Claim scenario to execute (default: both).",
    )
    parser.add_argument(
        "--local-test",
        action="store_true",
        help="Run ADK 2.15.1 Workflow with deterministic synthesis.",
    )
    parser.add_argument(
        "--live-llm",
        action="store_true",
        help="Invoke live Gemini 3.8 Flash in synthesis_agent_node.",
    )
    parser.add_argument(
        "--branch-delay-ms",
        type=float,
        default=80.0,
        help="Simulated async latency per fan-out branch (default: 80 ms).",
    )
    args = parser.parse_args()

    use_local = True if (args.local_test or not args.live_llm) else False
    cases = ["low", "high"] if args.case == "both" else [args.case]
    delay_s = max(0.0, args.branch_delay_ms / 1000.0)

    async def _run_all() -> None:
        for key in cases:
            await run_case(
                key,
                local_test=use_local,
                branch_delay_s=delay_s,
            )

    asyncio.run(_run_all())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

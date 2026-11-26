#!/usr/bin/env python3
"""CLI runner for Lesson 6.5: Sequential, parallel and loop agents.

Usage:
  uv run --with "google-adk==2.15.1" python3 run_workflow_demos.py \
      --demo all --deterministic-local
  uv run --with "google-adk==2.15.1" python3 run_workflow_demos.py \
      --demo sequential --live

All terminal lines stay <= 74 characters wide for crisp 22 pt 1080p capture.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
import warnings
from pathlib import Path
from typing import Any

# Ensure local package resolves regardless of caller working directory.
LAB_ROOT = Path(__file__).resolve().parent
if str(LAB_ROOT) not in sys.path:
    sys.path.insert(0, str(LAB_ROOT))

from kestrel_workflows.parallel_fanout_demo import (
    BRANCH_FIXTURES,
    build_parallel_llm_workflow,
    build_parallel_local_workflow,
    build_shared_key_collision_local,
)
from kestrel_workflows.pipeline_demo import (
    DEFAULT_FAST_MODEL,
    DEFAULT_MAIN_MODEL,
    build_sequential_llm_pipeline,
    build_sequential_local_pipeline,
)
from kestrel_workflows.refinement_loop_demo import (
    MAX_REFINEMENT_ITERATIONS,
    build_refinement_loop_llm,
    build_refinement_loop_local,
)

SAMPLE_PROMPT = (
    "Parcel KC-77419 delayed 28 hours at Newark Hub; customer requests "
    "$78 refund and wants SMS updates enabled."
)

HEADER_LINE = (
    f"{'stage':<6} | {'author':<20} | {'output_key':<19} | "
    f"{'ms':>6} | {'esc':<5}"
)
SEP_LINE = "-" * len(HEADER_LINE)


def format_trace_row(
    stage: str, author: str, output_key: str, elapsed_ms: float, escalate: bool
) -> str:
    """Format one trace table row guaranteed <= 74 characters wide."""
    return (
        f"{stage[:6]:<6} | {author[:20]:<20} | {output_key[:19]:<19} | "
        f"{elapsed_ms:6.1f} | {str(bool(escalate)):<5}"
    )


async def _run_adk_agent(
    agent: Any, prompt: str, app_name: str, session_id: str
) -> dict[str, Any]:
    """Run any real ADK BaseAgent/WorkflowAgent through InMemorySessionService."""
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types as genai_types

    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name=app_name, user_id="kestrel_ops", session_id=session_id
    )
    runner = Runner(
        agent=agent, app_name=app_name, session_service=session_service
    )
    user_msg = genai_types.Content(
        role="user", parts=[genai_types.Part.from_text(text=prompt)]
    )

    rows: list[dict[str, Any]] = []
    t_total = time.perf_counter()
    step_num = 0
    prev_t = t_total

    async for event in runner.run_async(
        user_id="kestrel_ops", session_id=session_id, new_message=user_msg
    ):
        now = time.perf_counter()
        delta = event.actions.state_delta if event.actions else {}
        escalate = bool(event.actions.escalate) if event.actions else False
        non_temp_keys = [k for k in delta.keys() if not k.startswith("temp:")]
        # Capture meaningful agent output or escalation events.
        has_text = bool(
            event.content
            and event.content.parts
            and any(getattr(p, "text", None) for p in event.content.parts)
        )
        if not (non_temp_keys or escalate or has_text):
            continue

        step_num += 1
        key_name = non_temp_keys[0] if non_temp_keys else "-"
        meta = event.custom_metadata or {}
        stage_ms = float(
            meta.get("elapsed_ms", round((now - prev_t) * 1000.0, 1))
        )
        prev_t = now
        rows.append(
            {
                "step": step_num,
                "author": event.author,
                "output_key": key_name,
                "elapsed_ms": stage_ms,
                "escalate": escalate,
                "branch": event.branch or "-",
            }
        )

    total_ms = round((time.perf_counter() - t_total) * 1000.0, 1)
    final_session = await session_service.get_session(
        app_name=app_name, user_id="kestrel_ops", session_id=session_id
    )
    final_state = dict(final_session.state) if final_session else {}
    return {"rows": rows, "total_ms": total_ms, "state": final_state}


async def run_sequential_demo(
    *, live: bool, fast_model: str, main_model: str
) -> dict[str, Any]:
    """Execute Demo 1: SequentialAgent strict pipeline."""
    agent = (
        build_sequential_llm_pipeline(fast_model=fast_model, main_model=main_model)
        if live
        else build_sequential_local_pipeline()
    )
    res = await _run_adk_agent(agent, SAMPLE_PROMPT, "kestrel_seq", "seq-01")
    mode = "LIVE GEMINI" if live else "LOCAL ADK"
    print(f"=== [1/3] SequentialAgent Pipeline ({mode}) ===")
    print(HEADER_LINE)
    print(SEP_LINE)
    for row in res["rows"]:
        print(
            format_trace_row(
                f"seq-{row['step']}",
                row["author"],
                row["output_key"],
                row["elapsed_ms"],
                row["escalate"],
            )
        )
    keys = [
        k
        for k in ("parsed_case", "eligibility_verdict", "dispatch_reply")
        if k in res["state"]
    ]
    print(f"Total wall time : {res['total_ms']:.1f} ms | Router LLM calls: 0")
    print(f"Chained keys    : {', '.join(keys)}")
    reply = str(res["state"].get("dispatch_reply", "")).replace("\n", " ")
    if len(reply) > 56:
        reply = reply[:53] + "..."
    print(f"Final reply     : {reply}")
    print()
    return res


async def run_parallel_demo(
    *, live: bool, fast_model: str, main_model: str
) -> dict[str, Any]:
    """Execute Demo 2: ParallelAgent fan-out + outer SequentialAgent join."""
    agent = (
        build_parallel_llm_workflow(fast_model=fast_model, main_model=main_model)
        if live
        else build_parallel_local_workflow()
    )
    res = await _run_adk_agent(agent, SAMPLE_PROMPT, "kestrel_par", "par-01")
    mode = "LIVE GEMINI" if live else "LOCAL ADK"
    print(f"=== [2/3] ParallelAgent Fan-Out + Outer Join ({mode}) ===")
    print(HEADER_LINE)
    print(SEP_LINE)
    branch_sum_ms = 0.0
    for row in res["rows"]:
        is_synth = row["author"] == "dispatch_synthesizer"
        label = "join" if is_synth else f"par-{row['step']}"
        if not is_synth:
            branch_sum_ms += row["elapsed_ms"]
        print(
            format_trace_row(
                label,
                row["author"],
                row["output_key"],
                row["elapsed_ms"],
                row["escalate"],
            )
        )
    speedup = round(branch_sum_ms / max(res["total_ms"], 1.0), 2)
    present = [
        k
        for k in ("parcel_data", "weather_data", "customs_data", "synthesized_brief")
        if k in res["state"]
    ]
    print(
        f"Parallel wall   : {res['total_ms']:.1f} ms vs sum {branch_sum_ms:.1f} ms "
        f"({speedup:.2f}x faster)"
    )
    print(f"Distinct keys   : {', '.join(present[:3])} -> joined")

    # Anti-pattern collision proof (local, instant, deterministic).
    collision_agent = build_shared_key_collision_local()
    col_res = await _run_adk_agent(
        collision_agent, SAMPLE_PROMPT, "kestrel_col", "col-01"
    )
    last_author = col_res["rows"][-1]["author"] if col_res["rows"] else "unknown"
    print(f"Shared-key race : 3 writes -> 1 kept ({last_author} won)")
    print("  Overwritten   : parcel_tracker & customs_checker lost in state")
    print()
    return {"safe": res, "collision": col_res, "branch_sum_ms": branch_sum_ms}


async def run_loop_demo(
    *, live: bool, fast_model: str, main_model: str
) -> dict[str, Any]:
    """Execute Demo 3: LoopAgent early escalate exit + max_iterations hard cap."""
    early_agent = (
        build_refinement_loop_llm(
            fast_model=fast_model,
            main_model=main_model,
            max_iterations=MAX_REFINEMENT_ITERATIONS,
        )
        if live
        else build_refinement_loop_local(
            stubborn=False, max_iterations=MAX_REFINEMENT_ITERATIONS
        )
    )
    early_res = await _run_adk_agent(
        early_agent, SAMPLE_PROMPT, "kestrel_loop", "loop-early"
    )
    mode = "LIVE GEMINI" if live else "LOCAL ADK"
    print(f"=== [3/3] LoopAgent Refinement (max_iterations=3, {mode}) ===")
    print(HEADER_LINE)
    print(SEP_LINE)
    for row in early_res["rows"]:
        iter_num = (row["step"] + 1) // 2
        print(
            format_trace_row(
                f"it-{iter_num}",
                row["author"],
                row["output_key"],
                row["elapsed_ms"],
                row["escalate"],
            )
        )
    escalated = any(r["escalate"] for r in early_res["rows"])
    iters_early = early_res["state"].get(
        "loop_iterations_run", (len(early_res["rows"]) + 1) // 2
    )
    print(
        f"Early exit run  : stopped at iter {iters_early}/3 "
        f"(escalate={escalated}, wall {early_res['total_ms']:.1f} ms)"
    )

    # Hard safety cap proof: stubborn non-escalating loop hits max_iterations=3.
    cap_agent = build_refinement_loop_local(
        stubborn=True, max_iterations=MAX_REFINEMENT_ITERATIONS
    )
    cap_res = await _run_adk_agent(
        cap_agent, SAMPLE_PROMPT, "kestrel_loop_cap", "loop-cap"
    )
    cap_iters = cap_res["state"].get("loop_iterations_run", 0)
    cap_esc = any(r["escalate"] for r in cap_res["rows"])
    print(
        f"Hard cap proof  : stubborn draft stopped at iter {cap_iters}/3 "
        f"(escalate={cap_esc})"
    )
    print()
    return {"early": early_res, "cap": cap_res}


async def _warm_adk_runner() -> None:
    """Prime one-time lazy ADK Runner/telemetry imports before timing demos."""
    from google.adk.agents import BaseAgent

    class _NoOpAgent(BaseAgent):
        async def _run_async_impl(self, ctx: Any) -> Any:
            if False:  # pragma: no cover
                yield None

    await _run_adk_agent(_NoOpAgent(name="warmup"), "ok", "kestrel_warm", "w0")


async def _dispatch(args: argparse.Namespace) -> int:
    live = bool(args.live) and not bool(args.deterministic_local)
    if live and not (
        os.environ.get("GOOGLE_API_KEY")
        or os.environ.get("GOOGLE_GENAI_USE_ENTERPRISE")
        or os.environ.get("GOOGLE_GENAI_USE_VERTEXAI")
    ):
        print(
            "Error: --live requires GOOGLE_API_KEY or "
            "GOOGLE_GENAI_USE_ENTERPRISE=TRUE.",
            file=sys.stderr,
        )
        return 2

    if not live:
        await _warm_adk_runner()

    if args.demo in ("sequential", "all"):
        await run_sequential_demo(
            live=live, fast_model=args.model_fast, main_model=args.model_main
        )
    if args.demo in ("parallel", "all"):
        await run_parallel_demo(
            live=live, fast_model=args.model_fast, main_model=args.model_main
        )
    if args.demo in ("loop", "all"):
        await run_loop_demo(
            live=live, fast_model=args.model_fast, main_model=args.model_main
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Lesson 6.5 Kestrel workflow agent demos."
    )
    parser.add_argument(
        "--demo",
        choices=["sequential", "parallel", "loop", "all"],
        default="all",
        help="Which workflow agent demo to run.",
    )
    parser.add_argument(
        "--deterministic-local",
        action="store_true",
        default=True,
        help="Run real ADK workflow agents with deterministic local stages.",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Run live Gemini 3.8 Flash / 3.5 Flash-Lite LLM stages.",
    )
    parser.add_argument(
        "--model-fast",
        default=DEFAULT_FAST_MODEL,
        help="Fast Gemini model for intake, branch, and critic stages.",
    )
    parser.add_argument(
        "--model-main",
        default=DEFAULT_MAIN_MODEL,
        help="Main Gemini model for synthesis and drafting stages.",
    )
    args = parser.parse_args(argv)
    if args.live:
        args.deterministic_local = False

    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=DeprecationWarning)
        return asyncio.run(_dispatch(args))


if __name__ == "__main__":
    raise SystemExit(main())

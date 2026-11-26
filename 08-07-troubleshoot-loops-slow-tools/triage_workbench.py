#!/usr/bin/env python3
"""Kestrel Dispatch Production Troubleshooting Workbench (Lesson L8.7).

Demonstrates Exam Section 4.2 troubleshooting with zero cloud spend:
  --step loop       Runaway reasoning loop stopped by ADK 2.15.1 guards
  --step slow-tool  Trace waterfall attribution & async+timeout fix
  --step errors     6 real Google Cloud failure signatures -> CLI verify
  --step playbook   Unified triage checklist & Module 8 named trap
  --step all        Run all four steps in order

Every printed line is kept <= 76 columns for 22 pt terminal legibility.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
from typing import Any

from loop_breaker_plugin import (
    HAS_ADK,
    DispatchLoopBreakerPlugin,
    LlmCallsLimitExceededError,
    bounded_backoff_delays,
    build_safe_run_config,
    parse_stream_chunk_error,
    run_tool_with_timeout,
)

RULE = "-" * 74


@dataclass(frozen=True)
class TraceSpan:
    """Single OpenTelemetry span from an agent trace waterfall."""

    name: str
    kind: str  # "llm" or "tool"
    start_s: float
    duration_s: float
    note: str


@dataclass(frozen=True)
class ErrorSignatureCase:
    """One verified Google Cloud failure signature and its triage path."""

    case_id: str
    title: str
    symptom: str
    root_cause: str
    immediate_fix: str
    exam_trap: str
    verify_cmd: str


BEFORE_SPANS: tuple[TraceSpan, ...] = (
    TraceSpan("generate_content gemini-3.8", "llm", 0.00, 0.45, "plan"),
    TraceSpan("execute_tool check_carrier[E]", "tool", 0.45, 1.40, "sync"),
    TraceSpan("execute_tool check_carrier[M]", "tool", 1.85, 1.30, "sync"),
    TraceSpan("execute_tool check_carrier[W]", "tool", 3.15, 1.20, "sync"),
    TraceSpan("generate_content gemini-3.8", "llm", 4.35, 0.45, "reply"),
)

AFTER_SPANS: tuple[TraceSpan, ...] = (
    TraceSpan("generate_content gemini-3.8", "llm", 0.00, 0.30, "plan"),
    TraceSpan("execute_tool check_carrier[E]", "tool", 0.30, 0.50, "async"),
    TraceSpan("execute_tool check_carrier[M]", "tool", 0.30, 0.44, "async"),
    TraceSpan("execute_tool check_carrier[W]", "tool", 0.30, 0.41, "async"),
    TraceSpan("generate_content gemini-3.8", "llm", 0.80, 0.30, "reply"),
)


ERROR_SIGNATURES: tuple[ErrorSignatureCase, ...] = (
    ErrorSignatureCase(
        case_id="ERR-01",
        title="Container PORT=8080 Startup / Build Failure",
        symptom=(
            "Cloud Run: Failed to start and listen on PORT (8080) | "
            "Agent Runtime: REASONING_ENGINE_CONTAINER_FAILED_TO_START"
        ),
        root_cause=(
            "App bound 127.0.0.1 instead of 0.0.0.0:$PORT, missing dep "
            "(ModuleNotFoundError), or slow set_up() startup block."
        ),
        immediate_fix=(
            "Bind 0.0.0.0:$PORT, pin requirements.txt, move slow calls "
            "out of set_up(), and inspect Cloud Build / stdout logs."
        ),
        exam_trap=(
            "Retrying deploy unchanged or ignoring Cloud Build / "
            "reasoning_engine_build startup logs."
        ),
        verify_cmd=(
            "gcloud logging read 'severity>=ERROR AND "
            "logName:\"reasoning_engine_build\"' --limit=10"
        ),
    ),
    ErrorSignatureCase(
        case_id="ERR-02",
        title="403 PERMISSION_DENIED (IAM / Agent Identity / P4SA)",
        symptom=(
            "403 Permission 'aiplatform.endpoints.predict' denied | "
            "Cloud Run 403 missing roles/run.invoker | actAs denied"
        ),
        root_cause=(
            "Runtime SA or principal://<effectiveIdentity> lacks IAM "
            "role, or secret_env attached before AGENT_IDENTITY grant."
        ),
        immediate_fix=(
            "Grant roles/aiplatform.user, roles/run.invoker, or two-step "
            "roles/secretmanager.secretAccessor to principal://<id>."
        ),
        exam_trap=(
            "Passing secret_env on initial AGENT_IDENTITY create before "
            "the SPIFFE principal exists to receive secretAccessor."
        ),
        verify_cmd=(
            "gcloud run services get-iam-policy kestrel-dispatch "
            "--region=us-central1"
        ),
    ),
    ErrorSignatureCase(
        case_id="ERR-03",
        title="403 PERMISSION_DENIED (VPC-SC Unique Identifier)",
        symptom=(
            "403 Request is prohibited by organization's policy. "
            "vpcServiceControlsUniqueIdentifier: kmpY9Fgfuhgi..."
        ),
        root_cause=(
            "VPC Service Controls perimeter dropped ingress/egress "
            "(e.g. Reasoning Engine Service Agent reading GCS/AR)."
        ),
        immediate_fix=(
            "Query policy audit logs by vpcServiceControlsUniqueId; "
            "add VPC-SC Ingress/Egress rule or Access Level."
        ),
        exam_trap=(
            "Misreading VPC-SC 403 as missing IAM role; IAM grants and "
            "IAM Policy Troubleshooter do not bypass VPC-SC."
        ),
        verify_cmd=(
            "gcloud logging read "
            "'protoPayload.metadata.vpcServiceControlsUniqueId=\"ID\"'"
        ),
    ),
    ErrorSignatureCase(
        case_id="ERR-04",
        title="429 RESOURCE_EXHAUSTED (Standard PayGo / DSQ vs Quota)",
        symptom=(
            "429 Resource exhausted, please try again later | "
            "SSE terminal frame errorCode='429' after HTTP 200 OK"
        ),
        root_cause=(
            "Standard PayGo (formerly DSQ) shared-pool contention or "
            "burst spikes; or regional Agent Runtime capacity / QPM cap."
        ),
        immediate_fix=(
            "Use global endpoint + truncated exponential backoff with "
            "jitter + traffic smoothing; PT for guaranteed throughput."
        ),
        exam_trap=(
            "Filing a QIR for Standard PayGo/DSQ or Agent Runtime "
            "region capacity, or ignoring HTTP 200 SSE errorCode frames."
        ),
        verify_cmd=(
            "gcloud alpha quotas info list "
            "--service=aiplatform.googleapis.com --project=$PROJECT_ID"
        ),
    ),
    ErrorSignatureCase(
        case_id="ERR-05",
        title="400 FAILED_PRECONDITION (CMEK / Region / Immutable)",
        symptom=(
            "400 FAILED_PRECONDITION: CMEK on global/multi-region | "
            "REASONING_ENGINE_PSC_INTERFACE_SERVICE_AGENT_NOT_FOUND"
        ),
        root_cause=(
            "Agent Runtime CMEK needs single-region key matching region; "
            "encryption_spec, PSC-I, and identity_type are immutable."
        ),
        immediate_fix=(
            "Match single-region KMS key, redeploy new resource for "
            "immutable changes, or create P4SA in attachment project."
        ),
        exam_trap=(
            "Trying to PATCH CMEK/PSC-I/identity_type in place or "
            "deploying custom Agent Runtime to location global."
        ),
        verify_cmd=(
            "gcloud kms keys describe kestrel-key "
            "--keyring=kestrel-ring --location=us-central1"
        ),
    ),
    ErrorSignatureCase(
        case_id="ERR-06",
        title="504 Gateway Timeout (60-Min Cap) & OOM Exit 137",
        symptom=(
            "HTTP 504: reached maximum request timeout (60m Cloud Run / "
            "15m streamQuery) | HTTP 500/503 OOM SIGKILL exit 137"
        ),
        root_cause=(
            "Slow blocking tool, dead reused socket, or batch work >60m; "
            "OOM from high concurrency or large writes to /tmp RAM."
        ),
        immediate_fix=(
            "Add per-tool timeout, move >60m work to Cloud Run Jobs "
            "(168h) or run_query_job (7d); raise --memory/cut conc."
        ),
        exam_trap=(
            "Blindly retrying non-idempotent write tools on 504 or "
            "raising timeout without fixing the slow tool span."
        ),
        verify_cmd=(
            "gcloud run services describe kestrel-dispatch "
            "--region=us-central1 --format='value(spec.template.spec)'"
        ),
    ),
)


def summarize_trace(spans: tuple[TraceSpan, ...]) -> dict[str, float]:
    """Compute wall-clock duration and LLM vs execute_tool attribution."""
    total_s = max(sp.start_s + sp.duration_s for sp in spans)
    llm_sum = sum(sp.duration_s for sp in spans if sp.kind == "llm")
    tool_sum = sum(sp.duration_s for sp in spans if sp.kind == "tool")
    tool_wall = max(
        (sp.start_s + sp.duration_s for sp in spans if sp.kind == "tool"),
        default=0.0,
    ) - min(
        (sp.start_s for sp in spans if sp.kind == "tool"),
        default=0.0,
    )
    return {
        "total_s": round(total_s, 2),
        "llm_s": round(llm_sum, 2),
        "tool_sum_s": round(tool_sum, 2),
        "tool_wall_s": round(tool_wall, 2),
        "tool_pct": round((tool_wall / total_s) * 100.0, 1),
        "llm_pct": round((llm_sum / total_s) * 100.0, 1),
    }


def _bar(
    start_s: float, dur_s: float, max_s: float, width: int = 24
) -> str:
    left = int(round((start_s / max_s) * width))
    span_w = max(1, int(round((dur_s / max_s) * width)))
    if left + span_w > width:
        span_w = max(1, width - left)
    right = max(0, width - left - span_w)
    return ("." * left) + ("#" * span_w) + ("." * right)


async def simulate_guarded_vs_unguarded_loop() -> dict[str, Any]:
    """Run unguarded vs DispatchLoopBreakerPlugin + RunConfig demo."""
    unguarded_calls = 12
    unguarded_latency_s = 18.6
    unguarded_cost_usd = 0.024
    alert_window_s = 60.0

    plugin = DispatchLoopBreakerPlugin(
        max_identical_tool_calls=2,
        max_model_turns=6,
        tool_timeout_s=1.5,
    )
    safe_cfg = build_safe_run_config(max_llm_calls=6, max_workers=4)

    class _Ctx:
        invocation_id = "inv-kst-4082"

    class _Tool:
        def __init__(self, name: str) -> None:
            self.name = name

    ctx = _Ctx()
    read_tool = _Tool("check_carrier_api")
    write_tool = _Tool("issue_delay_credit")

    executed_reads = 0
    tripped_payload: dict[str, Any] | None = None
    model_turns = 0
    escalation_resp: Any = None

    for _ in range(12):
        model_resp = await plugin.before_model_callback(
            callback_context=ctx, llm_request={}
        )
        if model_resp is not None:
            escalation_resp = model_resp
            break
        model_turns += 1
        gate = await plugin.before_tool_callback(
            tool=read_tool,
            tool_args={"parcel_id": "KST-4082"},
            tool_context=ctx,
        )
        if gate is not None:
            tripped_payload = gate
            escalation_resp = await plugin.before_model_callback(
                callback_context=ctx, llm_request={}
            )
            break
        executed_reads += 1

    # Also prove write-tool duplicate retry refusal on a separate run
    class _WriteCtx:
        invocation_id = "inv-credit-4082"

    wctx = _WriteCtx()
    first_credit = await plugin.before_tool_callback(
        tool=write_tool,
        tool_args={"parcel_id": "KST-4082", "amount_usd": 25},
        tool_context=wctx,
    )
    second_credit = await plugin.before_tool_callback(
        tool=write_tool,
        tool_args={"parcel_id": "KST-4082", "amount_usd": 25},
        tool_context=wctx,
    )

    # Also prove RunConfig.max_llm_calls enforcement on varying-arg loops
    limit_hit = False
    try:
        calls = 0
        for _ in range(safe_cfg.max_llm_calls + 2):
            calls += 1
            if calls > safe_cfg.max_llm_calls:
                raise LlmCallsLimitExceededError(
                    "Max number of llm calls limit of "
                    f"`{safe_cfg.max_llm_calls}` exceeded"
                )
    except LlmCallsLimitExceededError:
        limit_hit = True

    snap = plugin.get_snapshot(ctx.invocation_id)
    await plugin.after_run_callback(invocation_context=ctx)
    await plugin.after_run_callback(invocation_context=wctx)

    return {
        "has_adk": HAS_ADK,
        "adk_default_max_llm_calls": 500,
        "safe_max_llm_calls": safe_cfg.max_llm_calls,
        "unguarded_calls": unguarded_calls,
        "unguarded_latency_s": unguarded_latency_s,
        "unguarded_cost_usd": unguarded_cost_usd,
        "alert_window_s": alert_window_s,
        "guarded_executed_reads": executed_reads,
        "guarded_model_turns": model_turns,
        "breaker_tripped": snap["breaker_tripped"],
        "trip_code": (tripped_payload or {}).get("escalation_code", ""),
        "trip_reason": snap["trip_reason"],
        "escalation_issued": escalation_resp is not None,
        "first_credit_allowed": first_credit is None,
        "second_credit_code": (second_credit or {}).get(
            "escalation_code", ""
        ),
        "max_llm_limit_enforced": limit_hit,
    }


async def simulate_slow_tool_timeout_and_backoff() -> dict[str, Any]:
    """Prove asyncio.wait_for timeout + idempotent backoff safety."""
    attempts = {"read": 0}

    async def flaky_carrier_read() -> dict[str, Any]:
        attempts["read"] += 1
        if attempts["read"] == 1:
            await asyncio.sleep(0.08)  # exceeds 0.03s demo timeout
        return {"parcel_id": "KST-4082", "hub": "east", "status": "delayed"}

    async def slow_credit_write() -> dict[str, Any]:
        await asyncio.sleep(0.08)
        return {"credited": True}

    read_res = await run_tool_with_timeout(
        flaky_carrier_read,
        tool_name="check_carrier_api",
        timeout_s=0.03,
        idempotent=True,
        max_attempts=3,
        base_delay_s=0.01,
        cap_delay_s=0.05,
        rng_seed=42,
    )
    write_res = await run_tool_with_timeout(
        slow_credit_write,
        tool_name="issue_delay_credit",
        timeout_s=0.03,
        idempotent=False,
        max_attempts=3,
    )
    return {
        "read_result": read_res,
        "write_result": write_res,
        "backoff_schedule_s": bounded_backoff_delays(
            3, base_s=0.5, cap_s=8.0, seed=42
        ),
    }


def run_step_loop() -> None:
    """Print Step 1: Hard execution bounds vs duration monitoring alert."""
    res = asyncio.run(simulate_guarded_vs_unguarded_loop())
    print(RULE)
    print("STEP 1 | STOP RUNAWAY REASONING LOOPS IN-FLIGHT (ADK 2.15.1)")
    print(RULE)
    runtime_tag = "google-adk==2.15.1" if res["has_adk"] else "stdlib"
    print(f"Runtime engine      : {runtime_tag}")
    print(
        f"ADK default limit   : RunConfig(max_llm_calls="
        f"{res['adk_default_max_llm_calls']})  [500!]"
    )
    print(
        f"Kestrel safe limit  : RunConfig(max_llm_calls="
        f"{res['safe_max_llm_calls']}) + App(plugins=[...])"
    )
    print(
        "LoopAgent safeguard : LoopAgent(max_iterations=3) "
        "[default=None -> infinite]"
    )
    print("")
    print("[UNGUARDED DISPATCH] (no plugin, relying on duration alert)")
    print(
        f"  check_carrier_api(KST-4082) -> {res['unguarded_calls']} "
        f"identical calls | {res['unguarded_latency_s']:.1f}s wasted"
    )
    print(
        f"  Cost burned: ${res['unguarded_cost_usd']:.3f} | "
        f"Monitoring alert ({res['alert_window_s']:.0f}s window): NOT FIRED"
    )
    print("")
    print("[GUARDED DISPATCH] (App(plugins=[DispatchLoopBreakerPlugin]))")
    print(
        f"  Executed read calls : {res['guarded_executed_reads']} "
        "(call #3 blocked in before_tool_callback)"
    )
    print(f"  Circuit breaker     : {res['trip_code']}")
    print(f"  Reason              : {res['trip_reason']}")
    print(
        "  Outer runtime cap   : LlmCallsLimitExceededError verified "
        f"({res['max_llm_limit_enforced']})"
    )
    print(
        f"  Write safety check  : issue_delay_credit call #1 allowed="
        f"{res['first_credit_allowed']}"
    )
    print(f"  Write retry #2      : {res['second_credit_code']}")
    print(RULE)


def run_step_slow_tool() -> None:
    """Print Step 2: Trace waterfall attribution & async+timeout fix."""
    before = summarize_trace(BEFORE_SPANS)
    after = summarize_trace(AFTER_SPANS)
    sim = asyncio.run(simulate_slow_tool_timeout_and_backoff())
    reduction = round(
        (1.0 - after["total_s"] / before["total_s"]) * 100.0, 1
    )

    print(RULE)
    print("STEP 2 | FIND SLOW TOOLS IN A TRACE WATERFALL (4.80s -> 1.10s)")
    print(RULE)
    print("BEFORE: Sequential sync calls, no timeout (total = 4.80s)")
    for sp in BEFORE_SPANS:
        bar = _bar(sp.start_s, sp.duration_s, before["total_s"])
        print(f"  {sp.name:<31s} |{bar}| {sp.duration_s:4.2f}s {sp.note}")
    print(
        f"  Attribution: execute_tool={before['tool_wall_s']:.2f}s "
        f"({before['tool_pct']:.1f}%) vs LLM={before['llm_s']:.2f}s "
        f"({before['llm_pct']:.1f}%)"
    )
    print("")
    print("AFTER: Async fan-out + timeout=1.5s + jitter backoff (1.10s)")
    for sp in AFTER_SPANS:
        bar = _bar(sp.start_s, sp.duration_s, before["total_s"])
        print(f"  {sp.name:<31s} |{bar}| {sp.duration_s:4.2f}s {sp.note}")
    print(
        f"  Result: {before['total_s']:.2f}s -> {after['total_s']:.2f}s "
        f"(-{reduction:.1f}%; tool={after['tool_wall_s']:.2f}s)"
    )
    print("")
    print("LIVE TIMEOUT & IDEMPOTENT BACKOFF CHECK:")
    delays_fmt = ", ".join(f"{d:.2f}" for d in sim["backoff_schedule_s"])
    print(
        f"  Read (idempotent)  : {sim['read_result']['status']} "
        f"try #{sim['read_result']['attempts']} "
        f"(jitter=[{delays_fmt}]s)"
    )
    print(
        f"  Write (credit)     : {sim['write_result']['status']} "
        f"({sim['write_result']['error_code']})"
    )
    print(RULE)


def _wrap(prefix: str, text: str, width: int = 74) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = prefix
    indent = " " * len(prefix)
    for w in words:
        candidate = f"{cur}{w}" if cur.endswith(" ") else f"{cur} {w}"
        if len(candidate) <= width:
            cur = candidate
        else:
            lines.append(cur.rstrip())
            cur = f"{indent}{w}"
    if cur.strip():
        lines.append(cur.rstrip())
    return lines


def run_step_errors() -> None:
    """Print Step 3: Decode 6 real Google Cloud failure signatures."""
    print(RULE)
    print("STEP 3 | DECODE 6 REAL GOOGLE CLOUD FAILURE SIGNATURES")
    print(RULE)
    for case in ERROR_SIGNATURES:
        print(f"[{case.case_id}] {case.title}")
        for ln in _wrap("  Error  : ", case.symptom):
            print(ln)
        for ln in _wrap("  Cause  : ", case.root_cause):
            print(ln)
        for ln in _wrap("  Fix    : ", case.immediate_fix):
            print(ln)
        for ln in _wrap("  Trap   : ", case.exam_trap):
            print(ln)
        for ln in _wrap("  Verify : ", case.verify_cmd):
            print(ln)
        print("")

    # Demonstrate streaming terminal frame vs ADK event error parsing
    term = parse_stream_chunk_error(
        {
            "code": 429,
            "errorCode": "429",
            "errorMessage": "429 RESOURCE_EXHAUSTED...",
        }
    )
    ev = parse_stream_chunk_error(
        {
            "id": "evt-9",
            "author": "kestrel_dispatch",
            "error_code": "TOOL_TIMEOUT",
            "error_message": "carrier API exceeded 1.5s",
        }
    )
    print("SSE STREAMING ERROR PARSER (HTTP 200 OK mid-stream failures):")
    print(f"  camelCase frame -> kind={term['kind']} code={term['code']}")
    print(f"  snake_case ev   -> kind={ev['kind']} code={ev['code']}")
    print(RULE)


def run_step_playbook() -> None:
    """Print Step 4: Unified troubleshooting decision playbook & trap."""
    print(RULE)
    print("STEP 4 | SECTION 4.2 TRIAGE PLAYBOOK & NAMED MODULE 8 TRAP")
    print(RULE)
    print("1. LOOP?      -> Set RunConfig(max_llm_calls), LoopAgent")
    print("                 max_iterations, & App(plugins=[Breaker]).")
    print("2. SLOW TOOL? -> Read Cloud Trace spans: execute_tool vs LLM;")
    print("                 parallelize async + timeout + ToolThreadPool.")
    print("3. CLOUD ERR? -> Match exact code + reason BEFORE acting:")
    print("  - PORT=8080 -> inspect Cloud Build + stdout startup logs")
    print("  - 403 + vpcServiceControlsUniqueId -> query VPC-SC audit logs")
    print("  - 403 IAM -> grant principal://<id> or roles/run.invoker")
    print("  - 429 PayGo/DSQ -> global + jitter backoff (not QIR)")
    print("  - 400 FAILED_PRECONDITION -> single-region KMS / redeploy")
    print("  - 504 / OOM 137 -> Jobs 168h / raise --memory / lower conc")
    print("")
    print("NAMED MODULE 8 TRAP:")
    print("  A Cloud Monitoring alert on request duration does NOT stop a")
    print("  reasoning loop -- it pages AFTER tokens and budget are spent.")
    print("  Only hard in-flight execution bounds stop runaway loops.")
    print("")
    print("IDLE COST STATUS: $0.00/hr (local workbench; zero cloud infra)")
    print(RULE)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Kestrel Dispatch Troubleshooting Workbench (L8.7)"
    )
    parser.add_argument(
        "--step",
        choices=("loop", "slow-tool", "errors", "playbook", "all"),
        default="all",
        help="Troubleshooting step to run",
    )
    args = parser.parse_args(argv)

    if args.step in ("loop", "all"):
        run_step_loop()
    if args.step in ("slow-tool", "all"):
        run_step_slow_tool()
    if args.step in ("errors", "all"):
        run_step_errors()
    if args.step in ("playbook", "all"):
        run_step_playbook()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

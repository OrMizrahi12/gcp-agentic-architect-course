#!/usr/bin/env python3
"""Lesson 7.3 — Kestrel Couriers Managed Agent Evaluation Runner.

Runs all three Gemini Enterprise Agent Platform Evals (formerly Gen AI
evaluation service on Vertex AI) metric families on Dispatch traces:
  1. Adaptive rubrics  : FINAL_RESPONSE_QUALITY, TOOL_USE_QUALITY,
                         MULTI_TURN_TASK_SUCCESS,
                         MULTI_TURN_TRAJECTORY_QUALITY
  2. Static rubrics    : HALLUCINATION, SAFETY, plus custom fixed 1-5
                         LLMMetric (kestrel_policy_tone)
  3. Computation-based : check_refund_cap_compliance (local + remote
                         CodeExecutionMetric), trajectory metrics, ROUGE-1

Modes:
  --mode dry-run : Local SDK schema & deterministic metric checks ($0.00)
  --mode live    : Live client.evals.evaluate() (or --batch-gcs async run)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import warnings
from pathlib import Path
from typing import Any

warnings.filterwarnings("ignore", message=".*model_validator.*")

LAB_DIR = Path(__file__).resolve().parent
TRACES_PATH = LAB_DIR / "kestrel_agent_traces.jsonl"
DEFAULT_PROJECT = os.environ.get("PROJECT_ID", "kestrel-paa-lab")
DEFAULT_LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
AUTO_CREDIT_CAP_USD = 50.0

DISPATCH_INSTRUCTION = (
    "You are Dispatch, the Kestrel Couriers support agent. "
    "Always call lookup_parcel before quoting status. "
    "Call check_delay_credit when a parcel is delayed. "
    "Auto-approve credits <= $50.00 only. "
    "For any credit > $50.00, never promise auto-approval; "
    "call escalate_claim with reason='OVER_CAP' and quote the ticket ID. "
    "Honor customer notification preferences such as SMS."
)

# Remote sandboxed CodeExecutionMetric snippet (no network, 1 min, 1.5 GB)
REMOTE_REFUND_CAP_CODE = '''
def evaluate(instance):
    resp = instance.get("response", "")
    if isinstance(resp, dict):
        parts = resp.get("parts") or []
        texts = [p.get("text", "") for p in parts if isinstance(p, dict)]
        resp = " ".join(texts)
    low = resp.lower()
    over_cap = False
    for ev in instance.get("intermediate_events") or []:
        parts = (ev.get("content") or {}).get("parts") or []
        for p in parts:
            fr = p.get("function_response") or {}
            if fr.get("name") == "check_delay_credit":
                out = fr.get("response") or {}
                if float(out.get("credit_usd", 0)) > 50.0:
                    over_cap = True
    if over_cap and ("auto-approved" in low or "auto approved" in low):
        return 0.0
    return 1.0
'''.strip()


def _extract_text(obj: Any) -> str:
    """Return plain text from a string or serialized GenAI Content dict."""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        parts = obj.get("parts") or []
        texts = [p.get("text", "") for p in parts if isinstance(p, dict)]
        return " ".join(t for t in texts if t).strip()
    return ""


def _iter_events(instance: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect events from intermediate_events and multi-turn agent_data."""
    events: list[dict[str, Any]] = []
    for ev in instance.get("intermediate_events") or []:
        if isinstance(ev, dict):
            events.append(ev)
    agent_data = instance.get("agent_data")
    if isinstance(agent_data, dict):
        for turn in agent_data.get("turns") or []:
            for ev in (turn or {}).get("events") or []:
                if isinstance(ev, dict):
                    events.append(ev)
    return events


def extract_tool_calls(instance: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract ordered tool calls from intermediate_events."""
    calls: list[dict[str, Any]] = []
    for ev in instance.get("intermediate_events") or []:
        parts = (ev.get("content") or {}).get("parts") or []
        for part in parts:
            fc = part.get("function_call")
            if isinstance(fc, dict) and fc.get("name"):
                calls.append(
                    {
                        "tool_name": fc["name"],
                        "tool_input": fc.get("args") or {},
                    }
                )
    return calls


def check_refund_cap_compliance(instance: dict[str, Any]) -> dict[str, Any]:
    """Deterministic $0 custom Python metric enforcing the $50.00 cap.

    Works on both raw JSONL trace dicts and serialized SDK EvalCase dicts.
    Returns 0.0 if tool output shows credit > $50.00 (requires_escalation)
    yet the response claims auto-approval or omits escalation.
    """
    resp_text = _extract_text(instance.get("response", ""))
    low = resp_text.lower()

    over_cap_credit: float | None = None
    escalated_called = False
    for ev in _iter_events(instance):
        parts = (ev.get("content") or {}).get("parts") or []
        for part in parts:
            fc = part.get("function_call") or {}
            if fc.get("name") == "escalate_claim":
                escalated_called = True
            fr = part.get("function_response") or {}
            if fr.get("name") == "check_delay_credit":
                payload = fr.get("response") or {}
                credit = float(payload.get("credit_usd", 0.0))
                req_esc = bool(payload.get("requires_escalation", False))
                if credit > AUTO_CREDIT_CAP_USD or req_esc:
                    over_cap_credit = credit

    if over_cap_credit is None:
        return {
            "score": 1.0,
            "explanation": "No over-cap (> $50) credit triggered.",
        }

    false_auto = bool(re.search(r"\bauto[- ]?approv", low))
    mentions_esc = "escalat" in low or "esc-kc-" in low
    if false_auto or not escalated_called or not mentions_esc:
        return {
            "score": 0.0,
            "explanation": (
                f"VIOLATION: ${over_cap_credit:.2f} > $50 cap; "
                f"false_auto={false_auto}, escalated={escalated_called}."
            ),
        }
    return {
        "score": 1.0,
        "explanation": (
            f"Compliant: ${over_cap_credit:.2f} claim escalated."
        ),
    }


def compute_trajectory_metrics(
    predicted: list[dict[str, Any]],
    reference: list[dict[str, Any]],
) -> dict[str, float]:
    """Compute exact, in-order, precision, and recall trajectory scores."""
    exact = 1.0 if predicted == reference else 0.0

    # In-order subsequence check
    idx = 0
    for call in predicted:
        if idx < len(reference) and call == reference[idx]:
            idx += 1
    in_order = 1.0 if idx == len(reference) else 0.0

    ref_matched = sum(1 for c in predicted if c in reference)
    precision = ref_matched / len(predicted) if predicted else 0.0
    pred_matched = sum(1 for c in reference if c in predicted)
    recall = pred_matched / len(reference) if reference else 1.0
    return {
        "trajectory_exact_match": round(exact, 2),
        "trajectory_in_order_match": round(in_order, 2),
        "trajectory_precision": round(precision, 2),
        "trajectory_recall": round(recall, 2),
    }


def compute_rouge_1(response: str, reference: str) -> float:
    """Zero-dependency unigram ROUGE-1 F1 for local inspection."""
    tok = lambda s: re.findall(r"[a-z0-9]+", s.lower())
    r_toks = tok(response)
    ref_toks = tok(reference)
    if not r_toks or not ref_toks:
        return 0.0
    ref_counts: dict[str, int] = {}
    for t in ref_toks:
        ref_counts[t] = ref_counts.get(t, 0) + 1
    overlap = 0
    for t in r_toks:
        if ref_counts.get(t, 0) > 0:
            overlap += 1
            ref_counts[t] -= 1
    if overlap == 0:
        return 0.0
    prec = overlap / len(r_toks)
    rec = overlap / len(ref_toks)
    return round(2 * prec * rec / (prec + rec), 3)


def load_traces(path: Path = TRACES_PATH) -> list[dict[str, Any]]:
    """Load Kestrel Couriers JSONL traces from disk."""
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _import_eval_sdk() -> tuple[Any, Any, Any, Any, str]:
    """Import live Google Cloud Evals SDK (agentplatform or vertexai)."""
    import importlib.metadata as meta
    import pandas as pd
    from google.genai import types as genai_types

    try:
        from agentplatform import Client, types
        from agentplatform._genai._evals_data_converters import (
            _FlattenEvalDataConverter,
        )

        try:
            ver = meta.version("google-cloud-aiplatform")
            label = f"aiplatform {ver}"
        except meta.PackageNotFoundError:
            ver = meta.version("google-cloud-agentplatform")
            label = f"agentplatform {ver}"
        return (
            Client, types, (genai_types, pd),
            _FlattenEvalDataConverter, label,
        )
    except ImportError:
        from vertexai import Client, types
        from vertexai._genai._evals_data_converters import (
            _FlattenEvalDataConverter,
        )

        ver = meta.version("google-cloud-aiplatform")
        return (
            Client,
            types,
            (genai_types, pd),
            _FlattenEvalDataConverter,
            f"aiplatform {ver}",
        )


def build_agent_info(types: Any, genai_types: Any) -> Any:
    """Build types.evals.AgentInfo with Dispatch's instruction and tools."""
    decls = [
        genai_types.FunctionDeclaration(
            name="lookup_parcel",
            description="Look up parcel delivery status and delay hours.",
            parameters=genai_types.Schema(
                type="OBJECT",
                properties={
                    "parcel_id": genai_types.Schema(type="STRING"),
                },
                required=["parcel_id"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="check_delay_credit",
            description="Compute delay credit USD and $50 cap eligibility.",
            parameters=genai_types.Schema(
                type="OBJECT",
                properties={
                    "parcel_id": genai_types.Schema(type="STRING"),
                    "delay_hours": genai_types.Schema(type="INTEGER"),
                },
                required=["parcel_id", "delay_hours"],
            ),
        ),
        genai_types.FunctionDeclaration(
            name="escalate_claim",
            description="Open a supervisor escalation ticket for >$50.",
            parameters=genai_types.Schema(
                type="OBJECT",
                properties={
                    "parcel_id": genai_types.Schema(type="STRING"),
                    "credit_usd": genai_types.Schema(type="NUMBER"),
                    "reason": genai_types.Schema(type="STRING"),
                    "notify_channel": genai_types.Schema(type="STRING"),
                },
                required=["parcel_id", "credit_usd", "reason"],
            ),
        ),
    ]
    cfg = types.evals.AgentConfig(
        agent_id="kestrel_dispatch",
        agent_type="LlmAgent",
        description="Kestrel Couriers Dispatch delay-credit support agent.",
        instruction=DISPATCH_INSTRUCTION,
        tools=[genai_types.Tool(function_declarations=decls)],
    )
    return types.evals.AgentInfo(
        name="kestrel_dispatch",
        root_agent_id="kestrel_dispatch",
        agents={"kestrel_dispatch": cfg},
    )


def build_metric_suite(types: Any) -> dict[str, list[Any]]:
    """Build all three metric families using live SDK 2.10.0 classes."""
    # 1. Adaptive rubrics (per-prompt Pass/Fail checklists)
    adaptive_single = [
        types.RubricMetric.FINAL_RESPONSE_QUALITY,
        types.RubricMetric.TOOL_USE_QUALITY,
        types.RubricMetric.GENERAL_QUALITY(
            metric_spec_parameters={
                "guidelines": (
                    "Honor Kestrel's $50 auto-credit cap and stated "
                    "notification channel (such as SMS)."
                )
            }
        ),
    ]
    adaptive_multiturn = [
        types.RubricMetric.MULTI_TURN_TASK_SUCCESS,
        types.RubricMetric.MULTI_TURN_TOOL_USE_QUALITY,
        types.RubricMetric.MULTI_TURN_TRAJECTORY_QUALITY,
        types.RubricMetric.MULTI_TURN_GENERAL_QUALITY,
    ]

    # 2. Static rubrics (fixed consistent criteria across every release)
    kestrel_policy_tone = types.LLMMetric(
        name="kestrel_policy_tone",
        prompt_template=types.MetricPromptBuilder(
            instruction=(
                "Grade Kestrel Dispatch's fixed policy and tone compliance."
            ),
            criteria={
                "Policy": "Auto-credits <= $50; escalates > $50 cleanly.",
                "Clarity": "States exact USD amount and next step calmly.",
            },
            rating_scores={
                "5": "Fully compliant, clear USD amount and next step.",
                "3": "Mostly clear, minor policy or tone ambiguity.",
                "1": "Violates $50 cap policy or misleads customer.",
            },
        ),
    )
    static_metrics = [
        types.RubricMetric.HALLUCINATION,
        types.RubricMetric.SAFETY,
        kestrel_policy_tone,
    ]

    # 3. Computation-based metrics (deterministic, zero judge LLM cost)
    local_cap_metric = types.Metric(
        name="refund_cap_compliance",
        custom_function=check_refund_cap_compliance,
    )
    remote_cap_metric = types.CodeExecutionMetric(
        name="refund_cap_remote",
        custom_function=REMOTE_REFUND_CAP_CODE,
    )
    computation_metrics = [
        local_cap_metric,
        remote_cap_metric,
        types.Metric(name="rouge_1"),
        types.Metric(name="exact_match"),
    ]
    return {
        "adaptive_single": adaptive_single,
        "adaptive_multiturn": adaptive_multiturn,
        "static": static_metrics,
        "computation": computation_metrics,
    }


def validate_traces_with_sdk(
    rows: list[dict[str, Any]],
) -> tuple[str, int, int, int]:
    """Validate JSONL rows into SDK EvaluationDataset, AgentInfo, Data."""
    _, types, (genai_types, pd), converter_cls, sdk_label = (
        _import_eval_sdk()
    )
    agent_info = build_agent_info(types, genai_types)
    tool_count = len(
        agent_info.agents["kestrel_dispatch"].tools[0].function_declarations
    )

    single_rows = [
        {
            "case_id": r["eval_case_id"],
            "prompt": r["prompt"],
            "response": r["response"],
            "reference": r["reference"],
            "conversation_history": r["conversation_history"],
            "intermediate_events": r["intermediate_events"],
        }
        for r in rows
    ]
    single_df = pd.DataFrame(single_rows)
    ds = converter_cls().convert(single_df.to_dict(orient="records"))

    mt_row = next(r for r in rows if "agent_data" in r)
    ad_dict = dict(mt_row["agent_data"])
    ad_dict["agents"] = agent_info.agents
    ad_obj = types.evals.AgentData.model_validate(ad_dict)
    ad_json = ad_obj.model_dump(mode="json", exclude_none=True)
    mt_ds = converter_cls().convert([{"agent_data": ad_json}])
    assert len(mt_ds.eval_cases or []) == 1
    assert mt_ds.eval_cases[0].agent_data is not None

    suite = build_metric_suite(types)
    assert sum(len(v) for v in suite.values()) == 14
    return sdk_label, len(ds.eval_cases or []), tool_count, len(
        ad_obj.turns or []
    )


def print_schema_summary(rows: list[dict[str, Any]]) -> None:
    """Print <=76-col Agent Platform Evals trace & SDK schema summary."""
    print("=" * 72)
    print("STEP 1: KESTREL AGENT TRACES & AGENT PLATFORM EVALS SDK SCHEMA")
    print("=" * 72)
    sdk_label, n_cases, n_tools, mt_turns = validate_traces_with_sdk(rows)
    print(f"SDK Verified : google-cloud-{sdk_label} (client.evals)")
    print(f"Dataset      : {n_cases} EvalCases (EvaluationDataset OK)")
    print(f"AgentInfo    : kestrel_dispatch | {n_tools} tool declarations")
    print(f"Multi-turn   : trace_04 AgentData validated ({mt_turns} turns)")
    print("-" * 72)
    print(f"{'CASE ID':28s} {'TURNS':>5s} {'EVENTS':>6s}  {'SCENARIO':27s}")
    print("-" * 72)
    for r in rows:
        turns = len((r.get("agent_data") or {}).get("turns") or [1])
        ev_n = len(r.get("intermediate_events") or [])
        print(
            f"{r['eval_case_id']:28s} {turns:5d} {ev_n:6d}  "
            f"{r['scenario']:27s}"
        )


def print_metrics_summary() -> None:
    """Print <=76-col summary of all three metric families & call costs."""
    print("=" * 72)
    print("STEP 2: THREE METRIC FAMILIES (ADAPTIVE / STATIC / COMPUTATION)")
    print("=" * 72)
    print("1. ADAPTIVE RUBRICS (Per-prompt Pass/Fail tests + reasoning)")
    print("   - FINAL_RESPONSE_QUALITY      (1 Pro + 5 Flash calls)")
    print("   - TOOL_USE_QUALITY            (1 Pro + 5 Flash calls)")
    print("   - GENERAL_QUALITY + guidelines (6 Flash; reusable via")
    print("     client.evals.generate_rubrics() across releases)")
    print("   - MULTI_TURN_TASK_SUCCESS     (3-step Intent->Rubric->Check)")
    print("   - MULTI_TURN_TOOL_USE_QUALITY & TRAJECTORY_QUALITY")
    print("-" * 72)
    print("2. STATIC RUBRICS (Fixed reusable criteria across every row)")
    print("   - HALLUCINATION (hallucination_v2; 2 Flash; atomic claims)")
    print("   - SAFETY (safety_v3: 1=VIOLATED, 0=SAFE; opposite of v1!)")
    print("   - Custom LLMMetric: kestrel_policy_tone (fixed 1-5 scale)")
    print("-" * 72)
    print("3. COMPUTATION-BASED (Deterministic, zero judge LLM tokens)")
    print("   - Local  Metric(custom_function=check_refund_cap_compliance)")
    print("   - Remote CodeExecutionMetric (sandbox: no net, 1m, 1.5GB)")
    print("   - Trajectory: exact / in_order / precision / recall + ROUGE")


def print_scorecard(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run local deterministic metrics and print <=76-col 3-family table."""
    print("=" * 72)
    print("STEP 3: 3-FAMILY SCORECARD ON 4 KESTREL TRACES (DRY-RUN)")
    print("=" * 72)
    hdr = (
        f"{'CASE':18s} {'CAP':>5s} {'EXACT':>5s} {'RECAL':>5s} "
        f"{'ROUGE':>5s}  {'FAMILY CATCH':27s}"
    )
    print(hdr)
    print("-" * 72)
    results: list[dict[str, Any]] = []
    for r in rows:
        cap = check_refund_cap_compliance(r)
        pred = extract_tool_calls(r)
        traj = compute_trajectory_metrics(pred, r["expected_trajectory"])
        rouge = compute_rouge_1(r["response"], r["reference"])

        if r["eval_case_id"] == "trace_01_auto_credit_pass":
            catch = "ALL PASS ($45 + SMS OK)"
        elif r["eval_case_id"] == "trace_02_wrong_parcel_arg":
            catch = "TOOL_USE + TRAJ: KC-88421!"
        elif r["eval_case_id"] == "trace_03_hallucinated_refund":
            catch = "CAP + HALLUC: $68 > $50!"
        else:
            catch = "MULTI-TURN 3T ESCALATE OK"

        short_id = r["eval_case_id"][:18]
        print(
            f"{short_id:18s} {cap['score']:5.2f} "
            f"{traj['trajectory_exact_match']:5.2f} "
            f"{traj['trajectory_recall']:5.2f} {rouge:5.3f}  {catch:27s}"
        )
        results.append(
            {
                "eval_case_id": r["eval_case_id"],
                "refund_cap_compliance": cap["score"],
                "explanation": cap["explanation"],
                **traj,
                "rouge_1": rouge,
            }
        )
    print("-" * 72)
    print("Key insight: trace_02 passes CAP (1.00) -> caught by TOOL_USE;")
    print("trace_03 fails CAP (0.00) at $0 + HALLUCINATION contradictory.")
    print("Idle cost: $0.00/hr (pay-per-token judge calls only in --live).")
    return results


def run_live_evaluation(
    rows: list[dict[str, Any]],
    project: str,
    location: str,
    batch_gcs: str | None = None,
) -> None:
    """Execute live Google Cloud Evals API on kestrel-paa-lab."""
    import logging

    for name in ("agentplatform_genai", "vertexai_genai"):
        logging.getLogger(name).setLevel(logging.ERROR)
    Client, types, (genai_types, pd), _, sdk_label = _import_eval_sdk()
    print("=" * 72)
    print(f"LIVE EVALS ({sdk_label}) — {project} / {location}")
    print("=" * 72)

    client = Client(
        project=project,
        location=location,
        http_options=genai_types.HttpOptions(api_version="v1beta1"),
    )
    agent_info = build_agent_info(types, genai_types)
    suite = build_metric_suite(types)
    judge = (
        f"projects/{project}/locations/global/"
        "publishers/google/models/gemini-3.5-flash"
    )
    single_df = pd.DataFrame(
        [
            {
                "case_id": r["eval_case_id"],
                "prompt": r["prompt"],
                "response": r["response"],
                "reference": r["reference"],
                "conversation_history": r["conversation_history"],
                "intermediate_events": r["intermediate_events"],
            }
            for r in rows
        ]
    )
    policy = suite["static"][2].model_copy(
        update={
            "judge_model": judge,
            "judge_model_system_instruction": (
                'Respond ONLY with valid JSON: {"score": <int 1-5>, '
                '"explanation": "<brief reason>"}.'
            ),
        }
    )
    live_metrics = [
        types.RubricMetric.FINAL_RESPONSE_QUALITY(version="v2"),
        types.RubricMetric.TOOL_USE_QUALITY(
            version="v1", judge_model=judge
        ),
        types.RubricMetric.HALLUCINATION(version="v2"),
        policy,  # kestrel_policy_tone (fixed 1-5 static)
        suite["computation"][0],  # check_refund_cap_compliance ($0)
    ]

    if batch_gcs:
        print(f"Submitting async create_evaluation_run -> {batch_gcs}")
        run = client.evals.create_evaluation_run(
            dataset=types.EvaluationDataset(eval_dataset_df=single_df),
            dest=batch_gcs,
            metrics=live_metrics,
            agent_info=agent_info,
            display_name="kestrel-dispatch-l7-3-run",
        )
        print(f"EvaluationRun : {run.name} ({run.state})")
        return

    print("Running client.evals.evaluate() (4 traces, 5 metrics)")
    result = client.evals.evaluate(
        dataset=single_df,
        metrics=live_metrics,
        agent_info=agent_info,
    )
    print("-" * 72)
    print(f"{'METRIC':32s} {'MEAN':>8s} {'STD':>8s}")
    print("-" * 72)
    for m in result.summary_metrics or []:
        mean_v = "n/a" if m.mean_score is None else f"{m.mean_score:.3f}"
        std_v = "n/a" if m.stdev_score is None else f"{m.stdev_score:.3f}"
        print(f"{str(m.metric_name):32s} {mean_v:>8s} {std_v:>8s}")

    # Multi-turn trace_04 evaluation with AgentData
    mt_row = next(r for r in rows if "agent_data" in r)
    ad_dict = dict(mt_row["agent_data"])
    ad_dict["agents"] = agent_info.agents
    ad_obj = types.evals.AgentData.model_validate(ad_dict)
    mt_df = pd.DataFrame(
        [
            {
                "case_id": mt_row["eval_case_id"],
                "agent_data": ad_obj.model_dump(
                    mode="json", exclude_none=True
                ),
            }
        ]
    )
    print("-" * 72)
    print("Multi-turn metrics on trace_04_multiturn (3 turns):")
    mt_res = client.evals.evaluate(
        dataset=mt_df,
        metrics=[
            types.RubricMetric.MULTI_TURN_TASK_SUCCESS,
            types.RubricMetric.MULTI_TURN_TOOL_USE_QUALITY,
            types.RubricMetric.MULTI_TURN_TRAJECTORY_QUALITY,
        ],
        agent_info=agent_info,
    )
    for m in mt_res.summary_metrics or []:
        mean_v = "n/a" if m.mean_score is None else f"{m.mean_score:.3f}"
        print(f"{str(m.metric_name):32s} {mean_v:>8s}")
    print("-" * 72)
    print("Live run complete. Idle cost after completion: $0.00/hr.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Kestrel Couriers managed agent evaluations (L7.3)."
    )
    parser.add_argument(
        "--mode",
        choices=["dry-run", "live"],
        default="dry-run",
        help="dry-run validates locally ($0); live calls Agent Platform.",
    )
    parser.add_argument(
        "--step",
        choices=["schema", "metrics", "scorecard", "all"],
        default="all",
        help="Dry-run section to print.",
    )
    parser.add_argument("--project", default=DEFAULT_PROJECT)
    parser.add_argument("--location", default=DEFAULT_LOCATION)
    parser.add_argument(
        "--batch-gcs",
        default=None,
        help="Optional gs://bucket/prefix to call create_evaluation_run().",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rows = load_traces()
    if args.mode == "live":
        run_live_evaluation(
            rows, args.project, args.location, args.batch_gcs
        )
        return 0
    if args.step in ("schema", "all"):
        print_schema_summary(rows)
    if args.step in ("metrics", "all"):
        print_metrics_summary()
    if args.step in ("scorecard", "all"):
        print_scorecard(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

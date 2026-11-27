#!/usr/bin/env python3
"""Offline ADK 2.15.1 criteria proof for Kestrel Dispatch (Lesson 7.2).

Demonstrates ADK's real TrajectoryEvaluator (EXACT / IN_ORDER / ANY_ORDER),
RougeEvaluator (response_match_score paraphrase drop), and always-on
INFORMATIONAL efficiency metrics without spending LLM tokens.
"""

from __future__ import annotations

from pathlib import Path

from google.adk.evaluation.eval_case import IntermediateData
from google.adk.evaluation.eval_case import Invocation
from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_config import get_eval_metrics_from_config
from google.adk.evaluation.eval_metrics import EvalMetric
from google.adk.evaluation.eval_metrics import PrebuiltMetrics
from google.adk.evaluation.eval_metrics import ToolTrajectoryCriterion
from google.adk.evaluation.eval_set import EvalSet
from google.adk.evaluation.final_response_match_v1 import RougeEvaluator
from google.adk.evaluation.trajectory_evaluator import TrajectoryEvaluator
from google.genai import types as genai_types

ROOT = Path(__file__).resolve().parent


def make_inv(
    prompt: str,
    response: str,
    tools: list[tuple[str, dict[str, object]]],
) -> Invocation:
    """Create a real ADK Invocation object."""
    return Invocation(
        user_content=genai_types.Content(
            role="user", parts=[genai_types.Part(text=prompt)]
        ),
        final_response=genai_types.Content(
            role="model", parts=[genai_types.Part(text=response)]
        ),
        intermediate_data=IntermediateData(
            tool_uses=[
                genai_types.FunctionCall(name=n, args=a) for n, a in tools
            ],
            intermediate_responses=[],
        ),
    )


def score_trajectory(
    match_type: ToolTrajectoryCriterion.MatchType,
    actual: list[tuple[str, dict[str, object]]],
    expected: list[tuple[str, dict[str, object]]],
) -> tuple[float, str]:
    """Evaluate actual vs expected tool calls with TrajectoryEvaluator."""
    metric = EvalMetric(
        metric_name=PrebuiltMetrics.TOOL_TRAJECTORY_AVG_SCORE.value,
        threshold=1.0,
        criterion=ToolTrajectoryCriterion(
            threshold=1.0, match_type=match_type
        ),
    )
    res = TrajectoryEvaluator(eval_metric=metric).evaluate_invocations(
        [make_inv("q", "a", actual)], [make_inv("q", "a", expected)]
    )
    return float(res.overall_score or 0.0), res.overall_eval_status.name


def main() -> None:
    unit = EvalSet.model_validate_json(
        (ROOT / "evals/parcel_delay.test.json").read_text()
    )
    suite = EvalSet.model_validate_json(
        (ROOT / "evals/kestrel_suite.evalset.json").read_text()
    )
    cfg = EvalConfig.model_validate_json(
        (ROOT / "evals/test_config.json").read_text()
    )
    metrics = get_eval_metrics_from_config(cfg)

    print("=== 1. ADK 2.15.1 Schema & Config Validation ===")
    print(f"Unit file  : {unit.eval_set_id} ({len(unit.eval_cases)} case)")
    n_cases = len(suite.eval_cases)
    print(f"Evalset    : {suite.eval_set_id} ({n_cases} cases)")
    print(f"Configured : {len(cfg.criteria)} pass/fail criteria")
    print(f"Total list : {len(metrics)} (+4 INFORMATIONAL efficiency)")
    print()

    print("=== 2. tool_trajectory_avg_score: MatchType Comparison ===")
    credit_args = {"tracking_id": "KC-88412", "delay_hours": 26}
    exp_seq = [
        ("lookup_parcel", {"tracking_id": "KC-88412"}),
        ("check_delay_credit", credit_args),
    ]
    act_retry = [
        ("lookup_parcel", {"tracking_id": "KC-88412"}),
        ("lookup_parcel", {"tracking_id": "KC-88412"}),
        ("check_delay_credit", credit_args),
    ]
    for mt in (
        ToolTrajectoryCriterion.MatchType.EXACT,
        ToolTrajectoryCriterion.MatchType.IN_ORDER,
        ToolTrajectoryCriterion.MatchType.ANY_ORDER,
    ):
        sc, st = score_trajectory(mt, act_retry, exp_seq)
        print(f"  Extra retry lookup  | {mt.name:<9} -> {sc:.2f} [{st}]")

    exp_par = [
        ("lookup_parcel", {"tracking_id": "KC-88412"}),
        ("lookup_parcel", {"tracking_id": "KC-77204"}),
    ]
    act_swap = list(reversed(exp_par))
    for mt in (
        ToolTrajectoryCriterion.MatchType.EXACT,
        ToolTrajectoryCriterion.MatchType.IN_ORDER,
        ToolTrajectoryCriterion.MatchType.ANY_ORDER,
    ):
        sc, st = score_trajectory(mt, act_swap, exp_par)
        print(f"  Swapped 2 lookups   | {mt.name:<9} -> {sc:.2f} [{st}]")
    print()

    print("=== 3. response_match_score (ROUGE-1) Paraphrase Trap ===")
    ref = (
        "Parcel KC-88412 is delayed by 26 hours and qualifies for "
        "an automatic $45.00 delay credit."
    )
    para = (
        "Good news: shipment KC-88412 arrived 26 hours late, so "
        "we approved your $45.00 compensation right away."
    )
    r_metric = EvalMetric(
        metric_name=PrebuiltMetrics.RESPONSE_MATCH_SCORE.value,
        threshold=0.8,
    )
    r_res = RougeEvaluator(r_metric).evaluate_invocations(
        [make_inv("Check KC-88412", para, [])],
        [make_inv("Check KC-88412", ref, [])],
    )
    print(f"  Reference : {ref[:62]}...")
    print(f"  Paraphrase: {para[:62]}...")
    print(
        f"  ROUGE-1   : {r_res.overall_score:.3f} vs 0.800 "
        f"[{r_res.overall_eval_status.name}]"
    )
    print("  Fix       : Pair final_response_match_v2 or rubrics!")


if __name__ == "__main__":
    main()

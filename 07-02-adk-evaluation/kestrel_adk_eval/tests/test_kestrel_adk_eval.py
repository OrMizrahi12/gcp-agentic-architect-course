"""Pytest suite for Kestrel Couriers ADK 2.15.1 evaluation assets.

Runs deterministic offline checks by default (schemas, TrajectoryEvaluator
EXACT / IN_ORDER / ANY_ORDER, ROUGE-1 paraphrase trap, efficiency metrics).
Set RUN_LIVE_ADK_EVAL=1 to also run live AgentEvaluator.evaluate(...) tests.
"""

from __future__ import annotations

import os
from pathlib import Path
import sys

from google.adk.evaluation.agent_evaluator import AgentEvaluator
from google.adk.evaluation.eval_case import IntermediateData
from google.adk.evaluation.eval_case import Invocation
from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_config import get_eval_metrics_from_config
from google.adk.evaluation.eval_metrics import EvalMetric
from google.adk.evaluation.eval_metrics import EvalStatus
from google.adk.evaluation.eval_metrics import PrebuiltMetrics
from google.adk.evaluation.eval_metrics import ToolTrajectoryCriterion
from google.adk.evaluation.eval_set import EvalSet
from google.adk.evaluation.final_response_match_v1 import RougeEvaluator
from google.adk.evaluation.metric_evaluator_registry import (
    DEFAULT_METRIC_EVALUATOR_REGISTRY,
)
from google.adk.evaluation.trajectory_evaluator import TrajectoryEvaluator
from google.genai import types as genai_types
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from kestrel_dispatch.agent import check_delay_credit  # noqa: E402
from kestrel_dispatch.agent import escalate_claim  # noqa: E402
from kestrel_dispatch.agent import lookup_parcel  # noqa: E402
from kestrel_dispatch.agent import root_agent  # noqa: E402

EVALS_DIR = PROJECT_ROOT / "evals"
UNIT_TEST_FILE = EVALS_DIR / "parcel_delay.test.json"
SUITE_EVALSET_FILE = EVALS_DIR / "kestrel_suite.evalset.json"
TEST_CONFIG_FILE = EVALS_DIR / "test_config.json"


def _make_invocation(
    prompt: str,
    response: str,
    tool_calls: list[tuple[str, dict[str, object]]],
) -> Invocation:
    """Build a valid ADK Invocation for offline evaluator tests."""
    return Invocation(
        user_content=genai_types.Content(
            role="user",
            parts=[genai_types.Part(text=prompt)],
        ),
        final_response=genai_types.Content(
            role="model",
            parts=[genai_types.Part(text=response)],
        ),
        intermediate_data=IntermediateData(
            tool_uses=[
                genai_types.FunctionCall(name=name, args=args)
                for name, args in tool_calls
            ],
            intermediate_responses=[],
        ),
    )


def _trajectory_eval(
    match_type: ToolTrajectoryCriterion.MatchType,
    actual_tools: list[tuple[str, dict[str, object]]],
    expected_tools: list[tuple[str, dict[str, object]]],
):
    """Run ADK TrajectoryEvaluator with the chosen MatchType."""
    metric = EvalMetric(
        metric_name=PrebuiltMetrics.TOOL_TRAJECTORY_AVG_SCORE.value,
        threshold=1.0,
        criterion=ToolTrajectoryCriterion(
            threshold=1.0,
            match_type=match_type,
        ),
    )
    evaluator = TrajectoryEvaluator(eval_metric=metric)
    actual = [_make_invocation("Check parcel.", "Done.", actual_tools)]
    expected = [_make_invocation("Check parcel.", "Done.", expected_tools)]
    return evaluator.evaluate_invocations(actual, expected)


def test_agent_tools_and_definition() -> None:
    """Verify Kestrel Dispatch agent config and deterministic tools."""
    assert root_agent.name == "kestrel_dispatch"
    assert root_agent.model == "gemini-3.8-flash"
    assert len(root_agent.tools) == 3

    p1 = lookup_parcel("KC-88412")
    assert p1["found"] is True and p1["delay_hours"] == 26
    c1 = check_delay_credit("KC-88412", 26)
    assert c1["credit_usd"] == 45.0
    assert c1["requires_escalation"] is False

    c2 = check_delay_credit("KC-77204", 48)
    assert c2["credit_usd"] == 68.0
    assert c2["requires_escalation"] is True
    esc = escalate_claim("KC-77204", 68.0, "OVER_CAP")
    assert esc["ticket_id"] == "ESC-KC-77204"


def test_pydantic_evalset_and_test_file_schemas() -> None:
    """Validate *.test.json and *.evalset.json against ADK EvalSet."""
    unit_set = EvalSet.model_validate_json(UNIT_TEST_FILE.read_text())
    assert unit_set.eval_set_id == "parcel_delay_unit_test"
    assert len(unit_set.eval_cases) == 1

    suite = EvalSet.model_validate_json(SUITE_EVALSET_FILE.read_text())
    assert suite.eval_set_id == "kestrel_dispatch_suite"
    assert len(suite.eval_cases) == 4
    ids = [c.eval_id for c in suite.eval_cases]
    assert ids == [
        "case_01_auto_credit_kc88412",
        "case_02_escalate_kc77204",
        "case_03_unknown_tracking_id",
        "case_04_out_of_domain_refusal",
    ]
    ood_case = suite.eval_cases[3]
    assert ood_case.conversation is not None
    assert ood_case.conversation[0].intermediate_data.tool_uses == []


def test_eval_config_and_informational_efficiency_metrics() -> None:
    """Validate test_config.json, evaluators, and efficiency metrics."""
    cfg = EvalConfig.model_validate_json(TEST_CONFIG_FILE.read_text())
    discovered = AgentEvaluator.find_config_for_test_file(
        str(UNIT_TEST_FILE)
    )
    assert set(cfg.criteria.keys()) == set(discovered.criteria.keys())

    metrics = get_eval_metrics_from_config(cfg)
    names = [m.metric_name for m in metrics]
    for expected_name in (
        "tool_trajectory_avg_score",
        "response_match_score",
        "final_response_match_v2",
        "rubric_based_final_response_quality_v1",
        "tool_call_count_v1",
        "inference_call_count_v1",
        "token_usage_v1",
        "invocation_duration_v1",
    ):
        assert expected_name in names

    # Instantiate every configured evaluator to verify criterion schemas.
    for metric in metrics:
        ev = DEFAULT_METRIC_EVALUATOR_REGISTRY.get_evaluator(metric)
        assert ev is not None

    # Trap proof: setting a threshold on an efficiency metric fails fast.
    bad_cfg = EvalConfig(criteria={"token_usage_v1": 500.0})
    bad_metric = get_eval_metrics_from_config(bad_cfg)[0]
    with pytest.raises(ValueError):
        DEFAULT_METRIC_EVALUATOR_REGISTRY.get_evaluator(bad_metric)


def test_trajectory_exact_vs_in_order_with_extra_retry() -> None:
    """EXACT fails on a harmless retry; IN_ORDER preserves sequence."""
    credit_args = {"tracking_id": "KC-88412", "delay_hours": 26}
    expected = [
        ("lookup_parcel", {"tracking_id": "KC-88412"}),
        ("check_delay_credit", credit_args),
    ]
    actual_with_retry = [
        ("lookup_parcel", {"tracking_id": "KC-88412"}),
        ("lookup_parcel", {"tracking_id": "KC-88412"}),
        ("check_delay_credit", credit_args),
    ]

    exact_res = _trajectory_eval(
        ToolTrajectoryCriterion.MatchType.EXACT,
        actual_with_retry,
        expected,
    )
    in_order_res = _trajectory_eval(
        ToolTrajectoryCriterion.MatchType.IN_ORDER,
        actual_with_retry,
        expected,
    )

    assert exact_res.overall_score == 0.0
    assert exact_res.overall_eval_status == EvalStatus.FAILED
    assert in_order_res.overall_score == 1.0
    assert in_order_res.overall_eval_status == EvalStatus.PASSED


def test_trajectory_in_order_vs_any_order_parallel_lookups() -> None:
    """IN_ORDER fails when independent lookups swap; ANY_ORDER passes."""
    expected = [
        ("lookup_parcel", {"tracking_id": "KC-88412"}),
        ("lookup_parcel", {"tracking_id": "KC-77204"}),
    ]
    actual_swapped = [
        ("lookup_parcel", {"tracking_id": "KC-77204"}),
        ("lookup_parcel", {"tracking_id": "KC-88412"}),
    ]

    in_order_res = _trajectory_eval(
        ToolTrajectoryCriterion.MatchType.IN_ORDER,
        actual_swapped,
        expected,
    )
    any_order_res = _trajectory_eval(
        ToolTrajectoryCriterion.MatchType.ANY_ORDER,
        actual_swapped,
        expected,
    )

    assert in_order_res.overall_score == 0.0
    assert in_order_res.overall_eval_status == EvalStatus.FAILED
    assert any_order_res.overall_score == 1.0
    assert any_order_res.overall_eval_status == EvalStatus.PASSED


def test_exact_catches_stray_tool_call_on_ood_refusal() -> None:
    """EXACT catches an unexpected tool call when expected list is []."""
    stray = [("lookup_parcel", {"tracking_id": "KC-88412"})]
    exact_res = _trajectory_eval(
        ToolTrajectoryCriterion.MatchType.EXACT, stray, []
    )
    in_order_res = _trajectory_eval(
        ToolTrajectoryCriterion.MatchType.IN_ORDER, stray, []
    )
    assert exact_res.overall_score == 0.0
    assert exact_res.overall_eval_status == EvalStatus.FAILED
    # Note: IN_ORDER allows extra calls when expected is empty!
    assert in_order_res.overall_score == 1.0


def test_rouge1_paraphrase_trap_fails_default_threshold() -> None:
    """Valid paraphrase scores below default ROUGE-1 0.8 threshold."""
    reference = (
        "Parcel KC-88412 is delayed by 26 hours and qualifies for "
        "an automatic $45.00 delay credit."
    )
    valid_paraphrase = (
        "Good news: shipment KC-88412 arrived 26 hours late, so "
        "we approved your $45.00 compensation right away."
    )
    metric = EvalMetric(
        metric_name=PrebuiltMetrics.RESPONSE_MATCH_SCORE.value,
        threshold=0.8,
    )
    evaluator = RougeEvaluator(metric)
    actual_inv = _make_invocation("Check KC-88412.", valid_paraphrase, [])
    expected_inv = _make_invocation("Check KC-88412.", reference, [])
    result = evaluator.evaluate_invocations(
        actual_invocations=[actual_inv],
        expected_invocations=[expected_inv],
    )

    assert result.overall_score is not None
    assert result.overall_score < 0.50
    assert result.overall_eval_status == EvalStatus.FAILED


@pytest.mark.live_eval
@pytest.mark.asyncio
async def test_live_kestrel_unit_file_with_agent_evaluator() -> None:
    """Run live ADK AgentEvaluator.evaluate on parcel_delay.test.json."""
    if os.environ.get("RUN_LIVE_ADK_EVAL") != "1":
        pytest.skip("Set RUN_LIVE_ADK_EVAL=1 to execute live LLM eval.")
    await AgentEvaluator.evaluate(
        agent_module="kestrel_dispatch",
        eval_dataset_file_path_or_dir=str(UNIT_TEST_FILE),
        num_runs=2,
        print_detailed_results=True,
    )

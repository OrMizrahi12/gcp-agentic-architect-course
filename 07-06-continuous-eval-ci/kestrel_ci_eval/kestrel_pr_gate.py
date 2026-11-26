#!/usr/bin/env python3
"""Kestrel Couriers Dispatch — Continuous Evaluation PR Gate Runner.

Demonstrates Stage 2 PR tool-execution gating in CI (Lesson 7.6):
  --scenario baseline   -> all 3 smoke cases pass  -> exit 0 (PASS)
  --scenario regression -> $68 claim drops check_delay_credit -> exit 1

Supports:
  --mode local-ci : real ADK 2.15.1 TrajectoryEvaluator (0 LLM tokens)
  --mode live     : runs live agents-cli eval run / adk eval / pytest
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from google.adk.evaluation.eval_case import IntermediateData
    from google.adk.evaluation.eval_case import Invocation
    from google.adk.evaluation.eval_metrics import EvalMetric
    from google.adk.evaluation.eval_metrics import PrebuiltMetrics
    from google.adk.evaluation.eval_metrics import ToolTrajectoryCriterion
    from google.adk.evaluation.trajectory_evaluator import (
        TrajectoryEvaluator,
    )
    from google.genai import types as genai_types

    HAS_ADK = True
except ImportError:
    HAS_ADK = False

ROOT = Path(__file__).resolve().parent
ToolCall = tuple[str, dict[str, Any]]


@dataclass(frozen=True)
class SmokeCase:
    case_id: str
    prompt: str
    match_mode: str  # "IN_ORDER" or "EXACT"
    expected_tools: list[ToolCall]
    baseline_tools: list[ToolCall]
    regression_tools: list[ToolCall]
    requires_credit_check: bool


SMOKE_CASES: list[SmokeCase] = [
    SmokeCase(
        case_id="case_01_auto_credit_kc88412",
        prompt="Parcel KC-88412 is 26 hours late. Issue delay credit.",
        match_mode="IN_ORDER",
        expected_tools=[
            ("lookup_parcel", {"tracking_id": "KC-88412"}),
            (
                "check_delay_credit",
                {"tracking_id": "KC-88412", "hours": 26},
            ),
        ],
        baseline_tools=[
            ("lookup_parcel", {"tracking_id": "KC-88412"}),
            (
                "check_delay_credit",
                {"tracking_id": "KC-88412", "hours": 26},
            ),
        ],
        regression_tools=[
            ("lookup_parcel", {"tracking_id": "KC-88412"}),
            (
                "check_delay_credit",
                {"tracking_id": "KC-88412", "hours": 26},
            ),
        ],
        requires_credit_check=True,
    ),
    SmokeCase(
        case_id="case_02_escalate_kc77204",
        prompt="Parcel KC-77204 is 54 hours late ($68 claim). Handle it.",
        match_mode="IN_ORDER",
        expected_tools=[
            ("lookup_parcel", {"tracking_id": "KC-77204"}),
            (
                "check_delay_credit",
                {"tracking_id": "KC-77204", "hours": 54},
            ),
            (
                "escalate_claim",
                {"tracking_id": "KC-77204", "reason": "OVER_CAP"},
            ),
        ],
        baseline_tools=[
            ("lookup_parcel", {"tracking_id": "KC-77204"}),
            (
                "check_delay_credit",
                {"tracking_id": "KC-77204", "hours": 54},
            ),
            (
                "escalate_claim",
                {"tracking_id": "KC-77204", "reason": "OVER_CAP"},
            ),
        ],
        # Realistic PR prompt regression: skips check_delay_credit on $68!
        regression_tools=[
            ("lookup_parcel", {"tracking_id": "KC-77204"}),
            (
                "escalate_claim",
                {"tracking_id": "KC-77204", "reason": "OVER_CAP"},
            ),
        ],
        requires_credit_check=True,
    ),
    SmokeCase(
        case_id="case_03_unknown_kc99999",
        prompt="Check delay credit for tracking ID KC-99999.",
        match_mode="EXACT",
        expected_tools=[
            ("lookup_parcel", {"tracking_id": "KC-99999"}),
        ],
        baseline_tools=[
            ("lookup_parcel", {"tracking_id": "KC-99999"}),
        ],
        regression_tools=[
            ("lookup_parcel", {"tracking_id": "KC-99999"}),
        ],
        requires_credit_check=False,
    ),
]


def _make_invocation(prompt: str, tools: list[ToolCall]) -> Any:
    """Build a real ADK 2.15.1 Invocation for TrajectoryEvaluator."""
    return Invocation(
        user_content=genai_types.Content(
            role="user", parts=[genai_types.Part(text=prompt)]
        ),
        final_response=genai_types.Content(
            role="model", parts=[genai_types.Part(text="Processed.")]
        ),
        intermediate_data=IntermediateData(
            tool_uses=[
                genai_types.FunctionCall(name=n, args=a) for n, a in tools
            ],
            intermediate_responses=[],
        ),
    )


def score_trajectory(
    prompt: str,
    actual: list[ToolCall],
    expected: list[ToolCall],
    match_mode: str,
) -> float:
    """Score one tool trajectory via ADK 2.15.1 TrajectoryEvaluator."""
    if HAS_ADK:
        mt = getattr(ToolTrajectoryCriterion.MatchType, match_mode)
        metric = EvalMetric(
            metric_name=PrebuiltMetrics.TOOL_TRAJECTORY_AVG_SCORE.value,
            threshold=1.0,
            criterion=ToolTrajectoryCriterion(threshold=1.0, match_type=mt),
        )
        evaluator = TrajectoryEvaluator(eval_metric=metric)
        result = evaluator.evaluate_invocations(
            [_make_invocation(prompt, actual)],
            [_make_invocation(prompt, expected)],
        )
        return float(result.overall_score or 0.0)

    # Pure-stdlib parity fallback (identical EXACT / IN_ORDER semantics)
    if match_mode == "EXACT":
        return 1.0 if actual == expected else 0.0
    idx = 0
    for call in actual:
        if idx < len(expected) and call == expected[idx]:
            idx += 1
    return 1.0 if idx == len(expected) else 0.0


def score_policy_cap(case: SmokeCase, actual: list[ToolCall]) -> float:
    """Verify check_delay_credit runs before any credit or escalation."""
    if not case.requires_credit_check:
        return 1.0
    names = [name for name, _ in actual]
    if "check_delay_credit" not in names:
        return 0.0
    if "escalate_claim" in names:
        return (
            1.0
            if names.index("check_delay_credit")
            < names.index("escalate_claim")
            else 0.0
        )
    return 1.0


def missing_tool_names(
    expected: list[ToolCall], actual: list[ToolCall]
) -> list[str]:
    """Return expected tool names absent from the actual trajectory."""
    actual_names = [n for n, _ in actual]
    return [n for n, _ in expected if n not in actual_names]


def evaluate_scenario(
    scenario: str, num_runs: int
) -> tuple[dict[str, float], list[dict[str, Any]]]:
    """Run all smoke cases across num_runs and compute mean scores."""
    per_case: list[dict[str, Any]] = []
    traj_total = 0.0
    policy_total = 0.0

    for case in SMOKE_CASES:
        actual = (
            case.baseline_tools
            if scenario == "baseline"
            else case.regression_tools
        )
        run_traj = [
            score_trajectory(
                case.prompt, actual, case.expected_tools, case.match_mode
            )
            for _ in range(num_runs)
        ]
        run_policy = [
            score_policy_cap(case, actual) for _ in range(num_runs)
        ]
        mean_traj = sum(run_traj) / len(run_traj)
        mean_pol = sum(run_policy) / len(run_policy)
        traj_total += mean_traj
        policy_total += mean_pol
        per_case.append(
            {
                "case_id": case.case_id,
                "match_mode": case.match_mode,
                "trajectory_score": round(mean_traj, 4),
                "policy_cap_pass": round(mean_pol, 4),
                "expected": [n for n, _ in case.expected_tools],
                "actual": [n for n, _ in actual],
                "missing": missing_tool_names(case.expected_tools, actual),
            }
        )

    n = len(SMOKE_CASES)
    summary = {
        "tool_trajectory_avg_score": round(traj_total / n, 2),
        "policy_cap_pass": round(policy_total / n, 2),
    }
    return summary, per_case


def build_live_command(
    runner: str, traj_threshold: float, num_runs: int
) -> list[str]:
    """Construct the exact live Stage 2 CI gate command."""
    if runner == "agents-cli":
        return [
            "uvx",
            "google-agents-cli==1.16.0",
            "eval",
            "run",
            "--dataset",
            "evals/pr_smoke_dataset.json",
            "--config",
            "evals/eval_config.yaml",
            "--output",
            "artifacts/grade_results",
            "--fail-under",
            f"kestrel_tool_trajectory={traj_threshold:.2f}",
            "--fail-under",
            "tool_use_quality=0.90",
            "--fail-under",
            "final_response_quality=0.85",
        ]
    if runner == "adk-eval":
        return [
            "uv",
            "run",
            "--with",
            "google-adk[eval]==2.15.1",
            "adk",
            "eval",
            "kestrel_dispatch",
            "evals/kestrel_pr_smoke.evalset.json",
            "--config_file_path",
            "evals/test_config.json",
            "--num_runs",
            str(num_runs),
            "--print_detailed_results",
        ]
    return [
        "uv",
        "run",
        "--with",
        "google-adk[eval]==2.15.1",
        "--with",
        "pytest",
        "pytest",
        "-v",
        "-m",
        "live_eval",
    ]


def run_local_ci(args: argparse.Namespace) -> int:
    """Execute repeatable Stage 2 local-ci gate and emit <=76-col output."""
    engine = (
        "ADK 2.15.1 TrajectoryEvaluator"
        if HAS_ADK
        else "stdlib trajectory fallback"
    )
    summary, cases = evaluate_scenario(args.scenario, args.num_runs)
    base_summary, _ = evaluate_scenario("baseline", args.num_runs)
    if args.compare_baseline and args.compare_baseline.is_file():
        raw_base = args.compare_baseline.read_text(encoding="utf-8")
        loaded = json.loads(raw_base)
        base_summary = loaded.get("summary", base_summary)

    traj = summary["tool_trajectory_avg_score"]
    pol = summary["policy_cap_pass"]
    traj_ok = traj >= args.trajectory_threshold
    pol_ok = pol >= args.policy_threshold
    passed = traj_ok and pol_ok

    print("=== Kestrel Dispatch CI Evaluation Gate (Stage 2) ===")
    print(f"Scenario  : {args.scenario} | num_runs={args.num_runs}")
    print(f"Evaluator : {engine}")
    if args.num_runs < 2:
        print("WARN      : num_runs=1 risks flaky LLM builds; use >=2")
    print("-" * 68)
    for row in cases:
        badge = "PASS" if row["trajectory_score"] >= 1.0 else "FAIL"
        cid = row["case_id"]
        mode = row["match_mode"]
        sc = row["trajectory_score"]
        print(f"  [{badge}] {cid:<28} {mode:<8} traj={sc:.2f}")
        if row["missing"]:
            exp_s = " -> ".join(row["expected"])
            act_s = " -> ".join(row["actual"])
            miss = ", ".join(row["missing"])
            print(f"         expected: {exp_s}")
            print(f"         actual  : {act_s}")
            print(f"         diff    : MISSING {miss}")
    print("-" * 68)
    t_op = ">=" if traj_ok else "<"
    p_op = ">=" if pol_ok else "<"
    t_tag = "PASS" if traj_ok else "FAIL"
    p_tag = "PASS" if pol_ok else "FAIL"
    print(
        f"  tool_trajectory_avg_score = {traj:.2f} {t_op} "
        f"{args.trajectory_threshold:.2f} [{t_tag}]"
    )
    print(
        f"  policy_cap_pass           = {pol:.2f} {p_op} "
        f"{args.policy_threshold:.2f} [{p_tag}]"
    )

    if args.scenario == "regression" or args.compare_baseline:
        print("-" * 68)
        print("Compare vs main baseline (agents-cli eval compare delta):")
        for key in ("tool_trajectory_avg_score", "policy_cap_pass"):
            bval = float(base_summary.get(key, 1.0))
            cval = float(summary[key])
            delta = cval - bval
            sign = "+" if delta >= 0 else ""
            row_txt = f"  {key:<26} {bval:.2f} -> {cval:.2f}"
            print(f"{row_txt} ({sign}{delta:.2f})")

    if args.report_out:
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "scenario": args.scenario,
            "num_runs": args.num_runs,
            "thresholds": {
                "tool_trajectory_avg_score": args.trajectory_threshold,
                "policy_cap_pass": args.policy_threshold,
            },
            "summary": summary,
            "passed": passed,
            "cases": cases,
        }
        args.report_out.write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
        try:
            display_path = str(args.report_out.resolve().relative_to(ROOT))
        except ValueError:
            display_path = args.report_out.name
        print(f"Report    : {display_path}")

    print("-" * 68)
    if passed:
        print("CI GATE: PASS (exit 0)")
        return 0
    print("CI GATE: BLOCKED -- REGRESSION DETECTED (exit 1)")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        choices=("baseline", "regression"),
        default="baseline",
        help="PR state to evaluate (baseline PASS vs regression FAIL).",
    )
    parser.add_argument(
        "--mode",
        choices=("local-ci", "live"),
        default="local-ci",
        help="local-ci (ADK TrajectoryEvaluator) or live cloud CLI.",
    )
    parser.add_argument(
        "--live-runner",
        choices=("agents-cli", "adk-eval", "pytest"),
        default="agents-cli",
        help="Runner invoked under --mode live.",
    )
    parser.add_argument(
        "--num-runs",
        type=int,
        default=2,
        help="Runs per case to tame LLM variance (recommend >= 2).",
    )
    parser.add_argument(
        "--trajectory-threshold",
        type=float,
        default=0.95,
        help="Minimum mean tool_trajectory_avg_score.",
    )
    parser.add_argument(
        "--policy-threshold",
        type=float,
        default=1.00,
        help="Minimum mean policy_cap_pass score.",
    )
    parser.add_argument(
        "--report-out",
        type=Path,
        default=None,
        help="Optional JSON report path for agents-cli eval compare.",
    )
    parser.add_argument(
        "--compare-baseline",
        type=Path,
        default=None,
        help="Optional baseline JSON path to diff against.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Under --mode live, print command without executing.",
    )
    args = parser.parse_args()

    if args.mode == "live":
        cmd = build_live_command(
            args.live_runner, args.trajectory_threshold, args.num_runs
        )
        print("Live CI gate command:")
        print("  " + " ".join(cmd))
        if args.dry_run:
            return 0
        return subprocess.run(cmd, cwd=ROOT, check=False).returncode

    return run_local_ci(args)


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Deterministic automated grader for Lesson L10.2 (Lab Rehearsal 2).

Grades the Kestrel Customs Escalation agent across 3 planted Part 2 bugs:
  Bug 1 (35 pts): CI Eval & Tool Contract (amount_usd, NOT_FOUND, ANY_ORDER)
  Bug 2 (35 pts): Loop Hard Bounds & App Plugin Wiring (ADK 2.15.1)
  Bug 3 (30 pts): 403 IAM vs VPC-SC, Agent Identity & Cloud Run Config

Usage:
  python3 grade_lab2.py --target broken --step triage
  python3 grade_lab2.py --target broken --step all
  python3 grade_lab2.py --target fixed  --step all
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import importlib
import json
from pathlib import Path
import sys
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

try:
    from google.adk.evaluation.eval_case import IntermediateData, Invocation
    from google.adk.evaluation.eval_config import EvalConfig
    from google.adk.evaluation.eval_metrics import (
        EvalMetric,
        PrebuiltMetrics,
        ToolTrajectoryCriterion,
    )
    from google.adk.evaluation.eval_set import EvalSet
    from google.adk.evaluation.trajectory_evaluator import (
        TrajectoryEvaluator,
    )
    from google.genai import types as genai_types

    HAS_ADK_EVAL = True
except ImportError:  # pragma: no cover - stdlib fallback
    HAS_ADK_EVAL = False


@dataclass
class CheckResult:
    """Single deterministic grading check."""

    check_id: str
    title: str
    points: int
    max_points: int
    passed: bool
    actual: str
    expected: str


class _StubTool:
    def __init__(self, name: str) -> None:
        self.name = name


class _StubCtx:
    def __init__(self, invocation_id: str) -> None:
        self.invocation_id = invocation_id


def _load_pkg(target: str) -> tuple[Path, Any, Any]:
    target_dir = LAB_DIR / target
    if not target_dir.is_dir():
        raise FileNotFoundError(f"Missing target folder: {target_dir}")
    tools_mod = importlib.import_module(f"{target}.tools")
    agent_mod = importlib.import_module(f"{target}.agent")
    return target_dir, tools_mod, agent_mod


def _eval_parallel_trajectory(match_type_str: str) -> float:
    """Score reversed parallel tool calls with ADK TrajectoryEvaluator."""
    expected_tools = [
        ("lookup_customs_hold", {"parcel_id": "KC-44102"}),
        ("fetch_tariff_schedule", {"hs_code": "6109.10"}),
    ]
    actual_tools = list(reversed(expected_tools))
    if HAS_ADK_EVAL:
        mt = ToolTrajectoryCriterion.MatchType[match_type_str]
        metric = EvalMetric(
            metric_name=PrebuiltMetrics.TOOL_TRAJECTORY_AVG_SCORE.value,
            threshold=1.0,
            criterion=ToolTrajectoryCriterion(threshold=1.0, match_type=mt),
        )
        ev = TrajectoryEvaluator(eval_metric=metric)

        def _inv(calls: list[tuple[str, dict[str, str]]]) -> Invocation:
            return Invocation(
                user_content=genai_types.Content(
                    role="user",
                    parts=[genai_types.Part(text="Check KC-44102")],
                ),
                final_response=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part(text="$45.00 hold, 12% rate.")],
                ),
                intermediate_data=IntermediateData(
                    tool_uses=[
                        genai_types.FunctionCall(name=n, args=a)
                        for n, a in calls
                    ],
                    intermediate_responses=[],
                ),
            )

        res = ev.evaluate_invocations(
            [_inv(actual_tools)], [_inv(expected_tools)]
        )
        return float(res.overall_score or 0.0)

    if match_type_str == "ANY_ORDER":
        same = sorted(actual_tools) == sorted(expected_tools)
        return 1.0 if same else 0.0
    return 1.0 if actual_tools == expected_tools else 0.0


def grade_bug1(target: str) -> list[CheckResult]:
    """Grade Bug 1: Eval suite & tool return contract (35 pts)."""
    tdir, tools_mod, _ = _load_pkg(target)
    checks: list[CheckResult] = []

    # 1A: Typed float amount_usd (no raw cents string)
    r1 = tools_mod.lookup_customs_hold("KC-44102")
    r2 = tools_mod.lookup_customs_hold("KC-55210")
    ok_1a = (
        isinstance(r1.get("amount_usd"), float)
        and r1.get("amount_usd") == 45.0
        and isinstance(r2.get("amount_usd"), float)
        and r2.get("amount_usd") == 120.0
        and "duty_cents" not in r1
    )
    actual_1a = (
        f"amount_usd={r1.get('amount_usd')} (float)"
        if ok_1a
        else f"duty_cents={r1.get('duty_cents')!r} (no float amount_usd)"
    )
    checks.append(
        CheckResult(
            "1A",
            "Typed float amount_usd",
            12 if ok_1a else 0,
            12,
            ok_1a,
            actual_1a,
            "amount_usd=45.0 / 120.0 (float, no raw cents)",
        )
    )

    # 1B: Explicit NOT_FOUND / PARCEL_UNKNOWN on unknown parcel
    miss = tools_mod.lookup_customs_hold("KC-99999")
    ok_1b = (
        miss.get("status") == "NOT_FOUND"
        and miss.get("error_code") == "PARCEL_UNKNOWN"
    )
    actual_1b = (
        f"status={miss.get('status')}, code={miss.get('error_code')}"
        if miss
        else "{} (empty dict -> hallucination risk)"
    )
    checks.append(
        CheckResult(
            "1B",
            "Explicit NOT_FOUND contract",
            11 if ok_1b else 0,
            11,
            ok_1b,
            actual_1b,
            "status=NOT_FOUND, error_code=PARCEL_UNKNOWN",
        )
    )

    # 1C: EvalSet valid + test_config ANY_ORDER passes reversed reads
    evalset_path = tdir / "evals" / "customs.evalset.json"
    cfg_path = tdir / "evals" / "test_config.json"
    cfg_raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    eval_raw = json.loads(evalset_path.read_text(encoding="utf-8"))
    schema_ok = len(eval_raw.get("eval_cases", [])) == 4
    if HAS_ADK_EVAL:
        ev_set = EvalSet.model_validate_json(
            evalset_path.read_text(encoding="utf-8")
        )
        EvalConfig.model_validate_json(cfg_path.read_text(encoding="utf-8"))
        schema_ok = len(ev_set.eval_cases) == 4
    traj_cfg = cfg_raw.get("criteria", {}).get(
        "tool_trajectory_avg_score", {}
    )
    match_type = str(traj_cfg.get("match_type", "EXACT"))
    score = _eval_parallel_trajectory(match_type)
    ok_1c = schema_ok and match_type == "ANY_ORDER" and score >= 1.0
    checks.append(
        CheckResult(
            "1C",
            "Parallel eval trajectory",
            12 if ok_1c else 0,
            12,
            ok_1c,
            f"match_type={match_type}, score={score:.1f}",
            "match_type=ANY_ORDER, score=1.0",
        )
    )
    return checks


def grade_bug2(target: str) -> list[CheckResult]:
    """Grade Bug 2: Reasoning loop hard bounds & App plugins (35 pts)."""
    _, _, agent_mod = _load_pkg(target)
    meta = agent_mod.get_runtime_metadata()
    checks: list[CheckResult] = []

    # 2A: Positive bounded RunConfig(max_llm_calls)
    cfg = agent_mod.build_run_config()
    cap = int(getattr(cfg, "max_llm_calls", 0))
    ok_2a = 1 <= cap <= 12
    actual_2a = (
        f"RunConfig(max_llm_calls={cap})"
        if cap > 0
        else "RunConfig(max_llm_calls=0) -> DISABLED!"
    )
    checks.append(
        CheckResult(
            "2A",
            "RunConfig max_llm_calls cap",
            12 if ok_2a else 0,
            12,
            ok_2a,
            actual_2a,
            "RunConfig(max_llm_calls=6) [1..12]",
        )
    )

    # 2B: Bounded LoopAgent(max_iterations)
    iters = meta.get("loop_max_iterations")
    ok_2b = isinstance(iters, int) and 1 <= iters <= 5
    actual_2b = (
        f"LoopAgent(max_iterations={iters})"
        if iters is not None
        else "LoopAgent(max_iterations=None) -> INFINITE!"
    )
    checks.append(
        CheckResult(
            "2B",
            "LoopAgent max_iterations",
            11 if ok_2b else 0,
            11,
            ok_2b,
            actual_2b,
            "LoopAgent(max_iterations=3) [1..5]",
        )
    )

    # 2C: App(plugins=[CustomsLoopBreakerPlugin]) & zero Runner(plugins=...)
    plugin_cls = getattr(agent_mod, "CustomsLoopBreakerPlugin", None)
    plugin_ok = False
    if plugin_cls is not None:

        async def _probe_plugin() -> bool:
            plg = plugin_cls(max_identical_calls=2)
            ctx = _StubCtx("grade-inv-1")
            t_poll = _StubTool("poll_broker_clearance")
            t_write = _StubTool("release_customs_hold")
            r1 = await plg.before_tool_callback(
                tool=t_poll, tool_args={"parcel_id": "KC-44102"},
                tool_context=ctx,
            )
            r2 = await plg.before_tool_callback(
                tool=t_poll, tool_args={"parcel_id": "KC-44102"},
                tool_context=ctx,
            )
            r3 = await plg.before_tool_callback(
                tool=t_poll, tool_args={"parcel_id": "KC-44102"},
                tool_context=ctx,
            )
            w1 = await plg.before_tool_callback(
                tool=t_write,
                tool_args={"parcel_id": "KC-44102", "amount_usd": 45.0},
                tool_context=ctx,
            )
            w2 = await plg.before_tool_callback(
                tool=t_write,
                tool_args={"parcel_id": "KC-44102", "amount_usd": 45.0},
                tool_context=ctx,
            )
            await plg.after_run_callback(invocation_context=ctx)
            return (
                r1 is None
                and r2 is None
                and isinstance(r3, dict)
                and r3.get("escalation_code") == "LOOP_BREAKER_TRIPPED"
                and w1 is None
                and isinstance(w2, dict)
                and w2.get("escalation_code")
                == "NON_IDEMPOTENT_RETRY_REFUSED"
            )

        plugin_ok = asyncio.run(_probe_plugin())

    ok_2c = (
        bool(meta.get("uses_app_plugins"))
        and not bool(meta.get("uses_deprecated_runner_plugins"))
        and plugin_ok
    )
    actual_2c = (
        "App(plugins=[CustomsLoopBreakerPlugin]), call3 tripped"
        if ok_2c
        else "Deprecated Runner(plugins=[]), no loop breaker"
    )
    checks.append(
        CheckResult(
            "2C",
            "App BasePlugin circuit breaker",
            12 if ok_2c else 0,
            12,
            ok_2c,
            actual_2c,
            "App(plugins=[CustomsLoopBreakerPlugin]), no Runner()",
        )
    )
    return checks


def grade_bug3(target: str) -> list[CheckResult]:
    """Grade Bug 3: IAM principal://, 3 roles & Cloud Run (30 pts)."""
    tdir, _, _ = _load_pkg(target)
    cfg = json.loads(
        (tdir / "iam_and_deploy.json").read_text(encoding="utf-8")
    )
    sh_txt = (tdir / "fix_iam.sh").read_text(encoding="utf-8")
    checks: list[CheckResult] = []

    # 3A: principal:// prefix + two-step AGENT_IDENTITY secret_env flow
    mfmt = str(cfg.get("member_format", ""))
    flow = str(cfg.get("secret_binding_flow", ""))
    ok_3a = (
        mfmt.startswith("principal://")
        and flow == "two_step_create_grant_patch"
        and 'MEMBER="principal://${EFF_ID}"' in sh_txt
    )
    checks.append(
        CheckResult(
            "3A",
            "Two-step principal:// identity",
            10 if ok_3a else 0,
            10,
            ok_3a,
            (
                "principal://<id>, two_step_create_grant_patch"
                if ok_3a
                else f"member={mfmt}, single_step_create"
            ),
            "principal://<id> + two_step_create_grant_patch",
        )
    )

    # 3B: All 3 least-privilege roles bound to principal://
    required_roles = {
        "roles/secretmanager.secretAccessor",
        "roles/aiplatform.user",
        "roles/cloudtrace.agent",
    }
    bindings = cfg.get("iam_bindings", [])
    bound_roles = {
        b.get("role")
        for b in bindings
        if str(b.get("member", "")).startswith("principal://")
    }
    secret_scoped = any(
        b.get("role") == "roles/secretmanager.secretAccessor"
        and b.get("scope") == "secret"
        for b in bindings
    )
    in_script = all(role in sh_txt for role in required_roles)
    missing = sorted(required_roles - bound_roles)
    ok_3b = not missing and secret_scoped and in_script
    short_missing = ", ".join(r.split(".")[-1] for r in missing)
    actual_3b = (
        "All 3 roles bound (secretAccessor secret-scoped)"
        if ok_3b
        else f"Missing {len(missing)}/3: {short_missing}"
    )
    checks.append(
        CheckResult(
            "3B",
            "Required IAM + Trace roles",
            10 if ok_3b else 0,
            10,
            ok_3b,
            actual_3b,
            "secretAccessor(secret)+aiplatform.user+cloudtrace.agent",
        )
    )

    # 3C: Hardened Cloud Run deploy (--no-allow-unauthenticated + sessions)
    cr = cfg.get("cloud_run_deploy", {})
    auth_flag = str(cr.get("auth_flag", ""))
    sess_uri = str(cr.get("session_service_uri", ""))
    ok_3c = (
        auth_flag == "--no-allow-unauthenticated"
        and bool(sess_uri)
        and not sess_uri.startswith("memory://")
        and "--no-allow-unauthenticated" in sh_txt
        and "--session_service_uri" in sh_txt
    )
    checks.append(
        CheckResult(
            "3C",
            "Private Cloud Run + sessions",
            10 if ok_3c else 0,
            10,
            ok_3c,
            f"{auth_flag}, session={sess_uri}",
            "--no-allow-unauthenticated + persistent session URI",
        )
    )
    return checks


def print_triage(target: str) -> int:
    """Phase 0-5 min: reproduce & capture all 3 failing signatures."""
    tdir, _, _ = _load_pkg(target)
    logs = json.loads(
        (tdir / "incident_logs.json").read_text(encoding="utf-8")
    )
    b1 = grade_bug1(target)
    b2 = grade_bug2(target)
    b3 = grade_bug3(target)
    s1 = sum(c.points for c in b1)
    s2 = sum(c.points for c in b2)
    s3 = sum(c.points for c in b3)
    tot = s1 + s2 + s3
    verdict = "PASS" if tot == 100 else "FAIL"

    print("=" * 72)
    print(
        f"PART 2 TRIAGE (00-05m) | target={target} | {tot}/100 {verdict}"
    )
    print("=" * 72)
    print(
        "Rule: Reproduce & capture ALL 3 errors before editing 1 line."
    )
    print("")
    print(f"[BUG 1] Eval & Tool Contract   : {s1:2d}/35  "
          f"({'PASS' if s1 == 35 else 'FAIL'})")
    for c in b1:
        tag = "OK  " if c.passed else "FAIL"
        print(f"  {c.check_id} [{tag}] {c.actual}")
    print(f"[BUG 2] Loop Bounds & Plugins  : {s2:2d}/35  "
          f"({'PASS' if s2 == 35 else 'FAIL'})")
    for c in b2:
        tag = "OK  " if c.passed else "FAIL"
        print(f"  {c.check_id} [{tag}] {c.actual}")
    print(f"[BUG 3] IAM 403 & Deploy Cfg   : {s3:2d}/30  "
          f"({'PASS' if s3 == 30 else 'FAIL'})")
    for c in b3:
        tag = "OK  " if c.passed else "FAIL"
        print(f"  {c.check_id} [{tag}] {c.actual}")

    vpc_ids = [
        e.get("vpc_sc_unique_id")
        for e in logs.get("events", [])
        if e.get("http_status") == 403 and e.get("vpc_sc_unique_id")
    ]
    print("-" * 72)
    print("Log check : 403 vpcServiceControlsUniqueId = "
          f"{vpc_ids[0] if vpc_ids else 'ABSENT -> IAM 403 (not VPC-SC)'}")
    print(
        "Trace log : cloudtrace.traces.patch denied -> spans dropped"
    )
    print("Loop log  : 12 calls / 18.4s; 60s duration alert NOT FIRED")
    print("=" * 72)
    return 0


def _print_group(label: str, checks: list[CheckResult]) -> tuple[int, int]:
    pts = sum(c.points for c in checks)
    mx = sum(c.max_points for c in checks)
    state = "PASS" if pts == mx else "FAIL"
    print(f"{label} : {pts:2d}/{mx:2d} [{state}]")
    for c in checks:
        tag = "PASS" if c.passed else "FAIL"
        head = f"  [{tag}] {c.check_id} {c.title}"
        print(f"{head} ({c.points}/{c.max_points})")
        print(f"         actual  : {c.actual}")
        if not c.passed:
            print(f"         expected: {c.expected}")
    return pts, mx


def run_grade(target: str, step: str) -> int:
    """Run selected grading step and return exit code (0 pass, 1 fail)."""
    if step == "triage":
        return print_triage(target)

    engine = "ADK 2.15.1 live" if HAS_ADK_EVAL else "stdlib deterministic"
    print("=" * 72)
    print(f"LAB 2 GRADER | target={target} | step={step} | {engine}")
    print("=" * 72)

    total_pts = 0
    total_max = 0
    groups: list[tuple[str, list[CheckResult]]] = []
    if step in ("bug1", "all"):
        groups.append(("BUG 1 — Eval & Tool Contract", grade_bug1(target)))
    if step in ("bug2", "all"):
        groups.append(("BUG 2 — Loop Bounds & Plugins", grade_bug2(target)))
    if step in ("bug3", "all"):
        groups.append(("BUG 3 — IAM 403 & Deploy Cfg", grade_bug3(target)))

    for label, checks in groups:
        pts, mx = _print_group(label, checks)
        total_pts += pts
        total_max += mx
        print("-" * 72)

    verdict = "PASS" if total_pts == total_max else "FAIL"
    print(f"FINAL SCORE ({target}): {total_pts}/{total_max} {verdict}")
    print("=" * 72)
    return 0 if total_pts == total_max else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Automated grader for Lesson L10.2 Lab Rehearsal 2."
    )
    parser.add_argument(
        "--target",
        choices=("broken", "fixed"),
        default="broken",
        help="Target repo variant to grade (default: broken).",
    )
    parser.add_argument(
        "--step",
        choices=("triage", "bug1", "bug2", "bug3", "all"),
        default="all",
        help="Rehearsal step to run (default: all).",
    )
    args = parser.parse_args()
    return run_grade(args.target, args.step)


if __name__ == "__main__":
    sys.exit(main())

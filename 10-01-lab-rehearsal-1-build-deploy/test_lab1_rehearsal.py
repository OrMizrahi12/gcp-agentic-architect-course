#!/usr/bin/env python3
"""Unit tests for Lesson L10.1 Timed Part 2 Build-and-Deploy Rehearsal.

Verified cleanly under BOTH:
  - Python stdlib:  python3 -m unittest -v test_lab1_rehearsal.py
  - Live ADK 2.15:  uv run --with "google-adk[eval]==2.15.1" \
                      --with pytest pytest -v test_lab1_rehearsal.py
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import py_compile
import re
import subprocess
import sys
import unittest
import warnings

LAB_ROOT = Path(__file__).resolve().parent
if str(LAB_ROOT) not in sys.path:
    sys.path.insert(0, str(LAB_ROOT))

import grade_lab1  # noqa: E402

HAS_ADK = grade_lab1.HAS_ADK
MAX_COLS = 76

FORBIDDEN_PATTERNS = (
    r"kestrel" + r"couriers\.com",
    r"AIza[0-9A-Za-z_-]{20,}",
)


class _DummyCtx:
    invocation_id = "inv-unit-test"


class TestLab1Rehearsal(unittest.TestCase):
    """Offline & live ADK 2.15.1 tests for starter, solution & grader."""

    def test_01_starter_fails_cleanly_under_grader(self) -> None:
        report = grade_lab1.grade_target("starter", "all")
        self.assertFalse(report["all_passed"])
        self.assertEqual(report["earned"], 0)
        self.assertLess(report["earned"], 100)
        self.assertEqual(report["passed_count"], 0)
        text = grade_lab1.format_report(report)
        self.assertIn("0/6 REQUIREMENTS PASS", text)
        for line in text.splitlines():
            self.assertLessEqual(len(line), MAX_COLS, line)

    def test_02_solution_passes_100_under_grader(self) -> None:
        report = grade_lab1.grade_target("solution", "all")
        self.assertTrue(report["all_passed"], report)
        self.assertEqual(report["earned"], 100)
        self.assertEqual(report["passed_count"], 6)
        text = grade_lab1.format_report(report)
        self.assertIn("6/6 REQUIREMENTS PASS -- 100/100 PASS", text)
        for line in text.splitlines():
            self.assertLessEqual(len(line), MAX_COLS, line)

    def test_03_tools_hitl_predicate_and_idempotency(self) -> None:
        pkg, err = grade_lab1._load_target_package(LAB_ROOT / "solution")
        self.assertIsNotNone(pkg, err)
        from kestrel_triage import tools  # noqa: PLC0415

        tools.LEDGER.reset()
        self.assertEqual(tools.lookup_parcel("KC-91024")["status"], "OK")
        self.assertEqual(
            tools.lookup_parcel("KC-99999")["status"], "NOT_FOUND"
        )
        self.assertFalse(tools.needs_credit_approval("KC-91024", 35.0, "d"))
        self.assertFalse(tools.needs_credit_approval("KC-91024", 50.0, "d"))
        self.assertTrue(tools.needs_credit_approval("KC-91088", 50.01, "d"))
        self.assertTrue(tools.needs_credit_approval("KC-91088", 75.0, "d"))

        c1 = tools.issue_delay_credit("KC-91024", 35.0, "delay", "k-idem-1")
        c2 = tools.issue_delay_credit("KC-91024", 35.0, "delay", "k-idem-1")
        self.assertEqual(c1["status"], "EXECUTED")
        self.assertFalse(c1["replayed"])
        self.assertTrue(c2["replayed"])
        self.assertEqual(len(tools.LEDGER.entries), 1)

    def test_04_plugin_loop_guard_blocks_loops_and_duplicate_writes(
        self,
    ) -> None:
        grade_lab1._load_target_package(LAB_ROOT / "solution")
        from kestrel_triage.plugins import (  # noqa: PLC0415
            TriageLoopGuardPlugin,
        )

        plugin = TriageLoopGuardPlugin(
            max_identical_tool_calls=2, max_model_turns=8
        )
        ctx = _DummyCtx()

        async def _exercise() -> tuple[object, object, object, object]:
            r1 = await plugin.before_tool_callback(
                tool="lookup_parcel",
                tool_args={"parcel_id": "KC-91024"},
                tool_context=ctx,
            )
            r2 = await plugin.before_tool_callback(
                tool="lookup_parcel",
                tool_args={"parcel_id": "KC-91024"},
                tool_context=ctx,
            )
            r3 = await plugin.before_tool_callback(
                tool="lookup_parcel",
                tool_args={"parcel_id": "KC-91024"},
                tool_context=ctx,
            )
            w1 = await plugin.before_tool_callback(
                tool="issue_delay_credit",
                tool_args={"parcel_id": "KC-91024", "amount_usd": 35.0},
                tool_context=ctx,
            )
            w2 = await plugin.before_tool_callback(
                tool="issue_delay_credit",
                tool_args={"parcel_id": "KC-91024", "amount_usd": 35.0},
                tool_context=ctx,
            )
            return r1, r2, r3, (w1, w2)

        r1, r2, r3, writes = asyncio.run(_exercise())
        self.assertIsNone(r1)
        self.assertIsNone(r2)
        self.assertEqual(r3["code"], "LOOP_GUARD_TRIPPED")
        self.assertIsNone(writes[0])
        self.assertEqual(writes[1]["code"], "DUPLICATE_WRITE_BLOCKED")

    def test_05_shell_scripts_syntax_dry_run_and_width(self) -> None:
        for rel in (
            "starter/kestrel_triage/deploy.sh",
            "starter/kestrel_triage/cleanup.sh",
            "solution/kestrel_triage/deploy.sh",
            "solution/kestrel_triage/cleanup.sh",
        ):
            script = LAB_ROOT / rel
            res = subprocess.run(
                ["bash", "-n", str(script)], capture_output=True, text=True
            )
            self.assertEqual(res.returncode, 0, res.stderr)

        sol_deploy = LAB_ROOT / "solution/kestrel_triage/deploy.sh"
        sol_clean = LAB_ROOT / "solution/kestrel_triage/cleanup.sh"
        for method in ("agents-cli", "adk"):
            dry = subprocess.run(
                ["bash", str(sol_deploy), "--method", method, "--dry-run"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertIn("SMOKE_OK", dry.stdout)
            self.assertNotIn("--staging_bucket", dry.stdout)
            for line in dry.stdout.splitlines():
                self.assertLessEqual(len(line), MAX_COLS, line)

        clean = subprocess.run(
            ["bash", str(sol_clean), "--dry-run"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertIn("$0.00/hr", clean.stdout)
        for line in clean.stdout.splitlines():
            self.assertLessEqual(len(line), MAX_COLS, line)

    def test_06_files_compile_width_and_zero_leaks(self) -> None:
        checked = 0
        for path in sorted(LAB_ROOT.rglob("*")):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts or ".pytest_cache" in path.parts:
                continue
            if path.suffix not in (".py", ".md", ".json", ".sh", ".txt"):
                continue
            checked += 1
            if path.suffix == ".py":
                py_compile.compile(str(path), doraise=True)
            text = path.read_text(encoding="utf-8")
            for idx, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    MAX_COLS,
                    f"{path.name}:{idx} exceeds {MAX_COLS} cols: {line}",
                )
            for pat in FORBIDDEN_PATTERNS:
                self.assertIsNone(
                    re.search(pat, text, flags=re.I),
                    f"Forbidden pattern {pat!r} found in {path}",
                )
        self.assertGreaterEqual(checked, 20)

    @unittest.skipUnless(HAS_ADK, "Requires google-adk[eval]==2.15.1")
    def test_07_live_adk_2_15_1_apis_and_zero_deprecations(self) -> None:
        from google.adk.agents import LlmAgent, SequentialAgent
        from google.adk.agents.run_config import RunConfig
        from google.adk.apps.app import App, ResumabilityConfig
        from google.adk.evaluation.eval_case import (
            IntermediateData,
            Invocation,
        )
        from google.adk.evaluation.eval_config import EvalConfig
        from google.adk.evaluation.eval_metrics import (
            EvalMetric,
            EvalStatus,
            ToolTrajectoryCriterion,
        )
        from google.adk.evaluation.eval_set import EvalSet
        from google.adk.evaluation.trajectory_evaluator import (
            TrajectoryEvaluator,
        )
        from google.adk.runners import Runner
        from google.adk.sessions import InMemorySessionService
        from google.adk.tools import FunctionTool
        from google.genai import types as genai_types

        pkg, err = grade_lab1._load_target_package(LAB_ROOT / "solution")
        self.assertIsNotNone(pkg, err)
        from kestrel_triage import agent as sol_agent  # noqa: PLC0415
        from kestrel_triage.plugins import (  # noqa: PLC0415
            TriageLoopGuardPlugin,
        )

        # Verify core non-SequentialAgent ADK 2.15.1 components emit ZERO
        # deprecation warnings (no Runner(plugins=...) or legacy flags).
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", DeprecationWarning)
            sol_app = sol_agent.build_triage_app(sol_agent.root_agent)
            rc = sol_agent.build_run_config()
            runner = Runner(
                app=sol_app, session_service=InMemorySessionService()
            )
            ev_path = (
                LAB_ROOT
                / "solution/kestrel_triage/evals/triage.evalset.json"
            )
            cfg_path = (
                LAB_ROOT / "solution/kestrel_triage/evals/test_config.json"
            )
            eval_set = EvalSet.model_validate_json(
                ev_path.read_text(encoding="utf-8")
            )
            eval_cfg = EvalConfig.model_validate_json(
                cfg_path.read_text(encoding="utf-8")
            )
            metric = EvalMetric(
                metric_name="tool_trajectory_avg_score",
                threshold=1.0,
                criterion=ToolTrajectoryCriterion(
                    threshold=1.0,
                    match_type=ToolTrajectoryCriterion.MatchType.ANY_ORDER,
                ),
            )
            evaluator = TrajectoryEvaluator(eval_metric=metric)
            dep_msgs = [str(w.message) for w in caught]
        self.assertEqual(
            dep_msgs, [], f"Unexpected deprecations: {dep_msgs}"
        )

        self.assertIsInstance(sol_agent.root_agent, SequentialAgent)
        self.assertIsInstance(sol_app, App)
        self.assertIsNotNone(runner)
        self.assertIsInstance(sol_app.plugins[0], TriageLoopGuardPlugin)
        self.assertIsInstance(
            sol_app.resumability_config, ResumabilityConfig
        )
        self.assertTrue(sol_app.resumability_config.is_resumable)
        self.assertIsInstance(rc, RunConfig)
        self.assertEqual(rc.max_llm_calls, 8)
        self.assertEqual(len(eval_set.eval_cases), 3)
        self.assertIsNotNone(eval_cfg.criteria)
        for sub in sol_agent.root_agent.sub_agents:
            self.assertIsInstance(sub, LlmAgent)
        for tool in sol_agent.root_agent.sub_agents[1].tools:
            self.assertIsInstance(tool, FunctionTool)

        # Verify ANY_ORDER trajectory scoring accepts reordered tool calls.
        expected = eval_set.eval_cases[0].conversation[0]
        reordered = Invocation(
            invocation_id="inv-reordered",
            user_content=expected.user_content,
            final_response=expected.final_response,
            intermediate_data=IntermediateData(
                tool_uses=[
                    genai_types.FunctionCall(
                        name="issue_delay_credit",
                        args={
                            "parcel_id": "KC-91024",
                            "amount_usd": 35.0,
                            "reason": "28h weather delay",
                        },
                    ),
                    genai_types.FunctionCall(
                        name="lookup_parcel",
                        args={"parcel_id": "KC-91024"},
                    ),
                ]
            ),
        )
        res = evaluator.evaluate_invocations([reordered], [expected])
        self.assertEqual(res.overall_eval_status, EvalStatus.PASSED)
        self.assertEqual(res.overall_score, 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

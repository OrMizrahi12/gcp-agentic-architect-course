#!/usr/bin/env python3
"""Unit tests for Lesson 6.5 (Sequential, parallel and loop agents).

Runs cleanly under BOTH:
  - Python stdlib:  python3 test_workflow_agents.py
  - ADK 2.15.1:     uv run --with "google-adk==2.15.1" python3 test_workflow_agents.py
"""

from __future__ import annotations

import asyncio
import py_compile
import re
import subprocess
import sys
import unittest
import warnings
from io import StringIO
from pathlib import Path
from unittest.mock import patch

LAB_ROOT = Path(__file__).resolve().parent
if str(LAB_ROOT) not in sys.path:
    sys.path.insert(0, str(LAB_ROOT))

import run_workflow_demos as cli
from kestrel_workflows import parallel_fanout_demo as par_demo
from kestrel_workflows import pipeline_demo as seq_demo
from kestrel_workflows import refinement_loop_demo as loop_demo

HAS_ADK = seq_demo.HAS_ADK and par_demo.HAS_ADK and loop_demo.HAS_ADK
MAX_LINE_WIDTH = 76
FORBIDDEN_PATTERNS = [
    r"AIza[0-9A-Za-z_-]{20,}",
    r"sk-[A-Za-z0-9]{20,}",
    r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY",
]


class TestPureDomainAndHygiene(unittest.TestCase):
    """Tests that always run under both bare stdlib and google-adk 2.15.1."""

    def test_01_sequential_domain_helpers(self) -> None:
        parsed = seq_demo.parse_case_text(cli.SAMPLE_PROMPT)
        self.assertEqual(parsed["parcel_id"], "KC-77419")
        self.assertEqual(parsed["claim_usd"], 78.0)
        self.assertEqual(parsed["delay_hours"], 28)
        self.assertTrue(parsed["sms_opt_in"])

        verdict = seq_demo.evaluate_policy(parsed)
        self.assertTrue(verdict["eligible"])
        self.assertTrue(verdict["requires_supervisor_approval"])
        self.assertEqual(verdict["instant_credit_usd"], 50.0)

        summary = seq_demo.format_dispatch_summary(parsed, verdict)
        self.assertIn("KC-77419", summary)
        self.assertIn("supervisor review", summary)
        self.assertIn("SMS on", summary)

    def test_02_compliance_rules_reject_bad_and_accept_good_drafts(self) -> None:
        bad = (
            "Update for KC-77419: your $78 automatic refund is issued "
            "immediately for the Newark delay."
        )
        violations = loop_demo.check_kestrel_compliance(bad)
        self.assertEqual(len(violations), 2)
        self.assertTrue(any(">$50" in v for v in violations))
        self.assertTrue(any("SMS" in v for v in violations))

        good = (
            "Update for KC-77419: a $50 instant credit is applied now, "
            "supervisor approval is queued for the remaining $28, and "
            "SMS updates are enabled."
        )
        self.assertEqual(loop_demo.check_kestrel_compliance(good), [])

    def test_03_py_compile_all_python_files(self) -> None:
        py_files = sorted(LAB_ROOT.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 5)
        for py_file in py_files:
            py_compile.compile(str(py_file), doraise=True)

    def test_04_cleanup_script_syntax_and_dry_run(self) -> None:
        cleanup = LAB_ROOT / "cleanup.sh"
        self.assertTrue(cleanup.is_file())
        syntax = subprocess.run(
            ["bash", "-n", str(cleanup)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        dry = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            cwd=str(LAB_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("$0.00/hr", dry.stdout)
        for line in dry.stdout.splitlines():
            self.assertLessEqual(len(line), MAX_LINE_WIDTH, f"Wide line: {line}")

    def test_05_card_width_and_zero_leaks(self) -> None:
        card = LAB_ROOT / "workflow-agents-card.md"
        self.assertTrue(card.is_file())
        for idx, line in enumerate(card.read_text(encoding="utf-8").splitlines(), 1):
            self.assertLessEqual(
                len(line),
                MAX_LINE_WIDTH,
                f"workflow-agents-card.md:{idx} exceeds {MAX_LINE_WIDTH} chars: {line}",
            )

        for path in sorted(LAB_ROOT.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.name == "test_workflow_agents.py":
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pat in FORBIDDEN_PATTERNS:
                self.assertIsNone(
                    re.search(pat, text),
                    f"Leak pattern {pat!r} matched inside {path.name}",
                )


@unittest.skipUnless(HAS_ADK, "google-adk==2.15.1 not installed in bare stdlib env")
class TestRealAdkWorkflowAgents(unittest.TestCase):
    """Integration tests exercising real google-adk 2.15.1 workflow agents."""

    def test_06_sequential_agent_order_and_output_key_chaining(self) -> None:
        from google.adk.agents import BaseAgent, SequentialAgent

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=DeprecationWarning)
            agent = seq_demo.build_sequential_local_pipeline()
            self.assertIsInstance(agent, SequentialAgent)
            self.assertIsInstance(agent, BaseAgent)
            res = asyncio.run(
                cli._run_adk_agent(agent, cli.SAMPLE_PROMPT, "t_seq", "s1")
            )

        authors = [r["author"] for r in res["rows"]]
        self.assertEqual(
            authors,
            ["intake_parser", "policy_checker", "response_formatter"],
        )
        self.assertEqual(res["state"]["parsed_case"]["parcel_id"], "KC-77419")
        self.assertTrue(
            res["state"]["eligibility_verdict"]["requires_supervisor_approval"]
        )
        self.assertIn("KC-77419", res["state"]["dispatch_reply"])
        self.assertIn("SMS on", res["state"]["dispatch_reply"])

    def test_07_parallel_agent_speedup_distinct_keys_and_outer_join(self) -> None:
        from google.adk.agents import ParallelAgent, SequentialAgent

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=DeprecationWarning)
            wf = par_demo.build_parallel_local_workflow()
            self.assertIsInstance(wf, SequentialAgent)
            self.assertIsInstance(wf.sub_agents[0], ParallelAgent)
            res = asyncio.run(
                cli._run_adk_agent(wf, cli.SAMPLE_PROMPT, "t_par", "p1")
            )

        # Outer synthesizer MUST run strictly last, after all 3 parallel branches.
        authors = [r["author"] for r in res["rows"]]
        self.assertEqual(authors[-1], "dispatch_synthesizer")
        self.assertEqual(
            set(authors[:-1]),
            {"parcel_tracker", "hub_weather_checker", "customs_checker"},
        )

        # Parallel wall time must beat serial sum of the 3 simulated I/O branches.
        sum_ms = sum(cfg["delay_ms"] for cfg in par_demo.BRANCH_FIXTURES.values())
        self.assertLess(
            res["total_ms"],
            sum_ms * 0.80,
            f"Expected concurrent speedup: wall={res['total_ms']}ms vs sum={sum_ms}ms",
        )

        # All 3 distinct output_keys survive and appear in synthesized_brief.
        for key in ("parcel_data", "weather_data", "customs_data"):
            self.assertIn(key, res["state"])
            self.assertIn(res["state"][key], res["state"]["synthesized_brief"])

        # Each parallel branch ran on its own isolated ADK branch path.
        branches = {
            r["branch"] for r in res["rows"] if r["author"] != "dispatch_synthesizer"
        }
        self.assertEqual(len(branches), 3)
        for b in branches:
            self.assertIn("kestrel_parallel_lookups.", b)

    def test_08_parallel_shared_key_collision_proves_last_writer_wins(self) -> None:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=DeprecationWarning)
            bad_fanout = par_demo.build_shared_key_collision_local()
            res = asyncio.run(
                cli._run_adk_agent(bad_fanout, cli.SAMPLE_PROMPT, "t_col", "c1")
            )

        # Only ONE report survives in shared_lookup; slowest branch (240ms weather) wins.
        self.assertIn("shared_lookup", res["state"])
        self.assertEqual(
            res["state"]["shared_lookup"],
            par_demo.BRANCH_FIXTURES["hub_weather_checker"]["report"],
        )
        self.assertNotIn("Bay 4", res["state"]["shared_lookup"])
        self.assertNotIn("KST-9910", res["state"]["shared_lookup"])

    def test_09_loop_agent_early_exit_via_escalate_and_hard_cap(self) -> None:
        from google.adk.agents import LoopAgent

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=DeprecationWarning)
            # Confirm default max_iterations is None in google-adk 2.15.1.
            bare = LoopAgent(name="default_check", sub_agents=[])
            self.assertIsNone(bare.max_iterations)

            # 1) Early exit on iteration 2 of 3 via actions.escalate=True.
            early_loop = loop_demo.build_refinement_loop_local(
                stubborn=False, max_iterations=3
            )
            early_res = asyncio.run(
                cli._run_adk_agent(early_loop, cli.SAMPLE_PROMPT, "t_lp1", "l1")
            )
            self.assertEqual(early_res["state"]["loop_iterations_run"], 2)
            self.assertEqual(early_res["state"]["loop_exit_reason"], "escalate")
            self.assertTrue(any(r["escalate"] for r in early_res["rows"]))
            self.assertEqual(
                loop_demo.check_kestrel_compliance(early_res["state"]["approved_draft"]),
                [],
            )

            # 2) Stubborn failure stops deterministically at max_iterations=3.
            cap_loop = loop_demo.build_refinement_loop_local(
                stubborn=True, max_iterations=3
            )
            cap_res = asyncio.run(
                cli._run_adk_agent(cap_loop, cli.SAMPLE_PROMPT, "t_lp2", "l2")
            )
            self.assertEqual(cap_res["state"]["loop_iterations_run"], 3)
            self.assertEqual(cap_res["state"]["loop_exit_reason"], "max_iterations")
            self.assertFalse(any(r["escalate"] for r in cap_res["rows"]))

    def test_10_llm_builders_wire_models_placeholders_and_exit_tool(self) -> None:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=DeprecationWarning)
            seq_llm = seq_demo.build_sequential_llm_pipeline()
            par_llm = par_demo.build_parallel_llm_workflow()
            lp_llm = loop_demo.build_refinement_loop_llm()

        self.assertEqual(seq_llm.sub_agents[0].output_key, "parsed_case")
        self.assertIn("{parsed_case}", seq_llm.sub_agents[1].instruction)
        self.assertIn("{eligibility_verdict}", seq_llm.sub_agents[2].instruction)
        self.assertEqual(seq_llm.sub_agents[2].model, "gemini-3.8-flash")

        synth = par_llm.sub_agents[1]
        for placeholder in ("{parcel_data}", "{weather_data}", "{customs_data}"):
            self.assertIn(placeholder, synth.instruction)

        drafter, critic = lp_llm.sub_agents
        self.assertEqual(lp_llm.max_iterations, 3)
        self.assertIn("{compliance_feedback?}", drafter.instruction)
        self.assertIn(loop_demo.approve_draft, critic.tools)

    def test_11_cli_all_output_stays_within_76_chars(self) -> None:
        buf = StringIO()
        with patch("sys.stdout", buf):
            rc = cli.main(["--demo", "all", "--deterministic-local"])
        self.assertEqual(rc, 0)
        output = buf.getvalue()
        self.assertIn("SequentialAgent Pipeline", output)
        self.assertIn("ParallelAgent Fan-Out", output)
        self.assertIn("LoopAgent Refinement", output)
        for idx, line in enumerate(output.splitlines(), 1):
            self.assertLessEqual(
                len(line),
                MAX_LINE_WIDTH,
                f"CLI output line {idx} exceeds {MAX_LINE_WIDTH} chars: {line}",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)

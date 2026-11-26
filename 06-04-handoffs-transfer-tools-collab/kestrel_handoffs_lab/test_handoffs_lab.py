#!/usr/bin/env python3
"""Unit tests for Lesson 6.4 Kestrel Handoffs Lab.

Designed to pass under BOTH:
  1. Plain Python 3.12+ stdlib (`python3 test_handoffs_lab.py`)
  2. Full ADK 2.15.1 runtime (`uv run --with google-adk==2.15.1 python3 test_handoffs_lab.py`)
"""

from __future__ import annotations

import asyncio
import importlib.util
import py_compile
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

from kestrel_handoffs.common import (  # noqa: E402
    COORDINATOR_MODEL,
    PARCEL_ID,
    SPECIALIST_MODEL,
    TURN_1_PROMPT,
    TURN_2_PROMPT,
    adjudicate_delay_claim,
    lookup_hub_hours,
    lookup_parcel,
)

try:
    HAS_ADK = importlib.util.find_spec("google.adk") is not None
except ModuleNotFoundError:
    HAS_ADK = False


class TestStdlibAndHygiene(unittest.TestCase):
    """Checks that run with zero external dependencies (stdlib)."""

    def test_kestrel_tools_contracts(self) -> None:
        parcel = lookup_parcel(PARCEL_ID)
        self.assertEqual(parcel["status"], "DELAYED")
        self.assertEqual(parcel["delay_hours"], 38)
        self.assertTrue(parcel["refund_eligible"])
        self.assertEqual(parcel["refund_usd"], 45.0)

        quote = adjudicate_delay_claim(PARCEL_ID, action="quote")
        self.assertEqual(quote["status"], "ELIGIBLE")
        self.assertEqual(quote["claim_id"], "CLM-88412")

        submitted = adjudicate_delay_claim(PARCEL_ID, action="submit")
        self.assertEqual(submitted["status"], "SUBMITTED")
        self.assertEqual(submitted["refund_usd"], 45.0)

        hub = lookup_hub_hours("Denver")
        self.assertEqual(hub["status"], "OK")
        self.assertIn("06:00-22:00 MT", hub["hours"])

    def test_scenario_and_models(self) -> None:
        self.assertIn("KC-88412", TURN_1_PROMPT)
        self.assertIn("Denver", TURN_2_PROMPT)
        self.assertEqual(COORDINATOR_MODEL, "gemini-3.8-flash")
        self.assertEqual(SPECIALIST_MODEL, "gemini-3.5-flash-lite")

    def test_py_compile_all_python_files(self) -> None:
        py_files = sorted(LAB_DIR.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 6)
        for path in py_files:
            py_compile.compile(str(path), doraise=True)

    def test_decision_card_width_and_traps(self) -> None:
        card = (LAB_DIR / "handoffs-decision-card.md").read_text(encoding="utf-8")
        for idx, line in enumerate(card.splitlines(), 1):
            self.assertLessEqual(
                len(line),
                76,
                f"handoffs-decision-card.md line {idx} exceeds 76 chars ({len(line)}): {line}",
            )
        for required in (
            "transfer_to_agent",
            "AgentTool",
            "skip_summarization",
            "finish_task",
            "single_turn",
            "disallow_transfer_to_parent",
            ".clone()",
        ):
            self.assertIn(required, card)

    def test_cleanup_script_syntax(self) -> None:
        cleanup = LAB_DIR / "cleanup.sh"
        res = subprocess.run(
            ["bash", "-n", str(cleanup)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        dry = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("$0.00/hr", dry.stdout)

    def test_zero_secrets_and_live_keys(self) -> None:
        forbidden = (
            "aiza",
            "begin private key",
            "kestrelcouriers.com",
        )
        for path in sorted(LAB_DIR.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.name == Path(__file__).name:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            for term in forbidden:
                self.assertNotIn(
                    term, text, f"Forbidden secret/domain marker {term!r} found in {path.name}"
                )


@unittest.skipUnless(HAS_ADK, "google-adk not installed in plain stdlib Python")
class TestAdk215HandoffRuntime(unittest.TestCase):
    """Full google-adk==2.15.1 graph construction & 2-turn Runner tests."""

    def test_adk_graph_wiring_all_patterns(self) -> None:
        import google.adk
        from kestrel_handoffs.pattern_agent_tool import build_agent_tool_agent
        from kestrel_handoffs.pattern_collaborative import (
            build_collaborative_agent,
        )
        from kestrel_handoffs.pattern_transfer import (
            build_transfer_agent,
            demonstrate_single_parent_clone,
        )

        self.assertTrue(google.adk.__version__.startswith("2.15"))

        # 1A: Transfer default (chat)
        t_chat = build_transfer_agent(disallow_return=False)
        self.assertEqual(len(t_chat.sub_agents), 1)
        self.assertEqual(t_chat.sub_agents[0].mode, "chat")
        self.assertEqual(t_chat.sub_agents[0].parent_agent.name, "dispatch")
        self.assertEqual(type(t_chat.sub_agents[0]._llm_flow).__name__, "AutoFlow")

        # 1B: Transfer locked leaf -> SingleFlow
        t_lock = build_transfer_agent(disallow_return=True)
        self.assertTrue(t_lock.sub_agents[0].disallow_transfer_to_parent)
        self.assertTrue(t_lock.sub_agents[0].disallow_transfer_to_peers)
        self.assertEqual(
            type(t_lock.sub_agents[0]._llm_flow).__name__, "SingleFlow"
        )

        # 2: AgentTool -> parent_agent stays None
        a_tool = build_agent_tool_agent(skip_summarization=False)
        self.assertEqual(len(a_tool.sub_agents), 0)
        tool_names = [getattr(t, "name", "") for t in a_tool.tools]
        self.assertIn("claims_specialist", tool_names)
        wrapped = next(t for t in a_tool.tools if getattr(t, "name", "") == "claims_specialist")
        self.assertIsNone(wrapped.agent.parent_agent)

        # 3A: Collaborative mode='task' -> _TaskAgentTool + FinishTaskTool
        c_task = build_collaborative_agent(collab_mode="task")
        self.assertEqual(c_task.sub_agents[0].mode, "task")
        self.assertIn(
            "_TaskAgentTool", [type(t).__name__ for t in c_task.tools]
        )
        self.assertIn(
            "FinishTaskTool",
            [type(t).__name__ for t in c_task.sub_agents[0].tools],
        )

        # 3B: Collaborative mode='single_turn' -> _SingleTurnAgentTool
        c_1t = build_collaborative_agent(collab_mode="single_turn")
        self.assertEqual(c_1t.sub_agents[0].mode, "single_turn")
        self.assertIn(
            "_SingleTurnAgentTool", [type(t).__name__ for t in c_1t.tools]
        )

        # Duplicate parent raises ValidationError; .clone() succeeds
        clone_res = demonstrate_single_parent_clone()
        self.assertIn("already has a parent agent", clone_res["duplicate_error"])
        self.assertEqual(clone_res["cloned_parent"], "dispatch_eu")

    def test_two_turn_ownership_semantics_all_patterns(self) -> None:
        import compare_handoffs as ch

        async def _run_all() -> dict[str, dict]:
            return {
                "transfer": await ch.run_pattern_trace("transfer"),
                "transfer_locked": await ch.run_pattern_trace(
                    "transfer", disallow_return=True
                ),
                "agent_tool": await ch.run_pattern_trace("agent-tool"),
                "agent_tool_skip": await ch.run_pattern_trace(
                    "agent-tool", skip_summarization=True
                ),
                "collab_task": await ch.run_pattern_trace(
                    "collaborative", collab_mode="task"
                ),
                "collab_1turn": await ch.run_pattern_trace(
                    "collaborative", collab_mode="single_turn"
                ),
            }

        res = asyncio.run(_run_all())

        # Transfer (default chat): Turn 2 goes directly to claims_specialist
        self.assertEqual(res["transfer"]["t1_final_author"], "claims_specialist")
        self.assertEqual(res["transfer"]["t2_first_handler"], "claims_specialist")
        self.assertEqual(res["transfer"]["t2_final_author"], "dispatch")
        self.assertTrue(res["transfer"]["used_transfer"])
        self.assertEqual(res["transfer"]["specialist_branches"], [])

        # Transfer (disallow_transfer_to_parent=True): Turn 2 falls back to dispatch
        self.assertEqual(res["transfer_locked"]["t1_final_author"], "claims_specialist")
        self.assertEqual(res["transfer_locked"]["t2_first_handler"], "dispatch")

        # AgentTool (skip_summarization=False): dispatch owns T1 & T2; fresh specialist session
        self.assertEqual(res["agent_tool"]["t1_final_author"], "dispatch")
        self.assertEqual(res["agent_tool"]["t2_first_handler"], "dispatch")
        self.assertEqual(res["agent_tool"]["t2_final_author"], "dispatch")
        self.assertEqual(res["agent_tool"]["specialist_history_counts"][0], 1)
        self.assertEqual(res["agent_tool"]["specialist_history_counts"][2], 1)

        # AgentTool (skip_summarization=True): fewer dispatch LLM calls, dispatch keeps T2
        self.assertLess(
            res["agent_tool_skip"]["llm_calls_dispatch"],
            res["agent_tool"]["llm_calls_dispatch"],
        )
        self.assertEqual(res["agent_tool_skip"]["t2_first_handler"], "dispatch")

        # Collaborative mode='task': isolated sub-branch, Turn 2 resumes claims, finish_task auto-returns to dispatch
        self.assertEqual(res["collab_task"]["t1_final_author"], "claims_specialist")
        self.assertEqual(res["collab_task"]["t2_first_handler"], "claims_specialist")
        self.assertEqual(res["collab_task"]["t2_final_author"], "dispatch")
        self.assertTrue(res["collab_task"]["used_finish_task"])
        self.assertEqual(len(res["collab_task"]["specialist_branches"]), 1)

        # Collaborative mode='single_turn': dispatch owns T1 & T2; inline per-call sub-branches
        self.assertEqual(res["collab_1turn"]["t1_final_author"], "dispatch")
        self.assertEqual(res["collab_1turn"]["t2_first_handler"], "dispatch")
        self.assertEqual(res["collab_1turn"]["t2_final_author"], "dispatch")
        self.assertEqual(len(res["collab_1turn"]["specialist_branches"]), 2)

    def test_cli_width_and_line_budget(self) -> None:
        import compare_handoffs as ch

        # Inspect wiring width
        wiring = ch.inspect_wiring()
        for line in wiring.splitlines():
            self.assertLessEqual(len(line), 76, f"Wiring line too wide: {line}")
        self.assertLessEqual(len(wiring.splitlines()), 22)

        # Single pattern and all-pattern summary width
        async def _check() -> None:
            results = []
            for pat, kw in [
                ("transfer", {}),
                ("agent-tool", {}),
                ("collaborative", {"collab_mode": "task"}),
                ("collaborative", {"collab_mode": "single_turn"}),
            ]:
                r = await ch.run_pattern_trace(pat, **kw)
                results.append(r)
                rendered = ch.format_single_trace(r)
                for line in rendered.splitlines():
                    self.assertLessEqual(
                        len(line), 76, f"Trace line too wide ({pat}): {line}"
                    )
                self.assertLessEqual(
                    len(rendered.splitlines()),
                    22,
                    f"Trace too tall ({pat}): {len(rendered.splitlines())} lines",
                )
            summary = ch.format_all_summary(results)
            for line in summary.splitlines():
                self.assertLessEqual(len(line), 76, f"Summary line too wide: {line}")
            self.assertLessEqual(len(summary.splitlines()), 22)

        asyncio.run(_check())


if __name__ == "__main__":
    unittest.main(verbosity=2)

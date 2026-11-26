#!/usr/bin/env python3
"""Unit tests for Lesson 6.6 Kestrel Couriers ADK 2.15.1 Graph Workflow.

Run with:
  uv run --with google-adk==2.15.1 python3 -m unittest -v
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
from pathlib import Path
import py_compile
import subprocess
import sys
import unittest

from google.adk import Agent, Event, Runner, Workflow
from google.adk.sessions import InMemorySessionService
from google.adk.workflow._errors import (
    GraphValidationError,
    WorkflowConfigurationError,
)
from google.adk.workflow import JoinNode, node
from google.genai import types

from pydantic import ValidationError

from kestrel_graph import build_claims_workflow, root_agent
from kestrel_graph.workflow import deterministic_synthesis_node
from run_graph_demo import run_case

LAB_DIR = Path(__file__).resolve().parent
FORBIDDEN_TOKENS = (
    "kestrel" + "couriers.com",
    "aiza" + "sy",
    "sk-" + "proj-",
)


class KestrelGraphWorkflowTests(unittest.TestCase):
    """Verify ADK 2.15.1 graph topology, fan-out join, routing, HITL."""

    def test_live_workflow_builds_with_real_llm_agent(self) -> None:
        self.assertIsInstance(root_agent, Workflow)
        self.assertEqual(root_agent.name, "kestrel_claims_graph")
        node_map = {n.name: n for n in root_agent.graph.nodes}
        expected = {
            "__START__",
            "intake_node",
            "parcel_node",
            "weather_node",
            "policy_node",
            "join_checks",
            "risk_router",
            "auto_approve_node",
            "deny_claim_node",
            "human_approval_node",
            "manual_hold_node",
            "synthesis_agent_node",
        }
        self.assertTrue(expected.issubset(node_map.keys()))
        self.assertIsInstance(node_map["join_checks"], JoinNode)
        self.assertTrue(node_map["join_checks"]._requires_all_predecessors)
        synth = node_map["synthesis_agent_node"]
        self.assertIsInstance(synth, Agent)
        self.assertEqual(synth.model, "gemini-3.8-flash")
        self.assertEqual(synth.mode, "single_turn")

    def test_unconditional_cycle_rejected_at_build_time(self) -> None:
        def step_a(node_input: str) -> str:
            return node_input

        def step_b(node_input: str) -> str:
            return node_input

        errs = (ValidationError, GraphValidationError)
        with self.assertRaises(errs) as cm:
            Workflow(
                name="bad_cycle",
                edges=[
                    ("START", step_a, step_b),
                    (step_b, step_a),
                ],
            )
        self.assertIn("Unconditional cycle detected", str(cm.exception))

    def test_unjoined_parallel_terminals_fail(self) -> None:
        def branch_a(node_input: str) -> str:
            return f"A:{node_input}"

        def branch_b(node_input: str) -> str:
            return f"B:{node_input}"

        bad_wf = Workflow(
            name="unjoined_terminals",
            edges=[("START", (branch_a, branch_b))],
        )

        async def _run() -> None:
            svc = InMemorySessionService()
            await svc.create_session(
                app_name="t",
                user_id="u",
                session_id="s",
            )
            runner = Runner(agent=bad_wf, app_name="t", session_service=svc)
            msg = types.Content(
                role="user",
                parts=[types.Part.from_text(text="test")],
            )
            async for _ in runner.run_async(
                user_id="u",
                session_id="s",
                new_message=msg,
            ):
                pass

        prev_level = logging.getLogger("google_adk").level
        logging.getLogger("google_adk").setLevel(logging.CRITICAL)
        try:
            with self.assertRaises(WorkflowConfigurationError):
                asyncio.run(_run())
        finally:
            logging.getLogger("google_adk").setLevel(prev_level)

    def test_low_claim_parallel_fanout_join_and_auto_approve(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            res = asyncio.run(
                run_case("low", local_test=True, branch_delay_s=0.06)
            )
        nodes = res["pass1_nodes"]
        self.assertIsNone(res["interrupt_id"])
        self.assertEqual(res["pass2_nodes"], [])
        self.assertIn("join_checks", nodes)
        join_idx = nodes.index("join_checks")
        for branch in ("parcel_node", "weather_node", "policy_node"):
            self.assertIn(branch, nodes)
            self.assertLess(nodes.index(branch), join_idx)
        router_idx = nodes.index("risk_router")
        auto_idx = nodes.index("auto_approve_node")
        synth_idx = nodes.index("synthesis_agent_node")
        self.assertLess(join_idx, router_idx)
        self.assertLess(router_idx, auto_idx)
        self.assertLess(auto_idx, synth_idx)
        self.assertNotIn("human_approval_node", nodes)
        # 3 branches x 60ms = 180ms seq; parallel join finishes faster
        self.assertLess(res["join_ms"], 150.0)
        self.assertIn("AUTO_APPROVED", res["final_text"])

    def test_high_claim_pauses_at_hitl_and_resumes_cleanly(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            res = asyncio.run(
                run_case("high", local_test=True, branch_delay_s=0.05)
            )
        p1 = res["pass1_nodes"]
        p2 = res["pass2_nodes"]
        self.assertEqual(res["interrupt_id"], "approve_KC-77204")
        self.assertIn("join_checks", p1)
        self.assertIn("risk_router", p1)
        self.assertIn("human_approval_node", p1)
        self.assertNotIn("auto_approve_node", p1)
        self.assertNotIn("synthesis_agent_node", p1)
        # On resume, only synthesis runs; 0 upstream nodes re-run
        self.assertEqual(p2, ["synthesis_agent_node"])
        self.assertIn("SUPERVISOR_APPROVED", res["final_text"])
        self.assertIn("maya.chen", res["final_text"])

    def test_deny_claim_route_skips_hitl_and_auto_approve(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            res = asyncio.run(
                run_case("deny", local_test=True, branch_delay_s=0.02)
            )
        self.assertIsNone(res["interrupt_id"])
        self.assertIn("deny_claim_node", res["pass1_nodes"])
        self.assertNotIn("human_approval_node", res["pass1_nodes"])
        self.assertNotIn("auto_approve_node", res["pass1_nodes"])
        self.assertIn("DENIED", res["final_text"])

    def test_cli_output_width_syntax_and_zero_leaks(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(LAB_DIR / "run_graph_demo.py"),
                "--case",
                "both",
                "--local-test",
                "--branch-delay-ms",
                "30",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        for idx, line in enumerate(proc.stdout.splitlines(), start=1):
            self.assertLessEqual(
                len(line),
                76,
                f"CLI line {idx} > 76 chars ({len(line)}): {line}",
            )

        for path in sorted(LAB_DIR.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.suffix in {".py", ".md", ".sh"}:
                text = path.read_text(encoding="utf-8")
                low = text.lower()
                for token in FORBIDDEN_TOKENS:
                    self.assertNotIn(
                        token,
                        low,
                        f"Leak '{token}' in {path}",
                    )
                for idx, line in enumerate(text.splitlines(), start=1):
                    self.assertLessEqual(
                        len(line),
                        76,
                        f"{path.name}:{idx} exceeds 76 chars ({len(line)})",
                    )
            if path.suffix == ".py":
                py_compile.compile(str(path), doraise=True)

        bash_chk = subprocess.run(
            ["bash", "-n", str(LAB_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(bash_chk.returncode, 0, bash_chk.stderr)


if __name__ == "__main__":
    unittest.main()

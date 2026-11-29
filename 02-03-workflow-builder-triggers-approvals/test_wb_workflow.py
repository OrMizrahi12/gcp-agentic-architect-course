#!/usr/bin/env python3
"""Unit tests for Lesson L2.3 Workflow Builder workbench.

Verified under both stdlib `unittest` and `uv run --with pytest pytest -v`.
"""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

import wb_workflow_sim as sim  # noqa: E402

MAX_COLS = 76
FORBIDDEN_WORDS = (
    "bon" + "us",
    "billing." + "cloud.google.com",
    "kestrel" + "couriers.com",
)
HEBREW_RE = re.compile(r"[\u0590-\u05FF]")


class TestWorkflowBlueprint(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = sim.load_spec()

    def test_all_three_triggers_and_limits_present(self) -> None:
        triggers = self.spec["triggers"]
        self.assertEqual(
            set(triggers.keys()), {"manual", "schedule", "event"}
        )
        self.assertEqual(
            triggers["manual"]["launch_syntax"],
            "@kestrel_employee_delay_refund",
        )
        self.assertEqual(
            triggers["schedule"]["credential_validity_days"], 14
        )
        self.assertEqual(
            triggers["schedule"]["runs_visibility"],
            "Agents -> Runs (not Chats)",
        )
        self.assertEqual(triggers["event"]["connector"], "Jira Cloud")
        self.assertFalse(triggers["event"]["auto_retry_on_error"])

    def test_all_required_step_types_and_node_cap(self) -> None:
        raw = (LAB_DIR / "kestrel_refund_workflow_spec.json").read_text(
            encoding="utf-8"
        )
        for token in (
            '"Filter"',
            '"Loop"',
            '"Condition"',
            '"Approval"',
            '"Request info"',
            '"MCP step (deterministic)"',
            '"Existing agent step"',
            '"Needs Review"',
            '"input-required"',
            '"RequestInput"',
            '"search_for_data": true',
            '"add_or_update_data": true',
        ):
            self.assertIn(token, raw)
        node_count = sim.count_spec_nodes(self.spec)
        self.assertLessEqual(
            node_count, self.spec["limits_verified"]["max_nodes_per_flow"]
        )
        self.assertGreaterEqual(node_count, 9)


class TestWorkflowExecution(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = sim.load_spec()

    def test_trigger_dispatch_three_modes(self) -> None:
        m = sim.dispatch_trigger(
            self.spec, "manual", {"claim_batch_id": "B-01"}
        )
        self.assertEqual(m["trigger"], "Manual")
        with self.assertRaises(ValueError):
            sim.dispatch_trigger(self.spec, "manual", {})
        s = sim.dispatch_trigger(self.spec, "schedule", {})
        self.assertEqual(s["cred_days"], 14)
        e_ok = sim.dispatch_trigger(
            self.spec, "event", {"project": "KSL", "label": "delay-claim"}
        )
        self.assertTrue(e_ok["filter_match"])
        e_no = sim.dispatch_trigger(
            self.spec, "event", {"project": "HR", "label": "other"}
        )
        self.assertFalse(e_no["filter_match"])

    def test_flow_35_auto_vs_140_needs_review(self) -> None:
        rows = sim.run_flow_batch()
        by_id = {r["claim_id"]: r for r in rows}
        self.assertEqual(by_id["CLM-201"]["status"], "COMPLETED")
        self.assertEqual(by_id["CLM-201"]["writes"], 1)
        self.assertEqual(by_id["CLM-202"]["status"], "Needs Review")
        self.assertEqual(by_id["CLM-202"]["writes"], 0)
        self.assertEqual(by_id["CLM-203"]["status"], "SKIPPED")
        self.assertEqual(by_id["CLM-203"]["writes"], 0)

    def test_approval_reject_vs_approve_and_search_dependency(self) -> None:
        clm = sim.SAMPLE_CLAIMS[1]
        rej = sim.resume_approval_run(
            clm, approved=False, reviewer="ops-mgr@kestrel.example"
        )
        self.assertEqual(rej["writes"], 0)
        self.assertEqual(rej["decision"], "REJECTED")

        wait_cc = sim.resume_approval_run(
            clm, approved=True, reviewer="ops-mgr@kestrel.example"
        )
        self.assertEqual(wait_cc["status"], "Needs Review")
        self.assertEqual(wait_cc["writes"], 0)

        ok = sim.resume_approval_run(
            clm,
            approved=True,
            reviewer="ops-mgr@kestrel.example",
            cost_center="CC-OPS-14",
            search_for_data=True,
        )
        self.assertEqual(ok["status"], "COMPLETED")
        self.assertEqual(ok["writes"], 1)
        self.assertEqual(ok["resolved_issue_id"], "KSL-4192")

        # Named Module 2 trap: Write ON + Search OFF -> ENTITY_NOT_FOUND
        bad = sim.resume_approval_run(
            clm,
            approved=True,
            reviewer="ops-mgr@kestrel.example",
            cost_center="CC-OPS-14",
            search_for_data=False,
        )
        self.assertEqual(bad["status"], "ERROR")
        self.assertEqual(bad["writes"], 0)
        self.assertIn("ENTITY_NOT_FOUND", bad["error"])

        # Unapproved write above $50 must pause
        unapproved = sim.execute_connector_write(
            issue_key="KSL-4192",
            search_for_data=True,
            add_or_update_data=True,
            approved=False,
            amount_usd=140.0,
        )
        self.assertEqual(unapproved["status"], "PAUSED_NEEDS_REVIEW")
        self.assertEqual(unapproved["writes"], 0)

    def test_mcp_and_existing_agent_clarifying_pause_resume(self) -> None:
        mcp = sim.call_mcp_delay_proof("KC-88495")
        self.assertTrue(mcp["verified"])
        self.assertEqual(mcp["delay_code"], "HUB-MEM-42H")

        p1 = sim.call_existing_customs_agent(
            task_id="tsk-402",
            explicit_prompt_vars={
                "tracking_id": "KC-88495",
                "delay_code": "HUB-MEM-42H",
                "hs_code": None,
            },
        )
        self.assertEqual(p1["workflow_status"], "Needs Review")
        self.assertIn("input-required", p1["signal"])
        self.assertIn("RequestInput", p1["signal"])
        # Context isolation check: only explicit prompt keys visible
        self.assertEqual(
            p1["visible_vars"], ["delay_code", "hs_code", "tracking_id"]
        )

        p2 = sim.call_existing_customs_agent(
            task_id="tsk-402",
            explicit_prompt_vars={
                "tracking_id": "KC-88495",
                "delay_code": "HUB-MEM-42H",
                "hs_code": None,
            },
            clarifying_reply="HS-8504.40",
        )
        self.assertEqual(p2["task_id"], "tsk-402")
        self.assertEqual(p2["workflow_status"], "RESUMED_OK")
        self.assertIn("HS-8504.40", p2["verdict"])

    def test_four_way_orchestration_selector(self) -> None:
        self.assertEqual(
            sim.select_orchestrator("Employee Jira delay approval in GE"),
            "Workflow Builder",
        )
        self.assertEqual(
            sim.select_orchestrator("Customer bot with pages & routes"),
            "CX Agent Studio",
        )
        self.assertEqual(
            sim.select_orchestrator("iPaaS Salesforce sync and schema map"),
            "App Integration",
        )
        self.assertEqual(
            sim.select_orchestrator("Regional GCP HTTP YAML 1 year wait"),
            "Cloud Workflows",
        )
        self.assertEqual(
            sim.select_orchestrator("Custom code parallel fan-out in VPC"),
            "ADK Graph Code",
        )


class TestHygieneWidthAndCli(unittest.TestCase):
    def test_all_files_width_and_zero_leaks(self) -> None:
        files = (
            "kestrel_refund_workflow_spec.json",
            "wb_workflow_sim.py",
            "wb-workflow-steps-card.md",
            "cleanup.sh",
            "test_wb_workflow.py",
        )
        for name in files:
            text = (LAB_DIR / name).read_text(encoding="utf-8")
            self.assertIsNone(
                HEBREW_RE.search(text), f"Hebrew found in {name}"
            )
            low = text.lower()
            for tok in FORBIDDEN_WORDS:
                self.assertNotIn(tok, low, f"Leak {tok!r} in {name}")
            for idx, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    MAX_COLS,
                    f"{name}:{idx} exceeds {MAX_COLS} cols ({len(line)})",
                )

    def test_cli_steps_width_bash_and_py_compile(self) -> None:
        for step in ("triggers", "flow", "approval", "integrate", "traps"):
            res = subprocess.run(
                [sys.executable, "wb_workflow_sim.py", "--step", step],
                cwd=str(LAB_DIR),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            for idx, line in enumerate(res.stdout.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    MAX_COLS,
                    f"--step {step} line {idx} > {MAX_COLS} ({len(line)})",
                )

        chk_bash = subprocess.run(
            ["bash", "-n", "cleanup.sh"],
            cwd=str(LAB_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(chk_bash.returncode, 0, chk_bash.stderr)

        dry = subprocess.run(
            ["bash", "cleanup.sh", "--dry-run"],
            cwd=str(LAB_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("$0.00/hr", dry.stdout)
        for idx, line in enumerate(dry.stdout.splitlines(), 1):
            self.assertLessEqual(
                len(line),
                MAX_COLS,
                f"cleanup.sh --dry-run line {idx} > {MAX_COLS}",
            )


if __name__ == "__main__":
    unittest.main()

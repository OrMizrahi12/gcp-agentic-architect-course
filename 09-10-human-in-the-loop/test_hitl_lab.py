"""Unit tests for Lesson L9.10 Kestrel Dispatch HITL workbench.

Passes under BOTH bare stdlib unittest AND:
  uv run --with "google-adk==2.15.1" --with pytest pytest -v
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
import subprocess
import sys
import unittest
from pathlib import Path

from adk_hitl_tools import (
    AUTO_APPROVE_LIMIT_USD,
    HAS_ADK,
    LEDGER,
    build_customs_override_workflow,
    build_hitl_tools,
    build_kestrel_hitl_app,
    issue_delay_credit,
    lookup_parcel,
    needs_manager_approval,
)
from workflow_hitl_demo import (
    LOWCODE_APPROVAL_MAP,
    audit_hitl_config,
    run_tool_scenario,
    run_workflow_scenario,
)

LAB_DIR = Path(__file__).resolve().parent
MAX_COLS = 76
FORBIDDEN_LEAK_RE = re.compile(
    r"kestrelcouriers\.com|begin private key|"
    r"console\.cloud\.google\.com/billing|[\u0590-\u05ff]",
    re.IGNORECASE,
)


class TestDomainAndHygiene(unittest.TestCase):
    """Domain logic, low-code map, anti-pattern audit, width & hygiene."""

    def setUp(self) -> None:
        LEDGER.reset()

    def test_threshold_predicate_and_idempotency(self) -> None:
        self.assertEqual(AUTO_APPROVE_LIMIT_USD, 50.0)
        self.assertFalse(needs_manager_approval("KC-90488", 35.0, "sort"))
        self.assertFalse(needs_manager_approval("KC-90488", 50.0, "cap"))
        self.assertTrue(needs_manager_approval("KC-90412", 185.0, "storm"))
        self.assertEqual(lookup_parcel("KC-90412")["status"], "OK")

        first = issue_delay_credit("KC-90488", 35.0, "sort", "key-35")
        replay = issue_delay_credit("KC-90488", 35.0, "sort", "key-35")
        self.assertFalse(first["replayed"])
        self.assertTrue(replay["replayed"])
        self.assertEqual(len(LEDGER.credits), 1)

    def test_lowcode_approval_map_completeness(self) -> None:
        joined = " ".join(
            f"{r['surface']} {r['mechanism']} {r['pause_state']} {r['cue']}"
            for r in LOWCODE_APPROVAL_MAP
        )
        for token in (
            "adk_request_confirmation",
            "RequestInput",
            "TASK_STATE_INPUT_REQUIRED",
            "Approval task",
            "Suspend task",
            "await_callback",
            "Needs Review",
            "end_session",
        ):
            self.assertIn(token, joined)

    def test_audit_catches_section_5_2_antipatterns(self) -> None:
        broken = {
            "is_resumable": False,
            "deployment": "cloud_run",
            "session_service": "in_memory",
            "uses_tool_confirmation": True,
            "tools": [
                {
                    "name": "lookup_parcel",
                    "kind": "read",
                    "require_confirmation": True,
                },
                {
                    "name": "issue_delay_credit",
                    "kind": "write",
                    "require_confirmation": False,
                    "prompt_only_guard": True,
                    "idempotent": False,
                },
            ],
        }
        codes = {f.code for f in audit_hitl_config(broken)}
        self.assertEqual(
            codes,
            {
                "APPROVAL_FATIGUE",
                "PROMPT_ONLY_GUARD",
                "NON_IDEMPOTENT_TOOL",
                "MISSING_RESUMABILITY",
                "STATELESS_SESSION_LOSS",
            },
        )
        # Also verify ADK known session limitation warning
        db_cfg = {
            "is_resumable": True,
            "deployment": "cloud_run",
            "session_service": "vertex_ai_managed",
            "uses_tool_confirmation": True,
            "tools": [],
        }
        self.assertEqual(
            {f.code for f in audit_hitl_config(db_cfg)},
            {"ADK_CONFIRM_SESSION_LIMIT"},
        )

    def test_cli_steps_syntax_width_and_zero_leaks(self) -> None:
        for py_name in (
            "adk_hitl_tools.py",
            "workflow_hitl_demo.py",
            "test_hitl_lab.py",
        ):
            src = (LAB_DIR / py_name).read_text(encoding="utf-8")
            compile(src, str(LAB_DIR / py_name), "exec")

        sh = subprocess.run(
            ["bash", "-n", str(LAB_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(sh.returncode, 0, sh.stderr)

        for fname in (
            "adk_hitl_tools.py",
            "workflow_hitl_demo.py",
            "cleanup.sh",
            "test_hitl_lab.py",
        ):
            text = (LAB_DIR / fname).read_text(encoding="utf-8")
            if fname != "test_hitl_lab.py":
                self.assertIsNone(
                    FORBIDDEN_LEAK_RE.search(text),
                    f"Disallowed pattern in {fname}",
                )
            for i, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    MAX_COLS,
                    f"{fname}:{i} exceeds {MAX_COLS} cols ({len(line)})",
                )

        card_text = (LAB_DIR / "hitl-approval-map-card.md").read_text(
            encoding="utf-8"
        )
        self.assertIsNone(
            FORBIDDEN_LEAK_RE.search(card_text),
            "Disallowed pattern in hitl-approval-map-card.md",
        )
        for i, line in enumerate(card_text.splitlines(), 1):
            self.assertLessEqual(
                len(line),
                MAX_COLS,
                f"hitl-approval-map-card.md:{i} > {MAX_COLS} ({len(line)})",
            )

        for step in ("tool", "workflow", "lowcode", "audit", "all"):
            proc = subprocess.run(
                [
                    sys.executable,
                    str(LAB_DIR / "workflow_hitl_demo.py"),
                    "--step",
                    step,
                ],
                cwd=str(LAB_DIR),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for i, line in enumerate(proc.stdout.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    MAX_COLS,
                    f"--step {step} line {i} > {MAX_COLS} ({len(line)}): "
                    f"{line}",
                )


@unittest.skipUnless(HAS_ADK, "Requires google-adk==2.15.1")
class TestLiveAdkHitl(unittest.TestCase):
    """Live google-adk==2.15.1 tool confirmation & workflow RequestInput."""

    def setUp(self) -> None:
        logging.getLogger("google_adk").setLevel(logging.ERROR)
        LEDGER.reset()

    def test_adk_surface_and_resumability_config(self) -> None:
        import google.adk
        import google.adk.workflow as wf

        self.assertEqual(google.adk.__version__, "2.15.1")
        self.assertFalse(hasattr(wf, "HumanInputNode"))
        app = build_kestrel_hitl_app()
        self.assertTrue(app.resumability_config.is_resumable)
        tools = build_hitl_tools()
        self.assertEqual(len(tools), 3)
        self.assertIn(
            "require_confirmation",
            inspect.signature(type(tools[0]).__init__).parameters,
        )

    def test_read_only_and_low_credit_execute_without_pause(self) -> None:
        lookup = asyncio.run(
            run_tool_scenario(
                tool_name="lookup_parcel",
                tool_args={"parcel_id": "KC-90412"},
            )
        )
        self.assertFalse(lookup["paused"])
        self.assertEqual(lookup["pass1_response"]["status"], "OK")

        low = asyncio.run(
            run_tool_scenario(
                tool_name="issue_delay_credit",
                tool_args={
                    "parcel_id": "KC-90488",
                    "amount_usd": 35.0,
                    "reason": "sort delay",
                },
            )
        )
        self.assertFalse(low["paused"])
        self.assertEqual(low["credits_written"], 1)
        self.assertEqual(low["pass1_response"]["status"], "EXECUTED")

    def test_high_credit_pauses_then_approve_vs_reject_safety(self) -> None:
        approved = asyncio.run(
            run_tool_scenario(
                tool_name="issue_delay_credit",
                tool_args={
                    "parcel_id": "KC-90412",
                    "amount_usd": 185.0,
                    "reason": "weather delay",
                },
                confirm=True,
            )
        )
        self.assertTrue(approved["paused"])
        self.assertEqual(
            approved["confirm_call_name"], "adk_request_confirmation"
        )
        self.assertEqual(approved["side_effects_while_paused"], 0)
        self.assertEqual(approved["credits_written"], 1)
        self.assertEqual(approved["resume_response"]["status"], "EXECUTED")

        rejected = asyncio.run(
            run_tool_scenario(
                tool_name="issue_delay_credit",
                tool_args={
                    "parcel_id": "KC-90412",
                    "amount_usd": 185.0,
                    "reason": "weather delay",
                },
                confirm=False,
            )
        )
        self.assertTrue(rejected["paused"])
        self.assertEqual(rejected["side_effects_while_paused"], 0)
        self.assertEqual(rejected["credits_written"], 0)
        self.assertIn(
            "rejected", rejected["resume_response"]["error"].lower()
        )

    def test_cancel_bool_and_custom_payload_modes(self) -> None:
        # Mode A: unconditional require_confirmation=True on FunctionTool
        bool_ok = asyncio.run(
            run_tool_scenario(
                tool_name="cancel_priority_shipment",
                tool_args={"parcel_id": "KC-90412", "reason": "damaged"},
                confirm=True,
                payload={
                    "approver": "ops-lead@example.com",
                    "ticket_id": "INC-4402",
                },
                use_custom_cancel_payload=False,
            )
        )
        self.assertTrue(bool_ok["paused"])
        self.assertEqual(bool_ok["cancellations_written"], 1)
        self.assertEqual(
            bool_ok["resume_response"]["ticket_id"], "INC-4402"
        )

        # Mode B: custom ToolContext.request_confirmation(hint, payload)
        custom_ok = asyncio.run(
            run_tool_scenario(
                tool_name="cancel_priority_shipment",
                tool_args={"parcel_id": "KC-90412", "reason": "damaged"},
                confirm=True,
                payload={
                    "approver": "ops-lead@example.com",
                    "ticket_id": "INC-4402",
                },
                use_custom_cancel_payload=True,
            )
        )
        self.assertTrue(custom_ok["paused"])
        tc = custom_ok["confirm_args"]["toolConfirmation"]
        self.assertIn("KC-90412", tc["hint"])
        self.assertEqual(tc["payload"], {"approver": "", "ticket_id": ""})
        self.assertEqual(custom_ok["cancellations_written"], 1)

        custom_no = asyncio.run(
            run_tool_scenario(
                tool_name="cancel_priority_shipment",
                tool_args={"parcel_id": "KC-90412", "reason": "damaged"},
                confirm=False,
                use_custom_cancel_payload=True,
            )
        )
        self.assertTrue(custom_no["paused"])
        self.assertEqual(custom_no["cancellations_written"], 0)
        self.assertEqual(custom_no["resume_response"]["status"], "REJECTED")

    def test_graph_workflow_request_input_pause_and_resume(self) -> None:
        wf = build_customs_override_workflow()
        self.assertEqual(wf.name, "kestrel_customs_override")

        res_ok = asyncio.run(run_workflow_scenario(approved=True))
        self.assertEqual(res_ok["paused_event"], "adk_request_input")
        self.assertEqual(res_ok["interrupt_id"], "customs_KC-90510")
        self.assertEqual(res_ok["upstream_runs_pass1"], 1)
        self.assertEqual(res_ok["upstream_reruns_on_resume"], 0)
        self.assertEqual(res_ok["final_output"]["outcome"], "RELEASED")

        res_no = asyncio.run(run_workflow_scenario(approved=False))
        self.assertEqual(
            res_no["final_output"]["outcome"], "HELD_NO_RELEASE"
        )
        self.assertFalse(res_no["final_output"]["side_effect"])


if __name__ == "__main__":
    unittest.main()

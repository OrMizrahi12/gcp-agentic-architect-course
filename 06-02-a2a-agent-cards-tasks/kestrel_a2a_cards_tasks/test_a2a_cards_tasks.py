#!/usr/bin/env python3
"""Unit & integration tests for Lesson 6.2 (A2A: Agent Cards & Tasks).

Runs cleanly under BOTH:
  - bare stdlib: python3 test_a2a_cards_tasks.py
  - full A2A/ADK env:
    uv run --with "google-adk[a2a]==2.15.1" python3 test_a2a_cards_tasks.py
"""

from __future__ import annotations

import asyncio
import importlib.util
import io
from pathlib import Path
import py_compile
import re
import subprocess
import unittest
from contextlib import redirect_stdout

LAB_DIR = Path(__file__).resolve().parent
PKG_DIR = LAB_DIR / "kestrel_claims_a2a"
CARD_MD = LAB_DIR / "a2a-cards-and-tasks-card.md"
CLEANUP_SH = LAB_DIR / "cleanup.sh"

def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


HAS_A2A_ADK = (
    _has_module("google.adk")
    and _has_module("a2a")
    and _has_module("httpx")
)

from kestrel_claims_a2a.agent import (  # noqa: E402
    adjudicate_delay_claim,
    extract_claim_fields,
    request_claim_verification,
)


class TestClaimBusinessLogic(unittest.TestCase):
    """Domain helpers work identically in stdlib and ADK runtimes."""

    def test_extract_fields_turn1_and_turn2(self) -> None:
        t1 = extract_claim_fields("Process delay claim for parcel KC-88412")
        self.assertEqual(t1["parcel_id"], "KC-88412")
        self.assertIsNone(t1["order_id"])
        self.assertFalse(t1["thermal_breach_confirmed"])

        t2 = extract_claim_fields(
            "Order ID is ORD-7741, confirm thermal breach"
        )
        self.assertEqual(t2["order_id"], "ORD-7741")
        self.assertTrue(t2["thermal_breach_confirmed"])

    def test_adjudicate_approved_and_rejected(self) -> None:
        ok = adjudicate_delay_claim("KC-88412", "ORD-7741", True)
        self.assertEqual(ok["claim_id"], "CLM-88412")
        self.assertEqual(ok["status"], "APPROVED_ESCALATION")
        self.assertEqual(ok["amount_usd"], 68.0)

        mismatch = adjudicate_delay_claim("KC-88412", "ORD-9999", True)
        self.assertEqual(mismatch["status"], "DENIED_ORDER_MISMATCH")

        pending = adjudicate_delay_claim("KC-88412", "ORD-7741", False)
        self.assertEqual(pending["status"], "PENDING_THERMAL_CONFIRM")

        invalid = adjudicate_delay_claim("BAD-ID", "ORD-7741", True)
        self.assertEqual(invalid["status"], "REJECTED_INVALID_PARCEL")

    def test_request_claim_verification_payload(self) -> None:
        res = request_claim_verification("kc-88412", ["order_id"])
        self.assertEqual(res["status"], "pending_input")
        self.assertEqual(res["parcel_id"], "KC-88412")
        self.assertIn("taskId", res["instructions"])


class TestStaticQualityAndHygiene(unittest.TestCase):
    """Syntax, <=76-char terminal legibility, and zero-leak verification."""

    def test_py_compile_all_python_files(self) -> None:
        py_files = sorted(LAB_DIR.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 4)
        for path in py_files:
            py_compile.compile(str(path), doraise=True)

    def test_cleanup_script_syntax_and_dry_run(self) -> None:
        res = subprocess.run(
            ["bash", "-n", str(CLEANUP_SH)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)

        dry = subprocess.run(
            ["bash", str(CLEANUP_SH), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, msg=dry.stderr)
        self.assertIn("$0.00/hr", dry.stdout)

    def test_exam_card_width_and_required_concepts(self) -> None:
        lines = CARD_MD.read_text(encoding="utf-8").splitlines()
        too_wide = [
            (i + 1, len(ln), ln)
            for i, ln in enumerate(lines)
            if len(ln) > 76
        ]
        self.assertEqual(too_wide, [], msg=f"Lines > 76 chars: {too_wide}")
        body = "\n".join(lines)
        for required in (
            "/.well-known/agent-card.json",
            "/.well-known/agent.json",
            "INPUT_REQUIRED",
            "AUTH_REQUIRED",
            "COMPLETED",
            "Artifact",
            "contextId",
            "to_a2a",
            "Opacity",
            "Four Named Section 3.3 Exam Traps",
        ):
            self.assertIn(required, body)

    def test_zero_leaks_and_confidentiality(self) -> None:
        forbidden_patterns = [
            re.compile("kestrelcouriers" + r"\.com", re.I),
            re.compile(r"[\u0590-\u05FF]"),
            re.compile(r"\b" + "bon" + r"us\b", re.I),
            re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
            re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----"),
        ]
        for path in sorted(LAB_DIR.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.suffix not in {".py", ".md", ".sh", ".json", ".txt"}:
                continue
            content = path.read_text(encoding="utf-8")
            for pat in forbidden_patterns:
                self.assertIsNone(
                    pat.search(content),
                    msg=f"Forbidden pattern {pat.pattern!r} found in {path}",
                )


@unittest.skipUnless(
    HAS_A2A_ADK, "Run under uv --with 'google-adk[a2a]==2.15.1' for live A2A"
)
class TestLiveAdkA2aProtocol(unittest.TestCase):
    """Live A2A v1.0 + ADK 2.15.1 to_a2a() end-to-end tests."""

    def test_agent_card_discovery_and_legacy_404(self) -> None:
        from trace_a2a_lifecycle import parse_args, run_trace

        buf = io.StringIO()
        with redirect_stdout(buf):
            res = asyncio.run(
                run_trace(parse_args(["--card", "--local-executor"]))
            )
        card_res = res["card"]
        self.assertEqual(card_res["status_current"], 200)
        self.assertEqual(card_res["status_legacy"], 404)

        card = card_res["card"]
        self.assertEqual(card["name"], "Kestrel Claims Specialist")
        self.assertEqual(card["supportedInterfaces"][0]["protocolBinding"], "JSONRPC")
        self.assertEqual(card["supportedInterfaces"][0]["protocolVersion"], "1.0")
        self.assertTrue(card["capabilities"]["streaming"])
        self.assertIn("bearerAuth", card["securitySchemes"])
        self.assertEqual(len(card["skills"]), 2)

        # Ensure every printed line stays <= 76 chars for clean terminal output
        for line in buf.getvalue().splitlines():
            self.assertLessEqual(len(line), 76, msg=f"Wide line: {line!r}")

    def test_extended_card_exposes_supervisor_skill(self) -> None:
        from kestrel_claims_a2a.server import build_extended_agent_card

        ext = build_extended_agent_card()
        self.assertTrue(ext.capabilities.extended_agent_card)
        skill_ids = [s.id for s in ext.skills]
        self.assertIn("override-escalation-cap", skill_ids)

    def test_task_lifecycle_input_required_artifact_and_terminal_guard(
        self,
    ) -> None:
        from trace_a2a_lifecycle import parse_args, run_trace

        buf = io.StringIO()
        with redirect_stdout(buf):
            res = asyncio.run(
                run_trace(parse_args(["--task-lifecycle", "--local-executor"]))
            )
        lc = res["lifecycle"]

        self.assertEqual(
            lc["turn1_states"],
            [
                "TASK_STATE_SUBMITTED",
                "TASK_STATE_WORKING",
                "TASK_STATE_INPUT_REQUIRED",
            ],
        )
        self.assertEqual(
            lc["turn2_states"],
            ["TASK_STATE_WORKING", "TASK_STATE_COMPLETED"],
        )
        self.assertTrue(lc["same_task_on_resume"])
        self.assertTrue(lc["same_context_on_resume"])
        self.assertEqual(lc["final_state"], "TASK_STATE_COMPLETED")
        self.assertIsNotNone(lc["artifact"])
        self.assertEqual(lc["artifact"]["claim_id"], "CLM-88412")
        self.assertEqual(lc["artifact"]["status"], "APPROVED_ESCALATION")
        self.assertEqual(lc["artifact"]["amount_usd"], 68.0)

        # Terminal immutability guard
        self.assertEqual(lc["terminal_error_code"], -32004)
        self.assertEqual(lc["terminal_error_reason"], "UNSUPPORTED_OPERATION")

        # Follow-up creates new taskId under the SAME contextId
        self.assertNotEqual(lc["followup_task_id"], lc["task_id"])
        self.assertTrue(lc["followup_same_context"])

        for line in buf.getvalue().splitlines():
            self.assertLessEqual(len(line), 76, msg=f"Wide line: {line!r}")

    def test_auto_generated_agent_card_works_with_root_agent(self) -> None:
        import httpx
        from kestrel_claims_a2a.server import create_a2a_app

        async def _check() -> dict:
            app = create_a2a_app(mode="llm", use_auto_card=True)
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url="http://127.0.0.1:8001",
                ) as client:
                    r = await client.get("/.well-known/agent-card.json")
                    self.assertEqual(r.status_code, 200)
                    return r.json()

        auto_card = asyncio.run(_check())
        self.assertEqual(auto_card["name"], "kestrel_claims_specialist")
        skill_names = {s["name"] for s in auto_card["skills"]}
        self.assertIn("request_claim_verification", skill_names)
        self.assertIn("adjudicate_delay_claim", skill_names)


if __name__ == "__main__":
    unittest.main(verbosity=2)

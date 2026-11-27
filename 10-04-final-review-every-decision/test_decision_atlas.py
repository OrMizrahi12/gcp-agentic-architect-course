#!/usr/bin/env python3
"""Unit tests for Lesson 10.4 Master Decision Atlas CLI and Reference Card.

Verifies:
- All 20 CLI screens fit strictly <= 76 cols x <= 24 rows (0 wraps).
- VT100 cursor hide/restore (\x1b[?25l / \x1b[?25h) executes in try/finally.
- All 5 Exam Guide sections sum to 100% and cover key verified facts.
- All 10 Rapid-Fire constraints are balanced (2 per section) and validated.
- master-decision-atlas-card.md fits <= 76 cols on every single line.
- py_compile clean and all CLI flags render cleanly.
- Output text stays clean ASCII/UTF-8 learner-ready formatting.
"""

from __future__ import annotations

import io
import py_compile
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ATLAS_DIR = Path(__file__).resolve().parent
if str(ATLAS_DIR) not in sys.path:
    sys.path.insert(0, str(ATLAS_DIR))

import decision_atlas as da  # noqa: E402

CARD_PATH = ATLAS_DIR / "master-decision-atlas-card.md"
CLI_PATH = ATLAS_DIR / "decision_atlas.py"


class TestDecisionAtlas(unittest.TestCase):
    def test_01_all_screens_within_76x24(self) -> None:
        count, max_w, max_h = da.check_all_layouts()
        self.assertEqual(count, 20)
        self.assertLessEqual(max_w, 76)
        self.assertLessEqual(max_h, 24)
        proc = subprocess.run(
            [sys.executable, str(CLI_PATH), "--check-layout"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("LAYOUT CHECK PASS: 20 screens", proc.stdout)
        self.assertIn("0 wraps, 0 overflows", proc.stdout)

    def test_02_cursor_hide_restore_in_try_finally(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            with da.hidden_cursor(True):
                sys.stdout.write("BODY")
        out = buf.getvalue()
        self.assertTrue(out.startswith(da.HIDE_CURSOR))
        self.assertTrue(out.endswith(da.SHOW_CURSOR))
        self.assertIn("BODY", out)

        buf_err = io.StringIO()
        with self.assertRaises(RuntimeError):
            with redirect_stdout(buf_err):
                with da.hidden_cursor(True):
                    raise RuntimeError("boom")
        err_out = buf_err.getvalue()
        self.assertTrue(err_out.startswith(da.HIDE_CURSOR))
        self.assertTrue(err_out.endswith(da.SHOW_CURSOR))

        cli_src = CLI_PATH.read_text(encoding="utf-8")
        self.assertIn("try:", cli_src)
        self.assertIn("finally:", cli_src)
        self.assertIn("\\x1b[?25l", cli_src)
        self.assertIn("\\x1b[?25h", cli_src)

    def test_03_all_five_exam_sections_and_facts(self) -> None:
        self.assertEqual(len(da.SECTION_WEIGHTS), 5)
        self.assertEqual(sum(row[2] for row in da.SECTION_WEIGHTS), 100)

        s1 = "\n".join(da.render_sec1())
        for tok in ("Gemini Enterprise", "CX Agent Studio", "App Integration", "Cloud Workflows", "ADK 2.15.1", "end_session", "await_callback", "Needs Review"):
            self.assertIn(tok, s1)

        s2 = "\n".join(da.render_sec2())
        for tok in ("Antigravity", "CLAUDE_CODE_USE_VERTEX=1", "$0.20/hr", "gVisor", "v1.16.0", "PreToolUse"):
            self.assertIn(tok, s2)

        s3 = "\n".join(da.render_sec3())
        for tok in ("3.5-flash-lite", "3.8-flash", "Gemini 4", "95%", "Firestore", "Memorystore", "365d", "2026-07-28", "v1.0.1", "-32004", "v1.18.0", "$0.00"):
            self.assertIn(tok, s3)

        s4 = "\n".join(da.render_sec4())
        for tok in (".evalset.json", "ANY_ORDER", "SAFETY", "OnlineEvaluator", "max_inst=100", "60m", "168h", "@sha256:", "--otel_to_cloud", "max_llm_calls", "generate_loss_clusters", "1.8x", "97.5%"):
            self.assertIn(tok, s4)

        s5 = "\n".join(da.render_sec5())
        for tok in ("SPIFFE", "3LO", "is_agentic=true", "privateLogViewer", "PAB v4", "CLIENT_TO_AGENT", "AGENT_TO_ANYWHERE", "DRY_RUN", "Cloud Armor", "floorSettingsAdmin", "tools/list", "RequestInput"):
            self.assertIn(tok, s5)

    def test_04_ten_rapid_fire_constraints_balanced(self) -> None:
        self.assertEqual(len(da.RAPID_FIRE_ITEMS), 10)
        by_sec: dict[str, int] = {}
        for idx, item in enumerate(da.RAPID_FIRE_ITEMS, start=1):
            self.assertEqual(item.item_id, idx)
            by_sec[item.section] = by_sec.get(item.section, 0) + 1
            self.assertTrue(item.constraint_lines)
            self.assertTrue(item.winner_lines)
            self.assertTrue(item.eliminated_lines)
            self.assertTrue(item.mechanism_lines)
            card = "\n".join(da.render_rapid_fire_card(idx, masked=False))
            self.assertIn(f"RAPID-FIRE #{idx:02d} / 10", card)
            self.assertIn("VERIFIED", card)
        self.assertEqual(
            by_sec,
            {
                "Section 1": 2,
                "Section 2": 2,
                "Section 3": 2,
                "Section 4": 2,
                "Section 5": 2,
            },
        )
        masked = "\n".join(da.render_rapid_fire_card(5, masked=True))
        self.assertIn("PREDICT", masked)
        self.assertNotIn("single-region EU", masked)
        with self.assertRaises(ValueError):
            da.render_rapid_fire_card(0)
        with self.assertRaises(ValueError):
            da.render_rapid_fire_card(11)

    def test_05_master_card_width_and_completeness(self) -> None:
        self.assertTrue(CARD_PATH.is_file())
        lines = CARD_PATH.read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(len(lines), 100)
        over = [(i + 1, len(ln), ln) for i, ln in enumerate(lines) if len(ln) > 76]
        self.assertEqual(over, [], f"Card lines exceed 76 cols: {over}")
        full = "\n".join(lines)
        for sec_hdr in ("SECTION 1", "SECTION 2", "SECTION 3", "SECTION 4", "SECTION 5", "10-CONSTRAINT RAPID-FIRE"):
            self.assertIn(sec_hdr, full)
        for num in range(1, 11):
            self.assertIn(f"#{num:02d} S", full)

    def test_06_cli_steps_and_py_compile(self) -> None:
        py_compile.compile(str(CLI_PATH), doraise=True)
        py_compile.compile(str(Path(__file__).resolve()), doraise=True)
        for step in ("overview", "sec1", "sec2", "sec3", "sec4", "sec5", "rapid-fire", "traps", "all"):
            proc = subprocess.run(
                [sys.executable, str(CLI_PATH), "--step", step, "--no-color"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertTrue(proc.stdout.strip())
        proc_id = subprocess.run(
            [sys.executable, str(CLI_PATH), "--step", "rapid-fire", "--id", "9", "--hide-cursor"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertTrue(proc_id.stdout.startswith(da.HIDE_CURSOR))
        self.assertTrue(proc_id.stdout.endswith(da.SHOW_CURSOR))
        self.assertIn("Org PAB v4", proc_id.stdout)

    def test_07_top_ten_traps_and_overview_integrity(self) -> None:
        traps = "\n".join(da.render_traps())
        self.assertIn("TOP 10 COURSE-WIDE FATAL EXAM TRAPS", traps)
        for sec_tag in ("[S1]", "[S2]", "[S3]", "[S4]", "[S5]"):
            self.assertEqual(traps.count(sec_tag), 2, f"Expected 2 traps for {sec_tag}")
        ov = "\n".join(da.render_overview())
        self.assertIn("MASTER DECISION ATLAS", ov)
        self.assertIn("100% PASS", ov)
        self.assertIn("S3 + S4 = 55%", ov)


if __name__ == "__main__":
    unittest.main(verbosity=2)

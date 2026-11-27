#!/usr/bin/env python3
"""Unit tests for Lesson 10.5 Exam Day & Post-Exam Companion kit.

Verifies:
  1. py_compile clean on kit Python modules.
  2. check_all_layouts() and --check-layout CLI pass within <= 76x24 bounds.
  3. Every CLI --step (timeline, checklist, part2, recert, all) fits strictly
     within <= 76 columns x <= 24 rows with zero wraps.
  4. Printable exam-day-checklist-card.md has every line <= 76 columns.
  5. Exact verified certification policy figures and cross-artifact parity.
  6. VT100 hidden_cursor context manager cleanly hides and restores cursor.
"""

from __future__ import annotations

import io
import py_compile
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

KIT_DIR = Path(__file__).resolve().parent
CLI_PY = KIT_DIR / "exam_day_checklist.py"
CARD_MD = KIT_DIR / "exam-day-checklist-card.md"

sys.path.insert(0, str(KIT_DIR))
import exam_day_checklist as kit  # noqa: E402


class TestExamDayKit(unittest.TestCase):
    def test_py_compile_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            for path in (CLI_PY, Path(__file__).resolve()):
                py_compile.compile(
                    str(path),
                    cfile=str(Path(tmpdir) / f"{path.stem}.pyc"),
                    doraise=True,
                )

    def test_check_all_layouts_pass(self) -> None:
        count, max_w, max_h = kit.check_all_layouts()
        self.assertEqual(count, 5)
        self.assertLessEqual(max_w, kit.MAX_COLS)
        self.assertLessEqual(max_h, kit.MAX_ROWS)

        proc = subprocess.run(
            [sys.executable, str(CLI_PY), "--check-layout"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("LAYOUT CHECK PASS", proc.stdout)

    def test_all_cli_steps_within_76x24_bounds(self) -> None:
        for step in ("timeline", "checklist", "part2", "recert", "all"):
            proc = subprocess.run(
                [sys.executable, str(CLI_PY), "--step", step],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"--step {step} failed: {proc.stderr}",
            )
            lines = proc.stdout.splitlines()
            self.assertGreater(len(lines), 10, f"--step {step} too short")
            self.assertLessEqual(
                len(lines),
                kit.MAX_ROWS,
                f"--step {step} has {len(lines)} rows (> {kit.MAX_ROWS})",
            )
            for idx, line in enumerate(lines, 1):
                self.assertLessEqual(
                    len(line),
                    kit.MAX_COLS,
                    f"--step {step} line {idx} is {len(line)} cols (> {kit.MAX_COLS}): {line!r}",
                )

    def test_card_markdown_width_max_76(self) -> None:
        self.assertTrue(CARD_MD.is_file(), f"Missing {CARD_MD}")
        lines = CARD_MD.read_text(encoding="utf-8").splitlines()
        self.assertGreater(len(lines), 40)
        for idx, line in enumerate(lines, 1):
            self.assertLessEqual(
                len(line),
                76,
                f"Card line {idx} exceeds 76 cols ({len(line)}): {line!r}",
            )

    def test_verified_policy_figures_and_parity(self) -> None:
        card = CARD_MD.read_text(encoding="utf-8")
        all_cli = "\n".join(fn() for fn in kit.STEP_RENDERERS.values())

        self.assertEqual(kit.POLICIES["fee_usd"], 200)
        self.assertEqual(kit.POLICIES["part1_hours"], 2)
        self.assertEqual(kit.POLICIES["part1_questions"], "50-60")
        self.assertEqual(kit.POLICIES["reschedule_free_hours"], 24)
        self.assertEqual(kit.POLICIES["official_result_business_days"], "7-10")
        self.assertEqual(kit.POLICIES["retake_wait_days"], (14, 60, 365))
        self.assertEqual(kit.POLICIES["retake_max_attempts"], 4)
        self.assertEqual(kit.POLICIES["part2_window_months"], 2)
        self.assertEqual(kit.POLICIES["part2_lab_count"], 2)
        self.assertEqual(kit.POLICIES["paa_validity_years"], 1)
        self.assertEqual(kit.POLICIES["standard_prof_validity_years"], 2)
        self.assertEqual(kit.POLICIES["standard_prof_renewal_days"], 60)

        required_tokens = (
            "$200",
            "CM Connect",
            "Google Skills",
            "Pearson",
            "OnVUE",
            "Credly",
            "14",
            "60",
            "365",
            "24",
            "2026-11-26",
            "Extra",
        )
        for token in required_tokens:
            self.assertIn(token, card, f"Missing {token!r} in checklist card")
            self.assertIn(token, all_cli, f"Missing {token!r} in CLI output")

        for blob_name, blob in (("card", card), ("cli", all_cli)):
            self.assertRegex(
                blob, r"7[–-]10\s+(?:bus|business)", f"Missing 7-10 bus days in {blob_name}"
            )
            self.assertRegex(
                blob, r"2[–-]mo|2\s+month", f"Missing 2-month lab window in {blob_name}"
            )
            self.assertRegex(
                blob,
                r"1[–\-\s]year|1\s+YEAR|1\s+YR|1-yr",
                f"Missing 1-year PAA validity in {blob_name}",
            )

    def test_hidden_cursor_context_manager(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            try:
                with kit.hidden_cursor(True):
                    raise RuntimeError("simulated interrupt")
            except RuntimeError:
                pass
        out = buf.getvalue()
        self.assertIn(kit.HIDE_CURSOR, out)
        self.assertIn(kit.SHOW_CURSOR, out)


if __name__ == "__main__":
    unittest.main()

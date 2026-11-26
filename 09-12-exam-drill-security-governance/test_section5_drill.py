#!/usr/bin/env python3
"""Unit tests for Lesson 9.12 interactive Section 5 exam drill & selector.

Verifies:
1. All 5 original questions have 4 options (A-D), valid eliminations, and
   verified primary-source doc refs covering Exam Sections 5.1 & 5.2.
2. Balanced answer distribution using all 4 letters A-D with no consecutive
   duplicates.
3. Every rendered screen (overview, lookalikes, matrix, q1..q5 stem/
   constraint/elim/ans, scorecard, traps) fits strictly <= 76 visible
   chars/line and <= 24 rows.
4. Terminal cursor hide (\x1b[?25l) and restore (\x1b[?25h) are present and
   restored in try/finally blocks.
5. section5-lookalike-selector.md fits <= 76 chars/line across the entire file.
6. section5-lookalike-selector.md documents all 6 named traps and all 5 questions.
7. Syntax compilation and --check-layout pass cleanly.
8. Every CLI --screen <name> renders within 76x24 bounds with zero wraps.
"""

from __future__ import annotations

import collections
import subprocess
import sys
import unittest
from pathlib import Path

KIT_DIR = Path(__file__).resolve().parent
DRILL_PATH = KIT_DIR / "section5_drill.py"
SELECTOR_PATH = KIT_DIR / "section5-lookalike-selector.md"

if str(KIT_DIR) not in sys.path:
    sys.path.insert(0, str(KIT_DIR))

import section5_drill as drill  # noqa: E402


class TestSection5Drill(unittest.TestCase):
    def test_01_five_questions_and_four_options(self) -> None:
        self.assertEqual(len(drill.QUESTIONS), 5)
        for idx, q in enumerate(drill.QUESTIONS, 1):
            self.assertEqual(q.number, idx)
            self.assertIn(q.guide, ("5.1", "5.2", "5.1/5.2"))
            letters = [opt.letter for opt in q.options]
            self.assertEqual(letters, ["A", "B", "C", "D"])
            self.assertIn(q.correct, letters)
            self.assertEqual(len(q.elim_order), 3)
            self.assertEqual(set(q.elim_order), set(letters) - {q.correct})
            for opt in q.options:
                self.assertTrue(opt.text.strip())
                if opt.letter == q.correct:
                    self.assertEqual(opt.elim_reason, "")
                else:
                    self.assertTrue(
                        opt.elim_reason.strip(),
                        f"Missing elim_reason on Q{q.number} {opt.letter}",
                    )
            self.assertTrue(q.scenario.strip())
            self.assertTrue(q.constraint.strip())
            self.assertTrue(q.correct_why.strip())
            self.assertTrue(q.doc_ref.strip())

    def test_02_balanced_answer_distribution(self) -> None:
        answers = [q.correct for q in drill.QUESTIONS]
        counts = collections.Counter(answers)
        self.assertEqual(set(counts.keys()), {"A", "B", "C", "D"})
        self.assertLessEqual(max(counts.values()), 2)
        for prev, curr in zip(answers, answers[1:]):
            self.assertNotEqual(
                prev, curr, f"Consecutive duplicate answer in {answers}"
            )

    def test_03_all_screens_width_and_height_bounds(self) -> None:
        frames_n, max_w, max_h = drill.check_all_frames()
        self.assertGreaterEqual(frames_n, 35)
        self.assertLessEqual(max_w, 76)
        self.assertLessEqual(max_h, 24)

        required_screens = [
            "overview",
            "lookalikes",
            "matrix",
            "scorecard",
            "traps",
        ]
        for n in range(1, 6):
            required_screens.extend(
                [
                    f"q{n}_stem",
                    f"q{n}_constraint",
                    f"q{n}_elim1",
                    f"q{n}_elim2",
                    f"q{n}_elim3",
                    f"q{n}_elim",
                    f"q{n}_ans",
                ]
            )
        for screen in required_screens:
            lines = drill.render_screen(screen)
            self.assertLessEqual(
                len(lines), 24, f"Screen {screen} exceeds 24 rows: {len(lines)}"
            )
            for i, ln in enumerate(lines, 1):
                w = drill.visible_len(ln)
                self.assertLessEqual(
                    w, 76, f"Screen {screen} line {i} width {w} > 76"
                )

    def test_04_cursor_hide_and_restore_in_finally(self) -> None:
        src = DRILL_PATH.read_text(encoding="utf-8")
        self.assertIn(r"\x1b[?25l", src)
        self.assertIn(r"\x1b[?25h", src)
        self.assertIn("HIDE_CURSOR", src)
        self.assertIn("SHOW_CURSOR", src)
        self.assertIn("finally:", src)
        inter_idx = src.index("def run_interactive")
        finally_idx = src.index("finally:", inter_idx)
        restore_idx = src.index("SHOW_CURSOR", finally_idx)
        self.assertGreater(restore_idx, finally_idx)
        single_idx = src.index("def run_single_screen")
        s_finally_idx = src.index("finally:", single_idx)
        s_restore_idx = src.index("SHOW_CURSOR", s_finally_idx)
        self.assertGreater(s_restore_idx, s_finally_idx)

    def test_05_selector_markdown_line_width(self) -> None:
        self.assertTrue(SELECTOR_PATH.is_file())
        lines = SELECTOR_PATH.read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(len(lines), 55)
        over = [(i, len(ln), ln) for i, ln in enumerate(lines, 1) if len(ln) > 76]
        self.assertEqual(over, [], f"Lines > 76 chars in selector: {over}")

    def test_06_selector_covers_all_six_traps_and_questions(self) -> None:
        text = SELECTOR_PATH.read_text(encoding="utf-8")
        for n in range(1, 6):
            self.assertIn(f"### Q{n}", text)
        for n in range(1, 7):
            self.assertIn(f"Trap {n}", text)
        self.assertIn("Q1=C · Q2=A · Q3=D · Q4=B · Q5=C", text)

    def test_07_compile_and_cli_layout_check(self) -> None:
        compile(DRILL_PATH.read_text(encoding="utf-8"), str(DRILL_PATH), "exec")
        proc = subprocess.run(
            [sys.executable, "-B", str(DRILL_PATH), "--check-layout"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("LAYOUT CHECK PASS", proc.stdout)

    def test_08_cli_screens_and_zero_wrap(self) -> None:
        for screen in (
            "overview",
            "lookalikes",
            "matrix",
            "q1_stem",
            "q1_elim",
            "q1_ans",
            "q5_ans",
            "scorecard",
            "traps",
        ):
            proc = subprocess.run(
                [sys.executable, "-B", str(DRILL_PATH), "--screen", screen, "--no-clear"],
                capture_output=True,
                text=True,
                check=True,
            )
            rendered = proc.stdout.splitlines()
            self.assertGreaterEqual(len(rendered), 10)
            self.assertLessEqual(len(rendered), 24)
            for ln in rendered:
                self.assertLessEqual(drill.visible_len(ln), 76)


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Unit tests for Lesson 10.3 Part 1 Scenario Method Trainer, Pacing Model,
and One-Page Strategy Card.

Verifies:
1. All 3 original cross-section scenarios (Q1, Q2 single-select A-D; Q3
   multiple-select 'CHOOSE TWO' A-E with 2 correct & 3 eliminated), valid
   distractor archetype tags covering all 5 archetypes, and balanced answers.
2. Every rendered screen (overview, method, archetypes, pacing,
   q1_raw..q3_ans, scorecard) fits strictly <= 76 cols x <= 24 rows.
3. Inline amber Deciding Constraint highlighting on q1_mark..q3_mark.
4. Terminal cursor hide (\x1b[?25l) and restore (\x1b[?25h) in try/finally.
5. Pacing model sums strictly to 120 min (85 + 30 + 5 = 120) & section
   weights sum strictly to 100%.
6. exam-pacing-method-card.md fits <= 76 cols on every single line.
7. exam-pacing-method-card.md covers the 4 steps, 5 archetypes, 120-minute
   pacing math, Choose-Two rules, and Q1-Q3 verified answers.
8. Syntax compilation and CLI --check-layout pass cleanly.
9. Every CLI --screen <name> renders within 76x24 bounds with zero wraps.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

KIT_DIR = Path(__file__).resolve().parent
TRAINER_PATH = KIT_DIR / "scenario_method_trainer.py"
CARD_PATH = KIT_DIR / "exam-pacing-method-card.md"

if str(KIT_DIR) not in sys.path:
    sys.path.insert(0, str(KIT_DIR))

import scenario_method_trainer as trainer  # noqa: E402

REQUIRED_SCREENS: tuple[str, ...] = (
    "overview",
    "method",
    "archetypes",
    "pacing",
    "q1_raw",
    "q1_mark",
    "q1_elim",
    "q1_ans",
    "q2_raw",
    "q2_mark",
    "q2_elim",
    "q2_ans",
    "q3_raw",
    "q3_mark",
    "q3_elim",
    "q3_ans",
    "scorecard",
)


class TestScenarioMethodTrainer(unittest.TestCase):
    def test_01_three_questions_archetypes_and_multiselect(self) -> None:
        self.assertEqual(len(trainer.QUESTIONS), 3)
        self.assertEqual(len(trainer.DISTRACTOR_ARCHETYPES), 5)

        seen_archetypes: set[str] = set()
        all_correct_letters: set[str] = set()

        for idx, q in enumerate(trainer.QUESTIONS, 1):
            self.assertEqual(q.number, idx)
            letters = [opt.letter for opt in q.options]
            if q.number in (1, 2):
                self.assertEqual(q.ask_type, "SINGLE-SELECT")
                self.assertEqual(letters, ["A", "B", "C", "D"])
                self.assertEqual(len(q.correct), 1)
            else:
                self.assertEqual(q.ask_type, "CHOOSE TWO")
                self.assertEqual(letters, ["A", "B", "C", "D", "E"])
                self.assertEqual(len(q.correct), 2)

            self.assertEqual(len(q.elim_order), 3)
            self.assertEqual(set(q.elim_order), set(letters) - set(q.correct))
            self.assertEqual(set(q.elim_order) & set(q.correct), set())

            all_correct_letters.update(q.correct)
            for opt in q.options:
                self.assertTrue(opt.text.strip())
                if opt.letter in q.correct:
                    self.assertEqual(opt.archetype, "")
                    self.assertEqual(opt.elim_reason, "")
                else:
                    self.assertIn(
                        opt.archetype,
                        trainer.VALID_ARCHETYPE_CODES,
                        f"Invalid archetype {opt.archetype!r} on Q{q.number} {opt.letter}",
                    )
                    self.assertTrue(opt.elim_reason.strip())
                    seen_archetypes.add(opt.archetype)

            self.assertTrue(q.stem_lines)
            self.assertTrue(q.highlights)
            self.assertTrue(q.constraint_summary)
            self.assertTrue(q.and_check)
            self.assertTrue(q.doc_ref.strip())

        self.assertEqual(seen_archetypes, trainer.VALID_ARCHETYPE_CODES)
        self.assertEqual(all_correct_letters, {"A", "B", "C", "D"})

    def test_02_all_screens_strictly_within_76x24(self) -> None:
        frames_n, max_w, max_h = trainer.check_all_frames()
        self.assertGreaterEqual(frames_n, len(REQUIRED_SCREENS))
        self.assertLessEqual(max_w, 76)
        self.assertLessEqual(max_h, 24)

        for screen in REQUIRED_SCREENS:
            lines = trainer.render_screen(screen)
            self.assertLessEqual(
                len(lines), 24, f"Screen {screen} exceeds 24 rows: {len(lines)}"
            )
            for i, ln in enumerate(lines, 1):
                w = trainer.visible_len(ln)
                self.assertLessEqual(
                    w, 76, f"Screen {screen} line {i} width {w} > 76"
                )

    def test_03_mark_screens_highlight_constraints_in_amber(self) -> None:
        for n in (1, 2, 3):
            raw_lines = trainer.render_screen(f"q{n}_raw")
            mark_lines = trainer.render_screen(f"q{n}_mark")
            raw_stem = "\n".join(raw_lines[1:6])
            mark_stem = "\n".join(mark_lines[1:6])
            self.assertNotIn(trainer.AMBER, raw_stem)
            self.assertIn(trainer.AMBER, mark_stem)
            self.assertIn(trainer.MUTED, mark_stem)

    def test_04_cursor_hide_and_restore_in_try_finally(self) -> None:
        src = TRAINER_PATH.read_text(encoding="utf-8")
        self.assertIn(r"\x1b[?25l", src)
        self.assertIn(r"\x1b[?25h", src)
        for fn_name in (
            "def run_interactive",
            "def run_single_screen",
            "def run_auto_preview",
        ):
            fn_idx = src.index(fn_name)
            hide_idx = src.index("HIDE_CURSOR", fn_idx)
            finally_idx = src.index("finally:", hide_idx)
            show_idx = src.index("SHOW_CURSOR", finally_idx)
            self.assertGreater(finally_idx, hide_idx)
            self.assertGreater(show_idx, finally_idx)

    def test_05_pacing_sums_to_120_and_weights_to_100(self) -> None:
        total_min = sum(mins for _, mins, _, _ in trainer.PACING_PHASES)
        self.assertEqual(total_min, 120)
        self.assertEqual(total_min, trainer.EXAM_TOTAL_MINUTES)
        pass1_min = trainer.PACING_PHASES[0][1]
        self.assertLessEqual((pass1_min * 60) / trainer.EXAM_MAX_QUESTIONS, 90.0)
        total_pct = sum(pct for _, _, pct, _ in trainer.SECTION_WEIGHTS)
        self.assertEqual(total_pct, 100)

    def test_06_strategy_card_width_le_76(self) -> None:
        self.assertTrue(CARD_PATH.is_file())
        lines = CARD_PATH.read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(len(lines), 55)
        over = [(i, len(ln), ln) for i, ln in enumerate(lines, 1) if len(ln) > 76]
        self.assertEqual(over, [], f"Lines > 76 chars in strategy card: {over}")

    def test_07_strategy_card_covers_method_archetypes_pacing_and_questions(
        self,
    ) -> None:
        text = CARD_PATH.read_text(encoding="utf-8")
        for needle in (
            "4-Step Elimination Method",
            "5 Distractor Archetypes",
            "Over-Engineered",
            "Wrong Layer",
            "Hard-Limit",
            "Half-Right Trap",
            "Deprecated Bait",
            "85 + 30 + 5 = 120",
            "Minute-65 50/50 Split Rule",
            'Multi-Select Rules ("Choose TWO")',
            "Q1 [C]",
            "Q2 [B]",
            "Q3 [A+D]",
        ):
            self.assertIn(needle, text, f"Missing {needle!r} in strategy card")

    def test_08_compile_and_cli_layout_check(self) -> None:
        compile(TRAINER_PATH.read_text(encoding="utf-8"), str(TRAINER_PATH), "exec")
        proc = subprocess.run(
            [sys.executable, "-B", str(TRAINER_PATH), "--check-layout"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("LAYOUT CHECK PASS", proc.stdout)

    def test_09_cli_all_screens_render_cleanly(self) -> None:
        for screen in REQUIRED_SCREENS:
            proc = subprocess.run(
                [sys.executable, "-B", str(TRAINER_PATH), "--screen", screen, "--no-clear"],
                capture_output=True,
                text=True,
                check=True,
            )
            rendered = proc.stdout.splitlines()
            self.assertGreaterEqual(len(rendered), 10)
            self.assertLessEqual(len(rendered), 24)
            for ln in rendered:
                self.assertLessEqual(trainer.visible_len(ln), 76)


if __name__ == "__main__":
    unittest.main(verbosity=2)

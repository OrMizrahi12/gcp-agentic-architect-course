#!/usr/bin/env python3
"""Unit tests for Extra Lesson X.1 Exam Simulation Kit.

Verifies:
  1. py_compile clean on all kit Python modules.
  2. Exact Exam Guide weighting: 8 + 10 + 20 + 13 + 9 == 60 (13.3/16.7/33.3/21.7/15.0%).
  3. Exact 4 x 15 part split across CLI and answer-sheet-60q.md (Q01-Q60 + scorecard).
  4. Printable answer-sheet-60q.md width strictly <= 76 columns on every line.
  5. Sample JSON templates and Sim 1 -> Sim 2 score/delta math (71.7% -> 88.3%, +16.6%).
  6. Weak-section (< 75%) prioritization naming exact target lessons L4.9, L5.4, L6.1, L9.4, L9.8.
  7. Strict <= 76 columns x <= 24 rows CLI rendering (0 wraps) on every --step.
  8. Custom --input JSON loading and rendering within layout bounds.
  9. VT100 cursor hide/restore (\x1b[?25l / \x1b[?25h) inside try/finally.
 10. Matrix 24-bit ANSI layout check and ANSI-stripped column bounds.
 11. Clean UTF-8 learner text across all kit artifacts and CLI output.
"""

from __future__ import annotations

import io
import json
import py_compile
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT_DIR = Path(__file__).resolve().parent
CLI_PY = KIT_DIR / "sim_score_tracker.py"
SHEET_MD = KIT_DIR / "answer-sheet-60q.md"
SIM1_JSON = KIT_DIR / "sample_sim1_scores.json"
SIM2_JSON = KIT_DIR / "sample_sim2_scores.json"

if str(KIT_DIR) not in sys.path:
    sys.path.insert(0, str(KIT_DIR))
import sim_score_tracker as tracker  # noqa: E402


class TestSimKit(unittest.TestCase):
    def test_01_py_compile_clean(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            for path in (CLI_PY, Path(__file__).resolve()):
                py_compile.compile(str(path), cfile=str(Path(td) / (path.stem + ".pyc")), doraise=True)

    def test_02_exact_exam_guide_weighting(self) -> None:
        counts = [s["questions"] for s in tracker.EXAM_SECTIONS]
        shares = [s["share_pct"] for s in tracker.EXAM_SECTIONS]
        self.assertEqual(counts, [8, 10, 20, 13, 9])
        self.assertEqual(sum(counts), 60)
        self.assertEqual(shares, [13.3, 16.7, 33.3, 21.7, 15.0])
        self.assertAlmostEqual(sum(shares), 100.0, places=1)
        for spec in tracker.EXAM_SECTIONS:
            expected_pct = round((spec["questions"] / 60.0) * 100.0, 1)
            self.assertEqual(spec["share_pct"], expected_pct)

    def test_03_four_by_fifteen_part_split_and_answer_sheet_rows(self) -> None:
        self.assertEqual(len(tracker.PART_SPLIT), 4)
        self.assertEqual(sum(p[2] for p in tracker.PART_SPLIT), 60)
        for _, _, size in tracker.PART_SPLIT:
            self.assertEqual(size, 15)

        self.assertTrue(SHEET_MD.is_file(), f"Missing {SHEET_MD}")
        text = SHEET_MD.read_text(encoding="utf-8")

        for part_hdr in (
            "## Part A: Q01-Q15",
            "## Part B: Q16-Q30",
            "## Part C: Q31-Q45",
            "## Part D: Q46-Q60",
            "## Summary Scorecard",
        ):
            self.assertIn(part_hdr, text, f"Missing heading {part_hdr!r}")

        for q in range(1, 61):
            qid = f"Q{q:02d}"
            row_re = re.compile(
                rf"^\|\s*{qid}\s*\|\s*\[A\]\s+\[B\]\s+\[C\]\s+\[D\]\s*\|\s*\[F\]\s*\|\s*\[✓/✗\]\s*\|",
                re.MULTILINE,
            )
            self.assertIsNotNone(
                row_re.search(text), f"Answer sheet row missing or malformed for {qid}"
            )

        for token in ("___/8", "___/10", "___/20", "___/13", "___/9", "___/60"):
            self.assertIn(token, text, f"Missing scorecard slot {token!r}")

    def test_04_answer_sheet_width_within_76_cols(self) -> None:
        lines = SHEET_MD.read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(len(lines), 90)
        for idx, line in enumerate(lines, 1):
            self.assertLessEqual(
                len(line),
                76,
                f"answer-sheet-60q.md line {idx} exceeds 76 cols ({len(line)}): {line!r}",
            )

    def test_05_sample_json_templates_and_score_deltas(self) -> None:
        sim1 = tracker.load_score_file(SIM1_JSON)
        sim2 = tracker.load_score_file(SIM2_JSON)
        self.assertEqual(sim1, tracker.DEFAULT_SIM1)
        self.assertEqual(sim2, tracker.DEFAULT_SIM2)

        s1 = tracker.compute_summary(sim1)
        s2 = tracker.compute_summary(sim2)
        self.assertEqual(s1["total_correct"], 43)
        self.assertEqual(s1["total_pct"], 71.7)
        self.assertEqual(s1["flagged_count"], 4)
        self.assertEqual(s2["total_correct"], 53)
        self.assertEqual(s2["total_pct"], 88.3)

        comp = tracker.compute_comparison(sim1, sim2)
        self.assertEqual(comp["total_delta_qs"], 10)
        self.assertEqual(comp["total_delta_pct"], 16.6)
        self.assertTrue(comp["all_ready"])

        expected_deltas = {"1": 0.0, "2": 10.0, "3": 25.0, "4": 7.7, "5": 33.3}
        expected_status = {
            "1": "READY",
            "2": "READY",
            "3": "CLOSED",
            "4": "READY",
            "5": "CLOSED",
        }
        for row in comp["rows"]:
            self.assertEqual(row["delta_pct"], expected_deltas[row["id"]])
            self.assertEqual(row["status"], expected_status[row["id"]])

    def test_06_weak_section_prioritization_and_lessons(self) -> None:
        plan = tracker.build_review_plan(tracker.DEFAULT_SIM1)
        weak_ids = [p["section_id"] for p in plan["priorities"]]
        # Section 3 (8 missed * 33.3% wt) ranks above Section 5 (4 missed * 15.0% wt)
        self.assertEqual(weak_ids, ["3", "5"])

        plan_text = tracker.render_plan(tracker.DEFAULT_SIM1)
        for lesson in ("L4.9", "L5.4", "L6.1", "L9.4", "L9.8"):
            self.assertIn(lesson, plan_text, f"Missing target lesson {lesson} in review plan")

        plan2 = tracker.build_review_plan(tracker.DEFAULT_SIM2)
        self.assertEqual(plan2["priorities"], [])
        self.assertIn("ALL 5 SECTIONS >= 75.0%", tracker.render_plan(tracker.DEFAULT_SIM2))

    def test_07_all_cli_steps_within_76x24_bounds(self) -> None:
        invocations = [
            ["--step", "overview"],
            ["--step", "demo"],
            ["--step", "plan"],
            ["--step", "compare"],
            ["--step", "all"],
            ["--step", "demo", "--input", str(SIM1_JSON)],
            ["--step", "plan", "--input", str(SIM1_JSON)],
            ["--step", "demo", "--input", str(SIM2_JSON)],
            ["--step", "plan", "--input", str(SIM2_JSON)],
            [
                "--step",
                "compare",
                "--input",
                str(SIM1_JSON),
                "--compare-input",
                str(SIM2_JSON),
            ],
        ]
        for args in invocations:
            proc = subprocess.run(
                [sys.executable, "-B", str(CLI_PY), *args],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"CLI {args} failed: {proc.stderr}")
            lines = proc.stdout.splitlines()
            self.assertGreater(len(lines), 10, f"CLI {args} too short")
            self.assertLessEqual(
                len(lines),
                tracker.MAX_ROWS,
                f"CLI {args} has {len(lines)} rows (> {tracker.MAX_ROWS})",
            )
            for idx, line in enumerate(lines, 1):
                self.assertLessEqual(
                    len(line),
                    tracker.MAX_COLS,
                    f"CLI {args} line {idx} is {len(line)} cols (> {tracker.MAX_COLS}): {line!r}",
                )

    def test_08_custom_json_input_validation_and_rendering(self) -> None:
        custom = json.loads(SIM1_JSON.read_text(encoding="utf-8"))
        custom["simulation_name"] = "My Custom Practice Run"
        custom["sections"]["1"]["correct"] = 5
        custom["sections"]["1"]["missed_lessons"] = ["L2.2", "L2.5", "L2.7"]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "custom.json"
            p.write_text(json.dumps(custom), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-B", str(CLI_PY), "--step", "plan", "--input", str(p)],
                capture_output=True,
                text=True,
                check=True,
            )
            lines = proc.stdout.splitlines()
            self.assertLessEqual(len(lines), tracker.MAX_ROWS)
            self.assertTrue(all(len(ln) <= tracker.MAX_COLS for ln in lines))
            self.assertIn("41/60", proc.stdout)

    def test_09_cursor_hide_restore_in_try_finally(self) -> None:
        src = CLI_PY.read_text(encoding="utf-8")
        self.assertIn(r"\x1b[?25l", src)
        self.assertIn(r"\x1b[?25h", src)
        self.assertRegex(
            src,
            re.compile(r"CURSOR_HIDE.*try:.*finally:.*CURSOR_SHOW", re.DOTALL),
        )

        buf = io.StringIO()
        with tracker.hidden_cursor(buf, force=True):
            buf.write("body")
        self.assertEqual(buf.getvalue(), "\x1b[?25lbody\x1b[?25h")

        err_buf = io.StringIO()
        with self.assertRaises(RuntimeError):
            with tracker.hidden_cursor(err_buf, force=True):
                err_buf.write("partial")
                raise RuntimeError("boom")
        self.assertEqual(err_buf.getvalue(), "\x1b[?25lpartial\x1b[?25h")

    def test_10_matrix_ansi_layout_check_and_strip_bounds(self) -> None:
        count, max_w, max_h = tracker.check_all_layouts()
        self.assertEqual(count, 5)
        self.assertLessEqual(max_w, tracker.MAX_COLS)
        self.assertLessEqual(max_h, tracker.MAX_ROWS)
        colored = tracker.render_step("compare", use_color=True)
        self.assertIn("\x1b[38;2;", colored)
        self.assertIn("\x1b[48;2;", colored)
        for ln in colored.splitlines():
            self.assertLessEqual(len(tracker.strip_ansi(ln)), tracker.MAX_COLS)

    def test_11_all_kit_files_utf8_and_clean_extra_naming(self) -> None:
        for path in (CLI_PY, SHEET_MD, SIM1_JSON, SIM2_JSON, KIT_DIR / "README.md"):
            self.assertTrue(path.is_file(), f"Missing kit file {path.name}")
            content = path.read_text(encoding="utf-8")
            self.assertTrue(content.strip())
            self.assertIn("Extra", content)


if __name__ == "__main__":
    unittest.main()

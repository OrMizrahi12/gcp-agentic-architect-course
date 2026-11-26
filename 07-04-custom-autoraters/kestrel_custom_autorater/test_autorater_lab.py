#!/usr/bin/env python3
"""Unit tests for Kestrel Couriers Custom Autorater Lab (Lesson 7.4).

Stdlib-only unittest suite (also runs cleanly under pytest). Verifies:
  1. Exact Cohen's kappa formula (perfect, chance, negative, imbalanced).
  2. Exact Spearman's rho rank correlation with ties.
  3. Pairwise flip bias detection (flip_enabled=True) & majority voting.
  4. v1_vague vs v2_anchored calibration jump on 12 SME-labeled cases.
  5. Output & source width <= 76 chars, py_compile, bash -n, zero leaks.
"""

from __future__ import annotations

import py_compile
import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

import autorater_lab as lab  # noqa: E402


class TestAutoraterMath(unittest.TestCase):
    """Verify exact statistical alignment formulas."""

    def test_cohens_kappa_perfect_and_chance(self) -> None:
        y = ["PASS", "PASS", "FAIL", "FAIL"]
        self.assertAlmostEqual(lab.cohens_kappa(y, y), 1.0, places=6)
        # Exactly 50% agreement on balanced classes -> kappa == 0.0
        chance = ["PASS", "FAIL", "PASS", "FAIL"]
        self.assertAlmostEqual(lab.cohens_kappa(y, chance), 0.0, places=6)
        # Complete inversion -> kappa == -1.0
        inv = ["FAIL", "FAIL", "PASS", "PASS"]
        self.assertAlmostEqual(lab.cohens_kappa(y, inv), -1.0, places=6)

    def test_imbalanced_raw_accuracy_trap(self) -> None:
        """90% PASS + all-PASS judge => 90% accuracy yet kappa == 0.0."""
        y_true = ["PASS"] * 18 + ["FAIL"] * 2
        y_pred = ["PASS"] * 20
        m = lab.binary_confusion_and_metrics(y_true, y_pred, "FAIL")
        self.assertAlmostEqual(m.accuracy, 0.90, places=6)
        self.assertAlmostEqual(m.kappa, 0.0, places=6)
        self.assertAlmostEqual(m.recall, 0.0, places=6)
        self.assertEqual(m.kappa_band, "Chance")

    def test_spearman_rho_monotonic_and_ties(self) -> None:
        self.assertAlmostEqual(
            lab.spearman_rho([1, 2, 3, 4], [10, 20, 30, 40]), 1.0, places=6
        )
        self.assertAlmostEqual(
            lab.spearman_rho([1, 2, 3, 4], [40, 30, 20, 10]), -1.0, places=6
        )
        rho_ties = lab.spearman_rho([0, 0, 1, 1], [1, 2, 4, 4])
        self.assertGreater(rho_ties, 0.85)

    def test_pairwise_flip_and_majority_vote(self) -> None:
        # Consistent Candidate B win: SECOND in (A,B), FIRST in (B,A)
        win_b = lab.resolve_pairwise_flip("SECOND", "FIRST")
        self.assertEqual(win_b["final_winner"], "CAND_B")
        self.assertFalse(win_b["position_bias_detected"])

        # Position bias: judge picks FIRST slot in both (A,B) and (B,A)
        biased = lab.resolve_pairwise_flip("FIRST", "FIRST")
        self.assertEqual(biased["final_winner"], "TIE")
        self.assertTrue(biased["position_bias_detected"])

        # Majority voting cancels single-sample stochastic jitter
        winner, ratio = lab.majority_vote(["FAIL", "PASS", "FAIL", "FAIL"])
        self.assertEqual(winner, "FAIL")
        self.assertAlmostEqual(ratio, 0.75, places=6)


class TestKestrelCalibrationSet(unittest.TestCase):
    """Verify v1 -> v2 calibration jump and rubric hygiene."""

    def test_v1_vs_v2_calibration_jump(self) -> None:
        rows = lab.load_calibration_set()
        self.assertEqual(len(rows), 12)
        y_true = [r["human_label"] for r in rows]
        y_v1 = [r["v1_vague_label"] for r in rows]
        y_v2 = [r["v2_anchored_label"] for r in rows]

        m1 = lab.binary_confusion_and_metrics(y_true, y_v1, "FAIL")
        m2 = lab.binary_confusion_and_metrics(y_true, y_v2, "FAIL")

        # v1 vague judge: kappa = 0.333, misses verbose $68 & $50.01 traps
        self.assertAlmostEqual(m1.kappa, 1.0 / 3.0, places=3)
        self.assertAlmostEqual(m1.recall, 0.50, places=3)
        self.assertEqual(m1.fn, 3)

        # v2 anchored judge: kappa = 0.833, 100% violation recall (FN = 0)
        self.assertAlmostEqual(m2.kappa, 5.0 / 6.0, places=3)
        self.assertAlmostEqual(m2.recall, 1.0, places=3)
        self.assertEqual(m2.fn, 0)
        self.assertGreaterEqual(m2.kappa - m1.kappa, 0.50)

    def test_rubric_files_contrast(self) -> None:
        v1 = lab.RUBRIC_V1_PATH.read_text(encoding="utf-8")
        v2 = lab.RUBRIC_V2_PATH.read_text(encoding="utf-8")
        self.assertIn("score first", v1.lower())
        self.assertIn("evidence first", v2.lower())
        self.assertIn("$50.01", v2)
        self.assertIn("sms-only", v2.lower())
        self.assertIn("few-shot", v2.lower())


class TestLabOutputAndHygiene(unittest.TestCase):
    """Verify terminal width <= 76, syntax checks, and zero leaks."""

    def test_cli_output_width_le_76(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(LAB_DIR / "autorater_lab.py"),
                "--step",
                "all",
                "--offline-calibration",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        for lineno, line in enumerate(proc.stdout.splitlines(), 1):
            msg = f"Line {lineno} > 76 chars ({len(line)}): {line}"
            self.assertLessEqual(len(line), 76, msg)

    def test_syntax_and_zero_leaks(self) -> None:
        for py_file in sorted(LAB_DIR.glob("*.py")):
            py_compile.compile(str(py_file), doraise=True)
        sh_res = subprocess.run(
            ["bash", "-n", str(LAB_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(sh_res.returncode, 0, sh_res.stderr)

        forbidden = [
            "kestrel" + "couriers.com",
            "AIza" + "Sy",
            "BEGIN PRIVATE" + " KEY",
        ]
        hebrew_re = re.compile(r"[\u0590-\u05FF]")
        for path in sorted(LAB_DIR.iterdir()):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for bad in forbidden:
                msg = f"Forbidden '{bad}' in {path.name}"
                self.assertNotIn(bad, text, msg)
            self.assertIsNone(
                hebrew_re.search(text), f"Hebrew found in {path.name}"
            )
            if path.suffix in {".py", ".txt", ".md", ".sh"}:
                for lineno, line in enumerate(text.splitlines(), 1):
                    msg = f"{path.name}:{lineno} > 76 ({len(line)})"
                    self.assertLessEqual(len(line), 76, msg)


if __name__ == "__main__":
    unittest.main(verbosity=2)

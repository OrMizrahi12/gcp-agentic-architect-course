#!/usr/bin/env python3
"""Stdlib unit tests for Lesson 7.5 Kestrel RAG evaluation lab."""

from __future__ import annotations

import math
import py_compile
import subprocess
import unittest
from pathlib import Path

import rag_diagnostics_runner as runner

LAB_DIR = Path(__file__).resolve().parent
DATASET = LAB_DIR / "kestrel_rag_golden.jsonl"
CARD = LAB_DIR / "rag-failure-diagnosis-card.md"
CLEANUP = LAB_DIR / "cleanup.sh"


class TestRetrievalMath(unittest.TestCase):
    """Verify exact Recall@K, Precision@K, MRR, and NDCG@K formulas."""

    def test_single_relevant_rank_1(self) -> None:
        s = runner.compute_retrieval_metrics(["a", "b", "c"], ["a"], k=3)
        self.assertAlmostEqual(s.recall_at_k, 1.0)
        self.assertAlmostEqual(s.precision_at_k, 1.0 / 3.0)
        self.assertAlmostEqual(s.mrr_at_k, 1.0)
        self.assertAlmostEqual(s.ndcg_at_k, 1.0)
        self.assertEqual(s.first_hit_rank, 1)

    def test_single_relevant_rank_2(self) -> None:
        s = runner.compute_retrieval_metrics(["x", "a", "y"], ["a"], k=3)
        self.assertAlmostEqual(s.recall_at_k, 1.0)
        self.assertAlmostEqual(s.precision_at_k, 1.0 / 3.0)
        self.assertAlmostEqual(s.mrr_at_k, 0.5)
        expected_ndcg = (1.0 / math.log2(3)) / (1.0 / math.log2(2))
        self.assertAlmostEqual(s.ndcg_at_k, expected_ndcg, places=6)
        self.assertEqual(s.first_hit_rank, 2)

    def test_two_relevant_ranks_1_and_3(self) -> None:
        s = runner.compute_retrieval_metrics(["a", "x", "b"], ["a", "b"], k=3)
        self.assertAlmostEqual(s.recall_at_k, 1.0)
        self.assertAlmostEqual(s.precision_at_k, 2.0 / 3.0)
        self.assertAlmostEqual(s.mrr_at_k, 1.0)
        dcg = 1.0 / math.log2(2) + 1.0 / math.log2(4)
        idcg = 1.0 / math.log2(2) + 1.0 / math.log2(3)
        self.assertAlmostEqual(s.ndcg_at_k, dcg / idcg, places=6)

    def test_miss_all_zero(self) -> None:
        s = runner.compute_retrieval_metrics(["x", "y", "z"], ["a"], k=3)
        self.assertEqual(s.recall_at_k, 0.0)
        self.assertEqual(s.precision_at_k, 0.0)
        self.assertEqual(s.mrr_at_k, 0.0)
        self.assertEqual(s.ndcg_at_k, 0.0)
        self.assertIsNone(s.first_hit_rank)


class TestKestrelEightCaseMatrix(unittest.TestCase):
    """Verify all 4 quadrants and the Lucky Parametric Hallucination trap."""

    def setUp(self) -> None:
        self.cases = runner.load_golden_dataset(DATASET)
        self.results = runner.evaluate_all(self.cases, k=3, mode="offline")
        self.by_id = {r.case_id: r for r in self.results}

    def test_dataset_has_eight_cases_and_exact_quadrants(self) -> None:
        self.assertEqual(len(self.results), 8)
        expected = {
            "rag_01": "SHIP",
            "rag_02": "SHIP",
            "rag_03": "SHIP",
            "rag_04": "RETRIEVAL_FIX",
            "rag_05": "RETRIEVAL_FIX",
            "rag_06": "GENERATION_FIX",
            "rag_07": "GENERATION_FIX",
            "rag_08": "PARAMETRIC_LEAK",
        }
        actual = {r.case_id: r.quadrant for r in self.results}
        self.assertEqual(actual, expected)

    def test_parametric_leak_trap_signature(self) -> None:
        r8 = self.by_id["rag_08"]
        self.assertEqual(r8.retrieval.recall_at_k, 0.0)
        self.assertEqual(r8.groundedness, 0.0)
        self.assertEqual(r8.correctness, 1.0)
        self.assertEqual(r8.quadrant, "PARAMETRIC_LEAK")

    def test_wrong_chunk_faithful_and_abstention_are_retrieval_fixes(self) -> None:
        for cid in ("rag_04", "rag_05"):
            r = self.by_id[cid]
            self.assertEqual(r.retrieval.recall_at_k, 0.0)
            self.assertEqual(r.groundedness, 1.0)
            self.assertEqual(r.correctness, 0.0)
            self.assertEqual(r.quadrant, "RETRIEVAL_FIX")

    def test_generation_failures_have_perfect_recall(self) -> None:
        for cid in ("rag_06", "rag_07"):
            r = self.by_id[cid]
            self.assertEqual(r.retrieval.recall_at_k, 1.0)
            self.assertEqual(r.groundedness, 0.0)
            self.assertEqual(r.correctness, 0.0)
            self.assertEqual(r.quadrant, "GENERATION_FIX")

    def test_all_cli_outputs_fit_76_columns(self) -> None:
        for step in ("retrieval", "groundedness", "diagnose", "all"):
            proc = subprocess.run(
                [
                    "python3",
                    str(LAB_DIR / "rag_diagnostics_runner.py"),
                    "--step",
                    step,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            for idx, line in enumerate(proc.stdout.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"--step {step} line {idx} exceeds 76 chars ({len(line)}): {line}",
                )


class TestHygieneAndSyntax(unittest.TestCase):
    """Verify py_compile, bash -n, <=76 col card, and zero forbidden leaks."""

    def test_py_compile_and_bash_syntax(self) -> None:
        for pyf in (LAB_DIR / "rag_diagnostics_runner.py", Path(__file__)):
            py_compile.compile(str(pyf), doraise=True)
        subprocess.run(["bash", "-n", str(CLEANUP)], check=True)
        res = subprocess.run(
            ["bash", str(CLEANUP), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", res.stdout)

    def test_exam_card_width_and_zero_leaks(self) -> None:
        for idx, line in enumerate(CARD.read_text(encoding="utf-8").splitlines(), 1):
            self.assertLessEqual(
                len(line),
                76,
                f"Exam card line {idx} exceeds 76 chars ({len(line)}): {line}",
            )
        forbidden = (
            "AIzaSy",
            "-----BEGIN PRIVATE KEY-----",
            "kestrelcouriers.com",
        )
        for p in LAB_DIR.iterdir():
            if p.is_file() and p.name != Path(__file__).name:
                text = p.read_text(encoding="utf-8")
                for token in forbidden:
                    self.assertNotIn(
                        token, text, f"Forbidden token '{token}' in {p.name}"
                    )


if __name__ == "__main__":
    unittest.main(verbosity=2)

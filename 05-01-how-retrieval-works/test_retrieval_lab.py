#!/usr/bin/env python3
"""Local stdlib unit tests for Lesson 5.1 (Kestrel Retrieval Pipeline by Hand)."""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

import retrieval_by_hand as rbh  # noqa: E402

FORBIDDEN_TOKENS = (
    "kestrel" + "couriers.com",
    "aiza" + "sy",
    "sk-" + "ant-",
)


class TestRetrievalLab(unittest.TestCase):
    def test_01_syntax_checks(self) -> None:
        for py in ("retrieval_by_hand.py", "test_retrieval_lab.py"):
            path = LAB_DIR / py
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        chk = subprocess.run(
            ["bash", "-n", str(LAB_DIR / "cleanup.sh")], capture_output=True, text=True
        )
        self.assertEqual(chk.returncode, 0, f"cleanup.sh bash -n failed: {chk.stderr}")

    def test_02_handbook_quality_and_zero_leaks(self) -> None:
        text = (LAB_DIR / "kestrel_handbook.md").read_text(encoding="utf-8")
        words = len(text.split())
        self.assertGreaterEqual(words, 1500, "Handbook should be >= 1,500 words")
        self.assertLessEqual(words, 2200, "Handbook should stay <= 2,200 words")
        self.assertIn(rbh.CRITICAL_CLAUSE, text)
        for fname in (
            "kestrel_handbook.md",
            "retrieval_by_hand.py",
            "retrieval-engineering-card.md",
            "cleanup.sh",
        ):
            raw = (LAB_DIR / fname).read_text(encoding="utf-8").lower()
            for bad in FORBIDDEN_TOKENS:
                self.assertNotIn(bad, raw, f"Forbidden token {bad!r} found in {fname}")

    def test_03_chunking_naive_splits_vs_heading_aware_intact(self) -> None:
        text = (LAB_DIR / "kestrel_handbook.md").read_text(encoding="utf-8")
        naive = rbh.naive_fixed_chunks(text, size=180, overlap=0)
        smart = rbh.heading_aware_chunks(text, max_chars=650, overlap=110)

        self.assertFalse(
            any(rbh.CRITICAL_CLAUSE in c.text for c in naive),
            "Naive 180/0 window must split Exception 4.2 to prove chunking failure",
        )
        intact_smart = [c for c in smart if rbh.CRITICAL_CLAUSE in c.text]
        self.assertGreaterEqual(len(intact_smart), 1)
        self.assertIn("Section 4", intact_smart[0].section)
        self.assertIn("Bio-Safety Desk", intact_smart[0].text)

        # Verify actual trailing overlap between consecutive chunks inside Section 4
        s4 = [c for c in smart if c.chunk_id.startswith("S4P")]
        self.assertGreaterEqual(len(s4), 2)
        tail_words = s4[0].text.split()[-6:]
        self.assertIn(" ".join(tail_words), s4[1].text, "Consecutive chunks must overlap")

    def test_04_distance_math_divergence_and_unit_norm_equivalence(self) -> None:
        q = rbh.l2_normalize([1.0, 0.8, 0.2, 0.0])
        # d_near has closer angle (smaller norm 0.6); d_far has wider angle (huge norm 2.0)
        d_near = [0.6 * x for x in rbh.l2_normalize([0.98, 0.82, 0.18, 0.0])]
        d_far = [2.0 * x for x in rbh.l2_normalize([0.70, 0.55, 0.65, 0.50])]

        # Unnormalized: Cosine picks d_near, Dot Product picks d_far!
        self.assertGreater(rbh.cosine_similarity(q, d_near), rbh.cosine_similarity(q, d_far))
        self.assertGreater(rbh.dot_product(q, d_far), rbh.dot_product(q, d_near))

        # Unit-L2 normalized: Cosine == Dot Product and L2^2 == 2*(1 - Cosine)
        u_near = rbh.l2_normalize(d_near)
        u_far = rbh.l2_normalize(d_far)
        for u in (u_near, u_far):
            self.assertAlmostEqual(rbh.l2_norm(u), 1.0, places=9)
            cs = rbh.cosine_similarity(q, u)
            dp = rbh.dot_product(q, u)
            l2 = rbh.euclidean_distance(q, u)
            self.assertAlmostEqual(cs, dp, places=9)
            self.assertAlmostEqual(l2 * l2, 2.0 * (1.0 - cs), places=9)
        self.assertGreater(rbh.dot_product(q, u_near), rbh.dot_product(q, u_far))
        self.assertLess(rbh.euclidean_distance(q, u_near), rbh.euclidean_distance(q, u_far))

    def test_05_mrl_normalization_and_storage_math(self) -> None:
        vecs, _ = rbh.embed_texts_offline(
            ["Cold-chain hazmat policy override test"],
            model="gemini-embedding-001",
            task_type="RETRIEVAL_DOCUMENT",
            output_dim=768,
        )
        self.assertEqual(len(vecs[0]), 768)
        self.assertLess(rbh.l2_norm(vecs[0]), 0.999, "Raw MRL 768d slice must be non-unit")
        normed = rbh.l2_normalize(vecs[0])
        self.assertAlmostEqual(rbh.l2_norm(normed), 1.0, places=9)
        self.assertAlmostEqual((3072 * 4) / (768 * 4), 4.0, places=6)

    def test_06_end_to_end_offline_and_width_limit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_json = Path(td) / "receipt.json"
            res = subprocess.run(
                [
                    sys.executable,
                    str(LAB_DIR / "retrieval_by_hand.py"),
                    "--offline-test",
                    "--exp",
                    "all",
                    "--json-out",
                    str(out_json),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            for idx, line in enumerate(res.stdout.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"Output line {idx} exceeds 76 chars ({len(line)}): {line!r}",
                )
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertFalse(data["exp1"]["naive_intact"])
            self.assertTrue(data["exp1"]["smart_intact"])
            self.assertTrue(data["exp3"]["unnormalized_diverged"])
            self.assertTrue(data["exp3"]["normalized_all_match"])
            self.assertGreater(data["exp4"]["stage1_rank"], 1)
            self.assertEqual(data["exp4"]["stage2_rank"], 1)

    def test_07_card_and_cleanup_width(self) -> None:
        card_lines = (LAB_DIR / "retrieval-engineering-card.md").read_text(
            encoding="utf-8"
        ).splitlines()
        for idx, line in enumerate(card_lines, 1):
            self.assertLessEqual(
                len(line), 76, f"Card line {idx} exceeds 76 chars ({len(line)}): {line!r}"
            )
        res = subprocess.run(
            ["bash", str(LAB_DIR / "cleanup.sh"), "--dry-run"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("$0.00/hr", res.stdout)
        for idx, line in enumerate(res.stdout.splitlines(), 1):
            self.assertLessEqual(
                len(line), 76, f"Cleanup line {idx} exceeds 76 chars ({len(line)}): {line!r}"
            )


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Unit tests for Lesson L4.1 local helpers, cost math, width <= 76 chars, and cleanup."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import compare_models as cm  # noqa: E402
import context_cache_demo as ccd  # noqa: E402


class TestCompareModelsHelpers(unittest.TestCase):
    def test_thinking_tokens_billed_as_output(self) -> None:
        # gemini-3.5-flash-lite: $0.30/1M in, $2.50/1M out+think
        cost_no_think = cm.estimate_cost_usd("gemini-3.5-flash-lite", 1_000_000, 0, 100_000)
        cost_with_think = cm.estimate_cost_usd("gemini-3.5-flash-lite", 1_000_000, 900_000, 100_000)
        self.assertAlmostEqual(cost_no_think, 0.30 + 0.25, places=6)
        self.assertAlmostEqual(cost_with_think, 0.30 + 2.50, places=6)

    def test_regional_ten_percent_premium(self) -> None:
        global_cost = cm.estimate_cost_usd("gemini-4-argon", 1_000_000, 0, 1_000_000, location="global")
        eu_cost = cm.estimate_cost_usd("gemini-4-argon", 1_000_000, 0, 1_000_000, location="eu")
        self.assertAlmostEqual(global_cost, 12.00, places=6)  # promo $2 + $10
        self.assertAlmostEqual(eu_cost, 13.20, places=6)      # +10% non-global

    def test_standard_post_promo_rates(self) -> None:
        std_38 = cm.estimate_cost_usd(
            "gemini-3.8-flash", 1_000_000, 0, 1_000_000, use_standard_rates=True
        )
        std_4a = cm.estimate_cost_usd(
            "gemini-4-argon", 1_000_000, 0, 1_000_000, use_standard_rates=True
        )
        self.assertAlmostEqual(std_38, 9.00, places=6)   # $1.50 + $7.50
        self.assertAlmostEqual(std_4a, 24.00, places=6)  # $4.00 + $20.00

    def test_cached_discount_90_vs_95(self) -> None:
        # 1M cached input on 3.8-flash promo ($0.75 * 0.10 = $0.075)
        c38 = cm.estimate_cost_usd("gemini-3.8-flash", 1_000_000, 0, 0, cached_tokens=1_000_000)
        self.assertAlmostEqual(c38, 0.075, places=6)
        # 1M cached input on 4-hydrogen ($1.50 * 0.05 = $0.075 = 95% off)
        c4h = cm.estimate_cost_usd("gemini-4-hydrogen", 1_000_000, 0, 0, cached_tokens=1_000_000)
        self.assertAlmostEqual(c4h, 0.075, places=6)

    def test_validation_catches_api_traps(self) -> None:
        self.assertTrue(cm.validate_model_config("gemini-4-argon", thinking_budget=0))
        self.assertTrue(cm.validate_model_config("gemini-4-argon", thinking_level="MINIMAL"))
        self.assertTrue(cm.validate_model_config("gemini-3.8-flash", thinking_level="MINIMAL"))
        self.assertTrue(cm.validate_model_config("gemini-4-argon", use_explicit_cache=True))
        self.assertEqual(cm.validate_model_config("gemini-3.5-flash-lite", thinking_level="MINIMAL"), [])
        self.assertEqual(cm.validate_model_config("gemini-3.8-flash", thinking_level="MEDIUM", use_explicit_cache=True), [])
        self.assertEqual(cm.validate_model_config("gemini-4-hydrogen", thinking_level="XHIGH"), [])

    def test_task_evaluators(self) -> None:
        ok_triage = '{"intent": "track_parcel", "tracking_id": "KC-88412", "hub": "Hub 4", "needs_refund_review": false}'
        bad_triage = '{"intent": "refund_claim", "tracking_id": "KC-88412", "needs_refund_review": true}'
        self.assertEqual(cm.evaluate_task("triage", ok_triage), "PASS")
        self.assertEqual(cm.evaluate_task("triage", bad_triage), "MISS")

        ok_policy = '```json\n{"eligible": true, "refund_usd": 45.00, "reason_code": "LATE_FILING_COLD_CHAIN_BREACH"}\n```'
        wrong_total = '{"eligible": true, "refund_usd": 62.50, "reason_code": "INCLUDED_HAZMAT"}'
        wrong_weather = '{"eligible": false, "refund_usd": 0.0, "reason_code": "WEATHER"}'
        self.assertEqual(cm.evaluate_task("policy", ok_policy), "PASS")
        self.assertEqual(cm.evaluate_task("policy", wrong_total), "MISS")
        self.assertEqual(cm.evaluate_task("policy", wrong_weather), "MISS")

    def test_compare_table_width_within_76_chars(self) -> None:
        rows = cm.build_dry_run_rows("global")
        table = cm.format_table(rows, location="global", dry_run=True)
        for line in table.splitlines():
            self.assertLessEqual(len(line), 76, f"Line exceeds 76 chars ({len(line)}): {line!r}")


class TestContextCacheDemoHelpers(unittest.TestCase):
    def test_handbook_exceeds_6144_token_threshold(self) -> None:
        handbook = ccd.build_kestrel_handbook()
        est = ccd.estimate_token_count(handbook)
        self.assertGreater(est, 6500, f"Handbook estimate too small: {est}")
        self.assertIn("Clause KC-404", handbook)
        self.assertIn("Clause KC-912", handbook)

    def test_cache_summary_width_within_76_chars(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(HERE / "context_cache_demo.py"), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        for line in proc.stdout.splitlines():
            self.assertLessEqual(len(line), 76, f"Line exceeds 76 chars ({len(line)}): {line!r}")

    def test_model_selection_card_width_within_76_chars(self) -> None:
        card = (HERE / "model-selection-card.md").read_text(encoding="utf-8")
        for i, line in enumerate(card.splitlines(), 1):
            self.assertLessEqual(len(line), 76, f"Card line {i} exceeds 76 chars ({len(line)}): {line!r}")

    def test_cleanup_script_syntax_and_dry_run(self) -> None:
        script = HERE / "cleanup.sh"
        subprocess.run(["bash", "-n", str(script)], check=True)
        proc = subprocess.run(["bash", str(script), "--dry-run"], capture_output=True, text=True, check=True)
        self.assertIn("$0.00/hr", proc.stdout)


if __name__ == "__main__":
    unittest.main()

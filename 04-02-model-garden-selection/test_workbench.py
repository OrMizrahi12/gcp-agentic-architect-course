#!/usr/bin/env python3
"""Unit tests & terminal layout validator for Lesson L4.2 Model Garden Workbench."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

WORKBENCH_DIR = Path(__file__).resolve().parent
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

import model_garden_decision_workbench as wb  # noqa: E402


class TestModelGardenWorkbench(unittest.TestCase):
    def test_low_spiky_volume_maas_beats_24x7_gpu(self) -> None:
        r = wb.compute_breakeven(requests_per_month=50_000, in_tokens=800, out_tokens=200)
        self.assertEqual(r.gemma_maas_mo, 12.00)
        self.assertEqual(r.flash_lite_mo, 37.00)
        self.assertEqual(r.claude_sonnet_mo, 180.00)
        self.assertAlmostEqual(r.l4_single_24x7_mo, 593.44, places=2)
        self.assertAlmostEqual(r.l4_ha_cud1y_mo, 1068.19, places=2)
        self.assertLess(r.flash_lite_mo, r.l4_single_24x7_mo)
        self.assertLess(r.cloud_run_l4_mo, r.flash_lite_mo)

    def test_high_sustained_volume_dedicated_gpu_beats_maas(self) -> None:
        r = wb.compute_breakeven(requests_per_month=2_500_000, in_tokens=800, out_tokens=200)
        self.assertEqual(r.flash_lite_mo, 1850.00)
        self.assertLess(r.l4_ha_cud1y_mo, r.flash_lite_mo)
        self.assertGreater(r.crossover_single_vs_flash_lite, 750_000)
        self.assertLess(r.crossover_single_vs_flash_lite, 850_000)
        self.assertGreater(r.crossover_ha_vs_flash_lite, 1_400_000)
        self.assertLess(r.crossover_ha_vs_flash_lite, 1_500_000)

    def test_small_to_large_model_routing_savings(self) -> None:
        r = wb.compute_routing(requests_per_month=500_000, slm_share=0.85)
        self.assertEqual(r.frontier_only_mo, 2700.00)
        self.assertEqual(r.routed_cascade_mo, 719.50)
        self.assertAlmostEqual(r.savings_pct, 73.4, places=1)
        self.assertLess(r.routed_avg_ms, r.frontier_avg_ms)

    def test_four_kestrel_scenarios_cover_all_categories(self) -> None:
        self.assertEqual(len(wb.KESTREL_SCENARIOS), 4)
        verdicts = [s.verdict for s in wb.KESTREL_SCENARIOS]
        self.assertIn("MANAGED GEMINI", verdicts[0])
        self.assertIn("PARTNER MAAS", verdicts[1])
        self.assertIn("SELF-DEPLOYED OPEN", verdicts[2])
        self.assertIn("CLOUD RUN GPU", verdicts[3])

    def test_all_cli_screens_fit_76x24_with_zero_wraps(self) -> None:
        screens = [
            ("overview", wb.render_overview()),
            ("breakeven_50k", wb.render_breakeven(50_000)),
            ("breakeven_2500k", wb.render_breakeven(2_500_000)),
            ("routing", wb.render_routing(500_000, 0.85)),
            ("scenarios_all", wb.render_scenarios(None)),
            ("scenario_1", wb.render_scenarios(1)),
            ("scenario_2", wb.render_scenarios(2)),
            ("scenario_3", wb.render_scenarios(3)),
            ("scenario_4", wb.render_scenarios(4)),
            ("traps", wb.render_traps()),
        ]
        for name, text in screens:
            max_w, rows = wb.check_layout(text)
            self.assertLessEqual(
                max_w,
                wb.MAX_COLS,
                f"Screen {name!r} exceeded {wb.MAX_COLS} cols (got {max_w})",
            )
            self.assertLessEqual(
                rows,
                wb.MAX_ROWS,
                f"Screen {name!r} exceeded {wb.MAX_ROWS} rows (got {rows})",
            )
            self.assertNotIn("kestrelcouriers.com", text.lower())

    def test_cli_subprocess_execution(self) -> None:
        script = WORKBENCH_DIR / "model_garden_decision_workbench.py"
        for args in (
            ["overview"],
            ["breakeven", "--requests", "50000"],
            ["breakeven", "--requests", "2500000"],
            ["routing"],
            ["scenarios"],
            ["scenarios", "--id", "3"],
            ["traps"],
        ):
            proc = subprocess.run(
                [sys.executable, str(script), *args],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"CLI failed for {args}: {proc.stderr}")
            max_w, rows = wb.check_layout(proc.stdout)
            self.assertLessEqual(max_w, wb.MAX_COLS)
            self.assertLessEqual(rows, wb.MAX_ROWS)


if __name__ == "__main__":
    unittest.main()

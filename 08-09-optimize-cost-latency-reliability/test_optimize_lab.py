#!/usr/bin/env python3
"""Unit tests for Lesson L8.9 — Optimize cost, latency and reliability.

Passes under BOTH stdlib `python3 -m unittest` AND
`uv run --with "google-adk==2.15.1" --with pytest pytest -v`.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

import optimize_workbench as ow  # noqa: E402

ADK_APP_PY = LAB_DIR / "adk_compaction_cache_app.py"
WORKBENCH_PY = LAB_DIR / "optimize_workbench.py"
CARD_MD = LAB_DIR / "cost-latency-consumption-card.md"
CLEANUP_SH = LAB_DIR / "cleanup.sh"

HAS_ADK = (
    importlib.util.find_spec("google") is not None
    and importlib.util.find_spec("google.adk") is not None
)


class TestOptimizeLab(unittest.TestCase):
    def test_01_adk_2_15_1_app_compaction_and_cache(self) -> None:
        src = ADK_APP_PY.read_text(encoding="utf-8")
        for token in (
            "EventsCompactionConfig",
            "ContextCacheConfig",
            "LlmEventSummarizer",
            "static_instruction",
            "gemini-3.5-flash-lite",
            "gemini-3.8-flash",
            "gemini-4-neon",
            "ThinkingLevel.MINIMAL",
            "ThinkingLevel.LOW",
            "ThinkingLevel.HIGH",
        ):
            self.assertIn(token, src)
        self.assertNotIn("thinking_budget=", src)

        if HAS_ADK:
            import google.adk
            import adk_compaction_cache_app as app_mod

            self.assertEqual(google.adk.__version__, "2.15.1")
            app = app_mod.build_kestrel_optimized_app()
            self.assertEqual(app.name, "kestrel_dispatch_optimized")
            self.assertEqual(app.root_agent.name, "kestrel_dispatch_root")
            self.assertEqual(len(app.root_agent.sub_agents), 3)

            comp = app.events_compaction_config
            self.assertIsNotNone(comp)
            self.assertEqual(comp.token_threshold, 8000)
            self.assertEqual(comp.event_retention_size, 4)
            self.assertEqual(comp.compaction_interval, 4)
            self.assertEqual(comp.overlap_size, 1)
            self.assertEqual(
                comp.summarizer._llm.model, "gemini-3.5-flash-lite"
            )

            cache = app.context_cache_config
            self.assertIsNotNone(cache)
            self.assertEqual(cache.min_tokens, 4096)
            self.assertEqual(cache.ttl_seconds, 1800)
            self.assertEqual(cache.cache_intervals, 10)
            self.assertEqual(cache.create_http_options.timeout, 10000)

            summary = app_mod.format_app_inspection(app)
            for line in summary.splitlines():
                self.assertLessEqual(len(line), 76, line)

    def test_02_cache_prefix_detection_and_savings(self) -> None:
        res = ow.compute_cache_audit()
        self.assertEqual(res["broken"]["status"], "BUSTED")
        self.assertEqual(res["broken"]["hit_rate"], 0.0)
        self.assertIn("timestamp", res["broken"]["dynamic_in_prefix"])
        self.assertIn("session_id", res["broken"]["dynamic_in_prefix"])

        self.assertEqual(res["stable"]["status"], "STABLE")
        self.assertGreaterEqual(res["stable"]["hit_rate"], 0.90)
        self.assertGreater(res["f38_savings_pct"], 80.0)
        self.assertGreater(res["g4n_savings_pct"], 85.0)
        self.assertEqual(res["g4n_uncached"], 4800.0)
        self.assertEqual(res["g4n_cached"], 468.0)

    def test_03_context_compaction_savings_above_40_pct(self) -> None:
        res = ow.compute_compaction_curve()
        self.assertEqual(res["turns"], 20)
        self.assertGreater(res["savings_pct"], 40.0)
        self.assertLess(res["turn20_compacted"], res["turn20_raw"] * 0.45)
        self.assertLess(res["summarizer_cost_per_1k_sessions"], 10.0)

    def test_04_model_tiering_savings_above_50_pct(self) -> None:
        res = ow.compute_model_tiering()
        self.assertGreater(res["savings_pct"], 50.0)
        self.assertGreater(res["savings_2027_pct"], 50.0)
        self.assertEqual(res["flagship_cost"], 3000.0)
        self.assertLess(res["tiered_cost"], 500.0)
        self.assertLess(res["tiered_p95"], res["flagship_p95"] * 0.4)

    def test_05_scaling_concurrency_and_endpoints(self) -> None:
        res = ow.compute_scaling_math()
        self.assertEqual(res["ar_dev_idle_hr"], 0.0)
        self.assertAlmostEqual(res["ar_2vcpu_4gib_mo"], 150.38, places=2)
        self.assertAlmostEqual(res["ar_4vcpu_4gib_mo"], 274.48, places=2)
        self.assertAlmostEqual(
            res["cr_2vcpu_4gib_idle_mo"], 39.42, places=2
        )
        self.assertEqual(res["conc_9_max_s"], 60.0)
        self.assertEqual(res["conc_36_max_s"], 7.0)
        self.assertEqual(res["regional_surcharge_pct"], 10)

    def test_06_all_six_consumption_option_verdicts(self) -> None:
        expected = {
            "W1": "Standard PayGo (DSQ)",
            "W2": "Provisioned Throughput",
            "W3": "Priority PayGo",
            "W4": "Flex PayGo (Preview)",
            "W5": "Deferred Tier",
            "W6": "Batch Inference",
        }
        for w in ow.WORKLOADS:
            verdict = ow.select_consumption_option(w)
            self.assertEqual(verdict["option"], expected[w.id])

        g4_sync = ow.WorkloadProfile(
            id="X1",
            name="G4 slow sync",
            traffic="background",
            latency="sync_slow",
            multi_turn_agent=True,
            model_family="gemini-4-neon",
            residency_required=False,
            commitment_ok=False,
        )
        self.assertEqual(
            ow.select_consumption_option(g4_sync)["option"],
            "Deferred Tier",
        )

        eu_async = ow.WorkloadProfile(
            id="X2",
            name="EU async",
            traffic="background",
            latency="async_24h",
            multi_turn_agent=True,
            model_family="gemini-4-neon",
            residency_required=True,
            commitment_ok=False,
        )
        self.assertEqual(
            ow.select_consumption_option(eu_async)["option"],
            "Batch Inference",
        )

    def test_07_width_syntax_cleanup_and_zero_leaks(self) -> None:
        for py in (ADK_APP_PY, WORKBENCH_PY, Path(__file__)):
            res = subprocess.run(
                [sys.executable, "-m", "py_compile", str(py)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

        chk = subprocess.run(
            ["bash", "-n", str(CLEANUP_SH)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)
        dry = subprocess.run(
            ["bash", str(CLEANUP_SH), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("$0.00/hr", dry.stdout)
        for idx, line in enumerate(dry.stdout.splitlines(), 1):
            self.assertLessEqual(len(line), 76, f"cleanup L{idx}: {line}")
            self.assertNotIn("/home/", line)

        for step in (
            "scoreboard", "cache", "compact", "tier", "scale", "consumption"
        ):
            out = ow.STEP_RENDERERS[step]()
            for idx, line in enumerate(out.splitlines(), 1):
                msg = f"step={step} L{idx} ({len(line)}): {line}"
                self.assertLessEqual(len(line), 76, msg)

        for path in (
            ADK_APP_PY, WORKBENCH_PY, CARD_MD, CLEANUP_SH, Path(__file__)
        ):
            for idx, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), 1
            ):
                msg = f"{path.name} L{idx} ({len(line)}): {line}"
                self.assertLessEqual(len(line), 76, msg)

        forbidden = (
            "kestrel" + "couriers.com",
            "begin private key",
            "aiza",
            "/home/",
            "gmail.com",
        )
        for path in (ADK_APP_PY, WORKBENCH_PY, CARD_MD, CLEANUP_SH):
            text = path.read_text(encoding="utf-8")
            low = text.lower()
            for tok in forbidden:
                msg = f"Forbidden {tok!r} in {path.name}"
                self.assertNotIn(tok, low, msg)
            self.assertIsNone(
                re.search(r"[\u0590-\u05FF]", text),
                f"Hebrew chars found in {path.name}",
            )


if __name__ == "__main__":
    unittest.main()

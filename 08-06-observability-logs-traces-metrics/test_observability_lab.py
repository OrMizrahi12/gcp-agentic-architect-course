#!/usr/bin/env python3
"""Unit tests for Lesson L8.6 Kestrel Dispatch observability workbench.

Verified under BOTH:
  - python3 -m unittest test_observability_lab.py -v
  - uv run --with "google-adk==2.15.1" --with pytest pytest -v
"""

from __future__ import annotations

import copy
import json
import logging
import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import telemetry_setup as ts  # noqa: E402
import trace_waterfall_inspector as twi  # noqa: E402

LEAK_PATTERNS = (
    r"AIza[A-Za-z0-9_-]{20,}",
    r"sk-(?:proj-|ant-|live-)?[A-Za-z0-9_-]{20,}",
    r"gh[pousr]_[A-Za-z0-9]{8,}",
    r"billing\.cloud\.google\.com",
)


class TestObservabilityLab(unittest.TestCase):
    def setUp(self) -> None:
        self.trace = twi.load_trace(twi.DEFAULT_TRACE)

    def test_waterfall_timing_and_tokens_exact(self) -> None:
        stats = twi.compute_latency_breakdown(self.trace)
        self.assertEqual(stats["total_ms"], 4200)
        self.assertEqual(stats["model_ms"], 1100)
        self.assertEqual(stats["tool_ms"], 2800)
        self.assertEqual(stats["overhead_ms"], 300)
        self.assertAlmostEqual(stats["model_pct"], 26.2, places=1)
        self.assertAlmostEqual(stats["tool_pct"], 66.7, places=1)
        self.assertAlmostEqual(stats["overhead_pct"], 7.1, places=1)
        self.assertEqual(stats["input_tokens"], 2060)
        self.assertEqual(stats["output_tokens"], 260)
        self.assertEqual(stats["total_tokens"], 2320)
        self.assertEqual(stats["cache_read_tokens"], 960)

    def test_bottleneck_classification_tool_vs_model_bound(self) -> None:
        tool_stats = twi.compute_latency_breakdown(self.trace)
        self.assertEqual(tool_stats["bottleneck"], "TOOL-BOUND")
        self.assertEqual(
            tool_stats["slowest_span_name"],
            "execute_tool check_carrier_api",
        )
        self.assertEqual(tool_stats["slowest_span_ms"], 2560)

        # Synthetic model-bound trace: LLM dominates (3100 ms vs 400 ms tool)
        model_trace = copy.deepcopy(self.trace)
        model_trace["spans"][0]["end_ms"] = 3700
        model_trace["spans"][1]["end_ms"] = 3660
        model_trace["spans"][2]["start_ms"] = 60
        model_trace["spans"][2]["end_ms"] = 1860  # 1800 ms
        model_trace["spans"][3]["start_ms"] = 1900
        model_trace["spans"][3]["end_ms"] = 2100  # 200 ms
        model_trace["spans"][4]["start_ms"] = 2120
        model_trace["spans"][4]["end_ms"] = 2320  # 200 ms
        model_trace["spans"][5]["start_ms"] = 2350
        model_trace["spans"][5]["end_ms"] = 3650  # 1300 ms
        model_stats = twi.compute_latency_breakdown(model_trace)
        self.assertEqual(model_stats["model_ms"], 3100)
        self.assertEqual(model_stats["tool_ms"], 400)
        self.assertEqual(model_stats["bottleneck"], "MODEL-BOUND")

    def test_trace_span_correlation_to_cloud_logging_filter(self) -> None:
        filt = twi.build_cloud_logging_filter(
            self.trace, span_id="c300000000000002"
        )
        self.assertIn(
            'resource.type="aiplatform.googleapis.com/ReasoningEngine"',
            filt,
        )
        self.assertIn(
            'trace="projects/kestrel-paa-lab/traces/'
            '4bf92f3577b34da6a3ce929d0e0e4736"',
            filt,
        )
        self.assertIn('spanId="c300000000000002"', filt)

        fmt = ts.StructuredTraceFormatter("kestrel-paa-lab")
        rec = logging.LogRecord(
            name="kestrel.dispatch",
            level=logging.WARNING,
            pathname=__file__,
            lineno=1,
            msg="Carrier API 503 retry",
            args=(),
            exc_info=None,
        )
        rec.trace_id = self.trace["trace_id"]
        rec.span_id = "c300000000000002"
        rec.trace_sampled = True
        rec.extra_fields = {"tool": "check_carrier_api"}
        parsed = json.loads(fmt.format(rec))
        self.assertEqual(
            parsed["logging.googleapis.com/trace"],
            "projects/kestrel-paa-lab/traces/"
            "4bf92f3577b34da6a3ce929d0e0e4736",
        )
        self.assertEqual(
            parsed["logging.googleapis.com/spanId"], "c300000000000002"
        )
        self.assertTrue(parsed["logging.googleapis.com/trace_sampled"])
        self.assertEqual(parsed["tool"], "check_carrier_api")

    def test_privacy_preflight_no_content_vs_event_only_vs_gcs(self) -> None:
        env_safe = ts.build_runtime_telemetry_env("NO_CONTENT")
        pf_safe = ts.evaluate_privacy_preflight(env_safe)
        self.assertTrue(pf_safe["telemetry_enabled"])
        self.assertFalse(pf_safe["captures_prompts_and_responses"])
        self.assertFalse(pf_safe["captures_user_id"])
        self.assertFalse(pf_safe["requires_pii_governance"])
        self.assertEqual(pf_safe["posture"], "SAFE_METADATA_ONLY")

        env_ev = ts.build_runtime_telemetry_env("EVENT_ONLY")
        pf_ev = ts.evaluate_privacy_preflight(env_ev)
        self.assertTrue(pf_ev["captures_prompts_and_responses"])
        self.assertTrue(pf_ev["captures_user_id"])
        self.assertTrue(pf_ev["requires_pii_governance"])
        self.assertEqual(pf_ev["posture"], "PROMPTS_IN_LOGS_GOVERNED")

        env_gcs = ts.build_runtime_telemetry_env(
            "NO_CONTENT", upload_gcs_uri="gs://kestrel-paa-lab-otel/dispatch"
        )
        self.assertEqual(
            env_gcs["OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK"], "upload"
        )
        self.assertEqual(
            env_gcs["OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT"], "jsonl"
        )
        pf_gcs = ts.evaluate_privacy_preflight(env_gcs)
        self.assertTrue(pf_gcs["gcs_offload"])
        self.assertEqual(pf_gcs["posture"], "GCS_OFFLOAD_GOVERNED")

        with self.assertRaises(ValueError):
            ts.build_runtime_telemetry_env("BAD_MODE")

    def test_adk_2_15_1_telemetry_hooks_and_config(self) -> None:
        cfg_safe = ts.build_adk_telemetry_config("NO_CONTENT")
        cfg_ev = ts.build_adk_telemetry_config("EVENT_ONLY")
        self.assertEqual(cfg_safe["resolved_mode"], "NO_CONTENT")
        self.assertFalse(cfg_safe["logs_contain_content"])
        self.assertFalse(cfg_safe["spans_contain_content"])
        self.assertEqual(cfg_ev["resolved_mode"], "EVENT_ONLY")
        self.assertTrue(cfg_ev["logs_contain_content"])
        self.assertFalse(cfg_ev["spans_contain_content"])
        self.assertIn("get_gcp_exporters", cfg_safe["exporter_fn"])
        self.assertIn("maybe_set_otel_providers", cfg_safe["provider_fn"])
        if cfg_safe["adk_installed"]:
            self.assertEqual(cfg_safe["adk_version"], "2.15.1")

    def test_cli_outputs_and_field_card_width_76_cols(self) -> None:
        for step in ("waterfall", "breakdown", "logs", "metrics", "privacy", "all"):
            proc = subprocess.run(
                [
                    sys.executable,
                    str(LAB_DIR / "trace_waterfall_inspector.py"),
                    "--step",
                    step,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            for ln in proc.stdout.splitlines():
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"Line > 76 cols in --step {step}: {ln!r} ({len(ln)})",
                )

        proc_setup = subprocess.run(
            [sys.executable, str(LAB_DIR / "telemetry_setup.py"), "--mode", "NO_CONTENT"],
            capture_output=True,
            text=True,
            check=True,
        )
        for ln in proc_setup.stdout.splitlines():
            self.assertLessEqual(
                len(ln), 76, f"Line > 76 cols in telemetry_setup.py: {ln!r}"
            )

        card = (LAB_DIR / "observability-field-card.md").read_text(
            encoding="utf-8"
        )
        for idx, ln in enumerate(card.splitlines(), 1):
            self.assertLessEqual(
                len(ln),
                76,
                f"observability-field-card.md line {idx} > 76 cols ({len(ln)}): {ln!r}",
            )

    def test_bash_syntax_cleanup_and_zero_leaks(self) -> None:
        cleanup = LAB_DIR / "cleanup.sh"
        subprocess.run(["bash", "-n", str(cleanup)], check=True)
        dry = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry.stdout)

        for fname in (
            "telemetry_setup.py",
            "trace_waterfall_inspector.py",
            "sample_kestrel_trace.json",
            "observability-field-card.md",
            "cleanup.sh",
        ):
            content = (LAB_DIR / fname).read_text(encoding="utf-8")
            for pat in LEAK_PATTERNS:
                self.assertIsNone(
                    re.search(pat, content, re.I),
                    f"Forbidden pattern {pat!r} found in {fname}",
                )


if __name__ == "__main__":
    unittest.main()

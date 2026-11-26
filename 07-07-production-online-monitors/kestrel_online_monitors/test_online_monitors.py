#!/usr/bin/env python3
"""Stdlib unit tests for Lesson 7.7 online monitors, alerts, and IAM guard."""

from __future__ import annotations

import json
import py_compile
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import simulate_drift_monitor as sim  # noqa: E402


class TestOnlineMonitors(unittest.TestCase):
    def setUp(self) -> None:
        self.mon_cfg, self.alert_cfg = sim.load_configs()

    def test_monitor_config_v1beta1_schema(self) -> None:
        self.assertEqual(
            self.mon_cfg["schema_version"], "aiplatform.v1beta1.OnlineEvaluator"
        )
        env = self.mon_cfg["telemetry_governance"]["required_adk_env"]
        self.assertEqual(
            env["GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY"], "true"
        )
        self.assertEqual(
            env["OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"],
            "EVENT_ONLY",
        )
        self.assertTrue(
            self.mon_cfg["telemetry_governance"]["pii_redaction_enabled"]
        )

        for key, expected_pct in (
            ("baseline_monitor", 10),
            ("escalated_monitor", 100),
        ):
            m = self.mon_cfg[key]
            self.assertLessEqual(len(m["displayName"]), 63)
            self.assertIn("/reasoningEngines/", m["agentResource"])
            self.assertEqual(
                m["config"]["randomSampling"]["percentage"], expected_pct
            )
            self.assertGreater(int(m["config"]["maxEvaluatedSamplesPerRun"]), 0)
            self.assertEqual(
                m["cloudObservability"]["openTelemetry"]["semconvVersion"],
                "1.39.0",
            )
            specs = [
                s["metric"]["predefinedMetricSpec"]["metricSpecName"]
                for s in m["metricSources"]
            ]
            self.assertIn("final_response_quality_v1", specs)
            self.assertIn("tool_use_quality_v1", specs)
            self.assertIn("hallucination_v1", specs)

    def test_alert_policy_schema(self) -> None:
        self.assertEqual(self.alert_cfg["combiner"], "OR")
        self.assertTrue(self.alert_cfg["enabled"])
        self.assertEqual(len(self.alert_cfg["conditions"]), 2)
        for cond in self.alert_cfg["conditions"]:
            ct = cond["conditionThreshold"]
            self.assertIn(
                'metric.type="aiplatform.googleapis.com/online_evaluator/scores"',
                ct["filter"],
            )
            self.assertEqual(ct["comparison"], "COMPARISON_LT")
            self.assertAlmostEqual(ct["thresholdValue"], 0.85)
            self.assertEqual(ct["duration"], "7200s")
            agg = ct["aggregations"][0]
            self.assertEqual(agg["alignmentPeriod"], "3600s")
            self.assertEqual(agg["perSeriesAligner"], "ALIGN_MEAN")

    def test_sampling_cost_math_and_no_content_guard(self) -> None:
        ok_bad, _ = sim.check_telemetry_mode(
            {
                "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
                "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": "NO_CONTENT",
            }
        )
        self.assertFalse(ok_bad)

        ok_good, _ = sim.check_telemetry_mode(
            self.mon_cfg["telemetry_governance"]["required_adk_env"]
        )
        self.assertTrue(ok_good)

        plan = sim.compute_sampling_plan(self.mon_cfg)
        self.assertEqual(plan["naive_calls"], 6000)
        self.assertEqual(plan["strat_calls"], 816)
        self.assertGreater(plan["savings_pct"], 85.0)
        self.assertAlmostEqual(plan["escalated_coverage_pct"], 100.0)

    def test_alert_ignores_blip_and_fires_on_sustained_drift(self) -> None:
        rows = sim.evaluate_alert_windows(self.alert_cfg)
        by_w = {r["window"]: r for r in rows}
        self.assertFalse(by_w["W1"]["firing"])
        # W2 transient blip (0.83) must stay PENDING and NOT fire!
        self.assertTrue(by_w["W2"]["naive_fires"])
        self.assertFalse(by_w["W2"]["firing"])
        self.assertEqual(by_w["W2"]["streak"], 1)
        # W3 recovery resets streak
        self.assertEqual(by_w["W3"]["streak"], 0)
        # W4-W6 carrier API drift drops 0.96 -> 0.72 and fires at W5 & W6
        self.assertFalse(by_w["W4"]["firing"])
        self.assertTrue(by_w["W5"]["firing"])
        self.assertTrue(by_w["W6"]["firing"])
        self.assertAlmostEqual(by_w["W1"]["score"], 0.96)
        self.assertAlmostEqual(by_w["W6"]["score"], 0.72)

    def test_iam_separation_of_duties(self) -> None:
        # Developer viewer: read allowed, create/update/delete denied
        self.assertTrue(
            sim.check_iam_permission(
                "dispatch-dev", "aiplatform.onlineEvaluators.list"
            )[0]
        )
        for blocked in (
            "aiplatform.onlineEvaluators.create",
            "aiplatform.onlineEvaluators.update",
            "aiplatform.onlineEvaluators.delete",
            "monitoring.alertPolicies.update",
            "monitoring.alertPolicies.delete",
        ):
            ok, label = sim.check_iam_permission("dispatch-dev", blocked)
            self.assertFalse(ok, f"Expected DENY for {blocked}")
            self.assertIn("DENY", label)

        # Overprivileged roles/aiplatform.user exposes P4SA escalation risk
        ok_risk, label_risk = sim.check_iam_permission(
            "overpriv-dev", "aiplatform.onlineEvaluators.create"
        )
        self.assertTrue(ok_risk)
        self.assertIn("P4SA RISK", label_risk)

        # QA Observability Admin allowed for monitor & alert creation
        self.assertTrue(
            sim.check_iam_permission(
                "qa-obs-admin", "aiplatform.onlineEvaluators.create"
            )[0]
        )
        self.assertTrue(
            sim.check_iam_permission(
                "qa-obs-admin", "monitoring.alertPolicies.create"
            )[0]
        )

    def test_pii_scrubbed_golden_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_file = Path(td) / "promoted.evalset.json"
            ev = sim.promote_traces_to_golden(output_path=out_file)
            self.assertEqual(len(ev["eval_cases"]), 3)
            self.assertEqual(ev["pii_scrubbed_hits"], 9)
            self.assertEqual(ev["residual_pii_hits"], 0)
            raw = out_file.read_text(encoding="utf-8")
            parsed = json.loads(raw)
            self.assertEqual(len(parsed["eval_cases"]), 3)
            for leaked in ("Maya Chen", "example.net", "555-0192", "Priya Nair"):
                self.assertNotIn(leaked, raw)

    def test_syntax_width_and_zero_leaks(self) -> None:
        # py_compile + bash -n
        for py_file in (
            BASE_DIR / "simulate_drift_monitor.py",
            BASE_DIR / "test_online_monitors.py",
        ):
            py_compile.compile(str(py_file), doraise=True)
        for sh_file in (
            BASE_DIR / "provision_monitor_and_alerts.sh",
            BASE_DIR / "cleanup.sh",
        ):
            r = subprocess.run(
                ["bash", "-n", str(sh_file)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r.returncode, 0, r.stderr)

        # Every line in exam card and every CLI output line <= 76 cols
        card = (BASE_DIR / "online-monitors-governance-card.md").read_text(
            encoding="utf-8"
        )
        for idx, line in enumerate(card.splitlines(), start=1):
            self.assertLessEqual(
                len(line), 76, f"Card line {idx} > 76 cols ({len(line)}): {line}"
            )

        for cmd in (
            [sys.executable, str(BASE_DIR / "simulate_drift_monitor.py"), "--step", "all"],
            ["bash", str(BASE_DIR / "provision_monitor_and_alerts.sh"), "--step", "all", "--dry-run"],
            ["bash", str(BASE_DIR / "cleanup.sh"), "--dry-run"],
        ):
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            for idx, line in enumerate(res.stdout.splitlines(), start=1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{cmd} output line {idx} > 76 cols ({len(line)}): {line}",
                )

        # Zero leak scan across all learner assets
        forbidden = [
            re.compile("kestrel" + "couriers\\.com", re.I),
            re.compile(r"[\u0590-\u05FF]"),
            re.compile(r"AIza[0-9A-Za-z_-]{35}"),
        ]
        for path in BASE_DIR.iterdir():
            if path.is_file() and path.name != "test_online_monitors.py":
                txt = path.read_text(encoding="utf-8")
                for pat in forbidden:
                    self.assertIsNone(
                        pat.search(txt), f"Forbidden match {pat} in {path.name}"
                    )


if __name__ == "__main__":
    unittest.main(verbosity=2)

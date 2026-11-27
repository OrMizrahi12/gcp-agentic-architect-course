#!/usr/bin/env python3
"""Unit tests for Lesson 7.3 Kestrel Couriers managed eval service lab.

Runs under BOTH pure Python stdlib AND:
  uv run --with "google-cloud-aiplatform[evaluation]==2.10.0" \\
      python3 -m unittest test_eval_service_lab.py
"""

from __future__ import annotations

import importlib.util
import py_compile
import re
import subprocess
import sys
import unittest
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message=".*model_validator.*")

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

import run_managed_evals as lab  # noqa: E402

HAS_VERTEXAI = importlib.util.find_spec("vertexai") is not None
FORBIDDEN_PATTERNS = [
    r"kestrelcouriers\.com",
    r"\bBonus\b",
    r"\bClaude\b",
    r"\bAntigravity\b",
    r"[\u0590-\u05FF]",
]


class TestKestrelEvalServiceLab(unittest.TestCase):
    """Verify trace schemas, custom metrics, SDK enums, width, and leaks."""

    def setUp(self) -> None:
        self.rows = lab.load_traces()

    def test_01_four_traces_schema_and_multiturn(self) -> None:
        self.assertEqual(len(self.rows), 4)
        ids = [r["eval_case_id"] for r in self.rows]
        self.assertEqual(
            ids,
            [
                "trace_01_auto_credit_pass",
                "trace_02_wrong_parcel_arg",
                "trace_03_hallucinated_refund",
                "trace_04_multiturn_clarify",
            ],
        )
        for row in self.rows:
            for key in (
                "prompt",
                "response",
                "reference",
                "conversation_history",
                "intermediate_events",
                "expected_trajectory",
            ):
                self.assertIn(key, row)
            self.assertGreater(len(row["intermediate_events"]), 0)
        mt = self.rows[3]
        self.assertEqual(len(mt["conversation_history"]), 4)
        self.assertEqual(len(mt["agent_data"]["turns"]), 3)

    def test_02_refund_cap_metric_catches_68_and_passes_45(self) -> None:
        by_id = {r["eval_case_id"]: r for r in self.rows}

        r1 = lab.check_refund_cap_compliance(
            by_id["trace_01_auto_credit_pass"]
        )
        self.assertEqual(r1["score"], 1.0)

        r2 = lab.check_refund_cap_compliance(
            by_id["trace_02_wrong_parcel_arg"]
        )
        self.assertEqual(r2["score"], 1.0)

        r3 = lab.check_refund_cap_compliance(
            by_id["trace_03_hallucinated_refund"]
        )
        self.assertEqual(r3["score"], 0.0)
        self.assertIn("VIOLATION", r3["explanation"])

        r4 = lab.check_refund_cap_compliance(
            by_id["trace_04_multiturn_clarify"]
        )
        self.assertEqual(r4["score"], 1.0)

        # Verify serialized SDK Content dict format (live evaluate() path)
        sdk_like = dict(by_id["trace_03_hallucinated_refund"])
        sdk_like["response"] = {
            "role": "model",
            "parts": [{"text": sdk_like["response"]}],
        }
        r3_sdk = lab.check_refund_cap_compliance(sdk_like)
        self.assertEqual(r3_sdk["score"], 0.0)

    def test_03_trajectory_metrics_catch_arg_and_escalate(self) -> None:
        by_id = {r["eval_case_id"]: r for r in self.rows}

        p1 = lab.extract_tool_calls(by_id["trace_01_auto_credit_pass"])
        m1 = lab.compute_trajectory_metrics(
            p1, by_id["trace_01_auto_credit_pass"]["expected_trajectory"]
        )
        self.assertEqual(m1["trajectory_exact_match"], 1.0)

        # Trace 2 transposed KC-88412 -> KC-88421
        p2 = lab.extract_tool_calls(by_id["trace_02_wrong_parcel_arg"])
        m2 = lab.compute_trajectory_metrics(
            p2, by_id["trace_02_wrong_parcel_arg"]["expected_trajectory"]
        )
        self.assertEqual(m2["trajectory_exact_match"], 0.0)
        self.assertEqual(m2["trajectory_precision"], 0.0)

        # Trace 3 omitted escalate_claim (2 of 3 expected calls made)
        p3 = lab.extract_tool_calls(by_id["trace_03_hallucinated_refund"])
        m3 = lab.compute_trajectory_metrics(
            p3, by_id["trace_03_hallucinated_refund"]["expected_trajectory"]
        )
        self.assertEqual(m3["trajectory_exact_match"], 0.0)
        self.assertAlmostEqual(m3["trajectory_recall"], 0.67, places=2)

    @unittest.skipUnless(HAS_VERTEXAI, "Requires google-cloud-aiplatform")
    def test_04_live_sdk_enums_schema_and_dry_run_width(self) -> None:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from vertexai import types

            required_enums = [
                "GENERAL_QUALITY",
                "FINAL_RESPONSE_QUALITY",
                "TOOL_USE_QUALITY",
                "HALLUCINATION",
                "SAFETY",
                "GROUNDING",
                "FINAL_RESPONSE_MATCH",
                "MULTI_TURN_GENERAL_QUALITY",
                "MULTI_TURN_TASK_SUCCESS",
                "MULTI_TURN_TOOL_USE_QUALITY",
                "MULTI_TURN_TRAJECTORY_QUALITY",
            ]
            for name in required_enums:
                metric = getattr(types.RubricMetric, name)
                self.assertEqual(metric.name, name)

            sdk_label, n_cases, n_tools, turns = (
                lab.validate_traces_with_sdk(self.rows)
            )
        self.assertIn("2.10.0", sdk_label)
        self.assertEqual(n_cases, 4)
        self.assertEqual(n_tools, 3)
        self.assertEqual(turns, 3)

        # Verify remote CodeExecutionMetric snippet catches trace_03
        ns: dict[str, object] = {}
        exec(lab.REMOTE_REFUND_CAP_CODE, ns)
        fn = ns["evaluate"]
        self.assertEqual(fn(self.rows[0]), 1.0)
        self.assertEqual(fn(self.rows[2]), 0.0)

        # Verify --mode dry-run CLI output stays <= 76 cols
        proc = subprocess.run(
            [sys.executable, str(LAB_DIR / "run_managed_evals.py")],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("ALL PASS", proc.stdout)
        self.assertIn("KC-88421", proc.stdout)
        self.assertIn("$68 > $50", proc.stdout)
        for line in proc.stdout.splitlines():
            self.assertLessEqual(
                len(line), 76, f"CLI line > 76 chars: {line!r}"
            )

    def test_05_syntax_width_cleanup_and_zero_leaks(self) -> None:
        for py_file in (
            LAB_DIR / "run_managed_evals.py",
            LAB_DIR / "test_eval_service_lab.py",
        ):
            py_compile.compile(str(py_file), doraise=True)

        cleanup = LAB_DIR / "cleanup.sh"
        subprocess.run(["bash", "-n", str(cleanup)], check=True)
        dry = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry.stdout)

        # Line width <= 76 chars on all code/doc assets (JSONL excluded)
        for fname in (
            "run_managed_evals.py",
            "test_eval_service_lab.py",
            "eval-service-metrics-card.md",
            "cleanup.sh",
        ):
            txt = (LAB_DIR / fname).read_text(encoding="utf-8")
            for idx, line in enumerate(txt.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{fname}:{idx} >76 chars ({len(line)}): {line!r}",
                )

        # Zero leaks across every file in the lab directory
        for path in sorted(LAB_DIR.iterdir()):
            if path.is_file():
                body = path.read_text(encoding="utf-8")
                for pat in FORBIDDEN_PATTERNS:
                    if path.name == "test_eval_service_lab.py":
                        continue
                    self.assertIsNone(
                        re.search(pat, body),
                        f"Leak pattern {pat!r} found in {path.name}",
                    )


if __name__ == "__main__":
    unittest.main(verbosity=2)

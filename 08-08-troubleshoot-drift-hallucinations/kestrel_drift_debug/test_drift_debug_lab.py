#!/usr/bin/env python3
"""Unit tests for Lesson 8.8 Kestrel Dispatch drift & hallucination lab.

Verifies:
  1. Cluster counts (9 + 6 + 3 = 18) and official Loss Pattern taxonomies.
  2. Span-level causal attribution (execute_tool -> call_llm) on all 3 clusters.
  3. Before/After fixes (0/18 -> 18/18 drift PASS + 12/12 golden PASS, 0 reg).
  4. Prompt-only hack anti-pattern regression on golden $120 claim.
  5. Live google-cloud-agentplatform==2.10.0 generate_loss_clusters signature
     and RubricMetric.HALLUCINATION / GROUNDING constants (runs under uv/pytest,
     gracefully skipped if agentplatform is absent in bare stdlib python3).
  6. <= 76-column line width on all CLI steps and drift-hallucination-card.md.
  7. py_compile, bash -n on cleanup.sh, and zero confidentiality/PII leaks.
"""

from __future__ import annotations

import importlib.util
import inspect
import py_compile
import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

import drift_debugger as dd  # noqa: E402

HAS_AGENTPLATFORM = importlib.util.find_spec("agentplatform") is not None


class TestKestrelDriftDebugLab(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = dd.load_dataset()

    def test_01_cluster_counts_and_taxonomy(self) -> None:
        traces = self.data["failed_traces"]
        self.assertEqual(len(traces), 18)

        clusters = dd.cluster_failures(traces)
        self.assertEqual(len(clusters), 3)

        by_id = {c["cluster_id"]: c for c in clusters}
        self.assertEqual(by_id["tool_schema_unit_drift"]["count"], 9)
        self.assertEqual(by_id["missing_abstention_empty_tool"]["count"], 6)
        self.assertEqual(by_id["stale_corpus_policy_drift"]["count"], 3)
        self.assertEqual(sum(c["count"] for c in clusters), 18)

        # Verify ranking order (9 -> 6 -> 3)
        self.assertEqual([c["count"] for c in clusters], [9, 6, 3])
        self.assertEqual(
            by_id["tool_schema_unit_drift"]["taxonomy_l2"],
            "Incorrect Tool Output Processing",
        )
        self.assertEqual(
            by_id["missing_abstention_empty_tool"]["taxonomy_l2"],
            "Hallucination of Missing Information",
        )
        self.assertEqual(
            by_id["stale_corpus_policy_drift"]["taxonomy_l2"],
            "Irrelevant Tool Response",
        )

    def test_02_span_level_causal_attribution(self) -> None:
        by_id = {t["trace_id"]: t for t in self.data["failed_traces"]}

        c1 = dd.trace_root_cause(by_id["tr-c1-01"])
        self.assertEqual(c1["root_layer"], "TOOL_CONTRACT")
        self.assertIn("get_carrier_credit", c1["origin_span"])
        self.assertIn("2500", c1["signal"])
        self.assertEqual(c1["claim_label"], "contradictory")

        c2 = dd.trace_root_cause(by_id["tr-c2-01"])
        self.assertEqual(c2["root_layer"], "TOOL_ERROR + INSTRUCTION_ABSTENTION")
        self.assertIn("lookup_parcel", c2["origin_span"])
        self.assertEqual(c2["claim_label"], "unsupported")

        c3 = dd.trace_root_cause(by_id["tr-c3-01"])
        self.assertEqual(c3["root_layer"], "RETRIEVAL_CORPUS_FRESHNESS")
        self.assertIn("search_policy_corpus", c3["origin_span"])
        self.assertIn("refund-policy-2025.md", c3["signal"])
        self.assertEqual(c3["claim_label"], "disputed")

    def test_03_fixes_and_golden_preservation(self) -> None:
        report = dd.evaluate_before_after(self.data)
        self.assertEqual(report["drift_total"], 18)
        self.assertEqual(report["before_drift_pass"], 0)
        self.assertEqual(report["after_drift_pass"], 18)

        self.assertEqual(report["golden_total"], 12)
        self.assertEqual(report["golden_before_pass"], 12)
        self.assertEqual(report["golden_after_pass"], 12)
        self.assertEqual(report["golden_regressions"], 0)
        self.assertEqual(report["promoted_ci_total"], 30)
        self.assertEqual(report["promoted_ci_pass"], 30)

        # Prompt-only hack ("divide >100 by 100") triggers a golden regression!
        self.assertGreaterEqual(report["prompt_hack_golden_regressions"], 1)

        # Verify exact flagship fixed outputs
        r1 = report["sample_after_runs"]["tr-c1-01"]
        self.assertEqual(r1["tool_output"]["amount_usd"], 25.0)
        self.assertEqual(r1["tool_output"]["currency"], "USD")
        self.assertIn("$25.00 USD", r1["response"])

        r2 = report["sample_after_runs"]["tr-c2-01"]
        self.assertEqual(r2["tool_output"]["status"], "NOT_FOUND")
        self.assertEqual(r2["tool_output"]["error_code"], "PARCEL_UNKNOWN")
        self.assertIn("cannot provide an ETA", r2["response"])

        r3 = report["sample_after_runs"]["tr-c3-01"]
        self.assertEqual(
            [c["doc_id"] for c in r3["tool_output"]["chunks"]],
            ["refund-policy-2026.md"],
        )
        self.assertIn("$50", r3["response"])
        self.assertNotIn("$30", r3["response"])

    def test_04_cli_width_and_card_width_76_cols(self) -> None:
        for step in ("cluster", "trace", "fix", "verify", "all"):
            proc = subprocess.run(
                [
                    sys.executable,
                    str(LAB_DIR / "drift_debugger.py"),
                    "--step",
                    step,
                    "--no-write",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            lines = proc.stdout.splitlines()
            self.assertGreater(len(lines), 5)
            for idx, ln in enumerate(lines, 1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"--step {step} line {idx} exceeds 76 cols ({len(ln)}): {ln!r}",
                )

        for fname in (
            "drift_debugger.py",
            "cleanup.sh",
            "drift-hallucination-card.md",
        ):
            src_lines = (LAB_DIR / fname).read_text(
                encoding="utf-8"
            ).splitlines()
            self.assertGreaterEqual(len(src_lines), 20)
            for idx, ln in enumerate(src_lines, 1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"{fname} line {idx} exceeds 76 cols ({len(ln)}): {ln!r}",
                )

    def test_05_syntax_and_cleanup_script(self) -> None:
        py_compile.compile(str(LAB_DIR / "drift_debugger.py"), doraise=True)
        py_compile.compile(str(LAB_DIR / "test_drift_debug_lab.py"), doraise=True)

        cleanup = LAB_DIR / "cleanup.sh"
        subprocess.run(["bash", "-n", str(cleanup)], check=True)
        proc = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("$0.00/hr", proc.stdout)
        for ln in proc.stdout.splitlines():
            self.assertLessEqual(len(ln), 76, f"cleanup.sh line >76: {ln!r}")

    def test_06_zero_leaks_and_confidentiality(self) -> None:
        forbidden = [
            re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
            re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
            re.compile(r"ya29\.[0-9A-Za-z._-]{20,}"),
            re.compile(r"[A-Za-z0-9._%+-]+@gmail\.com", re.I),
        ]
        for path in LAB_DIR.iterdir():
            if path.is_file() and path.suffix in (".py", ".json", ".md", ".sh"):
                text = path.read_text(encoding="utf-8")
                for pat in forbidden:
                    self.assertIsNone(
                        pat.search(text),
                        f"Forbidden secret/PII pattern {pat.pattern!r} matched in {path.name}",
                    )

    @unittest.skipUnless(
        HAS_AGENTPLATFORM,
        "google-cloud-agentplatform==2.10.0 not installed in bare stdlib venv",
    )
    def test_07_live_agentplatform_2_10_0_signatures(self) -> None:
        import agentplatform
        from agentplatform import types
        from agentplatform._genai import _evals_constant, evals as evals_mod

        self.assertEqual(agentplatform.__version__, "2.10.0")

        glc = evals_mod.Evals.generate_loss_clusters
        sig = inspect.signature(glc)
        params = list(sig.parameters.keys())
        self.assertEqual(
            params, ["self", "eval_result", "metric", "candidate", "config"]
        )
        doc = inspect.getdoc(glc) or ""
        self.assertIn("global", doc)

        # Verify loss cluster Pydantic models exist with expected fields
        self.assertIn("predefined_taxonomy", types.LossAnalysisConfig.model_fields)
        self.assertIn("max_top_cluster_count", types.LossAnalysisConfig.model_fields)
        self.assertIn("taxonomy_entry", types.LossCluster.model_fields)
        self.assertIn("l1_category", types.LossTaxonomyEntry.model_fields)
        self.assertIn("l2_category", types.LossTaxonomyEntry.model_fields)

        # Verify HALLUCINATION & GROUNDING latest specs
        self.assertEqual(
            _evals_constant.METRIC_LATEST_SPEC_NAME["hallucination"],
            "hallucination_v2",
        )
        self.assertEqual(
            _evals_constant.METRIC_LATEST_SPEC_NAME["grounding"],
            "grounding_v2",
        )
        self.assertTrue(hasattr(types.RubricMetric, "HALLUCINATION"))
        self.assertTrue(hasattr(types.RubricMetric, "GROUNDING"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

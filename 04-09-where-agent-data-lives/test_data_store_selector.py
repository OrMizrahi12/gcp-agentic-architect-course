#!/usr/bin/env python3
"""Stdlib unit tests for Lesson L4.9 Agent Data Store Selector workbench.

Verifies:
  - All 7 Kestrel Dispatch workload mappings and primary GCP services
  - All 5 exam-style constraint scenario verdicts and eliminated distractors
  - Runtime-to-Storage Decision Bridge (Agent Runtime, Cloud Run, GKE)
  - Clean terminal layout bounds (<= 76 cols wide, <= 24 rows high, 0 wraps)
  - Decision card completeness
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

WORKBENCH_DIR = Path(__file__).resolve().parent
SCRIPT = WORKBENCH_DIR / "data_store_selector.py"
CARD = WORKBENCH_DIR / "agent-data-decision-card.md"

sys.path.insert(0, str(WORKBENCH_DIR))
import data_store_selector as dss  # noqa: E402


def _run_cli(*args: str) -> str:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(WORKBENCH_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"CLI {args} exited {proc.returncode}:\n{proc.stderr}")
    return proc.stdout.rstrip("\n")


class TestDataStoreSelector(unittest.TestCase):
    def test_kestrel_seven_workloads_mapped_correctly(self) -> None:
        self.assertEqual(len(dss.KESTREL_WORKLOADS), 7)
        expected = {
            1: "Agent Platform Sessions",
            2: "Memory Bank",
            3: "Memorystore (Valkey/Redis)",
            4: "Cloud SQL (PostgreSQL)",
            5: "Firestore (Native)",
            6: "BigQuery",
            7: "Cloud Storage (GCS)",
        }
        actual = {w.idx: w.service for w in dss.KESTREL_WORKLOADS}
        self.assertEqual(actual, expected)

    def test_five_scenario_verdicts_and_distractors(self) -> None:
        self.assertEqual(len(dss.SCENARIOS), 5)
        expected_tokens = {
            1: "Agent Platform Sessions + Memory Bank",
            2: "Cloud SQL for PostgreSQL",
            3: "Memorystore (Valkey or Redis Cluster)",
            4: "Cloud Storage (GCS) + BigQuery",
            5: "Firestore (Native mode)",
        }
        for sid, token in expected_tokens.items():
            out = _run_cli("scenarios", "--id", str(sid))
            self.assertIn(token, out)
            self.assertIn("ELIMINATED DISTRACTORS:", out)
            self.assertGreaterEqual(out.count("   x "), 3)

    def test_runtime_bridge_and_workload_7_proof(self) -> None:
        bridge = _run_cli("kestrel-map", "--bridge")
        for needle in (
            "AGENT RUNTIME",
            "CLOUD RUN",
            "GKE",
            "--session_service_uri",
            "postgresql+asyncpg://",
            "--bq-analytics",
        ):
            self.assertIn(needle, bridge)

        w7 = _run_cli("kestrel-map", "--workload", "7")
        for needle in ("1 MiB", "GcsArtifactService", "BigQuery", "Storage Write API"):
            self.assertIn(needle, w7)

    def test_all_cli_screens_fit_76x24_with_zero_wraps(self) -> None:
        invocations: list[tuple[str, ...]] = [
            ("overview",),
            ("matrix",),
            ("kestrel-map",),
            ("kestrel-map", "--bridge"),
            ("scenarios",),
            ("traps",),
        ]
        invocations.extend(("kestrel-map", "--workload", str(i)) for i in range(1, 8))
        invocations.extend(("scenarios", "--id", str(i)) for i in range(1, 6))

        for cmd in invocations:
            out = _run_cli(*cmd)
            rows = out.splitlines()
            max_w = max((len(r) for r in rows), default=0)
            self.assertLessEqual(
                len(rows),
                dss.MAX_ROWS,
                f"Screen {cmd} has {len(rows)} rows (> {dss.MAX_ROWS})",
            )
            self.assertLessEqual(
                max_w,
                dss.MAX_COLS,
                f"Screen {cmd} has line width {max_w} (> {dss.MAX_COLS})",
            )
            self.assertNotIn("\t", out, f"Tab found in {cmd}")

    def test_five_named_exam_traps_present(self) -> None:
        out = _run_cli("traps")
        self.assertEqual(len(dss.EXAM_TRAPS), 5)
        for i in range(1, 6):
            self.assertIn(f"TRAP {i}:", out)
        for key in ("BigQuery", "Memorystore", "1 MiB", "GcsArtifactService", "AlloyDB", "Spanner"):
            self.assertIn(key, out)

    def test_decision_card_completeness(self) -> None:
        self.assertTrue(CARD.is_file(), "Missing agent-data-decision-card.md")
        card_text = CARD.read_text(encoding="utf-8")
        for needle in (
            "Firestore",
            "Cloud SQL",
            "Memorystore",
            "BigQuery",
            "Cloud Storage",
            "Memory Bank",
            "AlloyDB",
            "Spanner",
            "GcsArtifactService",
            "DatabaseSessionService",
            "BigQueryAgentAnalyticsPlugin",
            "v_llm_response",
            "Bucket Lock",
            "Object Retention Lock",
            "Five Named Section 3.1 / 3.2 Exam Traps",
        ):
            self.assertIn(needle, card_text)


if __name__ == "__main__":
    unittest.main()

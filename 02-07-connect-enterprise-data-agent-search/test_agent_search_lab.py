#!/usr/bin/env python3
"""Unit tests for Lesson 2.7 Agent Search & Connectors workbench.

Runnable with both stdlib unittest and pytest:
  python3 -m unittest -v test_agent_search_lab.py
  uv run --with pytest pytest -v test_agent_search_lab.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kestrel_search_lab as lab  # noqa: E402

HEBREW_RE = re.compile(r"[\u0590-\u05FF]")
LEAK_PATTERNS = (
    re.compile("billing." + "cloud.google.com", re.IGNORECASE),
    re.compile("console.cloud.google.com/" + "billing", re.IGNORECASE),
    re.compile("kestrel" + "couriers.com", re.IGNORECASE),
    re.compile(r"AIza[0-9A-Za-z\-_]{35}"),
)


class TestAgentSearchWorkbench(unittest.TestCase):
    def test_unstructured_store_spec_valid(self) -> None:
        spec = lab.load_spec("unstructured_store_spec.json")
        self.assertEqual(spec["contentConfig"], "CONTENT_REQUIRED")
        self.assertEqual(spec["location"], "us")
        self.assertEqual(lab.validate_unstructured_store(spec), [])

    def test_structured_store_spec_valid(self) -> None:
        spec = lab.load_spec("structured_store_spec.json")
        self.assertEqual(spec["contentConfig"], "NO_CONTENT")
        self.assertEqual(
            spec["bigqueryImportSource"]["tableId"], "kestrel_sla_rates"
        )
        props = spec["structSchema"]["properties"]
        self.assertTrue(props["service_tier"]["searchable"])
        self.assertTrue(props["refund_cap_usd"]["indexable"])
        self.assertTrue(props["refund_cap_usd"]["retrievable"])
        self.assertEqual(lab.validate_structured_store(spec), [])

    def test_multi_store_app_spec_valid(self) -> None:
        app = lab.load_spec("multi_store_app_spec.json")
        self.assertEqual(app["location"], "us")
        self.assertEqual(len(app["dataStoreIds"]), 3)
        self.assertEqual(lab.validate_multi_store_app(app), [])

    def test_location_mismatch_rejected(self) -> None:
        ok, msg = lab.validate_location_match(
            "us", "kestrel-eu-customs-eu", "eu"
        )
        self.assertFalse(ok)
        self.assertIn("ERROR: LOCATION_MISMATCH", msg)
        app = lab.load_spec("multi_store_app_spec.json")
        bad = app["rejectedCandidateDemo"]
        errs = lab.validate_multi_store_app(
            app, list(app["attachedStores"]) + [bad]
        )
        self.assertTrue(
            any("ERROR: LOCATION_MISMATCH" in e for e in errs)
        )

    def test_connector_decision_matrix_all_four_verdicts(self) -> None:
        expected = {
            1: "FEDERATED",
            2: "INGESTION",
            3: "INGESTION",
            4: "FEDERATED",
        }
        self.assertEqual(len(lab.CONNECTOR_CASES), 4)
        for case in lab.CONNECTOR_CASES:
            res = lab.evaluate_connector_constraint(case)
            self.assertEqual(res["verdict"], expected[case["id"]])
            self.assertEqual(res["verdict"], case["expected"])

    def test_multi_store_grounded_citations(self) -> None:
        res = lab.synthesize_grounded_answer()
        joined = "\n".join(res["answer_lines"])
        for tag in ("[1]", "[2]", "[3]"):
            self.assertIn(tag, joined)
        self.assertIn("$50.00", joined)
        self.assertIn("KSL-2088", joined)
        self.assertEqual(len(res["citations"]), 3)
        stores = [c["store"] for c in res["citations"]]
        self.assertEqual(
            stores,
            [
                "kestrel-sop-policies-us",
                "kestrel-sla-rates-us",
                "kestrel-jira-live-us",
            ],
        )

    def test_cli_steps_width_and_bounds(self) -> None:
        for step in lab.STEPS:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(HERE / "kestrel_search_lab.py"),
                    "--step",
                    step,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            lines = proc.stdout.splitlines()
            self.assertGreater(len(lines), 5)
            max_w = max(len(ln) for ln in lines)
            self.assertLessEqual(
                max_w, 76, f"step {step} exceeded 76 cols ({max_w})"
            )
            if step != "all":
                self.assertLessEqual(
                    len(lines),
                    22,
                    f"step {step} exceeded 22 rows ({len(lines)})",
                )

    def test_all_files_width_le_76_and_zero_leaks(self) -> None:
        files = [
            HERE / "unstructured_store_spec.json",
            HERE / "structured_store_spec.json",
            HERE / "multi_store_app_spec.json",
            HERE / "kestrel_search_lab.py",
            HERE / "agent-search-connectors-card.md",
            HERE / "cleanup.sh",
            HERE / "test_agent_search_lab.py",
        ]
        for path in files:
            text = path.read_text(encoding="utf-8")
            for idx, ln in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"{path.name}:{idx} len={len(ln)} > 76",
                )
            self.assertIsNone(
                HEBREW_RE.search(text), f"non-ASCII Hebrew in {path.name}"
            )
            for pat in LEAK_PATTERNS:
                self.assertIsNone(
                    pat.search(text),
                    f"pattern {pat.pattern!r} matched in {path.name}",
                )
            if path.suffix == ".json":
                json.loads(text)

    def test_cleanup_bash_syntax_and_dry_run(self) -> None:
        sh = str(HERE / "cleanup.sh")
        chk = subprocess.run(
            ["bash", "-n", sh], capture_output=True, text=True
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)
        dry = subprocess.run(
            ["bash", sh, "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("[DRY-RUN] DELETE engine/", dry.stdout)
        self.assertIn("$0.00/hr idle", dry.stdout)
        for ln in dry.stdout.splitlines():
            self.assertLessEqual(
                len(ln), 76, f"cleanup output > 76 cols: {ln}"
            )


if __name__ == "__main__":
    unittest.main()

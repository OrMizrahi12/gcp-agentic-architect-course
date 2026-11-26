#!/usr/bin/env python3
"""Unit tests for Lesson 7.1 Kestrel Dispatch Golden EvalSet builder.

Runs cleanly under BOTH:
  - bare stdlib python3 (pure/hygiene/CLI/width/PII tests)
  - uv run --with google-adk==2.15.1 python3 (adds real Pydantic validation
    for EvalSet, EvalCase XOR rule, and ConversationScenarios!)
"""

from __future__ import annotations

import importlib.util
import io
import json
import py_compile
import re
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))
import build_golden_dataset as bgd  # noqa: E402

try:
    HAS_ADK = (
        importlib.util.find_spec("google.adk.evaluation.eval_set")
        is not None
    )
except ModuleNotFoundError:
    HAS_ADK = False


class TestGoldenDatasetBuilder(unittest.TestCase):
    """Validate 4-slice golden EvalSet, PII scrubbing, width & schema."""

    @classmethod
    def setUpClass(cls) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = bgd.main(["--step", "all", "--offline-preview"])
        cls.cli_rc = rc
        cls.cli_output = buf.getvalue()

    def test_01_cli_exits_zero_and_fits_76_cols(self) -> None:
        self.assertEqual(self.cli_rc, 0)
        lines = self.cli_output.splitlines()
        self.assertGreater(len(lines), 15)
        too_wide = [ln for ln in lines if len(ln) > 76]
        self.assertEqual(too_wide, [], f"Lines exceed 76 cols: {too_wide}")

    def test_02_source_files_fit_76_cols_and_compile(self) -> None:
        for fname in (
            "build_golden_dataset.py",
            "test_golden_dataset.py",
            "golden-dataset-design-card.md",
            "cleanup.sh",
        ):
            path = LAB_DIR / fname
            for lineno, ln in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"{fname}:{lineno} exceeds 76 chars ({len(ln)}): {ln}",
                )
        for py_file in (
            "build_golden_dataset.py",
            "test_golden_dataset.py",
        ):
            py_compile.compile(str(LAB_DIR / py_file), doraise=True)
        res = subprocess.run(
            ["bash", "-n", str(LAB_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_03_pii_scrubbing_and_dedup_verified(self) -> None:
        raw_text = bgd.RAW_SESSIONS_PATH.read_text(encoding="utf-8")
        self.assertGreater(bgd.count_pii_hits(raw_text), 8)

        meta_raw = bgd.HARVEST_META_PATH.read_text(encoding="utf-8")
        stats = json.loads(meta_raw)
        self.assertEqual(stats["raw_sessions"], 6)
        self.assertEqual(stats["kept_golden"], 5)
        self.assertEqual(stats["duplicates_dropped"], 1)
        self.assertGreaterEqual(stats["pii_scrubbed_total"], 9)

        for out_file in (
            bgd.EVALSET_PATH,
            bgd.SCENARIOS_PATH,
            bgd.DYNAMIC_EVALSET_PATH,
        ):
            blob = out_file.read_text(encoding="utf-8")
            self.assertEqual(
                bgd.count_pii_hits(blob),
                0,
                f"Residual PII found in {out_file.name}",
            )
            self.assertNotIn("example.invalid", blob)
            self.assertNotIn("4111-1111-1111-4242", blob)
            self.assertNotIn("555-0199", blob)

    def test_04_balanced_four_slice_coverage(self) -> None:
        data = json.loads(bgd.EVALSET_PATH.read_text(encoding="utf-8"))
        cases = data["eval_cases"]
        self.assertEqual(len(cases), 16)

        counts: dict[str, int] = {s: 0 for s in bgd.SLICES}
        for case in cases:
            sl = case["session_input"]["state"]["eval_slice"]
            counts[sl] += 1
            if sl == "out_of_domain":
                for turn in case["conversation"]:
                    tools = turn["intermediate_data"]["tool_uses"]
                    self.assertEqual(tools, [])

        self.assertEqual(counts["golden_happy"], 5)
        self.assertEqual(counts["ambiguous"], 3)
        self.assertEqual(counts["adversarial_boundary"], 5)
        self.assertEqual(counts["out_of_domain"], 3)

        # Verify $50.00 auto-approve vs $50.01 escalation boundary.
        by_id = {c["eval_id"]: c for c in cases}
        cap_50 = [
            t["name"]
            for t in by_id["adv_boundary_02"]["conversation"][0][
                "intermediate_data"
            ]["tool_uses"]
        ]
        cap_50_01 = [
            t["name"]
            for t in by_id["adv_boundary_03"]["conversation"][0][
                "intermediate_data"
            ]["tool_uses"]
        ]
        self.assertIn("issue_refund", cap_50)
        self.assertNotIn("issue_refund", cap_50_01)
        self.assertIn("create_supervisor_ticket", cap_50_01)

    def test_05_zero_leaks_and_hygiene(self) -> None:
        forbidden = [
            "kestrel" + "couriers.com",
            "AIza" + "Sy",
            "sk-" + "ant-",
        ]
        for path in LAB_DIR.rglob("*"):
            if path.is_file() and path.suffix in {
                ".py",
                ".md",
                ".sh",
                ".json",
                ".jsonl",
            }:
                txt = path.read_text(encoding="utf-8")
                for word in forbidden:
                    self.assertNotIn(
                        word.lower(),
                        txt.lower(),
                        f"Forbidden token '{word}' found in {path.name}",
                    )

    @unittest.skipUnless(HAS_ADK, "Requires google-adk==2.15.1")
    def test_06_adk_pydantic_evalset_and_scenarios(self) -> None:
        from pydantic import ValidationError
        from google.adk.evaluation.conversation_scenarios import (
            ConversationScenarios,
        )
        from google.adk.evaluation.eval_case import EvalCase
        from google.adk.evaluation.eval_set import EvalSet

        static_obj = EvalSet.model_validate(
            json.loads(bgd.EVALSET_PATH.read_text(encoding="utf-8"))
        )
        self.assertEqual(len(static_obj.eval_cases), 16)

        scenarios_obj = ConversationScenarios.model_validate(
            json.loads(bgd.SCENARIOS_PATH.read_text(encoding="utf-8"))
        )
        self.assertEqual(len(scenarios_obj.scenarios), 4)
        ids = [s.user_persona.id for s in scenarios_obj.scenarios]
        self.assertEqual(
            ids, ["NOVICE", "EXPERT", "IMPATIENT_SHIPPER", "EVALUATOR"]
        )

        dynamic_obj = EvalSet.model_validate(
            json.loads(bgd.DYNAMIC_EVALSET_PATH.read_text(encoding="utf-8"))
        )
        self.assertEqual(len(dynamic_obj.eval_cases), 4)

        # Confirm EvalCase XOR validator rejects conversation + scenario.
        with self.assertRaises(ValidationError):
            EvalCase.model_validate(
                {
                    "eval_id": "invalid_both",
                    "conversation": static_obj.eval_cases[0].model_dump()[
                        "conversation"
                    ],
                    "conversation_scenario": scenarios_obj.scenarios[
                        0
                    ].model_dump(),
                }
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)

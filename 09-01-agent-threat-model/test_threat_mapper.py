#!/usr/bin/env python3
"""Unit tests for Kestrel Dispatch Agent Threat Mapper Workbench (L9.1).

Verifies:
  1. All 5 threat-to-control verdicts (Direct PI, Indirect PI, Tool
     Poisoning / Shadow MCP, Excessive Agency, Data Leakage / Exfil).
  2. Look-alike distractor rejections (Cloud Armor, Secure Web Proxy
     standalone, Cloud Service Mesh, API Gateway, shared SA, prompt
     wording alone, Model Armor alone for tools/list).
  3. Layout bounds (<= 76 cols, <= 24 rows, 0 wraps) across ALL 10 CLI
     screens.
  4. py_compile on workbench scripts and <= 76 char lines across the
     entire reference card plus all 5 threats and 5 traps present.
  5. Clean local hygiene (no hardcoded keys, tokens, or private URLs).
"""

from __future__ import annotations

import py_compile
import re
import subprocess
import sys
import unittest
from pathlib import Path

WORK_DIR = Path(__file__).resolve().parent
if str(WORK_DIR) not in sys.path:
    sys.path.insert(0, str(WORK_DIR))

import threat_mapper as tm  # noqa: E402

FORBIDDEN_PATTERNS = (
    r"AIza[0-9A-Za-z_-]{35}",
    r"-----BEGIN [A-Z ]+PRIVATE KEY-----",
    r"sk-[A-Za-z0-9]{20,}",
)


class TestThreatMapper(unittest.TestCase):
    def test_five_threat_verdicts_and_controls(self) -> None:
        self.assertEqual(len(tm.SCENARIOS), 5)
        expected_matches = [
            ("T1", "Model Armor"),
            ("T2", "Semantic Governance"),
            ("T2", "HITL"),
            ("T3", "Agent Registry"),
            ("T3", "Agent Gateway"),
            ("T4", "Agent Identity"),
            ("T4", "3LO OAuth"),
            ("T4", "PAB"),
            ("T5", "Sensitive Data Protection"),
            ("T5", "VPC Service Controls"),
            ("T5", "NO_CONTENT"),
        ]
        for code, control in expected_matches:
            ok, msg = tm.verify_control_choice(code, control)
            self.assertTrue(ok, f"Expected match for {code}/{control}: {msg}")

    def test_lookalike_and_trap_rejections(self) -> None:
        rejected_pairs = [
            ("T1", "Prompt wording alone"),
            ("T1", "Cloud Armor WAF"),
            ("T2", "User-input filter only"),
            ("T2", "Cloud Armor WAF"),
            ("T3", "Model Armor alone"),
            ("T3", "Secure Web Proxy alone"),
            ("T3", "API Gateway"),
            ("T4", "Shared service account"),
            ("T4", "VPC-SC alone"),
            ("T5", "Model Armor basic alone"),
            ("T5", "PAB alone"),
        ]
        for code, bad_ctrl in rejected_pairs:
            ok, msg = tm.verify_control_choice(code, bad_ctrl)
            self.assertFalse(ok, f"Should reject {code}/{bad_ctrl}: {msg}")
            self.assertIn("REJECTED", msg)

        lookalike_names = {item.product for item in tm.LOOKALIKES}
        for needed in (
            "Cloud Armor",
            "Secure Web Proxy*",
            "Cloud Service Mesh",
            "API Gateway",
            "Shared Service Acct",
        ):
            self.assertIn(needed, lookalike_names)

    def test_invalid_scenario_id_raises(self) -> None:
        with self.assertRaises(ValueError):
            tm.get_scenario(0)
        with self.assertRaises(ValueError):
            tm.get_scenario(6)

    def test_all_ten_cli_screens_fit_76x24_zero_wraps(self) -> None:
        invocations = [
            ["overview"],
            ["matrix"],
            ["scenarios"],
            *([["scenarios", "--id", str(i)] for i in range(1, 6)]),
            ["lookalikes"],
            ["traps"],
        ]
        self.assertEqual(len(invocations), 10)
        for args in invocations:
            proc = subprocess.run(
                [sys.executable, str(WORK_DIR / "threat_mapper.py"), *args],
                capture_output=True,
                text=True,
                check=True,
            )
            lines = proc.stdout.splitlines()
            self.assertGreater(len(lines), 8, f"Too short for {args}")
            self.assertLessEqual(
                len(lines),
                tm.MAX_ROWS,
                f"Too many rows ({len(lines)} > {tm.MAX_ROWS}) for {args}",
            )
            for idx, ln in enumerate(lines, 1):
                self.assertLessEqual(
                    len(ln),
                    tm.MAX_COLS,
                    f"Line wrap ({len(ln)} > {tm.MAX_COLS}) in {args} L{idx}: {ln!r}",
                )

    def test_py_compile_and_reference_card_bounds(self) -> None:
        for pyf in (
            WORK_DIR / "threat_mapper.py",
            WORK_DIR / "test_threat_mapper.py",
        ):
            py_compile.compile(str(pyf), doraise=True)

        card_path = WORK_DIR / "agent-threat-model-card.md"
        card_text = card_path.read_text(encoding="utf-8")
        for idx, ln in enumerate(card_text.splitlines(), 1):
            self.assertLessEqual(
                len(ln),
                tm.MAX_COLS,
                f"Card line {idx} exceeds {tm.MAX_COLS} chars ({len(ln)}): {ln!r}",
            )
        for i in range(1, 6):
            self.assertIn(f"{i}. **", card_text)
        for term in (
            "Model Armor",
            "Sensitive Data Protection",
            "Agent Identity",
            "Agent Gateway",
            "Agent Registry",
            "Cloud Armor",
            "Secure Web Proxy",
            "Cloud Service Mesh",
            "API Gateway",
            "VPC-SC",
            "PAB",
            "HITL",
        ):
            self.assertIn(term, card_text)

    def test_zero_leaks_across_workbench(self) -> None:
        for path in (
            WORK_DIR / "threat_mapper.py",
            WORK_DIR / "test_threat_mapper.py",
            WORK_DIR / "agent-threat-model-card.md",
        ):
            content = path.read_text(encoding="utf-8")
            for pat in FORBIDDEN_PATTERNS:
                m = re.search(pat, content, re.I)
                self.assertIsNone(
                    m, f"Forbidden pattern {pat!r} matched in {path.name}: {m}"
                )


if __name__ == "__main__":
    unittest.main()

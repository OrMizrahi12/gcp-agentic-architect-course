#!/usr/bin/env python3
"""Stdlib unit tests for Kestrel Dispatch Runtime Selector Workbench (L8.1).

Verifies:
  1. All 6 Kestrel & enterprise scenario verdicts (2 per runtime).
  2. Hard-limit disqualification rules (multi-GPU/H100/gVisor -> GKE;
     custom MCP / 1x GPU / batch >60m -> Cloud Run; managed ADK + least ops
     -> Agent Runtime; Gemini self-hosting rejection).
  3. Layout bounds (<= 76 cols, <= 24 rows, 0 wraps) across ALL 11 CLI screens.
  4. py_compile on workbench scripts and <= 76 char fenced blocks in card.
  5. Zero privacy / confidentiality leaks across all workbench files.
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

import runtime_selector as rs  # noqa: E402

FORBIDDEN_PATTERNS = (
    r"kestrelcouriers\.com",
    r"[\u0590-\u05FF]",  # non-Latin script check
    r"AIza[0-9A-Za-z_-]{35}",
    r"sk-[A-Za-z0-9]{20,}",
    r"console\.cloud\.google\.com/billing",
)


class TestRuntimeSelector(unittest.TestCase):
    def test_six_scenarios_two_per_runtime(self) -> None:
        counts = {"Agent Runtime": 0, "Cloud Run": 0, "GKE": 0}
        for sc in rs.SCENARIOS:
            res = rs.choose_runtime(sc.spec)
            self.assertEqual(res.runtime, sc.expected_runtime, f"Scenario {sc.idx}")
            counts[res.runtime] += 1
        self.assertEqual(counts, {"Agent Runtime": 2, "Cloud Run": 2, "GKE": 2})

    def test_hard_limit_disqualification_rules(self) -> None:
        # Multi-GPU (>1) or H100/TPU or gVisor pod forces GKE
        self.assertEqual(
            rs.choose_runtime(rs.WorkloadSpec(gpus_per_instance=2)).runtime,
            "GKE",
        )
        self.assertEqual(
            rs.choose_runtime(rs.WorkloadSpec(needs_h100_b200_or_tpu=True)).runtime,
            "GKE",
        )
        self.assertEqual(
            rs.choose_runtime(
                rs.WorkloadSpec(needs_gvisor_or_microvm_pods=True)
            ).runtime,
            "GKE",
        )
        self.assertEqual(
            rs.choose_runtime(
                rs.WorkloadSpec(needs_statefulsets_or_mesh=True)
            ).runtime,
            "GKE",
        )
        # Custom MCP server, 1x GPU, >15m request, or Jobs/Worker Pools -> Cloud Run
        self.assertEqual(
            rs.choose_runtime(rs.WorkloadSpec(hosts_custom_mcp_server=True)).runtime,
            "Cloud Run",
        )
        self.assertEqual(
            rs.choose_runtime(rs.WorkloadSpec(gpus_per_instance=1)).runtime,
            "Cloud Run",
        )
        self.assertEqual(
            rs.choose_runtime(
                rs.WorkloadSpec(needs_batch_job_or_worker_pool=True)
            ).runtime,
            "Cloud Run",
        )
        self.assertEqual(
            rs.choose_runtime(rs.WorkloadSpec(max_request_minutes=45)).runtime,
            "Cloud Run",
        )
        # Managed ADK + Agent Identity + least ops -> Agent Runtime
        self.assertEqual(
            rs.choose_runtime(
                rs.WorkloadSpec(
                    wants_least_ops_managed_agent=True,
                    uses_agent_platform_suite=True,
                )
            ).runtime,
            "Agent Runtime",
        )

    def test_gemini_cannot_be_self_hosted(self) -> None:
        with self.assertRaisesRegex(ValueError, "API-only"):
            rs.choose_runtime(rs.WorkloadSpec(attempts_self_host_gemini=True))

    def test_all_cli_screens_fit_76x24_zero_wraps(self) -> None:
        invocations = [
            ["overview"],
            ["limits"],
            ["costs"],
            ["scenarios"],
            *([["scenarios", "--id", str(i)] for i in range(1, 7)]),
            ["traps"],
        ]
        self.assertEqual(len(invocations), 11)
        for args in invocations:
            proc = subprocess.run(
                [sys.executable, str(WORK_DIR / "runtime_selector.py"), *args],
                capture_output=True,
                text=True,
                check=True,
            )
            lines = proc.stdout.splitlines()
            self.assertGreater(len(lines), 5, f"Empty output for {args}")
            self.assertLessEqual(
                len(lines),
                rs.MAX_ROWS,
                f"Too many rows ({len(lines)} > {rs.MAX_ROWS}) for {args}",
            )
            for idx, ln in enumerate(lines, 1):
                self.assertLessEqual(
                    len(ln),
                    rs.MAX_COLS,
                    f"Line wrap ({len(ln)} > {rs.MAX_COLS}) in {args} L{idx}: {ln!r}",
                )

    def test_py_compile_and_card_fenced_blocks(self) -> None:
        for pyf in (WORK_DIR / "runtime_selector.py", WORK_DIR / "test_runtime_selector.py"):
            py_compile.compile(str(pyf), doraise=True)

        card_text = (WORK_DIR / "choose-runtime-card.md").read_text(encoding="utf-8")
        # Check all 5 traps present
        for i in range(1, 6):
            self.assertIn(f"{i}. **", card_text)
        # Check fenced code blocks <= 76 chars
        in_fence = False
        for idx, ln in enumerate(card_text.splitlines(), 1):
            if ln.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"Card fenced block L{idx} exceeds 76 chars ({len(ln)}): {ln!r}",
                )

    def test_zero_leaks_across_workbench(self) -> None:
        for path in sorted(WORK_DIR.iterdir()):
            if not path.is_file() or path.name.startswith("."):
                continue
            txt = path.read_text(encoding="utf-8")
            for pat in FORBIDDEN_PATTERNS:
                self.assertIsNone(
                    re.search(pat, txt, re.I),
                    f"Forbidden leak {pat!r} found in {path.name}",
                )


if __name__ == "__main__":
    unittest.main()

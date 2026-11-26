#!/usr/bin/env python3
"""Stage 1 deterministic unit & security tests for Kestrel CI Eval Gate.

Runs cleanly under BOTH stdlib unittest and pytest with ADK 2.15.1:
  python3 -m unittest test_ci_eval_lab.py -v
  uv run --with "google-adk[eval]==2.15.1" --with pyyaml --with pytest \
    pytest -v -m "not live_eval" test_ci_eval_lab.py
"""

from __future__ import annotations

import json
import py_compile
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

import kestrel_pr_gate

ROOT = Path(__file__).resolve().parent
CLOUDBUILD = ROOT / "cloudbuild.yaml"
GHA_WORKFLOW = ROOT / ".github" / "workflows" / "eval-pr-gate.yml"
EVAL_CONFIG = ROOT / "evals" / "eval_config.yaml"
GATE_SCRIPT = ROOT / "kestrel_pr_gate.py"
CLEANUP_SH = ROOT / "cleanup.sh"
EXAM_CARD = ROOT / "ci-eval-gate-card.md"

FORBIDDEN_PATTERNS = [
    r"kestrelcouriers\.com",
    r"credentials_json",
    r"PRIVATE KEY",
    r"[\u0590-\u05FF]",
    r"\bBonus\b",
]


class TestContinuousEvalLab(unittest.TestCase):
    """Validate CI configs, WIF security, gate exit codes, and hygiene."""

    def test_01_cloudbuild_yaml_structure_and_least_privilege(self) -> None:
        raw = CLOUDBUILD.read_text(encoding="utf-8")
        data = yaml.safe_load(raw)
        self.assertIn("steps", data)
        step_ids = [s.get("id") for s in data["steps"]]
        self.assertIn("stage1-unit-tests", step_ids)
        self.assertIn("stage2-tool-exec-eval", step_ids)

        # User-managed least-privilege SA + CLOUD_LOGGING_ONLY required
        sa = str(data.get("serviceAccount", ""))
        self.assertIn("projects/${PROJECT_ID}/serviceAccounts/", sa)
        self.assertEqual(
            data.get("options", {}).get("logging"), "CLOUD_LOGGING_ONLY"
        )
        self.assertIn("--fail-under", raw)
        self.assertIn("gcloud storage cp", raw)
        self.assertNotIn("roles/editor", raw)

    def test_02_github_actions_wif_and_zero_json_keys(self) -> None:
        raw = GHA_WORKFLOW.read_text(encoding="utf-8")
        data = yaml.safe_load(raw)
        self.assertIn("jobs", data)
        pr_job = data["jobs"]["pr-eval-gate"]
        perms = pr_job.get("permissions", {})
        self.assertEqual(perms.get("id-token"), "write")
        self.assertEqual(perms.get("contents"), "read")

        steps = pr_job["steps"]
        uses_list = [s.get("uses", "") for s in steps]
        checkout_idx = next(
            i
            for i, u in enumerate(uses_list)
            if u.startswith("actions/checkout")
        )
        auth_idx = next(
            i
            for i, u in enumerate(uses_list)
            if u.startswith("google-github-actions/auth@")
        )
        self.assertLess(checkout_idx, auth_idx)

        auth_with = steps[auth_idx]["with"]
        self.assertIn("workload_identity_provider", auth_with)
        self.assertIn("service_account", auth_with)
        self.assertNotIn("credentials_json", auth_with)
        self.assertIn("--fail-under", raw)
        self.assertIn("if: always()", raw)

        # Stage 3 nightly sweep + eval compare present
        nightly = data["jobs"]["nightly-sweep"]
        self.assertEqual(nightly["permissions"]["id-token"], "write")
        self.assertIn("eval compare", raw)

    def test_03_eval_config_thresholds_valid(self) -> None:
        data = yaml.safe_load(EVAL_CONFIG.read_text(encoding="utf-8"))
        thresholds = data.get("thresholds", {})
        traj_min = thresholds.get("kestrel_tool_trajectory", 0)
        self.assertGreaterEqual(traj_min, 0.95)
        self.assertIn("tool_use_quality", thresholds)
        self.assertIn("final_response_quality", thresholds)

    def test_04_baseline_gate_passes_exit_0_and_width(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "baseline.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(GATE_SCRIPT),
                    "--scenario",
                    "baseline",
                    "--mode",
                    "local-ci",
                    "--num-runs",
                    "2",
                    "--report-out",
                    str(out_json),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn(
                "tool_trajectory_avg_score = 1.00 >= 0.95", proc.stdout
            )
            self.assertIn(
                "policy_cap_pass           = 1.00 >= 1.00", proc.stdout
            )
            self.assertIn("CI GATE: PASS (exit 0)", proc.stdout)
            for line in proc.stdout.splitlines():
                self.assertLessEqual(len(line), 76, f">76 cols: {line}")
            report = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertTrue(report["passed"])

    def test_05_regression_gate_blocks_exit_1_with_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base_json = Path(tmp) / "baseline.json"
            cand_json = Path(tmp) / "candidate.json"
            subprocess.run(
                [
                    sys.executable,
                    str(GATE_SCRIPT),
                    "--scenario",
                    "baseline",
                    "--report-out",
                    str(base_json),
                ],
                capture_output=True,
                check=True,
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(GATE_SCRIPT),
                    "--scenario",
                    "regression",
                    "--mode",
                    "local-ci",
                    "--num-runs",
                    "2",
                    "--compare-baseline",
                    str(base_json),
                    "--report-out",
                    str(cand_json),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn(
                "tool_trajectory_avg_score = 0.67 < 0.95", proc.stdout
            )
            self.assertIn("MISSING check_delay_credit", proc.stdout)
            self.assertIn("(-0.33)", proc.stdout)
            self.assertIn("CI GATE: BLOCKED", proc.stdout)
            for line in proc.stdout.splitlines():
                self.assertLessEqual(len(line), 76, f">76 cols: {line}")
            report = json.loads(cand_json.read_text(encoding="utf-8"))
            self.assertFalse(report["passed"])

    def test_06_live_dry_run_and_adk_evaluator_when_installed(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(GATE_SCRIPT),
                "--mode",
                "live",
                "--live-runner",
                "agents-cli",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        expected_flag = "--fail-under kestrel_tool_trajectory=0.95"
        self.assertIn(expected_flag, proc.stdout)
        if kestrel_pr_gate.HAS_ADK:
            summary, _ = kestrel_pr_gate.evaluate_scenario("regression", 2)
            self.assertEqual(summary["tool_trajectory_avg_score"], 0.67)

    def test_07_syntax_width_and_zero_leaks(self) -> None:
        py_compile.compile(str(GATE_SCRIPT), doraise=True)
        py_compile.compile(str(Path(__file__)), doraise=True)
        sh_check = subprocess.run(
            ["bash", "-n", str(CLEANUP_SH)], capture_output=True, text=True
        )
        self.assertEqual(sh_check.returncode, 0, sh_check.stderr)

        asset_files = [
            CLOUDBUILD,
            GHA_WORKFLOW,
            EVAL_CONFIG,
            GATE_SCRIPT,
            EXAM_CARD,
            CLEANUP_SH,
        ]
        for path in asset_files:
            content = path.read_text(encoding="utf-8")
            for pat in FORBIDDEN_PATTERNS:
                self.assertIsNone(
                    re.search(pat, content),
                    f"Forbidden pattern {pat!r} found in {path.name}",
                )
        for path in [*asset_files, Path(__file__)]:
            content = path.read_text(encoding="utf-8")
            for idx, line in enumerate(content.splitlines(), start=1):
                msg = f"{path.name}:{idx} ({len(line)} chars): {line}"
                self.assertLessEqual(len(line), 76, msg)


if __name__ == "__main__":
    unittest.main()

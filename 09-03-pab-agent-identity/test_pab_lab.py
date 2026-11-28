#!/usr/bin/env python3
"""Unit tests for the Kestrel Dispatch PAB + Agent Identity workbench.

Verified under both stdlib unittest and `uv run --with pytest pytest -v`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import pab_eval_lab as lab  # noqa: E402

MAX_COLS = 76
HEBREW_RE = re.compile(r"[\u0590-\u05FF]")
FORBIDDEN_WORDS = (
    "kestrel" + "couriers.com",
    "bon" + "us",
    "clau" + "de",
    "anthro" + "pic",
    "carte" + "sia",
    "antigra" + "vity",
    "console.cloud.google.com/bill" + "ing",
)


class TestKestrelPabIdentityLab(unittest.TestCase):
    """Validate schema, 6 cases, shell scripts, layout, and zero leaks."""

    def test_pab_policy_json_schema(self) -> None:
        pol = lab.load_pab_policy(LAB_DIR / "pab_policy.json")
        self.assertLessEqual(len(pol["displayName"]), 63)
        details = pol["details"]
        self.assertEqual(details["enforcementVersion"], "4")
        rules = details["rules"]
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]["effect"], "ALLOW")
        resources = rules[0]["resources"]
        crm = "//cloudresourcemanager.googleapis.com/projects"
        self.assertIn(f"{crm}/{lab.PROJ_LAB_NUM}", resources)
        self.assertIn(f"{crm}/{lab.PROJ_CAT_NUM}", resources)
        self.assertNotIn(f"{crm}/{lab.PROJ_FIN_NUM}", resources)

    def test_all_six_evaluation_cases(self) -> None:
        results = lab.evaluate_all_cases(LAB_DIR / "pab_policy.json")
        self.assertEqual(len(results), 6)

        expected = {
            1: ("ALLOW", "ALLOW", True, True, True, True),
            2: ("DENY", "DENY (BLOCKED BY PAB)", False, True, True, True),
            3: (
                "DENY",
                "DENY (NO ALLOW - PAB DOES NOT GRANT)",
                True,
                True,
                False,
                True,
            ),
            4: (
                "DENY",
                "DENY (IAM DENY OVERRIDES ALLOW)",
                True,
                False,
                True,
                True,
            ),
            5: ("DENY", "DENY (VPC-SC PERIMETER)", True, True, True, False),
            6: (
                "DENY",
                "DENY (BLOCKED BY PAB - AUTO-INHERITED)",
                False,
                True,
                True,
                True,
            ),
        }
        for res in results:
            cid = res.request.case_id
            dec, code, pab_ok, deny_ok, alw_ok, vpc_ok = expected[cid]
            self.assertEqual(res.decision, dec, f"case {cid} decision")
            self.assertEqual(res.verdict_code, code, f"case {cid} code")
            self.assertEqual(res.pab_pass, pab_ok, f"case {cid} pab")
            self.assertEqual(res.deny_pass, deny_ok, f"case {cid} deny")
            self.assertEqual(res.allow_pass, alw_ok, f"case {cid} allow")
            self.assertEqual(res.vpc_pass, vpc_ok, f"case {cid} vpc")

        self.assertTrue(results[5].request.auto_inherited)
        self.assertEqual(results[5].request.agent_id, lab.AGENT_REFUND_NEW)

    def test_principal_uri_and_org_requirements(self) -> None:
        org_agent = lab.single_agent_uri(
            lab.AGENT_DISPATCH, org_id=lab.ORG_ID
        )
        org_prefix = (
            f"principal://agents.global.org-{lab.ORG_ID}.system.id.goog/"
            "resources/aiplatform/projects/"
        )
        self.assertTrue(org_agent.startswith(org_prefix))
        orgless = lab.single_agent_uri(lab.AGENT_DISPATCH, org_id=None)
        proj_td = f"agents.global.proj-{lab.PROJ_LAB_NUM}.system.id.goog"
        self.assertIn(proj_td, orgless)

        eff_raw = org_agent.removeprefix("principal://")
        norm = lab.normalize_effective_identity(eff_raw)
        self.assertEqual(norm, org_agent)

        iam_pset = lab.iam_project_agents_set()
        self.assertTrue(
            iam_pset.startswith("principalSet://agents.global.org-")
        )
        self.assertIn(
            "/attribute.platformContainer/aiplatform/projects/",
            iam_pset,
        )

        pab_target = lab.pab_project_agents_target()
        self.assertTrue(lab.validate_pab_target(pab_target))
        self.assertIn("/attribute.container/projects/", pab_target)
        self.assertFalse(lab.validate_pab_target(org_agent))
        self.assertFalse(lab.validate_pab_target(iam_pset))

        with self.assertRaises(ValueError):
            lab.pab_project_agents_target(org_id="")

    def test_shell_scripts_syntax_dry_run_and_org_preflight(self) -> None:
        for script_name in ("apply_pab.sh", "cleanup.sh"):
            chk = subprocess.run(
                ["bash", "-n", str(LAB_DIR / script_name)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(chk.returncode, 0, chk.stderr)

        apply_cmd = [
            "bash",
            str(LAB_DIR / "apply_pab.sh"),
            "--dry-run",
            "--with-cel",
        ]
        dry = subprocess.run(
            apply_cmd,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        pab_create = "gcloud iam principal-access-boundary-policies create"
        self.assertIn(pab_create, dry.stdout)
        self.assertIn("gcloud iam policy-bindings create", dry.stdout)
        self.assertIn(
            "--target-principal-set=//agents.global.org-361934874045."
            "system.id.goog/attribute.container/projects/100100200300",
            dry.stdout,
        )
        self.assertIn(
            "principal.type == 'iam.googleapis.com/AgentPoolIdentity'",
            dry.stdout,
        )

        # Orgless preflight MUST fail cleanly with actionable message.
        env = dict(os.environ)
        env["ORG_ID"] = ""
        fail = subprocess.run(
            ["bash", str(LAB_DIR / "apply_pab.sh"), "--dry-run"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(fail.returncode, 0)
        self.assertIn("Organization", fail.stderr)

        # Cleanup dry-run deletes binding FIRST, then PAB policy.
        cln = subprocess.run(
            ["bash", str(LAB_DIR / "cleanup.sh"), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cln.returncode, 0, cln.stderr)
        idx_bind = cln.stdout.find("gcloud iam policy-bindings delete")
        idx_pol = cln.stdout.find(
            "gcloud iam principal-access-boundary-policies delete"
        )
        self.assertGreater(idx_bind, -1)
        self.assertGreater(idx_pol, idx_bind)

    def test_cli_steps_and_screen_bounds(self) -> None:
        cli_calls = [
            (["--step", "identity"], 24),
            (["--step", "policy"], 24),
            (["--step", "evaluate"], 24),
            (["--step", "matrix"], 24),
            (["--step", "all"], 120),
        ]
        for i in range(1, 7):
            cli_calls.append((["--step", "evaluate", "--case", str(i)], 20))

        for args, max_rows in cli_calls:
            res = subprocess.run(
                [sys.executable, str(LAB_DIR / "pab_eval_lab.py"), *args],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"{args}: {res.stderr}")
            lines = res.stdout.splitlines()
            self.assertLessEqual(
                len(lines), max_rows, f"{args} rows={len(lines)}"
            )
            for idx, line in enumerate(lines, 1):
                self.assertLessEqual(
                    len(line),
                    MAX_COLS,
                    f"{args} line {idx} len={len(line)}: {line!r}",
                )

    def test_file_widths_py_compile_and_zero_leaks(self) -> None:
        files = (
            "pab_policy.json",
            "apply_pab.sh",
            "cleanup.sh",
            "pab_eval_lab.py",
            "pab-iam-stack-card.md",
            "test_pab_lab.py",
        )
        for name in files:
            path = LAB_DIR / name
            self.assertTrue(path.is_file(), f"Missing {name}")
            text = path.read_text(encoding="utf-8")
            for idx, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    MAX_COLS,
                    f"{name}:{idx} len={len(line)}: {line!r}",
                )
            self.assertIsNone(HEBREW_RE.search(text), f"Hebrew in {name}")
            low = text.lower()
            for tok in FORBIDDEN_WORDS:
                self.assertNotIn(tok, low, f"Forbidden {tok!r} in {name}")

        # Verify valid JSON and Python syntax without leaving __pycache__
        raw_pol = (LAB_DIR / "pab_policy.json").read_text(encoding="utf-8")
        json.loads(raw_pol)
        for py in ("pab_eval_lab.py", "test_pab_lab.py"):
            src = (LAB_DIR / py).read_text(encoding="utf-8")
            compile(src, str(LAB_DIR / py), "exec")


if __name__ == "__main__":
    unittest.main()

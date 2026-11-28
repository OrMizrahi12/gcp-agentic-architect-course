#!/usr/bin/env python3
"""Unit tests for Kestrel Gemini Enterprise Foundations workbench (L2.1).

Passes under both stdlib unittest and pytest:
  python3 -m unittest -v test_ge_setup.py
  uv run --with pytest pytest -v test_ge_setup.py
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

import ge_setup_lab as lab  # noqa: E402

HEBREW_RE = re.compile(r"[\u0590-\u05ff]")
FORBIDDEN_WORDS = (
    "kestrel" + "couriers.com",
    "bon" + "us",
)


class TestGeSetupWorkbench(unittest.TestCase):
    """Verify schemas, licence scope rules, layout bounds & zero leaks."""

    def setUp(self) -> None:
        self.app_spec, self.lic_plan = lab.load_specs()

    def test_app_spec_schema_and_verified_facts(self) -> None:
        spec = self.app_spec
        self.assertEqual(spec["app_id"], "kestrel-employee-hub")
        self.assertEqual(spec["location"], "us")
        self.assertTrue(spec["location_immutable"])
        self.assertEqual(spec["app_type"], "APP_TYPE_INTRANET")
        self.assertEqual(spec["idp"]["provider"], "Google Identity")
        ds_kinds = {d["kind"] for d in spec["data_stores"]}
        expected_ds = {"unstructured", "structured", "third_party"}
        self.assertEqual(ds_kinds, expected_ds)
        # Idea Generation was removed July 14, 2026; must not be active
        gm = spec["agent_types"]["google_made"]
        self.assertIn("Core Assistant", gm)
        self.assertIn("Deep Research", gm)
        self.assertTrue(all("Idea Generation" not in item for item in gm))
        retired = spec["agent_types"]["retired_google_made_note"]
        self.assertIn("2026-07-14", retired)
        # Model Armor built-in screening parity with L9.8
        ma = spec["assistant"]["model_armor"]
        self.assertTrue(ma["screens_uploaded_pdfs_and_images"])
        self.assertFalse(ma["masks_pii"])
        self.assertFalse(ma["screens_custom_adk_a2a_dialogflow"])
        # Actions parity with L2.10
        mut = spec["actions"]["add_or_update_data"]
        self.assertTrue(mut["human_review_required"])
        self.assertIn("ENTITY_NOT_FOUND", mut["dependency_rule"])

    def test_licence_plan_editions_and_lifecycle(self) -> None:
        editions = {e["id"]: e for e in self.lic_plan["editions"]}
        self.assertEqual(
            set(editions.keys()),
            {"business", "standard", "plus", "payg", "frontline"},
        )
        self.assertEqual(editions["standard"]["storage_gib_per_user"], 30)
        self.assertEqual(editions["plus"]["storage_gib_per_user"], 75)
        self.assertEqual(editions["frontline"]["storage_gib_per_user"], 2)
        self.assertEqual(editions["frontline"]["create_agents_per_day"], 0)
        self.assertFalse(editions["business"]["console_access"])
        # Verify 3-step lifecycle keys
        lc = self.lic_plan["lifecycle"]
        self.assertIn("step_1_procure", lc)
        self.assertIn("step_2_distribute", lc)
        self.assertIn("step_3_assign", lc)
        self.assertEqual(
            lc["step_3_assign"]["iam_prerequisite"],
            "roles/discoveryengine.agentspaceUser",
        )
        roles_joined = " ".join(lc["step_1_procure"]["required_iam_roles"])
        self.assertIn("roles/billing.admin", roles_joined)
        self.assertIn("roles/discoveryengine.agentspaceAdmin", roles_joined)

    def test_per_project_and_per_location_licence_validation(self) -> None:
        # 1. Exact matching (project, location) + seat + IAM -> ALLOWED
        ok = lab.check_user_access(
            self.lic_plan,
            user_principal="maya@kestrel.example",
            target_project="kestrel-lab-prod",
            target_location="us",
            action="sign_in",
        )
        self.assertTrue(ok.allowed)
        self.assertEqual(ok.code, "ACCESS_GRANTED")

        # 2. Same project, WRONG multi-region (global -> eu) -> REJECTED
        bad_loc = lab.check_user_access(
            self.lic_plan,
            user_principal="liam@kestrel.example",
            target_project="kestrel-lab-prod",
            target_location="eu",
            action="sign_in",
        )
        self.assertFalse(bad_loc.allowed)
        self.assertEqual(bad_loc.code, "LICENSE_NOT_FOUND")
        self.assertIn("per-location", bad_loc.reason)

        # 3. Same location, WRONG project (prod -> dev) -> REJECTED
        bad_proj = lab.check_user_access(
            self.lic_plan,
            user_principal="liam@kestrel.example",
            target_project="kestrel-lab-dev",
            target_location="global",
            action="sign_in",
        )
        self.assertFalse(bad_proj.allowed)
        self.assertEqual(bad_proj.code, "LICENSE_NOT_FOUND")
        self.assertIn("per-project", bad_proj.reason)

        # 4. IAM Admin role without an assigned seat -> REJECTED
        no_seat = lab.check_user_access(
            self.lic_plan,
            user_principal="noah@kestrel.example",
            target_project="kestrel-lab-prod",
            target_location="us",
            action="sign_in",
        )
        self.assertFalse(no_seat.allowed)
        self.assertEqual(no_seat.code, "NO_LICENSE_ASSIGNED")

        # 5. Frontline user attempting custom agent creation -> REJECTED
        frontline = lab.check_user_access(
            self.lic_plan,
            user_principal="sara@kestrel.example",
            target_project="kestrel-lab-prod",
            target_location="us",
            action="create_agent",
        )
        self.assertFalse(frontline.allowed)
        self.assertEqual(frontline.code, "FAILED_PRECONDITION")

    def test_cli_steps_width_and_row_bounds(self) -> None:
        steps = ("overview", "editions", "licences", "anatomy", "cancel")
        lab_py = str(HERE / "ge_setup_lab.py")
        for step in steps:
            proc = subprocess.run(
                [sys.executable, lab_py, "--step", step],
                capture_output=True,
                text=True,
                check=True,
            )
            lines = proc.stdout.splitlines()
            self.assertGreaterEqual(len(lines), 12, f"step {step} short")
            self.assertLessEqual(
                len(lines), 23, f"step {step} exceeds 23 rows: {len(lines)}"
            )
            for idx, ln in enumerate(lines, 1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"step {step} L{idx} > 76 ({len(ln)}): {ln!r}",
                )

        # Also test --step all
        proc_all = subprocess.run(
            [sys.executable, lab_py, "--step", "all"],
            capture_output=True,
            text=True,
            check=True,
        )
        for idx, ln in enumerate(proc_all.stdout.splitlines(), 1):
            self.assertLessEqual(
                len(ln), 76, f"step all line {idx} > 76 cols ({len(ln)})"
            )

    def test_all_workbench_files_width_and_zero_leaks(self) -> None:
        files = [
            HERE / "ge_app_spec.json",
            HERE / "ge_licence_plan.json",
            HERE / "ge_setup_lab.py",
            HERE / "ge-foundations-card.md",
            HERE / "cleanup.sh",
            HERE / "test_ge_setup.py",
        ]
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(
                HEBREW_RE.search(text), f"Hebrew found in {path.name}"
            )
            low = text.lower()
            for bad in FORBIDDEN_WORDS:
                self.assertNotIn(
                    bad, low, f"Forbidden token {bad!r} in {path.name}"
                )
            for idx, ln in enumerate(text.splitlines(), 1):
                msg = f"{path.name}:{idx} > 76 ({len(ln)}): {ln!r}"
                self.assertLessEqual(len(ln), 76, msg)
            if path.suffix == ".json":
                json.loads(text)

    def test_cleanup_script_syntax_and_dry_run(self) -> None:
        sh_path = HERE / "cleanup.sh"
        chk = subprocess.run(
            ["bash", "-n", str(sh_path)], capture_output=True, text=True
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)
        dry = subprocess.run(
            ["bash", str(sh_path), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry.stdout)
        self.assertIn("Auto renewal", dry.stdout)
        for idx, ln in enumerate(dry.stdout.splitlines(), 1):
            self.assertLessEqual(
                len(ln), 76, f"cleanup.sh output line {idx} > 76 cols"
            )


if __name__ == "__main__":
    unittest.main()

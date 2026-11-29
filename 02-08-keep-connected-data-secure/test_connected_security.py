#!/usr/bin/env python3
"""Unit tests for Kestrel connected-data security lab (Lesson L2.8).

Runs cleanly under BOTH:
  - python3 -m unittest test_connected_security.py -v
  - uv run --with pyyaml --with pytest pytest -v test_connected_security.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover - stdlib fallback path
    yaml = None

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import connected_security_lab as lab  # noqa: E402

LEAK_PATTERNS = (
    re.compile(r"[\u0590-\u05FF]"),  # Zero Hebrew
    re.compile(r"\bbon" + r"us\b", re.I),
    re.compile(r"billing\." + r"cloud\.google\.com", re.I),
    re.compile(r"kestrel" + r"couriers\.com", re.I),
)


class TestConnectedSecurityLab(unittest.TestCase):
    """Verify Gate 1 IdP, Gate 2 Org Policy, Gate 3 ACLs & hygiene."""

    def test_datastore_create_json_schema(self) -> None:
        cfg = lab.load_datastore_config()
        self.assertTrue(cfg["aclEnabled"])
        self.assertEqual(cfg["industryVertical"], "GENERIC")
        self.assertNotEqual(cfg["contentConfig"], "PUBLIC_WEBSITE")
        self.assertIn("SOLUTION_TYPE_SEARCH", cfg["solutionTypes"])

    def test_acl_creation_time_immutability(self) -> None:
        reg = lab.DataStoreRegistry()
        ok = reg.create("kestrel-ops-acl", lab.load_datastore_config())
        self.assertTrue(ok["ok"])
        self.assertTrue(ok["store"]["aclEnabled"])

        legacy = reg.create("kestrel-legacy-no-acl", {"aclEnabled": False})
        self.assertTrue(legacy["ok"])
        patch_res = reg.patch_acl_enabled("kestrel-legacy-no-acl", True)
        self.assertFalse(patch_res["ok"])
        self.assertEqual(
            patch_res["error"],
            "FAILED_PRECONDITION: ACL_MUST_BE_SET_AT_CREATION",
        )

        # Public website store cannot enable ACLs
        bad_cfg = {"aclEnabled": True, "contentConfig": "PUBLIC_WEBSITE"}
        bad_web = reg.create("bad-web", bad_cfg)
        self.assertFalse(bad_web["ok"])

    def test_docs_jsonl_schema_and_reader_cap(self) -> None:
        docs = lab.load_acl_documents()
        self.assertEqual(len(docs), 4)
        ids = {d["id"] for d in docs}
        expected = {
            "ksl-sop-001",
            "ksl-eu-042",
            "ksl-fin-099",
            "ksl-unlab-004",
        }
        self.assertEqual(ids, expected)
        for doc in docs:
            self.assertIn("aclInfo", doc)
            self.assertLessEqual(
                lab.count_document_readers(doc), lab.MAX_READERS_PER_DOC
            )

    def test_alice_bob_zero_leak_isolation_and_default_deny(self) -> None:
        docs = lab.load_acl_documents()
        alice = lab.UserIdentity(
            user_id="alice@kestrel.example",
            groups=("eu-dispatch@kestrel.example",),
        )
        bob = lab.UserIdentity(
            user_id="bob@kestrel.example",
            groups=("finance-exec@kestrel.example",),
        )
        cara = lab.UserIdentity(
            user_id="cara@kestrel.example",
            groups=(),
        )

        alice_ids = [d["id"] for d in lab.query_acl_store(docs, alice)]
        bob_ids = [d["id"] for d in lab.query_acl_store(docs, bob)]
        cara_ids = [d["id"] for d in lab.query_acl_store(docs, cara)]

        self.assertEqual(alice_ids, ["ksl-sop-001", "ksl-eu-042"])
        self.assertNotIn("ksl-fin-099", alice_ids)
        self.assertNotIn("ksl-unlab-004", alice_ids)

        self.assertEqual(bob_ids, ["ksl-sop-001", "ksl-fin-099"])
        self.assertNotIn("ksl-eu-042", bob_ids)
        self.assertNotIn("ksl-unlab-004", bob_ids)

        # Cara matches ksl-eu-042 via Identity Mapping externalEntityId
        self.assertEqual(cara_ids, ["ksl-sop-001", "ksl-eu-042"])

        unlab = [d for d in docs if d["id"] == "ksl-unlab-004"][0]
        allowed, reason = lab.can_read_document(unlab, alice)
        self.assertFalse(allowed)
        self.assertIn("DEFAULT_DENY", reason)

    def test_idp_selector_rules(self) -> None:
        g_rec = lab.choose_idp(
            uses_google_workspace=True,
            uses_m365_ingestion=False,
            has_external_idp_no_google_sync=False,
        )
        self.assertEqual(g_rec.idp_choice, "Google Identity")

        w_rec = lab.choose_idp(
            uses_google_workspace=False,
            uses_m365_ingestion=True,
            has_external_idp_no_google_sync=True,
            has_custom_saas_local_ids=True,
        )
        self.assertEqual(w_rec.idp_choice, "Workforce Identity Federation")
        self.assertIn("global", w_rec.pool_location)
        self.assertTrue(w_rec.needs_id_map)

    def test_org_policy_yaml_and_enforcement(self) -> None:
        pol = lab.parse_org_policy_yaml()
        self.assertEqual(
            pol["constraint"], "discoveryengine.managed.allowedDataSources"
        )
        self.assertTrue(pol["enforce"])
        self.assertEqual(
            pol["allowedDataSources"], ["gcs", "bigquery", "jira"]
        )
        self.assertIn("projects/kestrel/", pol["enforcedProjects"])

        if yaml is not None:
            parsed = yaml.safe_load(
                lab.ORG_POLICY_YAML.read_text(encoding="utf-8")
            )
            rule = parsed["spec"]["rules"][0]
            self.assertTrue(rule["enforce"])
            self.assertEqual(
                rule["parameters"]["allowedDataSources"],
                ["gcs", "bigquery", "jira"],
            )
            self.assertEqual(
                rule["parameters"]["enforcedProjects"],
                ["projects/kestrel/"],
            )

        for ok_src in ("gcs", "bigquery", "jira"):
            res = lab.check_connector_org_policy(pol, ok_src)
            self.assertTrue(res["allowed"], f"{ok_src} should be allowed")
            self.assertIn("ALLOW", res["verdict"])

        for bad_src in ("slack", "box", "dropbox"):
            res = lab.check_connector_org_policy(pol, bad_src)
            self.assertFalse(res["allowed"], f"{bad_src} should be blocked")
            self.assertEqual(res["verdict"], "DENY (BLOCKED BY ORG POLICY)")

        # Project outside enforcedProjects without VPC-SC is NOT enforced
        unenforced = lab.check_connector_org_policy(
            pol, "slack", project_id="sandbox-free", vpcsc_enabled=False
        )
        self.assertTrue(unenforced["allowed"])

        # Same project WITH VPC-SC enabled IS automatically enforced
        vpcsc_blocked = lab.check_connector_org_policy(
            pol, "slack", project_id="sandbox-free", vpcsc_enabled=True
        )
        self.assertFalse(vpcsc_blocked["allowed"])

    def test_cli_outputs_widths_bash_and_zero_leaks(self) -> None:
        for step in ("idp", "acl", "org-policy", "traps", "all"):
            proc = subprocess.run(
                [
                    sys.executable,
                    str(LAB_DIR / "connected_security_lab.py"),
                    "--step",
                    step,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            lines = proc.stdout.splitlines()
            self.assertLessEqual(
                len(lines), 24, f"--step {step} exceeded 24 lines"
            )
            for idx, ln in enumerate(lines, 1):
                self.assertLessEqual(
                    len(ln), 76, f"--step {step}:{idx} > 76 cols"
                )
            for pat in LEAK_PATTERNS:
                self.assertIsNone(
                    pat.search(proc.stdout), f"Leak in --step {step}: {pat}"
                )

        # Verify human-readable workbench files are <= 76 cols & leak-free
        width_files = (
            "acl_datastore_create.json",
            "org_policy_allowed_connectors.yaml",
            "connected_security_lab.py",
            "connected-data-security-card.md",
            "cleanup.sh",
            "test_connected_security.py",
        )
        for fname in width_files:
            content = (LAB_DIR / fname).read_text(encoding="utf-8")
            for idx, ln in enumerate(content.splitlines(), 1):
                self.assertLessEqual(
                    len(ln), 76, f"{fname}:{idx} > 76 cols ({len(ln)})"
                )
            for pat in LEAK_PATTERNS:
                self.assertIsNone(
                    pat.search(content), f"Leak in {fname}: {pat}"
                )

        # Verify JSONL file has zero leaks and valid JSON per line
        jsonl_txt = lab.DOCS_JSONL.read_text(encoding="utf-8")
        for pat in LEAK_PATTERNS:
            self.assertIsNone(pat.search(jsonl_txt), f"Leak in JSONL")
        for raw in jsonl_txt.splitlines():
            if raw.strip():
                json.loads(raw)

        # Verify cleanup.sh syntax and dry-run
        cleanup = LAB_DIR / "cleanup.sh"
        subprocess.run(["bash", "-n", str(cleanup)], check=True)
        dry = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry.stdout)
        for idx, ln in enumerate(dry.stdout.splitlines(), 1):
            self.assertLessEqual(
                len(ln), 76, f"cleanup.sh --dry-run line {idx} > 76 cols"
            )


if __name__ == "__main__":
    unittest.main()

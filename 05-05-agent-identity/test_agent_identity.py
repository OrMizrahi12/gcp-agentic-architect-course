#!/usr/bin/env python3
"""Stdlib unit tests for Lesson L5.5 Agent Identity starter assets.

Verifies URI validation (org & orgless), effectiveIdentity normalization,
allowed vs restricted GCS bucket access, legacy-role rejection, update vs
redeploy lifecycle semantics, py_compile, bash -n, --dry-run, zero leaks,
and <= 76-character line width for crisp 22 pt terminal legibility.
"""

from __future__ import annotations

import importlib
import json
import py_compile
import subprocess
import sys
import types
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import verify_identity_uri as viu  # noqa: E402

SAMPLE_ORG_RAW = (
    "agents.global.org-123456789012.system.id.goog/resources/aiplatform"
    "/projects/987654321098/locations/us-central1"
    "/reasoningEngines/1111222233334444555"
)
SAMPLE_ORG_URI = "principal://" + SAMPLE_ORG_RAW
SAMPLE_ORG_REDEPLOY = (
    "principal://agents.global.org-123456789012.system.id.goog/resources"
    "/aiplatform/projects/987654321098/locations/us-central1"
    "/reasoningEngines/9999888877776666555"
)
SAMPLE_PROJ_URI = (
    "principal://agents.global.proj-987654321098.system.id.goog/resources"
    "/aiplatform/projects/987654321098/locations/us-central1"
    "/reasoningEngines/1111222233334444555"
)


class _FakeForbiddenError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.code = 403


class _FakeBlob:
    def __init__(self, bucket: str, name: str, allowed: bool, text: str):
        self._bucket = bucket
        self._name = name
        self._allowed = allowed
        self._text = text

    def download_as_text(self, encoding: str = "utf-8") -> str:
        if not self._allowed:
            raise _FakeForbiddenError(
                f"No storage.objects.get permission on {self._bucket}"
            )
        return self._text


class _FakeBucket:
    def __init__(self, name: str, allowed: bool, objects: dict[str, str]):
        self._name = name
        self._allowed = allowed
        self._objects = objects

    def blob(self, object_name: str) -> _FakeBlob:
        return _FakeBlob(
            self._name,
            object_name,
            self._allowed,
            self._objects.get(object_name, ""),
        )


class _FakeStorageClient:
    def __init__(
        self,
        principal_uri: str,
        bindings: dict[str, dict[str, set[str]]],
        objects: dict[str, dict[str, str]],
    ) -> None:
        self._principal = principal_uri
        self._bindings = bindings
        self._objects = objects

    def bucket(self, name: str) -> _FakeBucket:
        verdict = viu.check_bucket_access(
            self._principal, name, self._bindings
        )
        return _FakeBucket(
            name,
            verdict["http_code"] == 200,
            self._objects.get(name, {}),
        )


def _import_agent_module():
    """Import kestrel_bucket_reader.agent even when ADK is not installed."""
    if "google.adk.agents" not in sys.modules:
        try:
            importlib.import_module("google.adk.agents")
        except ModuleNotFoundError:
            google_mod = sys.modules.setdefault(
                "google", types.ModuleType("google")
            )
            adk_mod = types.ModuleType("google.adk")
            agents_mod = types.ModuleType("google.adk.agents")

            class _StubAgent:
                def __init__(self, **kwargs):
                    self.kwargs = kwargs
                    self.name = kwargs.get("name", "")
                    self.tools = kwargs.get("tools", [])

            agents_mod.Agent = _StubAgent  # type: ignore[attr-defined]
            adk_mod.agents = agents_mod  # type: ignore[attr-defined]
            google_mod.adk = adk_mod  # type: ignore[attr-defined]
            sys.modules["google.adk"] = adk_mod
            sys.modules["google.adk.agents"] = agents_mod
    return importlib.import_module("kestrel_bucket_reader.agent")


class TestAgentIdentityLab(unittest.TestCase):
    def test_parse_org_and_orgless_uris(self) -> None:
        norm = viu.normalize_effective_identity(SAMPLE_ORG_RAW)
        self.assertEqual(norm, SAMPLE_ORG_URI)
        org_p = viu.parse_agent_identity(norm)
        self.assertTrue(org_p.has_organization)
        self.assertEqual(org_p.agent_id, "1111222233334444555")
        self.assertTrue(org_p.spiffe_id.startswith("spiffe://"))

        proj_p = viu.parse_agent_identity(SAMPLE_PROJ_URI)
        self.assertFalse(proj_p.has_organization)
        self.assertEqual(proj_p.scope_kind, "proj")
        self.assertEqual(proj_p.project_number, "987654321098")

    def test_reject_service_account_and_bad_uri(self) -> None:
        sa = (
            "service-987654321098@gcp-sa-aiplatform-re"
            ".iam.gserviceaccount.com"
        )
        with self.assertRaises(ValueError):
            viu.normalize_effective_identity(sa)
        with self.assertRaises(ValueError):
            viu.parse_agent_identity("principal://bad.domain/no/match")

    def test_principal_set_and_pab_formats(self) -> None:
        pset = (
            "principalSet://agents.global.org-123456789012.system.id.goog"
            "/attribute.platformContainer/aiplatform/projects/987654321098"
        )
        parsed = viu.validate_principal_set(pset)
        self.assertEqual(parsed["scope_kind"], "org")
        pab = (
            "//agents.global.org-123456789012.system.id.goog"
            "/attribute.container/projects/987654321098"
        )
        pab_parsed = viu.validate_pab_target(pab)
        self.assertEqual(pab_parsed["project_number"], "987654321098")

    def test_allowed_vs_restricted_bucket_tool(self) -> None:
        agent_mod = _import_agent_module()
        bindings = {
            "kestrel-policy-docs-kestrel-paa-lab": {
                "roles/storage.objectViewer": {SAMPLE_ORG_URI}
            }
        }
        objects = {
            "kestrel-policy-docs-kestrel-paa-lab": {
                "refund-policy.txt": "14 calendar days damaged refund."
            },
            "kestrel-finance-restricted-kestrel-paa-lab": {
                "payroll-summary.txt": "Q4 payroll confidential."
            },
        }
        fake = _FakeStorageClient(SAMPLE_ORG_URI, bindings, objects)
        prev = agent_mod._STORAGE_CLIENT_FACTORY
        agent_mod._STORAGE_CLIENT_FACTORY = lambda: fake
        try:
            ok = agent_mod.read_policy_object(
                "kestrel-policy-docs-kestrel-paa-lab", "refund-policy.txt"
            )
            self.assertEqual(ok["status"], "ok")
            self.assertEqual(ok["http_code"], 200)
            self.assertIn("14 calendar days", ok["excerpt"])

            denied = agent_mod.read_policy_object(
                "kestrel-finance-restricted-kestrel-paa-lab",
                "payroll-summary.txt",
            )
            self.assertEqual(denied["status"], "denied")
            self.assertEqual(denied["http_code"], 403)
            self.assertIn("403 PermissionDenied", denied["error"])
        finally:
            agent_mod._STORAGE_CLIENT_FACTORY = prev

    def test_reject_unsupported_gcs_legacy_bucket_roles(self) -> None:
        for role in (
            "roles/storage.legacyBucketReader",
            "roles/storage.legacyBucketWriter",
            "roles/storage.legacyBucketOwner",
        ):
            with self.assertRaises(ValueError):
                viu.validate_role_for_agent_identity(role)

    def test_lifecycle_update_preserves_redeploy_changes_identity(self):
        same = viu.compare_identities(SAMPLE_ORG_RAW, SAMPLE_ORG_URI)
        self.assertEqual(same["verdict"], "SAME_IDENTITY")
        self.assertEqual(same["lifecycle"], "IN_PLACE_UPDATE")

        diff = viu.compare_identities(SAMPLE_ORG_URI, SAMPLE_ORG_REDEPLOY)
        self.assertEqual(diff["verdict"], "NEW_IDENTITY")
        self.assertEqual(diff["lifecycle"], "DELETE_AND_REDEPLOY")

        # After delete + redeploy, old bucket binding does NOT match new ID
        bindings = {
            "kestrel-policy-docs-kestrel-paa-lab": {
                "roles/storage.objectViewer": {SAMPLE_ORG_URI}
            }
        }
        old_check = viu.check_bucket_access(
            SAMPLE_ORG_URI, "kestrel-policy-docs-kestrel-paa-lab", bindings
        )
        new_check = viu.check_bucket_access(
            SAMPLE_ORG_REDEPLOY,
            "kestrel-policy-docs-kestrel-paa-lab",
            bindings,
        )
        self.assertEqual(old_check["http_code"], 200)
        self.assertEqual(new_check["http_code"], 403)

    def test_syntax_dry_run_leaks_and_line_width(self) -> None:
        py_files = [
            LAB_DIR / "verify_identity_uri.py",
            LAB_DIR / "test_agent_identity.py",
            LAB_DIR / "kestrel_bucket_reader" / "__init__.py",
            LAB_DIR / "kestrel_bucket_reader" / "agent.py",
        ]
        for path in py_files:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")

        cfg_path = (
            LAB_DIR / "kestrel_bucket_reader" / ".agent_engine_config.json"
        )
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(cfg, {"identity_type": "AGENT_IDENTITY"})

        sh_files = (
            LAB_DIR / "provision_and_verify.sh",
            LAB_DIR / "cleanup.sh",
        )
        for sh in sh_files:
            res = subprocess.run(
                ["bash", "-n", str(sh)], capture_output=True, text=True
            )
            self.assertEqual(res.returncode, 0, res.stderr)

        dry = subprocess.run(
            ["bash", str(LAB_DIR / "provision_and_verify.sh"),
             "--step", "all", "--dry-run"],
            cwd=str(LAB_DIR),
            capture_output=True,
            text=True,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("SAME_IDENTITY", dry.stdout)
        self.assertIn("NEW_IDENTITY", dry.stdout)

        cln = subprocess.run(
            ["bash", str(LAB_DIR / "cleanup.sh"), "--dry-run"],
            cwd=str(LAB_DIR),
            capture_output=True,
            text=True,
        )
        self.assertEqual(cln.returncode, 0, cln.stderr)
        self.assertIn("$0.00/hr", cln.stdout)

        # Enforce zero leaks and <= 76 char terminal width across all files
        bad_domain = "kestrel" + "couriers.com"
        checked = py_files + [
            LAB_DIR / "provision_and_verify.sh",
            LAB_DIR / "cleanup.sh",
            LAB_DIR / "agent-identity-vs-sa-card.md",
        ]
        for path in checked:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(
                bad_domain, text, f"Forbidden domain in {path.name}"
            )
            for m in viu.re.finditer(r"org-([0-9]+)", text):
                self.assertEqual(
                    m.group(1),
                    "123456789012",
                    f"Hardcoded non-sample org ID in {path.name}",
                )
            for lineno, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{path.name}:{lineno} exceeds 76 chars ({len(line)}): "
                    f"{line}",
                )


if __name__ == "__main__":
    unittest.main()

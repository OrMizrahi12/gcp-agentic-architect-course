#!/usr/bin/env python3
"""Unit tests for Kestrel L9.11 Identity Propagation & Secure Data lab."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import identity_propagation_lab as lab  # noqa: E402

HEBREW_RE = re.compile(r"[\u0590-\u05FF]")
EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])"
    r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})"
    r"(?![A-Za-z0-9._%+-])"
)
ALLOWED_DOMAINS = {"example.com", "example.org", "example.net"}
SECRET_PATTERNS = (
    re.compile(r"AIza[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bsk-(?:proj-|ant-|live-)?[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]*"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{8,})\b"),
    re.compile(r"console\.cloud\.google\.com/billing", re.IGNORECASE),
)


class IdentityPropagationTests(unittest.TestCase):
    def __str__(self) -> str:
        return f"{self._testMethodName} ({self.__class__.__name__})"

    def setUp(self) -> None:
        self.registry = lab.load_registry()

    def test_token_exchange_vs_passthrough(self) -> None:
        fe_tok = lab.AccessToken(
            sub="alice@example.com",
            act=None,
            aud=lab.FRONTEND_AUD,
            scopes=("chat.invoke",),
            token_kind="FRONTEND_INGRESS",
        )
        delegated = lab.exchange_delegated_token(
            fe_tok, "lookup_parcel", self.registry
        )
        self.assertEqual(delegated.sub, "alice@example.com")
        self.assertIsNotNone(delegated.act)
        self.assertTrue(str(delegated.act).startswith("spiffe://"))
        self.assertEqual(delegated.aud, "kestrel-parcels-api")
        self.assertEqual(delegated.scopes, ("kestrel.parcels.read",))

        ok = lab.call_parcel_api(delegated, "KST-4491", self.registry)
        self.assertEqual(ok["http_status"], 200)
        self.assertEqual(ok["owner_email"], "alice@example.com")

        # Raw Token Passthrough MUST fail with 401 INVALID_AUDIENCE
        bad = lab.call_parcel_api(fe_tok, "KST-4491", self.registry)
        self.assertEqual(bad["http_status"], 401)
        self.assertEqual(bad["error"], "INVALID_AUDIENCE")
        self.assertEqual(bad["reason"], "TOKEN_PASSTHROUGH_BLOCKED")

        # Delegated Alice cannot read Bob's parcel
        cross = lab.call_parcel_api(delegated, "KST-9012", self.registry)
        self.assertEqual(cross["http_status"], 403)
        self.assertEqual(cross["reason"], "OWNER_ACL_MISMATCH")

    def test_row_level_isolation_and_shared_sa_leak(self) -> None:
        alice = lab.query_shipments_rls("alice@example.com")
        self.assertEqual(alice["row_count"], 2)
        self.assertEqual(alice["leaked_other_region"], 0)
        self.assertFalse(alice["cross_tenant_leak"])
        self.assertTrue(
            all(r["region"] == "eu-west1" for r in alice["rows"])
        )
        self.assertTrue(
            all(
                r["customs_tax_id"] == "[MASKED:CLS_TAG]"
                for r in alice["rows"]
            )
        )

        bob = lab.query_shipments_rls("bob@example.com")
        self.assertEqual(bob["row_count"], 2)
        self.assertEqual(bob["leaked_other_region"], 0)
        self.assertFalse(bob["cross_tenant_leak"])
        self.assertTrue(all(r["region"] == "us-gov" for r in bob["rows"]))

        # Default-deny RLS: unmatched user gets 0 rows
        unmatched = lab.query_shipments_rls("contractor@example.com")
        self.assertEqual(unmatched["row_count"], 0)

        # Shared 2LO SA exposes all 4 rows across tenants
        shared = lab.query_shipments_rls(
            "alice@example.com", use_shared_sa=True
        )
        self.assertEqual(len(shared["rows"]), 4)
        self.assertEqual(shared["eu_west_count"], 2)
        self.assertEqual(shared["us_gov_count"], 2)
        self.assertTrue(shared["cross_tenant_leak"])

    def test_dual_attribution_audit_validation(self) -> None:
        good = lab.build_dual_attribution_audit_log(
            "alice@example.com", "query_shipping_bq", self.registry
        )
        res_good = lab.validate_audit_attribution(good)
        self.assertTrue(res_good["valid_dual_attribution"])
        self.assertEqual(res_good["user"], "alice@example.com")
        self.assertTrue(
            res_good["agent_principal"].startswith("principal://agents.")
        )
        self.assertTrue(res_good["is_agentic"])
        self.assertEqual(res_good["tool"], "query_shipping_bq")
        self.assertEqual(res_good["scope"], "bigquery.readonly")
        self.assertEqual(res_good["trace_id"], lab.TRACE_ID)

        bad = lab.build_dual_attribution_audit_log(
            "alice@example.com",
            "query_shipping_bq",
            self.registry,
            shared_sa_mode=True,
        )
        res_bad = lab.validate_audit_attribution(bad)
        self.assertFalse(res_bad["valid_dual_attribution"])
        self.assertIn("AUDIT_BLIND_SPOT", res_bad["verdict"])

    def test_registered_scope_cap_and_pab_intersection(self) -> None:
        # Admin holds personal dataEditor, yet SELECT succeeds (200)
        sel = lab.evaluate_permission_intersection(
            "admin@example.com",
            "query_shipping_bq",
            "SELECT",
            "kestrel-paa-lab",
            self.registry,
        )
        self.assertEqual(sel["http_status"], 200)
        self.assertEqual(sel["decision"], "ALLOW")

        # Admin DELETE & UPDATE MUST be blocked by bigquery.readonly tool!
        for mut in ("DELETE", "UPDATE"):
            res = lab.evaluate_permission_intersection(
                "admin@example.com",
                "query_shipping_bq",
                mut,
                "kestrel-paa-lab",
                self.registry,
            )
            self.assertEqual(res["http_status"], 403)
            self.assertEqual(res["code"], "INSUFFICIENT_SCOPE")
            self.assertTrue(res["user_allows"])
            self.assertFalse(res["tool_allows"])

        # PAB blocks access outside eligible projects even for read
        pab = lab.evaluate_permission_intersection(
            "admin@example.com",
            "query_shipping_bq",
            "SELECT",
            "external-partner-prod",
            self.registry,
        )
        self.assertEqual(pab["http_status"], 403)
        self.assertEqual(pab["code"], "PAB_DENIED")

    def test_bigquery_sql_and_registry_valid(self) -> None:
        sql = lab.SQL_PATH.read_text(encoding="utf-8")
        self.assertIn("CREATE OR REPLACE ROW ACCESS POLICY", sql)
        self.assertIn("GRANT TO ('domain:example.com')", sql)
        self.assertIn("FILTER USING (owner_email = SESSION_USER());", sql)
        self.assertEqual(sql.count("("), sql.count(")"))

        reg = json.loads(lab.REGISTRY_PATH.read_text(encoding="utf-8"))
        self.assertEqual(
            reg["tools"]["lookup_parcel"]["registered_scopes"],
            ["kestrel.parcels.read"],
        )
        self.assertEqual(
            reg["tools"]["query_shipping_bq"]["registered_scopes"],
            ["bigquery.readonly"],
        )

    def test_cli_outputs_card_width_and_cleanup_sh(self) -> None:
        for step in ("propagate", "rls", "audit", "scope", "all"):
            proc = subprocess.run(
                [
                    sys.executable,
                    str(LAB_DIR / "identity_propagation_lab.py"),
                    "--step",
                    step,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            for idx, ln in enumerate(proc.stdout.splitlines(), start=1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"--step {step} line {idx} > 76 cols ({len(ln)}): {ln}",
                )

        for fname in (
            "bigquery_rls_policy.sql",
            "tool_scope_registry.json",
            "identity_propagation_lab.py",
            "identity-propagation-card.md",
            "cleanup.sh",
            "test_identity_propagation.py",
        ):
            path = LAB_DIR / fname
            for idx, ln in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"{fname} line {idx} > 76 cols ({len(ln)}): {ln}",
                )

        cleanup = LAB_DIR / "cleanup.sh"
        subprocess.run(["bash", "-n", str(cleanup)], check=True)
        dry = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry.stdout)

    def test_zero_confidentiality_and_privacy_leaks(self) -> None:
        files = (
            LAB_DIR / "bigquery_rls_policy.sql",
            LAB_DIR / "tool_scope_registry.json",
            LAB_DIR / "identity_propagation_lab.py",
            LAB_DIR / "identity-propagation-card.md",
            LAB_DIR / "cleanup.sh",
            LAB_DIR / "test_identity_propagation.py",
        )
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(
                HEBREW_RE.search(text), f"Hebrew text found in {path.name}"
            )
            for match in EMAIL_RE.findall(text):
                domain = match.rsplit("@", 1)[1].lower()
                self.assertIn(
                    domain,
                    ALLOWED_DOMAINS,
                    f"Non-RFC-2606 email {match!r} in {path.name}",
                )
            if path.name == "test_identity_propagation.py":
                continue
            for pat in SECRET_PATTERNS:
                self.assertIsNone(
                    pat.search(text),
                    f"Secret/billing pattern matched in {path.name}",
                )


if __name__ == "__main__":
    unittest.main()

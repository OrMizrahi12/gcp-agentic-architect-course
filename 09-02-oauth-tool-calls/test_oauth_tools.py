"""Unit tests for Lesson 9.2 Kestrel Dispatch OAuth 2.0 workbench.

Passes under BOTH:
  - python3 -m unittest test_oauth_tools.py -v
  - uv run --with "google-adk==2.15.1" --with pytest pytest -v
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys
import unittest
import urllib.parse

LAB_DIR = pathlib.Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import adk_oauth_tools as tools  # noqa: E402
import oauth_flow_lab as lab  # noqa: E402

FORBIDDEN_PATTERNS = (
    r"kestrelcouriers\.com",
    r"AIza[0-9A-Za-z_-]{35}",
    r"ya29\.[0-9A-Za-z._-]{20,}",
    r"-----BEGIN PRIVATE KEY-----",
    r"[\u0590-\u05FF]",
)


class TestKestrelOAuthWorkbench(unittest.TestCase):
    """Verify ADK 2.15.1 auth schemas, PKCE S256, ACLs, guards, hygiene."""

    def test_01_adk_schemas_and_secret_redaction(self) -> None:
        built = tools.build_authenticated_tools("http://127.0.0.1:9999")
        self.assertIn("cfg_2lo", built)
        self.assertIn("cfg_3lo", built)
        s2 = tools.carrier_hub_spec()
        s3 = tools.delivery_notes_spec()
        self.assertEqual(s2.grant_type, "client_credentials")
        self.assertFalse(s2.user_consent_required)
        self.assertEqual(s3.grant_type, "authorization_code")
        self.assertTrue(s3.user_consent_required)
        self.assertEqual(s3.pkce_method, "S256")

        if tools.ADK_AVAILABLE:
            from google.adk.auth.auth_handler import AuthHandler

            self.assertEqual(built["grant_2lo"], "client_credentials")
            self.assertEqual(built["grant_3lo"], "authorization_code")
            # ADK hides client_secret in repr()
            self.assertNotIn(
                "kestrel-2lo-vault-secret",
                repr(built["cfg_2lo"].raw_auth_credential),
            )
            # AuthHandler strips client_secret from adk_request_credential
            safe_req = built["safe_3lo_request"]
            raw_oa = safe_req.raw_auth_credential.oauth2
            ex_oa = safe_req.exchanged_auth_credential.oauth2
            self.assertIsNone(raw_oa.client_secret)
            self.assertIsNone(ex_oa.client_secret)
            self.assertEqual(ex_oa.code_challenge_method, "S256")
            self.assertIn("code_challenge_method=S256", ex_oa.auth_uri)
            # Reject non-S256 PKCE method
            bad_cfg = built["cfg_3lo"].model_copy(deep=True)
            bad_oa = bad_cfg.raw_auth_credential.oauth2
            bad_oa.code_challenge_method = "plain"
            with self.assertRaises(ValueError):
                AuthHandler(bad_cfg).generate_auth_request()

    def test_02_live_2lo_client_credentials_flow(self) -> None:
        with lab.LocalAuthServer() as server:
            data = lab.run_2lo_demo(server)
            res = data["result"]
            self.assertEqual(res["http_status"], 200)
            self.assertEqual(res["act_as"], "agent")
            self.assertEqual(res["aud"], tools.CARRIER_AUDIENCE)
            self.assertEqual(res["hub"], "CHI-MW")
            self.assertEqual(res["status"], "ON_TIME")
            if tools.ADK_AVAILABLE:
                self.assertEqual(data["engine"], "adk-2.15.1-exchanger")

    def test_03_live_3lo_pkce_s256_and_user_acl_isolation(self) -> None:
        with lab.LocalAuthServer() as server:
            data = lab.run_3lo_demo(server)
            self.assertTrue(data["secret_stripped"])
            self.assertEqual(data["pkce_method"], "S256")
            alice = data["alice_result"]
            bob = data["bob_result"]
            # Alice's own note succeeds with dual attribution
            self.assertEqual(alice["http_status"], 200)
            self.assertEqual(alice["sub"], lab.ALICE_SUB)
            self.assertEqual(alice["act"], lab.AGENT_SPIFFE)
            self.assertEqual(alice["aud"], tools.NOTES_AUDIENCE)
            self.assertEqual(alice["owner"], lab.ALICE_SUB)
            # Bob's private note is strictly denied under Alice's token
            self.assertEqual(bob["http_status"], 403)
            self.assertEqual(bob["error"], "FORBIDDEN")
            self.assertEqual(bob["reason"], "ACL_OWNER_MISMATCH")

    def test_04_pkce_tamper_and_single_use_code_rejected(self) -> None:
        with lab.LocalAuthServer() as server:
            verifier = "kestrel-valid-pkce-verifier-length-48-characters"
            challenge = lab.compute_pkce_s256(verifier)
            redir = f"{server.base_url}/callback"
            q = urllib.parse.urlencode(
                {
                    "client_id": lab.CLIENT_3LO_ID,
                    "redirect_uri": redir,
                    "scope": tools.NOTES_SCOPE,
                    "state": "s-pkce",
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                }
            )
            auth_u = f"{server.base_url}/oauth/authorize?{q}"
            st, consent = lab._get_json(auth_u)
            self.assertEqual(st, 200)

            # Tampered verifier fails
            bad_st, bad_body = lab._post_form(
                f"{server.base_url}/oauth/token",
                {
                    "grant_type": "authorization_code",
                    "code": consent["code"],
                    "redirect_uri": redir,
                    "code_verifier": "wrong-verifier-value",
                },
                basic_auth=(lab.CLIENT_3LO_ID, lab.CLIENT_3LO_SECRET),
            )
            self.assertEqual(bad_st, 400)
            self.assertEqual(bad_body["detail"], "pkce_mismatch")

            # Valid verifier succeeds once
            ok_st, ok_body = lab._post_form(
                f"{server.base_url}/oauth/token",
                {
                    "grant_type": "authorization_code",
                    "code": consent["code"],
                    "redirect_uri": redir,
                    "code_verifier": verifier,
                },
                basic_auth=(lab.CLIENT_3LO_ID, lab.CLIENT_3LO_SECRET),
            )
            self.assertEqual(ok_st, 200)
            self.assertIn("access_token", ok_body)

            # Replaying single-use auth code fails
            rep_st, rep_body = lab._post_form(
                f"{server.base_url}/oauth/token",
                {
                    "grant_type": "authorization_code",
                    "code": consent["code"],
                    "redirect_uri": redir,
                    "code_verifier": verifier,
                },
                basic_auth=(lab.CLIENT_3LO_ID, lab.CLIENT_3LO_SECRET),
            )
            self.assertEqual(rep_st, 400)
            self.assertEqual(rep_body["detail"], "bad_code")

    def test_05_token_passthrough_and_scope_rejected(self) -> None:
        with lab.LocalAuthServer() as server:
            guard = lab.run_confused_deputy_demo(server)
            pt = guard["passthrough_result"]
            self.assertEqual(pt["http_status"], 401)
            self.assertEqual(pt["error"], "INVALID_AUDIENCE")
            self.assertEqual(pt["got"], "dispatch-agent")
            self.assertEqual(pt["expected"], tools.NOTES_AUDIENCE)
            self.assertTrue(pt["token_passthrough_blocked"])
            self.assertEqual(guard["pkce_tamper_status"], 400)

            # Wrong scope also rejected with 403 INSUFFICIENT_SCOPE
            wrong_scope_tok = server.state.sign_token(
                {
                    "sub": lab.ALICE_SUB,
                    "act_as": "user",
                    "aud": tools.NOTES_AUDIENCE,
                    "scope": "carrier.status.read",
                }
            )
            res = tools.read_customer_delivery_notes(
                "NOTE-ALICE-01",
                server.base_url,
                {"access_token": wrong_scope_tok},
            )
            self.assertEqual(res["http_status"], 403)
            self.assertEqual(res["error"], "INSUFFICIENT_SCOPE")

    def test_06_selector_verdicts(self) -> None:
        by_id = {c.case_id: c.verdict for c in lab.SELECTOR_CASES}
        self.assertEqual(len(by_id), 5)
        self.assertEqual(by_id["S1"], "2LO (client_credentials)")
        self.assertEqual(by_id["S2"], "3LO (auth_code + PKCE S256)")
        self.assertEqual(by_id["S3"], "Agent Identity (ADC/mTLS)")
        self.assertEqual(by_id["S4"], "Agent Identity OIDC ID token")
        self.assertEqual(by_id["S5"], "DENY (Token Passthrough ban)")

    def test_07_width_bash_syntax_and_zero_leaks(self) -> None:
        # CLI outputs strictly <= 76 chars per line
        for step in ("2lo", "3lo", "confused-deputy", "selector"):
            out = lab.run_cli(step)
            for idx, line in enumerate(out.splitlines(), 1):
                msg = f"{step}:{idx} > 76 ({len(line)}): {line}"
                self.assertLessEqual(len(line), 76, msg)
        summary_lines = tools.format_tool_summary().splitlines()
        for idx, line in enumerate(summary_lines, 1):
            msg = f"summary:{idx} > 76 ({len(line)}): {line}"
            self.assertLessEqual(len(line), 76, msg)

        # Card & source files <= 76 chars per line + zero forbidden leaks
        for path in (
            LAB_DIR / "adk_oauth_tools.py",
            LAB_DIR / "oauth_flow_lab.py",
            LAB_DIR / "oauth-2lo-3lo-card.md",
            LAB_DIR / "cleanup.sh",
            LAB_DIR / "test_oauth_tools.py",
        ):
            text = path.read_text(encoding="utf-8")
            for idx, line in enumerate(text.splitlines(), 1):
                msg = f"{path.name}:{idx} > 76 ({len(line)}): {line}"
                self.assertLessEqual(len(line), 76, msg)
            if path.name != "test_oauth_tools.py":
                for pat in FORBIDDEN_PATTERNS:
                    self.assertIsNone(
                        re.search(pat, text, re.I),
                        f"Forbidden pattern {pat!r} found in {path.name}",
                    )

        # cleanup.sh bash -n and --dry-run
        chk = subprocess.run(
            ["bash", "-n", str(LAB_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)
        dry = subprocess.run(
            ["bash", str(LAB_DIR / "cleanup.sh"), "--dry-run"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("$0.00/hr", dry.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Unit tests for Lesson L6.3 (works under stdlib AND google-adk[a2a])."""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import py_compile
import re
import subprocess
import sys
import unittest

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

from dispatch_coordinator.agent import (  # noqa: E402
    build_dispatch_coordinator,
    build_remote_claims_agent,
    select_integration_pattern,
)
from dispatch_coordinator.auth import (  # noqa: E402
    CloudRunOidcAuth,
    GoogleBearerAuth,
    classify_endpoint_auth,
)
from remote_claims_service.a2a_app import (  # noqa: E402
    build_agent_runtime_urls,
)
from remote_claims_service.agent import (  # noqa: E402
    evaluate_delay_claim,
    extract_claim_fields,
)
from verify_remote_a2a import (  # noqa: E402
    SCENARIOS,
    run_local_wire_verification,
)

def _has_module(mod_name: str) -> bool:
    try:
        return importlib.util.find_spec(mod_name) is not None
    except ModuleNotFoundError:
        return False


HAS_ADK_A2A = (
    _has_module("google.adk")
    and _has_module("a2a")
    and _has_module("uvicorn")
)

FORBIDDEN_TOKENS = (
    "kestrel" + "couriers.com",
    "claude" + " code created",
    "antigravity" + " generated",
    "cloned" + " voice",
)


class _FakeReq:
    def __init__(self) -> None:
        self.headers: dict[str, str] = {}


class _FakeCreds:
    def __init__(self) -> None:
        self.valid = False
        self.token = ""
        self.refreshes = 0

    def refresh(self, _request) -> None:
        self.refreshes += 1
        self.token = f"oauth-tok-{self.refreshes}"
        self.valid = True


class TestRemoteA2aLab(unittest.TestCase):
    """Verify A2A remote wiring, dynamic auth, IAM rules, and quality."""

    def test_01_claims_domain_logic(self) -> None:
        fields = extract_claim_fields(
            "Check parcel KC-88412 order ORD-7741 delayed 30 hours."
        )
        self.assertEqual(fields["parcel_id"], "KC-88412")
        self.assertEqual(fields["order_id"], "ORD-7741")
        self.assertEqual(fields["delay_hours"], 30)

        approved = evaluate_delay_claim("KC-88412", "ORD-7741", 30)
        self.assertEqual(approved["status"], "APPROVED")
        self.assertEqual(approved["credit_usd"], 68.00)

        denied = evaluate_delay_claim("KC-88412", "ORD-7741", 6)
        self.assertEqual(denied["status"], "DENIED")
        self.assertEqual(denied["credit_usd"], 0.00)

    def test_02_agent_runtime_urls_and_auth_classifier(self) -> None:
        urls = build_agent_runtime_urls(
            "kestrel-paa-lab", "us-central1", "9876543210"
        )
        self.assertTrue(
            urls["card_url"].endswith(
                "/reasoningEngines/9876543210/a2a/v1/card"
            )
        )
        self.assertTrue(
            urls["send_message_url"].endswith("/a2a/v1/message:send")
        )

        rt = classify_endpoint_auth(urls["card_url"])
        self.assertEqual(rt["runtime"], "Agent Runtime")
        self.assertIn("OAuth 2.0", rt["token_type"])
        self.assertIn("reasoningEngines.query", rt["iam_role"])

        cr = classify_endpoint_auth(
            "https://kestrel-claims.a.run.app/.well-known/agent-card.json"
        )
        self.assertEqual(cr["runtime"], "Cloud Run")
        self.assertIn("OIDC ID token", cr["token_type"])
        self.assertEqual(cr["iam_role"], "roles/run.invoker")

    def test_03_dynamic_auth_header_injection(self) -> None:
        creds = _FakeCreds()
        auth = GoogleBearerAuth(
            quota_project_id="kestrel-paa-lab",
            credentials=creds,
            request_factory=lambda: object(),
        )
        req1 = _FakeReq()
        next(auth.auth_flow(req1))
        self.assertEqual(
            req1.headers["Authorization"], "Bearer oauth-tok-1"
        )
        self.assertEqual(
            req1.headers["X-Goog-User-Project"], "kestrel-paa-lab"
        )
        self.assertEqual(auth.refresh_count, 1)

        # Simulate token expiry -> must refresh dynamically
        creds.valid = False
        req2 = _FakeReq()
        next(auth.auth_flow(req2))
        self.assertEqual(
            req2.headers["Authorization"], "Bearer oauth-tok-2"
        )
        self.assertEqual(auth.refresh_count, 2)
        self.assertEqual(auth.injected_count, 2)

        # Cloud Run OIDC ID token checks aud = scheme://host
        seen_aud: list[str] = []

        def fake_fetch(_req, aud: str) -> str:
            seen_aud.append(aud)
            return "oidc-jwt-99"

        oidc = CloudRunOidcAuth(
            service_url=(
                "https://claims-svc-abc.a.run.app"
                "/.well-known/agent-card.json"
            ),
            id_token_fetcher=fake_fetch,
            request_factory=lambda: object(),
        )
        req3 = _FakeReq()
        next(oidc.auth_flow(req3))
        self.assertEqual(seen_aud, ["https://claims-svc-abc.a.run.app"])
        self.assertEqual(
            req3.headers["Authorization"], "Bearer oidc-jwt-99"
        )

    def test_04_mcp_vs_a2a_vs_local_subagent_six_scenarios(self) -> None:
        self.assertEqual(len(SCENARIOS), 6)
        for item in SCENARIOS:
            pick, reason = select_integration_pattern(**item["kwargs"])
            self.assertEqual(
                pick,
                item["expected"],
                msg=f"Scenario {item['id']} failed: got {pick} ({reason})",
            )

    @unittest.skipUnless(HAS_ADK_A2A, "google-adk[a2a] not installed")
    def test_05_adk_remote_a2a_wiring_and_clone(self) -> None:
        from google.adk.agents.remote_a2a_agent import (
            AGENT_CARD_WELL_KNOWN_PATH,
        )

        self.assertEqual(
            AGENT_CARD_WELL_KNOWN_PATH, "/.well-known/agent-card.json"
        )
        card_url = f"http://127.0.0.1:8002{AGENT_CARD_WELL_KNOWN_PATH}"

        remote = build_remote_claims_agent(
            card_url=card_url, token_provider=lambda: "tok"
        )
        self.assertEqual(remote.name, "kestrel_claims_remote")
        cloned = remote.clone()
        self.assertEqual(cloned.name, "kestrel_claims_remote")

        coord_sub = build_dispatch_coordinator(
            card_url=card_url,
            attachment="sub_agents",
            token_provider=lambda: "tok",
        )
        self.assertEqual(
            [a.name for a in coord_sub.sub_agents],
            ["kestrel_claims_remote"],
        )

        coord_tool = build_dispatch_coordinator(
            card_url=card_url,
            attachment="agent_tool",
            token_provider=lambda: "tok",
        )
        self.assertEqual(
            [t.name for t in coord_tool.tools], ["kestrel_claims_remote"]
        )

    @unittest.skipUnless(HAS_ADK_A2A, "google-adk[a2a] not installed")
    def test_06_live_local_wire_403_200_and_opaque_state(self) -> None:
        res = asyncio.run(run_local_wire_verification(port=0))
        self.assertEqual(res["ungranted_status"], 403)
        self.assertEqual(res["granted_card_status"], 200)
        self.assertGreaterEqual(res["auth_headers_injected"], 3)
        dec = res["decision"]
        self.assertEqual(dec["claim_id"], "KST-CLM-209")
        self.assertEqual(dec["status"], "APPROVED")
        self.assertEqual(dec["credit_usd"], 68.00)
        self.assertFalse(dec["leaked_caller_state"])
        self.assertIn("dispatch_internal_pin", res["caller_state_keys"])
        self.assertNotIn("claims_private_audit", res["caller_state_keys"])

    def test_07_compile_bash_dry_run_width_and_zero_leaks(self) -> None:
        py_files = sorted(LAB_DIR.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 6)
        for p in py_files:
            py_compile.compile(str(p), doraise=True)

        sh_files = sorted(LAB_DIR.rglob("*.sh"))
        self.assertEqual(len(sh_files), 2)
        for sh in sh_files:
            res = subprocess.run(
                ["bash", "-n", str(sh)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

        deploy_sh = (
            LAB_DIR / "remote_claims_service" / "deploy_a2a_runtime.sh"
        )
        dep = subprocess.run(
            ["bash", str(deploy_sh), "--step", "all", "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dep.returncode, 0, msg=dep.stderr)
        self.assertIn("[DRY-RUN]", dep.stdout)

        cln = subprocess.run(
            ["bash", str(LAB_DIR / "cleanup.sh"), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cln.returncode, 0, msg=cln.stderr)
        self.assertIn("$0.00/hr", cln.stdout)

        # Enforce <= 76 chars per line & zero leaks across lab files
        checked_exts = {".py", ".sh", ".md", ".txt"}
        hebrew_re = re.compile(r"[\u0590-\u05FF]")
        for fpath in sorted(LAB_DIR.rglob("*")):
            if not fpath.is_file() or fpath.suffix not in checked_exts:
                continue
            text = fpath.read_text(encoding="utf-8")
            low = text.lower()
            for bad in FORBIDDEN_TOKENS:
                self.assertNotIn(bad, low, msg=f"Leak {bad} in {fpath}")
            self.assertIsNone(
                hebrew_re.search(text), msg=f"Hebrew found in {fpath}"
            )
            for idx, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    msg=(
                        f"{fpath.name}:{idx} len={len(line)} > 76: {line}"
                    ),
                )


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Stdlib unit tests for Lesson 5.8 (Custom MCP Server on Cloud Run).

Validates:
  1. Proprietary Kestrel tool logic & strict input validation
  2. Stateless Streamable HTTP configuration (`stateless_http=True`, `$PORT`)
  3. OIDC ID token vs OAuth2 access token detection, audience stripping, and
     automatic token refresh on simulated 1-hour JWT expiry
  4. Synchronous ADK 2.15.1 agent structure (no async factory, no static token)
  5. Shell scripts (`deploy_cloud_run_mcp.sh`, `cleanup.sh`): `bash -n` and
     `--dry-run` across both `--ingress-mode internal` and `all-iam`
  6. `py_compile` across all Python source files
  7. Terminal readability width (`<= 76` chars) on exam card
  8. Zero confidentiality / privacy leaks across all starter assets
"""

from __future__ import annotations

import ast
import base64
import json
from pathlib import Path
import re
import subprocess
import sys
import types
import unittest

LAB_DIR = Path(__file__).resolve().parent
SERVER_DIR = LAB_DIR / "server"
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from kestrel_mcp_client.agent import (  # noqa: E402
    CloudRunOidcHeaderProvider,
    build_mcp_endpoint_url,
    decode_jwt_payload,
    looks_like_oidc_id_token,
    normalize_audience,
)


def _fake_jwt(aud: str, exp: int) -> str:
    h = base64.urlsafe_b64encode(b'{"alg":"RS256"}').decode().rstrip("=")
    p = (
        base64.urlsafe_b64encode(
            json.dumps({"aud": aud, "exp": exp}).encode()
        )
        .decode()
        .rstrip("=")
    )
    return f"{h}.{p}.sig"


class TestCustomMcpLab(unittest.TestCase):
    def test_01_server_business_logic_and_validation(self) -> None:
        """Verify all three Kestrel tools cleanly without external servers."""
        src = (SERVER_DIR / "server.py").read_text(encoding="utf-8")
        self.assertIn("stateless_http=True", src)
        self.assertIn('transport="streamable-http"', src)
        self.assertIn('path="/mcp"', src)
        self.assertIn('os.environ.get("PORT", "8080")', src)
        self.assertNotIn('transport="stdio"', src)

        # Load core pure-Python functions cleanly even when fastmcp is absent.
        try:
            import server as srv  # type: ignore
        except ImportError:
            # Execute pure business logic block with a minimal FastMCP stub.
            ns: dict[str, object] = {}

            class _StubFastMCP:
                def __init__(self, *a, **kw):
                    pass

                def tool(self, *a, **kw):
                    return lambda fn: fn

                def http_app(self, *a, **kw):
                    return None

            sys.modules.setdefault(
                "fastmcp", type("m", (), {"FastMCP": _StubFastMCP})()
            )
            sys.modules.setdefault(
                "uvicorn", type("m", (), {"run": lambda *a, **kw: None})()
            )
            exec(compile(src, str(SERVER_DIR / "server.py"), "exec"), ns)
            srv = types.SimpleNamespace(**ns)

        c1 = srv.lookup_customs_clearance("kc-88412")
        self.assertTrue(c1["found"])
        self.assertEqual(c1["status"], "CLEARED")
        self.assertEqual(c1["duty_usd"], 42.5)

        q1 = srv.calculate_expedited_reroute(
            "KC-88412", "ORD-HUB", "next_flight"
        )
        self.assertTrue(q1["approved"])
        self.assertEqual(q1["base_fee_usd"], 67.5)
        self.assertEqual(q1["sla_waiver_usd"], 33.75)
        self.assertEqual(q1["total_quote_usd"], 33.75)

        q_hold = srv.calculate_expedited_reroute(
            "KC-90215", "JFK-HUB", "next_flight"
        )
        self.assertFalse(q_hold["approved"])
        self.assertIn("customs hold", str(q_hold["reason"]).lower())

        r_auto = srv.evaluate_refund_policy("KC-88412", 18.0, 95.0, "express")
        self.assertTrue(r_auto["eligible"])
        self.assertEqual(r_auto["decision"], "AUTO_APPROVE")
        self.assertEqual(r_auto["payout_usd"], 95.0)

        r_esc = srv.evaluate_refund_policy("KC-88412", 18.0, 220.0, "express")
        self.assertEqual(r_esc["decision"], "ESCALATE_SUPERVISOR")
        self.assertEqual(r_esc["payout_usd"], 220.0)

        r_hold = srv.evaluate_refund_policy("KC-90215", 30.0, 120.0, "express")
        self.assertFalse(r_hold["eligible"])
        self.assertEqual(r_hold["policy_code"], "KST-REF-402")

        with self.assertRaises(ValueError):
            srv.lookup_customs_clearance("KC-88412' OR '1'='1")
        with self.assertRaises(ValueError):
            srv.evaluate_refund_policy("KC-88412", -5.0, 50.0, "express")

    def test_02_oidc_id_token_vs_access_token_and_refresh(self) -> None:
        """Verify audience normalization, token type check, and expiry refresh."""
        self.assertEqual(
            normalize_audience("https://kestrel-claims-mcp-xyz.us-central1.run.app/mcp"),
            "https://kestrel-claims-mcp-xyz.us-central1.run.app",
        )
        self.assertEqual(
            build_mcp_endpoint_url("https://kestrel-claims-mcp-xyz.us-central1.run.app"),
            "https://kestrel-claims-mcp-xyz.us-central1.run.app/mcp",
        )
        self.assertFalse(looks_like_oidc_id_token("ya29.a0AfH6SM_access_token"))

        fake_now = [1_700_000_000.0]
        seen_audiences: list[str] = []

        def fetcher(aud: str) -> str:
            seen_audiences.append(aud)
            return _fake_jwt(aud, int(fake_now[0]) + 3600)

        provider = CloudRunOidcHeaderProvider(
            "https://kestrel-claims-mcp-abc.us-central1.run.app/mcp",
            token_fetcher=fetcher,
            clock=lambda: fake_now[0],
        )

        h1 = provider()
        token1 = h1["Authorization"].removeprefix("Bearer ")
        self.assertTrue(looks_like_oidc_id_token(token1))
        self.assertEqual(
            decode_jwt_payload(token1)["aud"],
            "https://kestrel-claims-mcp-abc.us-central1.run.app",
        )
        self.assertEqual(provider.refresh_count, 1)

        # Within validity window -> cached token reused
        fake_now[0] += 600
        h2 = provider()
        self.assertEqual(h1["Authorization"], h2["Authorization"])
        self.assertEqual(provider.refresh_count, 1)

        # Advance past exp - 300s -> automatic refresh triggers
        fake_now[0] += 2800
        h3 = provider()
        self.assertNotEqual(h1["Authorization"], h3["Authorization"])
        self.assertEqual(provider.refresh_count, 2)
        self.assertEqual(
            seen_audiences,
            [
                "https://kestrel-claims-mcp-abc.us-central1.run.app",
                "https://kestrel-claims-mcp-abc.us-central1.run.app",
            ],
        )

        # Verify X-Serverless-Authorization custom header option
        alt = CloudRunOidcHeaderProvider(
            "https://kestrel-claims-mcp-abc.us-central1.run.app",
            header_name="X-Serverless-Authorization",
            token_fetcher=fetcher,
            clock=lambda: fake_now[0],
        )
        self.assertIn("X-Serverless-Authorization", alt())

    def test_03_synchronous_adk_agent_and_dockerfile(self) -> None:
        """Check ADK synchronous agent rule and non-root stateless Dockerfile."""
        agent_src = (
            LAB_DIR / "kestrel_mcp_client" / "agent.py"
        ).read_text(encoding="utf-8")
        tree = ast.parse(agent_src)
        async_defs = [
            n.name for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)
        ]
        self.assertEqual(async_defs, [], "agent.py must stay synchronous")
        self.assertIn("StreamableHTTPConnectionParams", agent_src)
        self.assertIn("header_provider=provider", agent_src)
        self.assertIn("fetch_id_token", agent_src)

        df = (SERVER_DIR / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("FASTMCP_STATELESS_HTTP=true", df)
        self.assertIn("USER mcpuser", df)
        self.assertIn("EXPOSE 8080", df)

    def test_04_shell_scripts_syntax_and_dry_run(self) -> None:
        """Verify bash -n and --dry-run across deploy & cleanup scripts."""
        deploy = LAB_DIR / "deploy_cloud_run_mcp.sh"
        cleanup = LAB_DIR / "cleanup.sh"

        for script in (deploy, cleanup):
            res = subprocess.run(
                ["bash", "-n", str(script)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

        # Dry-run strict production mode (--ingress=internal)
        res_int = subprocess.run(
            ["bash", str(deploy), "--step", "all", "--ingress-mode", "internal", "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_int.returncode, 0, res_int.stderr)
        self.assertIn("--no-allow-unauthenticated", res_int.stdout)
        self.assertIn("--ingress=internal", res_int.stdout)
        self.assertIn("--min-instances=0", res_int.stdout)
        self.assertIn("--service-account=", res_int.stdout)
        self.assertIn("HTTP 404", res_int.stdout)

        # Dry-run laptop demo mode (--ingress=all + --no-allow-unauthenticated)
        res_iam = subprocess.run(
            ["bash", str(deploy), "--step", "all", "--ingress-mode", "all-iam", "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_iam.returncode, 0, res_iam.stderr)
        self.assertIn("--ingress=all", res_iam.stdout)
        self.assertIn("--no-allow-unauthenticated", res_iam.stdout)
        self.assertIn("HTTP 403 Forbidden", res_iam.stdout)

        # Cleanup dry-run
        res_cln = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_cln.returncode, 0, res_cln.stderr)
        self.assertIn("gcloud run services delete", res_cln.stdout)
        self.assertIn("gcloud artifacts repositories delete", res_cln.stdout)
        self.assertIn("gcloud iam service-accounts delete", res_cln.stdout)
        self.assertIn("$0.00/hr", res_cln.stdout)

    def test_05_py_compile_all_python_files(self) -> None:
        """Ensure every Python file in work/kestrel_custom_mcp/ compiles (in-memory)."""
        py_files = sorted(LAB_DIR.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 4)
        for path in py_files:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")

    def test_06_exam_card_width_and_required_traps(self) -> None:
        """Verify exam cheat sheet fits <= 76 chars for 22 pt terminal display."""
        card = (LAB_DIR / "custom-mcp-cloud-run-card.md").read_text(
            encoding="utf-8"
        )
        long_lines = [
            (i, len(line), line)
            for i, line in enumerate(card.splitlines(), start=1)
            if len(line) > 76
        ]
        self.assertEqual(long_lines, [], f"Lines > 76 chars: {long_lines}")
        for phrase in (
            "stateless_http=True",
            "OIDC ID token",
            "--no-allow-unauthenticated",
            "--ingress=internal",
            "Agent Runtime does NOT host custom MCP servers",
        ):
            self.assertIn(phrase, card)

    def test_07_zero_leaks_across_starter_assets(self) -> None:
        """Verify zero hardcoded secrets, private keys, or live deploy files."""
        forbidden = [
            re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
            re.compile(r"BEGIN (?:RSA )?PRIVATE KEY"),
            re.compile(r"sk-[A-Za-z0-9]{20,}"),
        ]
        for path in sorted(LAB_DIR.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.name == Path(__file__).name:
                continue
            self.assertNotEqual(
                path.name,
                ".mcp_deploy.env",
                "Live deploy state file must not be shipped in starter kit",
            )
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pat in forbidden:
                self.assertIsNone(
                    pat.search(text),
                    f"Forbidden secret pattern {pat.pattern!r} in {path}",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)

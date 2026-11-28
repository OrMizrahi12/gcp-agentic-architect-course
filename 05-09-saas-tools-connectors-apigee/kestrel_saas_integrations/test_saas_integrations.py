#!/usr/bin/env python3
"""Unit tests for Lesson 5.9 SaaS & API integrations lab (stdlib only)."""

from __future__ import annotations

import ipaddress
import os
import py_compile
import re
import subprocess
import sys
import unittest
from pathlib import Path
from urllib.parse import urlparse

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

from kestrel_saas_agent.agent import (  # noqa: E402
    ALLOW_PRIVATE_NETWORK_ACCESS,
    ALLOWED_OPENAPI_TOOLS,
    ALLOWED_REMOTE_MCP_TOOLS,
    REMOTE_MCP_URL,
    SPEC_PATH,
    SecretTokenHeaderProvider,
    build_apigee_apihub_spec,
    build_enterprise_connector_spec,
)
from verify_remote_mcp_and_rest import (  # noqa: E402
    classify_delay_risk,
    recommend_integration_path,
    render_decision_demo,
    render_enterprise_code,
    run_offline_test,
)

FORBIDDEN_SECRETS = [
    "ya29.",
    "aizasy",
    "-----begin private key-----",
    "-----begin rsa private key-----",
    "sk-live-",
    "ghp_",
]


def _extract_server_urls(yaml_text: str) -> list[str]:
    return re.findall(r"^\s*-\s+url:\s+(\S+)\s*$", yaml_text, flags=re.M)


def _extract_operation_ids(yaml_text: str) -> list[str]:
    return re.findall(r"^\s*operationId:\s+(\S+)\s*$", yaml_text, flags=re.M)


def _is_safe_public_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in ("localhost", "metadata.google.internal") or host.endswith(
        ".internal"
    ):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            return False
    except ValueError:
        pass
    return True


class TestSaasIntegrations(unittest.TestCase):
    """Validate OpenAPI YAML, tool filters, headers, selector & hygiene."""

    def test_openapi_yaml_structure_and_public_url(self) -> None:
        text = SPEC_PATH.read_text(encoding="utf-8")
        self.assertIn("openapi: 3.0.3", text)
        urls = _extract_server_urls(text)
        self.assertEqual(urls, ["https://api.open-meteo.com"])
        self.assertTrue(_is_safe_public_url(urls[0]))
        ops = _extract_operation_ids(text)
        self.assertEqual(ops, ["getHubForecast", "getHubElevation"])

    def test_ssrf_guard_default_and_metadata_rejection(self) -> None:
        self.assertFalse(ALLOW_PRIVATE_NETWORK_ACCESS)
        self.assertFalse(
            _is_safe_public_url("http://169.254.169.254/computeMetadata/v1/")
        )
        self.assertFalse(
            _is_safe_public_url("https://metadata.google.internal/v1/")
        )
        self.assertTrue(_is_safe_public_url(REMOTE_MCP_URL))

    def test_tool_filter_allowlists(self) -> None:
        raw_mcp = [
            "ask_wiki_question",
            "read_wiki_contents",
            "read_wiki_structure",
        ]
        kept_mcp = [t for t in raw_mcp if t in ALLOWED_REMOTE_MCP_TOOLS]
        self.assertEqual(
            kept_mcp,
            ["read_wiki_contents", "read_wiki_structure"],
        )
        self.assertNotIn("ask_wiki_question", kept_mcp)

        raw_openapi = ["get_hub_forecast", "get_hub_elevation"]
        kept_oa = [t for t in raw_openapi if t in ALLOWED_OPENAPI_TOOLS]
        self.assertEqual(kept_oa, ["get_hub_forecast"])

    def test_dynamic_header_provider_secret_injection(self) -> None:
        env_key = "TEST_KESTREL_REMOTE_MCP_TOKEN"
        os.environ.pop(env_key, None)
        provider = SecretTokenHeaderProvider(env_var=env_key)

        h1 = provider(None)
        self.assertEqual(h1, {"X-Kestrel-Client": "dispatch-desk"})
        self.assertNotIn("Authorization", h1)

        try:
            os.environ[env_key] = "scoped-read-token-demo"
            h2 = provider(None)
            self.assertEqual(
                h2["Authorization"],
                "Bearer scoped-read-token-demo",
            )
            self.assertEqual(provider.calls, 2)
        finally:
            os.environ.pop(env_key, None)

    def test_four_pattern_selector_logic(self) -> None:
        p1 = recommend_integration_path({"vendor_remote_mcp": True})
        self.assertIn("Path 1", p1["tier"])

        p2 = recommend_integration_path({"clean_openapi_spec": True})
        self.assertIn("Path 2", p2["tier"])

        p3 = recommend_integration_path(
            {"enterprise_saas_erp": True, "least_ops_overhead": True}
        )
        self.assertIn("Path 3", p3["tier"])
        self.assertIn("ApplicationIntegrationToolset", p3["path"])

        p4 = recommend_integration_path(
            {"per_agent_quotas": True, "expose_rest_as_mcp": True}
        )
        self.assertIn("Path 4", p4["tier"])
        self.assertIn("Apigee", p4["path"])

    def test_enterprise_specs_and_delay_classifier(self) -> None:
        conn = build_enterprise_connector_spec()
        self.assertIn(
            "roles/integrations.integrationEditor",
            conn["iam_roles"],
        )
        self.assertFalse(conn["kwargs"]["allow_private_network_access"])

        hub = build_apigee_apihub_spec()
        self.assertIn("roles/apihub.viewer", hub["iam_roles"])
        self.assertFalse(hub["kwargs"]["allow_private_network_access"])

        self.assertEqual(classify_delay_risk(6.0, 0.0), "CLEAR")
        self.assertEqual(classify_delay_risk(18.0, 0.0), "ADVISORY")
        self.assertEqual(classify_delay_risk(28.0, 0.0), "DELAY RISK")
        self.assertEqual(classify_delay_risk(8.0, 3.2), "DELAY RISK")

    def test_py_compile_bash_width_and_zero_leaks(self) -> None:
        py_files = [
            LAB_DIR / "kestrel_saas_agent" / "__init__.py",
            LAB_DIR / "kestrel_saas_agent" / "agent.py",
            LAB_DIR / "verify_remote_mcp_and_rest.py",
            LAB_DIR / "test_saas_integrations.py",
        ]
        for pf in py_files:
            py_compile.compile(str(pf), doraise=True)

        # Strict <= 76 chars/line for on-camera code, YAML, and CLI output
        for path in [
            LAB_DIR / "kestrel_saas_agent" / "agent.py",
            SPEC_PATH,
        ]:
            for lineno, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), 1
            ):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{path.name}:{lineno} exceeds 76 chars ({len(line)})",
                )

        for output in (render_enterprise_code(), render_decision_demo()):
            for line in output.splitlines():
                self.assertLessEqual(len(line), 76, f"Wide output: {line}")

        self.assertEqual(run_offline_test(), 0)

        cleanup = LAB_DIR / "cleanup.sh"
        res = subprocess.run(
            ["bash", "-n", str(cleanup)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        dry = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("$0.00/hr", dry.stdout)

        # Hardcoded-secret scan across all lab files
        for path in LAB_DIR.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.name == "test_saas_integrations.py":
                continue
            content = path.read_text(encoding="utf-8").lower()
            for token in FORBIDDEN_SECRETS:
                self.assertNotIn(
                    token,
                    content,
                    f"Secret pattern {token!r} found in {path.name}",
                )
            self.assertNotRegex(
                content,
                r"[\u0590-\u05ff]",
                f"Hebrew chars found in {path.name}",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)

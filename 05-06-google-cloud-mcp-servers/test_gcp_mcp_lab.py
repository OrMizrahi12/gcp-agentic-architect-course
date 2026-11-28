#!/usr/bin/env python3
"""Local stdlib unit tests for Lesson 5.6 (Google Cloud MCP servers)."""

from __future__ import annotations

import py_compile
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

from inspect_mcp_tools import (  # noqa: E402
    MAX_LINE_WIDTH,
    OFFLINE_BIGQUERY_TOOLS,
    apply_tool_filter,
    evaluate_dual_gate_iam,
)
from kestrel_mcp_agent.agent import (  # noqa: E402
    BIGQUERY_MCP_URL,
    CLOUDSQL_READONLY_MCP_URL,
    READONLY_BQ_TOOLS,
    DynamicGcpTokenProvider,
)


class FakeCredentials:
    """In-memory stand-in for google.auth.credentials.Credentials."""

    def __init__(self) -> None:
        self.token: str | None = None
        self.valid: bool = False
        self.expired: bool = True
        self.refresh_count: int = 0

    def refresh(self, _request: object) -> None:
        self.refresh_count += 1
        self.token = f"tok-fresh-{self.refresh_count}"
        self.valid = True
        self.expired = False


class TestGcpMcpLab(unittest.TestCase):
    def test_tool_filter_allows_exact_five_readonly_tools(self) -> None:
        kept, blocked = apply_tool_filter(OFFLINE_BIGQUERY_TOOLS, READONLY_BQ_TOOLS)
        kept_names = [t["name"] for t in kept]
        blocked_names = {t["name"] for t in blocked}

        self.assertEqual(kept_names, READONLY_BQ_TOOLS)
        self.assertEqual(len(kept_names), 5)
        self.assertIn("execute_sql", blocked_names)
        self.assertIn("cancel_job", blocked_names)
        self.assertTrue(all(t["readOnly"] for t in kept))

    def test_dynamic_oauth_header_provider_refreshes_expired_token(self) -> None:
        creds = FakeCredentials()
        provider = DynamicGcpTokenProvider(
            project_id="kestrel-paa-lab",
            credentials_factory=lambda: (creds, "kestrel-paa-lab"),
            request_factory=lambda: object(),
        )

        # First call triggers initial token refresh.
        h1 = provider(readonly_context=None)
        self.assertEqual(h1["Authorization"], "Bearer tok-fresh-1")
        self.assertEqual(h1["x-goog-user-project"], "kestrel-paa-lab")
        self.assertEqual(creds.refresh_count, 1)

        # Second call while still valid reuses cached token without extra refresh.
        h2 = provider(readonly_context=object())
        self.assertEqual(h2["Authorization"], "Bearer tok-fresh-1")
        self.assertEqual(creds.refresh_count, 1)

        # Simulate 1-hour expiry: next call refreshes dynamically (no 401 stale token).
        creds.expired = True
        creds.valid = False
        h3 = provider(readonly_context=object())
        self.assertEqual(h3["Authorization"], "Bearer tok-fresh-2")
        self.assertEqual(creds.refresh_count, 2)

    def test_dual_gate_iam_matrix(self) -> None:
        only_mcp = evaluate_dual_gate_iam({"roles/mcp.toolUser"})
        self.assertFalse(only_mcp["allowed"])
        self.assertIn("Gate 2", only_mcp["diagnosis"])

        only_bq = evaluate_dual_gate_iam(
            {"roles/bigquery.jobUser", "roles/bigquery.dataViewer"}
        )
        self.assertFalse(only_bq["allowed"])
        self.assertIn("Gate 1", only_bq["diagnosis"])

        overpriv = evaluate_dual_gate_iam(
            {
                "roles/mcp.toolUser",
                "roles/bigquery.jobUser",
                "roles/bigquery.dataViewer",
                "roles/bigquery.dataEditor",
            }
        )
        self.assertTrue(overpriv["allowed"])
        self.assertFalse(overpriv["least_privilege"])

        good = evaluate_dual_gate_iam(
            {
                "roles/mcp.toolUser",
                "roles/bigquery.jobUser",
                "roles/bigquery.dataViewer",
            }
        )
        self.assertTrue(good["allowed"])
        self.assertTrue(good["least_privilege"])

        maps = evaluate_dual_gate_iam(set(), is_google_cloud_mcp=False)
        self.assertTrue(maps["allowed"])
        self.assertIn("roles/mcp.toolUser", maps["diagnosis"])

    def test_verified_endpoints(self) -> None:
        self.assertEqual(BIGQUERY_MCP_URL, "https://bigquery.googleapis.com/mcp")
        self.assertEqual(
            CLOUDSQL_READONLY_MCP_URL, "https://sqladmin.googleapis.com/mcp/readonly"
        )

    def test_offline_inspector_cli_width_and_exit_zero(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(LAB_DIR / "inspect_mcp_tools.py"), "--offline-test"],
            capture_output=True,
            text=True,
            check=True,
        )
        lines = proc.stdout.splitlines()
        self.assertGreaterEqual(len(lines), 15)
        for line in lines:
            self.assertLessEqual(
                len(line),
                MAX_LINE_WIDTH,
                f"Line too wide ({len(line)} > {MAX_LINE_WIDTH}): {line}",
            )

    def test_python_compile_and_bash_syntax_and_dry_run(self) -> None:
        for py_file in sorted(LAB_DIR.rglob("*.py")):
            compile(py_file.read_text(encoding="utf-8"), str(py_file), "exec")

        for sh_name in ("setup_bigquery_mcp.sh", "cleanup.sh"):
            sh_path = LAB_DIR / sh_name
            subprocess.run(["bash", "-n", str(sh_path)], check=True)
            proc = subprocess.run(
                ["bash", str(sh_path), "--dry-run"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("[dry-run]", proc.stdout)

    def test_zero_leaks_in_lab_assets(self) -> None:
        forbidden = (
            "kestrel" + "couriers.com",
            "AIzaSy",
            "-----BEGIN PRIVATE KEY-----",
            "superposition" + "academy.com",
        )
        setup_src = (LAB_DIR / "setup_bigquery_mcp.sh").read_text(encoding="utf-8")
        self.assertIn("--format=none", setup_src)
        self.assertNotIn('echo "Principal: $principal"', setup_src)
        for path in sorted(LAB_DIR.rglob("*")):
            if path.is_file() and path.suffix in {".py", ".sh", ".md"}:
                content = path.read_text(encoding="utf-8").lower()
                for token in forbidden:
                    self.assertNotIn(token, content, f"Forbidden token in {path.name}")


if __name__ == "__main__":
    unittest.main(verbosity=2)

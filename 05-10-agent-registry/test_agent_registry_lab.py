#!/usr/bin/env python3
"""Local stdlib unit tests for Lesson L5.10 (Agent Registry) starter assets.

Runs with zero network calls and zero Google Cloud billing:
    python3 test_agent_registry_lab.py -v
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

LAB_DIR = Path(__file__).resolve().parent
SPECS_DIR = LAB_DIR / "specs"
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

from kestrel_registry_client.agent import (  # noqa: E402
    READONLY_CUSTOMS_TOOLS,
    resolve_kestrel_components,
)
from resolve_from_registry import InMemoryAgentRegistry  # noqa: E402

RESOURCE_RE = re.compile(
    r"^projects/[a-z0-9-]+/locations/[a-z0-9-]+/"
    r"(services|agents|mcpServers|endpoints)/[a-z0-9-]+$"
)
URN_RE = re.compile(r"^urn:(agent|mcp|endpoint|skill):[a-z0-9.:-]+$")

FORBIDDEN_PLACEHOLDER_PATTERNS = (
    "kestrel" + "couriers.com",
    "AIzaSy",
    "BEGIN PRIVATE KEY",
)


class TestAgentRegistryLab(unittest.TestCase):
    """Validates specs, resource naming, search, dynamic resolution, and hygiene."""

    def test_01_spec_payloads_schema_and_limits(self) -> None:
        card_path = SPECS_DIR / "dispatch-refund-agent-card.json"
        spec_path = SPECS_DIR / "kestrel-customs-toolspec.json"
        self.assertTrue(card_path.is_file())
        self.assertTrue(spec_path.is_file())

        # Stay well under both 10 KB gcloud CLI note and 150 KB API guide cap.
        self.assertLessEqual(card_path.stat().st_size, 10_240)
        self.assertLessEqual(spec_path.stat().st_size, 10_240)

        card = json.loads(card_path.read_text(encoding="utf-8"))
        self.assertEqual(card["name"], "dispatch-refund-agent")
        self.assertEqual(card["version"], "1.0.0")
        self.assertGreaterEqual(len(card["supportedInterfaces"]), 1)
        iface = card["supportedInterfaces"][0]
        self.assertEqual(iface["protocolBinding"], "JSONRPC")
        self.assertEqual(iface["protocolVersion"], "1.0")
        self.assertTrue(iface["url"].startswith("https://"))
        skill_tags = {
            tag for s in card["skills"] for tag in s.get("tags", [])
        }
        self.assertIn("refunds", skill_tags)

        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        tools = {t["name"]: t for t in spec["tools"]}
        self.assertEqual(
            set(tools.keys()),
            {
                "lookup_customs_clearance",
                "calculate_expedited_reroute",
                "evaluate_refund_policy",
            },
        )
        self.assertTrue(
            tools["lookup_customs_clearance"]["annotations"]["readOnlyHint"]
        )
        policy_hints = tools["evaluate_refund_policy"]["_meta"][
            "com.googleapis.iap/PolicyHints"
        ]["authorization"]
        self.assertFalse(policy_hints["toolDisabled"])
        self.assertEqual(policy_hints["hitlMode"], "HITL_MODE_IF_UNSAFE")

    def test_02_resource_names_and_urn_separation(self) -> None:
        reg = InMemoryAgentRegistry()
        reg.seed_kestrel_specs()
        bundle = resolve_kestrel_components(
            reg, project_id="kestrel-paa-lab", location="us-central1"
        )

        for rname in (
            bundle.agent_resource_name,
            bundle.mcp_resource_name,
            bundle.endpoint_resource_name,
        ):
            self.assertRegex(rname, RESOURCE_RE)
            self.assertFalse(rname.startswith("urn:"))

        for urn in (bundle.agent_urn, bundle.mcp_urn, bundle.endpoint_urn):
            self.assertRegex(urn, URN_RE)
            self.assertFalse(urn.startswith("principal://"))
            self.assertFalse(urn.startswith("projects/"))

    def test_03_catalog_search_filtering_and_global_mcp_scope(self) -> None:
        reg = InMemoryAgentRegistry()
        reg.seed_kestrel_specs()

        # Search agents by inline A2A skill tag
        agents = reg.search_agents(search_string="skills.tags:refunds")["agents"]
        self.assertEqual(len(agents), 1)
        self.assertEqual(agents[0]["displayName"], "Kestrel Dispatch Refund Agent")

        # Search regional MCP servers by tool keyword
        mcps = reg.search_mcp_servers(search_string="customs")["mcpServers"]
        self.assertEqual(len(mcps), 1)
        self.assertEqual(mcps[0]["displayName"], "Kestrel Customs MCP Server")

        # Auto-registered Google Cloud MCP server lives in global, NOT us-central1
        regional_bq = reg.list_mcp_servers(
            filter_str="displayName='BigQuery Remote MCP'", location="us-central1"
        )["mcpServers"]
        global_bq = reg.list_mcp_servers(
            filter_str="displayName='BigQuery Remote MCP'", location="global"
        )["mcpServers"]
        self.assertEqual(len(regional_bq), 0)
        self.assertEqual(len(global_bq), 1)

        # Endpoints support list --filter
        eps = reg.list_endpoints(
            filter_str="displayName='Kestrel Carrier Rates Endpoint'"
        )["endpoints"]
        self.assertEqual(len(eps), 1)

    def test_04_dynamic_resolution_tool_filter_and_zero_code_migration(self) -> None:
        reg = InMemoryAgentRegistry()
        reg.seed_kestrel_specs()

        before = resolve_kestrel_components(
            reg, project_id="kestrel-paa-lab", location="us-central1"
        )
        self.assertEqual(
            before.mcp_toolset.url,
            "https://kestrel-customs-mcp.us-central1.run.app/mcp",
        )
        # Verify BaseToolset.tool_filter stripped evaluate_refund_policy cleanly
        self.assertEqual(
            set(before.mcp_toolset.selected_tools()),
            set(READONLY_CUSTOMS_TOOLS),
        )
        self.assertNotIn(
            "evaluate_refund_policy", before.mcp_toolset.selected_tools()
        )
        self.assertEqual(
            before.remote_a2a_agent.url,
            "https://dispatch-refund-agent.us-central1.run.app/a2a",
        )
        # Verify clone() produces an independent RemoteA2aAgent for multi-parent reuse
        cloned = before.remote_a2a_agent.clone()
        self.assertIsNot(cloned, before.remote_a2a_agent)
        self.assertEqual(cloned.url, before.remote_a2a_agent.url)

        # Simulate operator updating URL in Agent Registry without touching agent.py
        new_url = "https://kestrel-customs-mcp-v2.us-central1.run.app/mcp"
        reg.update_service_interface("kestrel-customs-mcp", new_url)
        after = resolve_kestrel_components(
            reg,
            project_id="kestrel-paa-lab",
            location="us-central1",
            agent_resource_name=before.agent_resource_name,
            mcp_resource_name=before.mcp_resource_name,
            endpoint_resource_name=before.endpoint_resource_name,
        )
        self.assertEqual(after.mcp_toolset.url, new_url)
        self.assertEqual(after.mcp_resource_name, before.mcp_resource_name)

    def test_05_agent_code_has_zero_hardcoded_service_urls_and_compiles(self) -> None:
        agent_src = (
            LAB_DIR / "kestrel_registry_client" / "agent.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn(".run.app", agent_src)
        self.assertNotIn("example.com", agent_src)
        # Confirm we never pass unsupported tool_filter= kwarg into get_mcp_toolset()
        self.assertNotRegex(
            agent_src, r"get_mcp_toolset\([^)]*tool_filter\s*="
        )

        for py_file in sorted(LAB_DIR.rglob("*.py")):
            compile(py_file.read_text(encoding="utf-8"), str(py_file), "exec")

    def test_06_shell_scripts_syntax_and_dry_run_rules(self) -> None:
        reg_sh = LAB_DIR / "register_kestrel_catalog.sh"
        clean_sh = LAB_DIR / "cleanup.sh"

        for sh in (reg_sh, clean_sh):
            res = subprocess.run(
                ["bash", "-n", str(sh)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=f"bash -n failed on {sh}: {res.stderr}")

        # Verify register_kestrel_catalog.sh --step all --dry-run
        dry = subprocess.run(
            ["bash", str(reg_sh), "--step", "all", "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertIn("--agent-spec-type=a2a-agent-card", dry)
        self.assertIn("--mcp-server-spec-type=tool-spec", dry)
        self.assertIn("--endpoint-spec-type=no-spec", dry)
        self.assertIn("endpoints list", dry)
        self.assertNotIn("endpoints search", dry)
        self.assertIn("--location=global", dry)

        # Ensure register-agent dry-run block never passes --interfaces with a2a-agent-card
        agent_dry = subprocess.run(
            ["bash", str(reg_sh), "--step", "register-agent", "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertNotIn("--interfaces=", agent_dry)

        # Verify cleanup.sh --dry-run deletes all three Kestrel services
        clean_dry = subprocess.run(
            ["bash", str(clean_sh), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for svc in (
            "dispatch-refund-agent",
            "kestrel-customs-mcp",
            "kestrel-dispatch-endpoint",
        ):
            self.assertIn(f"services delete {svc}", clean_dry)

    def test_07_terminal_width_and_zero_leaks(self) -> None:
        # Check --offline-test output width <= 76 chars
        probe = subprocess.run(
            [sys.executable, str(LAB_DIR / "resolve_from_registry.py"), "--offline-test"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for i, line in enumerate(probe.splitlines(), 1):
            self.assertLessEqual(
                len(line),
                76,
                msg=f"resolve_from_registry line {i} exceeds 76 chars ({len(line)}): {line!r}",
            )

        # Check register & cleanup --dry-run width <= 76 chars
        for cmd in (
            ["bash", str(LAB_DIR / "register_kestrel_catalog.sh"), "--step", "all", "--dry-run"],
            ["bash", str(LAB_DIR / "cleanup.sh"), "--dry-run"],
        ):
            out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
            for i, line in enumerate(out.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    msg=f"{cmd[1]} dry-run line {i} exceeds 76 chars ({len(line)}): {line!r}",
                )

        # Check catalog card & kit files have zero accidental secrets or private domains
        for fpath in sorted(LAB_DIR.rglob("*")):
            if not fpath.is_file() or "__pycache__" in fpath.parts:
                continue
            if fpath.name == "test_agent_registry_lab.py":
                continue
            text = fpath.read_text(encoding="utf-8")
            for bad in FORBIDDEN_PLACEHOLDER_PATTERNS:
                self.assertNotIn(
                    bad.lower(),
                    text.lower(),
                    msg=f"Disallowed token {bad!r} found in {fpath.name}",
                )


if __name__ == "__main__":
    unittest.main()

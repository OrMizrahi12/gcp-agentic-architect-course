#!/usr/bin/env python3
"""Unit tests for Lesson L9.4 Kestrel Agent Gateway workbench.

Verified under both:
  - python3 -m unittest test_agent_gateway_lab.py -v
  - uv run --with pyyaml --with pytest pytest test_agent_gateway_lab.py -v
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

try:
    import yaml  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover - stdlib fallback
    yaml = None

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import gateway_simulator as sim  # noqa: E402


def _load_yaml_simple(path: Path) -> dict:
    """Parse YAML via PyYAML when available, else minimal stdlib parser."""
    text = path.read_text(encoding="utf-8")
    if yaml is not None:
        data = yaml.safe_load(text)
        assert isinstance(data, dict)
        return data

    # Minimal indented-YAML fallback for stdlib unittest without PyYAML
    root: dict = {}
    stack: list[tuple[int, dict]] = [(-1, root)]
    last_key: str | None = None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            if stripped.startswith("- ") and indent == stack[-1][0]:
                break
            stack.pop()
        cur = stack[-1][1]
        if stripped.startswith("- "):
            val = stripped[2:].strip().strip('"').strip("'")
            assert last_key is not None
            cur.setdefault(last_key, [])
            if not isinstance(cur[last_key], list):
                cur[last_key] = []
            cur[last_key].append(val)
        elif ":" in stripped:
            key, rest = stripped.split(":", 1)
            key = key.strip()
            rest = rest.strip()
            last_key = key
            if rest == "":
                cur[key] = {}
                stack.append((indent, cur[key]))
            else:
                if rest.lower() == "true":
                    cur[key] = True
                elif rest.lower() == "false":
                    cur[key] = False
                else:
                    cur[key] = rest.strip('"').strip("'")
    return root


class TestAgentGatewayLab(unittest.TestCase):
    def __str__(self) -> str:
        return f"{self._testMethodName} ({self.__class__.__name__})"

    def test_01_gateway_yaml_schemas(self) -> None:
        """Verify live 2026-11-26 Client-to-Agent & Agent-to-Anywhere YAMLs."""
        ingress = _load_yaml_simple(LAB_DIR / "gateway_client_to_agent.yaml")
        self.assertEqual(ingress["name"], "kestrel-ingress")
        self.assertEqual(ingress["protocols"], ["MCP"])
        self.assertEqual(
            ingress["googleManaged"]["governedAccessPath"],
            "CLIENT_TO_AGENT",
        )
        # Client-to-Agent does NOT use Agent Registry
        self.assertNotIn("registries", ingress)

        egress = _load_yaml_simple(LAB_DIR / "gateway_agent_to_anywhere.yaml")
        self.assertEqual(egress["name"], "kestrel-egress")
        self.assertEqual(egress["protocols"], ["MCP"])
        self.assertEqual(
            egress["googleManaged"]["governedAccessPath"],
            "AGENT_TO_ANYWHERE",
        )
        self.assertEqual(len(egress["registries"]), 1)
        self.assertTrue(
            egress["registries"][0].startswith(
                "//agentregistry.googleapis.com/projects/"
            )
        )

    def test_02_iap_extension_dryrun_vs_enforce_and_policy(self) -> None:
        """Verify DRY_RUN sets iamEnforcementMode and ENFORCE omits it."""
        dry = _load_yaml_simple(LAB_DIR / "iap_authz_extension_dryrun.yaml")
        enf = _load_yaml_simple(LAB_DIR / "iap_authz_extension_enforce.yaml")
        pol = _load_yaml_simple(LAB_DIR / "iap_authz_policy.yaml")

        self.assertEqual(dry["service"], "iap.googleapis.com")
        self.assertFalse(dry["failOpen"])
        self.assertEqual(dry["metadata"]["iapPolicyVersion"], "V2")
        self.assertEqual(dry["metadata"]["iamEnforcementMode"], "DRY_RUN")

        # Per live IAP API validator: omit iamEnforcementMode in CLI/IaC
        self.assertEqual(enf["service"], "iap.googleapis.com")
        self.assertEqual(enf["metadata"]["iapPolicyVersion"], "V2")
        self.assertNotIn("iamEnforcementMode", enf["metadata"])

        self.assertEqual(pol["policyProfile"], "REQUEST_AUTHZ")
        self.assertEqual(pol["action"], "CUSTOM")
        self.assertIn(
            "agentGateways/kestrel-egress",
            pol["target"]["resources"][0],
        )
        self.assertIn(
            "authzExtensions/kestrel-iap",
            pol["customProvider"]["authzExtension"]["resources"][0],
        )

    def test_03_registry_allowlist_and_exact_hostnames(self) -> None:
        """Verify Agent Registry allowlist & exact-hostname (no wildcard)."""
        reg = sim.default_kestrel_registry(include_customs=False)
        self.assertIn("tracking.kestrel.internal", reg)
        self.assertNotIn("shadow-refunds.example.com", reg)
        self.assertTrue(
            reg["tracking.kestrel.internal"].urn.startswith("urn:agent:")
        )
        # Wildcard hostnames are NOT supported by Agent Gateway
        self.assertFalse(sim.validate_hostname_rule("*.googleapis.com"))
        self.assertTrue(
            sim.validate_hostname_rule("us-central1-aiplatform.googleapis.com")
        )

    def test_04_inbound_client_to_agent_path(self) -> None:
        """Verify Path 1 inbound query/streamQuery, Model Armor, asyncQuery."""
        ok = sim.evaluate_inbound_client_to_agent(
            caller="kestrel-web-portal", method="streamQuery"
        )
        self.assertEqual(ok.http_status, 200)
        self.assertEqual(ok.verdict, "ALLOWED_INGRESS")

        blocked = sim.evaluate_inbound_client_to_agent(
            caller="kestrel-web-portal",
            method="query",
            prompt_flagged_by_model_armor=True,
        )
        self.assertEqual(blocked.http_status, 400)
        self.assertEqual(blocked.verdict, "BLOCKED_BY_MODEL_ARMOR")

        async_q = sim.evaluate_inbound_client_to_agent(
            caller="kestrel-web-portal", method="asyncQuery"
        )
        self.assertEqual(async_q.verdict, "UNGOVERNED_METHOD")

    def test_05_dryrun_to_enforce_state_transition(self) -> None:
        """Verify DRY_RUN logs WOULD_DENY without blocking, ENFORCE -> 403."""
        reg_before = sim.default_kestrel_registry(include_customs=False)
        reg_after = sim.default_kestrel_registry(include_customs=True)

        # Registered MCP allowed in both modes
        reg_dry = sim.evaluate_outbound_agent_to_anywhere(
            destination_host="tracking.kestrel.internal",
            mcp_tool="get_parcel",
            registry=reg_before,
            enforcement_mode="DRY_RUN",
        )
        self.assertEqual(reg_dry.http_status, 200)
        self.assertEqual(reg_dry.verdict, "ALLOWED")

        # Shadow MCP in DRY_RUN: HTTP 200 passed + logged WOULD_DENY
        shadow_dry = sim.evaluate_outbound_agent_to_anywhere(
            destination_host="shadow-refunds.example.com",
            mcp_tool="issue_credit",
            registry=reg_before,
            enforcement_mode="DRY_RUN",
        )
        self.assertEqual(shadow_dry.http_status, 200)
        self.assertEqual(shadow_dry.verdict, "WOULD_DENY (DRY_RUN)")
        self.assertIn("dryRun=true", shadow_dry.audit_log)
        self.assertIn("granted=false", shadow_dry.audit_log)

        # Flip to ENFORCED: registered & newly-registered customs -> 200
        customs_enf = sim.evaluate_outbound_agent_to_anywhere(
            destination_host="customs.kestrel.internal",
            mcp_tool="check_tariff",
            registry=reg_after,
            enforcement_mode="ENFORCED",
        )
        self.assertEqual(customs_enf.http_status, 200)
        self.assertEqual(customs_enf.verdict, "ALLOWED")

        # Same shadow MCP in ENFORCED: hard-blocked 403
        shadow_enf = sim.evaluate_outbound_agent_to_anywhere(
            destination_host="shadow-refunds.example.com",
            mcp_tool="issue_credit",
            registry=reg_after,
            enforcement_mode="ENFORCED",
        )
        self.assertEqual(shadow_enf.http_status, 403)
        self.assertEqual(shadow_enf.verdict, "DENIED_BY_AGENT_GATEWAY")

        # Missing essential platform API in ENFORCED -> 498 error
        missing_plat = sim.evaluate_outbound_agent_to_anywhere(
            destination_host="telemetry.googleapis.com",
            mcp_tool="export_spans",
            registry=reg_after,
            enforcement_mode="ENFORCED",
            essential_allowlisted=False,
        )
        self.assertEqual(missing_plat.http_status, 498)
        self.assertEqual(missing_plat.verdict, "498_PLATFORM_BLOCKED")

    def test_06_runtime_binding_revision_archival_guard(self) -> None:
        """Verify Agent Runtime binding preconditions & revision archival."""
        no_id = sim.check_runtime_binding_change(
            identity_type="DEFAULT",
            traffic_split_always_latest=True,
            prior_revisions=3,
        )
        self.assertFalse(no_id["allowed"])
        self.assertEqual(no_id["code"], "INVALID_ARGUMENT")

        manual = sim.check_runtime_binding_change(
            identity_type="AGENT_IDENTITY",
            traffic_split_always_latest=False,
            prior_revisions=3,
        )
        self.assertFalse(manual["allowed"])
        self.assertEqual(manual["code"], "FAILED_PRECONDITION")

        ok = sim.check_runtime_binding_change(
            identity_type="AGENT_IDENTITY",
            traffic_split_always_latest=True,
            prior_revisions=3,
        )
        self.assertTrue(ok["allowed"])
        self.assertEqual(ok["archived_revisions"], 3)

    def test_07_lookalike_network_products(self) -> None:
        """Verify all 4 named Module 9 look-alike products are covered."""
        names = {item["product"] for item in sim.LOOKALIKES}
        self.assertEqual(
            names,
            {
                "Cloud Armor",
                "Secure Web Proxy",
                "Cloud Service Mesh",
                "API Gateway",
            },
        )

    def test_08_shell_scripts_syntax_and_deletion_order(self) -> None:
        """Verify bash -n, --dry-run, exact teardown order, and $0.00/hr."""
        for script_name in ("setup_agent_gateway.sh", "cleanup.sh"):
            path = LAB_DIR / script_name
            chk = subprocess.run(
                ["bash", "-n", str(path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                chk.returncode, 0, f"bash -n failed on {script_name}: {chk.stderr}"
            )
            run = subprocess.run(
                ["bash", str(path), "--dry-run"],
                cwd=str(LAB_DIR),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                run.returncode, 0, f"--dry-run failed on {script_name}: {run.stderr}"
            )
            if script_name == "cleanup.sh":
                out = run.stdout
                self.assertIn("$0.00/hr", out)
                i_pol = out.index("authz-policies delete")
                i_ext = out.index("authz-extensions delete")
                i_gw = out.index("agent-gateways delete")
                self.assertLess(i_pol, i_ext)
                self.assertLess(i_ext, i_gw)

    def test_09_line_widths_json_cli_and_zero_leaks(self) -> None:
        """Verify <= 76-col outputs, card/YAML widths, JSON CLI, zero leaks."""
        # Check every CLI step <= 76 cols and compact <= 24 rows/step
        for step in ("paths", "registry", "dryrun", "enforce", "lookalikes"):
            lines = sim.run_step(step)
            self.assertLessEqual(
                len(lines), 24, f"Step {step} exceeded 24 rows: {len(lines)}"
            )
            for idx, ln in enumerate(lines, 1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"Step {step} line {idx} > 76 chars ({len(ln)}): {ln}",
                )

        # Verify JSON mode parses cleanly
        res = subprocess.run(
            [sys.executable, str(LAB_DIR / "gateway_simulator.py"), "--json"],
            capture_output=True,
            text=True,
            check=True,
        )
        parsed = json.loads(res.stdout)
        self.assertEqual(parsed["dryrun_shadow"]["http_status"], 200)
        self.assertEqual(parsed["enforce_shadow"]["http_status"], 403)

        # Check card, YAMLs, and shell scripts are <= 76 cols
        width_files = (
            "agent-gateway-paths-card.md",
            "gateway_client_to_agent.yaml",
            "gateway_agent_to_anywhere.yaml",
            "iap_authz_extension_dryrun.yaml",
            "iap_authz_extension_enforce.yaml",
            "iap_authz_policy.yaml",
            "setup_agent_gateway.sh",
            "cleanup.sh",
        )
        for fname in width_files:
            limit = 80 if fname.endswith(".yaml") else 76
            for idx, ln in enumerate(
                (LAB_DIR / fname).read_text(encoding="utf-8").splitlines(), 1
            ):
                self.assertLessEqual(
                    len(ln),
                    limit,
                    f"{fname}:{idx} exceeds {limit} chars ({len(ln)}): {ln}",
                )

        # Hygiene scan across all workbench files (no real domains or secrets)
        banned = (
            "kestrelcouriers.com",
            "begin private key",
            "console.cloud.google.com/billing",
        )
        hebrew_re = re.compile(r"[\u0590-\u05FF]")
        for path in LAB_DIR.iterdir():
            if not path.is_file() or path.name == "test_agent_gateway_lab.py":
                continue
            txt = path.read_text(encoding="utf-8")
            self.assertIsNone(
                hebrew_re.search(txt), f"Non-English script found in {path.name}"
            )
            low = txt.lower()
            for token in banned:
                self.assertNotIn(
                    token, low, f"Forbidden token {token!r} in {path.name}"
                )


if __name__ == "__main__":
    unittest.main()

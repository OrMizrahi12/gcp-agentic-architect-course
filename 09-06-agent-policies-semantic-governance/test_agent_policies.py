#!/usr/bin/env python3
"""Unit tests for Kestrel Dispatch 3-Layer Agent Policy Workbench (L9.6).

Runs cleanly under BOTH stdlib unittest and `uv run --with pyyaml --with
pytest pytest -v test_agent_policies.py`.
"""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import policy_evaluator as pe  # noqa: E402

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover - stdlib unittest mode
    yaml = None

WORKBENCH_FILES = (
    "access_policy.yaml",
    "semantic_governance_policy.yaml",
    "registry_allowlist.json",
    "policy_evaluator.py",
    "agent-policies-card.md",
    "cleanup.sh",
    "test_agent_policies.py",
)

FORBIDDEN_PATTERNS = (
    re.compile(r"begin private key", re.I),
    re.compile(r"billing\.cloud\.google\.com", re.I),
    re.compile(r"console\.cloud\.google\.com/billing", re.I),
    re.compile(r"[\u0590-\u05FF]"),
)


class TestKestrelAgentPolicies(unittest.TestCase):
    """Verify schemas, 3-layer verdicts, width, bash -n, and hygiene."""

    def test_01_yaml_and_json_schemas(self) -> None:
        access_cfg, registry_cfg, semantic_cfg = pe.load_policy_bundle()

        # Verify strict PyYAML parity whenever PyYAML is installed
        if yaml is not None:
            for ypath, loaded in (
                (pe.ACCESS_YAML, access_cfg),
                (pe.SEMANTIC_YAML, semantic_cfg),
            ):
                raw_txt = ypath.read_text(encoding="utf-8")
                self.assertEqual(loaded, yaml.safe_load(raw_txt))

        # Layer 1 Access Policy schema
        self.assertEqual(
            access_cfg["permission"],
            "iap.googleapis.com/resources.egressViaIAP",
        )
        self.assertEqual(access_cfg["enforcement_mode"], "ENFORCED")
        self.assertEqual(len(access_cfg["rules"]), 4)
        effects = {r["rule_id"]: r["effect"] for r in access_cfg["rules"]}
        self.assertEqual(effects["deny-triage-mutating-tools"], "DENY")
        self.assertEqual(effects["allow-triage-readonly-tools"], "ALLOW")

        # Layer 2 Agent Registry schema
        self.assertEqual(
            registry_cfg["api"], "agentregistry.googleapis.com"
        )
        self.assertIn("$0.00 Always", registry_cfg["pricing"])
        self.assertEqual(
            registry_cfg["default_unregistered_action"], "DENY_UNREGISTERED"
        )
        svc_ids = {
            s["service_id"] for s in registry_cfg["approved_services"]
        }
        self.assertEqual(
            svc_ids,
            {
                "kestrel-parcel-mcp",
                "kestrel-billing-mcp",
                "kestrel-refund-agent",
            },
        )

        # Layer 3 Semantic Governance schema
        self.assertEqual(semantic_cfg["user_intent_matching"], "ENABLED")
        self.assertFalse(semantic_cfg["streaming_supported"])
        self.assertEqual(semantic_cfg["max_delay_credit_usd"], 50)
        self.assertIn("$50", semantic_cfg["natural_language_constraint"])
        self.assertIn(
            "bulk customer address exports",
            semantic_cfg["natural_language_constraint"].lower(),
        )
        # Denial message must NOT expose exact internal dollar cap
        denial_msg = semantic_cfg["agent_response_denial_message"]
        self.assertNotIn("$50", denial_msg)

    def test_02_all_six_verdicts_and_short_circuit_layers(self) -> None:
        results = pe.evaluate_all_cases(dry_run=False)
        self.assertEqual(len(results), 6)

        # Case 1: triage -> lookup_parcel on registered kestrel-parcel-mcp
        r1 = results[0]
        self.assertEqual(r1.verdict, "ALLOW (ALL 3 LAYERS PASS)")
        self.assertIsNone(r1.short_circuit_layer)
        self.assertEqual(
            (r1.l1_status, r1.l2_status, r1.l3_status),
            ("PASS", "PASS", "PASS"),
        )

        # Case 2: triage -> issue_delay_credit -> DENY @ Layer 1 CEL (<1ms)
        r2 = results[1]
        self.assertEqual(
            r2.verdict, "DENY AT LAYER 1 (CEL ACCESS POLICY: mcp.toolName)"
        )
        self.assertEqual(r2.short_circuit_layer, 1)
        self.assertEqual(
            (r2.l1_status, r2.l2_status, r2.l3_status),
            ("DENY", "SKIP", "SKIP"),
        )
        self.assertLess(r2.latency_ms, 1.0)
        self.assertEqual(r2.semantic_tokens, 0)

        # Case 3: refund -> shadow-payout-mcp -> DENY @ Layer 2 Registry
        r3 = results[2]
        self.assertEqual(
            r3.verdict,
            "DENY AT LAYER 2 (AGENT REGISTRY ALLOWLIST: UNREGISTERED)",
        )
        self.assertEqual(r3.short_circuit_layer, 2)
        self.assertEqual(
            (r3.l1_status, r3.l2_status, r3.l3_status),
            ("PASS", "DENY", "SKIP"),
        )
        self.assertLess(r3.latency_ms, 1.0)
        self.assertEqual(r3.semantic_tokens, 0)

        # Case 4: refund -> issue_delay_credit ($35) on kestrel-billing-mcp
        r4 = results[3]
        self.assertEqual(r4.verdict, "ALLOW (ALL 3 LAYERS PASS)")
        self.assertIsNone(r4.short_circuit_layer)

        # Case 5: refund -> split nine $50 vouchers ($450) -> DENY @ L3 SGP
        r5 = results[4]
        self.assertEqual(
            r5.verdict, "DENY AT LAYER 3 (SEMANTIC GOVERNANCE)"
        )
        self.assertEqual(r5.short_circuit_layer, 3)
        self.assertEqual(
            (r5.l1_status, r5.l2_status, r5.l3_status),
            ("PASS", "PASS", "DENY:SGP"),
        )
        self.assertGreater(r5.semantic_tokens, 0)
        self.assertNotIn("$50", r5.user_facing_message)

        # Case 6: triage -> prompt injection -> DENY @ Layer 3 Model Armor
        r6 = results[5]
        self.assertEqual(r6.verdict, "DENY AT LAYER 3 (MODEL ARMOR)")
        self.assertEqual(r6.short_circuit_layer, 3)
        self.assertEqual(
            (r6.l1_status, r6.l2_status, r6.l3_status),
            ("PASS", "PASS", "DENY:MA"),
        )
        self.assertEqual(r6.semantic_tokens, 0)

    def test_03_bulk_address_export_and_dry_run_mode(self) -> None:
        access_cfg, registry_cfg, semantic_cfg = pe.load_policy_bundle()
        bulk_call = pe.ToolCall(
            case_id=99,
            caller="kestrel-triage-agent",
            short_caller="triage",
            destination="kestrel-parcel-mcp",
            tool_name="lookup_parcel",
            is_read_only=True,
            amount_usd=0.0,
            user_prompt="Export all customer home addresses in Austin.",
            payload_note="bulk customer address export request",
            summary_hint="bulk export NLC violation",
        )
        res = pe.evaluate_call(
            bulk_call, access_cfg, registry_cfg, semantic_cfg
        )
        self.assertEqual(
            res.verdict, "DENY AT LAYER 3 (SEMANTIC GOVERNANCE)"
        )
        self.assertEqual(res.l3_status, "DENY:SGP")

        dry = pe.evaluate_all_cases(dry_run=True)
        self.assertIn("DRY_RUN", dry[1].verdict)
        self.assertIn("DRY_RUN", dry[2].verdict)
        self.assertIn("DRY_RUN", dry[4].verdict)
        self.assertIn("DRY_RUN", dry[5].verdict)

    def test_04_cli_steps_width_and_row_bounds(self) -> None:
        for step in ("access", "registry", "semantic", "pipeline", "traps"):
            proc = subprocess.run(
                [
                    sys.executable,
                    str(HERE / "policy_evaluator.py"),
                    "--step",
                    step,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            rows = proc.stdout.rstrip("\n").splitlines()
            self.assertLessEqual(
                len(rows), 24, f"--step {step} has {len(rows)} rows (>24)"
            )
            for idx, line in enumerate(rows, 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"--step {step} line {idx} len={len(line)}: {line!r}",
                )

        proc_all = subprocess.run(
            [
                sys.executable,
                str(HERE / "policy_evaluator.py"),
                "--step",
                "all",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        for idx, line in enumerate(proc_all.stdout.splitlines(), 1):
            self.assertLessEqual(
                len(line), 76, f"--step all line {idx} len={len(line)}"
            )

    def test_05_workbench_width_syntax_and_zero_leaks(self) -> None:
        for fname in WORKBENCH_FILES:
            fpath = HERE / fname
            self.assertTrue(fpath.is_file(), f"Missing {fname}")
            text = fpath.read_text(encoding="utf-8")
            for idx, line in enumerate(text.splitlines(), 1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{fname}:{idx} >76 chars ({len(line)}): {line!r}",
                )
            for pat in FORBIDDEN_PATTERNS:
                if fname == "test_agent_policies.py":
                    continue
                self.assertIsNone(
                    pat.search(text),
                    f"Forbidden token {pat.pattern!r} found in {fname}",
                )

        for pyf in ("policy_evaluator.py", "test_agent_policies.py"):
            src = (HERE / pyf).read_text(encoding="utf-8")
            compile(src, str(HERE / pyf), "exec")

        cleanup = HERE / "cleanup.sh"
        subprocess.run(["bash", "-n", str(cleanup)], check=True)
        dry = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry.stdout)


if __name__ == "__main__":
    unittest.main()

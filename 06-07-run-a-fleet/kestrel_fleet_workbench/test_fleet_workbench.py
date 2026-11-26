#!/usr/bin/env python3
"""Stdlib unit tests for Lesson L6.7 Kestrel Fleet Policy Simulator."""

from __future__ import annotations

import py_compile
import re
import subprocess
import sys
import unittest
from pathlib import Path

WORKBENCH_DIR = Path(__file__).resolve().parent
SIM_PATH = WORKBENCH_DIR / "fleet_policy_simulator.py"
CARD_PATH = WORKBENCH_DIR / "fleet-governance-architecture-card.md"

sys.path.insert(0, str(WORKBENCH_DIR))
import fleet_policy_simulator as sim  # noqa: E402

FORBIDDEN_LEAK_PATTERNS = (
    r"kestrelcouriers\.com",
    r"sk-[A-Za-z0-9]{10,}",
    r"AIza[0-9A-Za-z\-_]{20,}",
    r"\bclaude\b",
    r"\bantigravity\b",
    r"\bbonus\b",
    r"[\u0590-\u05FF]",
)


class TestFleetPolicySimulator(unittest.TestCase):
    """Verify all 5 scenarios, policy precedence, diagnostics, and layout."""

    def test_all_five_scenarios_verdicts(self) -> None:
        """All 5 multi-team scenarios match expected HTTP codes and layers."""
        expected = {
            1: (200, "ALLOWED_END_TO_END", "NONE"),
            2: (403, "BLOCKED_BY_PAB_DESPITE_ALLOW", "4a.PAB"),
            3: (403, "DENIED_AFTER_REDEPLOY_ROTATION", "4c.Allow"),
            4: (403, "DENIED_MISSING_RESOURCE_ALLOW", "4c.Allow"),
            5: (403, "BLOCKED_BY_IAM_DENY", "4b.Deny"),
        }
        self.assertEqual(len(sim.SCENARIOS), 5)
        for req in sim.SCENARIOS:
            ev = sim.evaluate_fleet_call(req)
            self.assertEqual(
                (ev.http_status, ev.verdict, ev.blocking_layer),
                expected[req.scenario_id],
                f"Mismatch on scenario {req.scenario_id} ({req.slug})",
            )
        # Also verify Hop 2 of Scenario 1 (Claims -> Customs Cloud Run OIDC)
        hop2 = sim.evaluate_fleet_call(sim.CUSTOMS_HOP_REQ)
        self.assertEqual(hop2.http_status, 200)
        self.assertEqual(hop2.verdict, "ALLOWED_END_TO_END")

    def test_pab_beats_iam_allow_precedence(self) -> None:
        """Org PAB hard-blocks Finance bucket EVEN WHEN IAM Allow exists."""
        req = sim.SCENARIOS[1]
        # Prove IAM Allow explicitly grants storage.objects.get on Finance!
        granted = sim.IAM_ALLOW_BINDINGS[
            (req.target_resource, req.caller_principal)
        ]
        self.assertIn("storage.objects.get", granted)

        # With Org PAB active -> Stage 1 PAB blocks with 403
        ev_with_org = sim.evaluate_fleet_call(req)
        self.assertEqual(ev_with_org.http_status, 403)
        self.assertEqual(ev_with_org.blocking_layer, "4a.PAB")

        # Without an Organization, PAB cannot be enforced -> Allow succeeds
        req_no_org = sim.FleetCallRequest(
            **{**req.__dict__, "org_present": False}
        )
        ev_no_org = sim.evaluate_fleet_call(req_no_org)
        self.assertEqual(ev_no_org.http_status, 200)

    def test_iam_deny_beats_iam_allow_and_org_policy_blocks_model(self) -> None:
        """IAM Deny overrides overbroad Allow; Org Policy blocks rogue LLM."""
        req = sim.SCENARIOS[4]
        granted = sim.IAM_ALLOW_BINDINGS[
            (req.target_resource, req.caller_principal)
        ]
        self.assertIn("mcp.tools.call", granted)
        ev_deny = sim.evaluate_fleet_call(req)
        self.assertEqual(ev_deny.http_status, 403)
        self.assertEqual(ev_deny.blocking_layer, "4b.Deny")

        # Switching to a read-only tool clears IAM Deny
        ro_req = sim.FleetCallRequest(
            **{**req.__dict__, "tool_is_read_only": True}
        )
        ev_ro = sim.evaluate_fleet_call(ro_req)
        self.assertEqual(ev_ro.http_status, 200)

        # Unapproved partner model is blocked by vertexai.allowedModels
        rogue_model_req = sim.FleetCallRequest(
            **{
                **ro_req.__dict__,
                "requested_model": "publishers/partner/models/rogue:predict",
            }
        )
        ev_org = sim.evaluate_fleet_call(rogue_model_req)
        self.assertEqual(ev_org.http_status, 403)
        self.assertEqual(ev_org.blocking_layer, "4d.OrgPol")

    def test_registry_viewer_is_not_invoke_and_urn_not_iam(self) -> None:
        """Registry viewer never grants invoke; URN is rejected as IAM ID."""
        req_viewer = sim.SCENARIOS[3]
        self.assertTrue(req_viewer.caller_has_registry_viewer)
        ev = sim.evaluate_fleet_call(req_viewer)
        self.assertEqual(ev.http_status, 403)
        self.assertEqual(ev.blocking_layer, "4c.Allow")

        urn_req = sim.FleetCallRequest(
            **{**sim.SCENARIOS[0].__dict__, "caller_principal": "urn:agent:x"}
        )
        ev_urn = sim.evaluate_fleet_call(urn_req)
        self.assertEqual(ev_urn.http_status, 403)
        self.assertEqual(ev_urn.verdict, "INVALID_URN_AS_IAM_PRINCIPAL")

    def test_diagnostic_failure_modes(self) -> None:
        """All 5 diagnostic codes return the exact layer and HTTP code."""
        diag_expected = {
            "404-global": (404, "1.Registry"),
            "401-oidc": (401, "2.Runtime"),
            "403-redeploy": (403, "4c.Allow"),
            "403-viewer": (403, "4c.Allow"),
            "403-pab": (403, "4a.PAB"),
        }
        for code, (http_code, layer) in diag_expected.items():
            ev = sim.evaluate_fleet_call(sim.DIAG_REQUESTS[code])
            self.assertEqual(
                (ev.http_status, ev.blocking_layer),
                (http_code, layer),
                f"Diagnostic mismatch for {code}",
            )

    def test_cli_layout_bounds_and_zero_wraps(self) -> None:
        """Every CLI screen stays strictly <= 76 cols and <= 24 rows."""
        invocations = [
            ["topology"],
            ["trace-call"],
            ["trace-call", "--scenario", "1"],
            ["trace-call", "--scenario", "2"],
            ["trace-call", "--scenario", "3"],
            ["trace-call", "--scenario", "4"],
            ["trace-call", "--scenario", "5"],
            ["diagnose"],
            ["diagnose", "--code", "404-global"],
            ["diagnose", "--code", "401-oidc"],
            ["diagnose", "--code", "403-redeploy"],
            ["diagnose", "--code", "403-viewer"],
            ["diagnose", "--code", "403-pab"],
            ["scenarios"],
            ["scenarios", "--id", "1"],
            ["scenarios", "--id", "2"],
            ["scenarios", "--id", "3"],
            ["scenarios", "--id", "4"],
            ["scenarios", "--id", "5"],
            ["traps"],
        ]
        for args in invocations:
            res = subprocess.run(
                [sys.executable, str(SIM_PATH), *args],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"CLI failed on {args}: {res.stderr}")
            lines = res.stdout.rstrip("\n").splitlines()
            self.assertLessEqual(
                len(lines),
                sim.MAX_ROWS,
                f"{args} exceeded {sim.MAX_ROWS} rows ({len(lines)})",
            )
            for idx, line in enumerate(lines, 1):
                self.assertLessEqual(
                    len(line),
                    sim.MAX_COLS,
                    f"{args} line {idx} exceeded {sim.MAX_COLS} cols "
                    f"({len(line)}): {line!r}",
                )

    def test_py_compile_card_blocks_and_zero_leaks(self) -> None:
        """Validate py_compile, card terminal block width <= 76, zero leaks."""
        py_compile.compile(str(SIM_PATH), doraise=True)
        py_compile.compile(str(Path(__file__)), doraise=True)

        # Verify every code block line in cheat sheet <= 76 chars
        in_block = False
        for idx, line in enumerate(
            CARD_PATH.read_text(encoding="utf-8").splitlines(), 1
        ):
            if line.startswith("```"):
                in_block = not in_block
                continue
            if in_block:
                self.assertLessEqual(
                    len(line),
                    76,
                    f"Card code block line {idx} > 76 chars ({len(line)}): {line}",
                )

        # Verify zero leaks across workbench files
        for path in (SIM_PATH, CARD_PATH):
            text = path.read_text(encoding="utf-8")
            for pat in FORBIDDEN_LEAK_PATTERNS:
                self.assertIsNone(
                    re.search(pat, text, re.I),
                    f"Leak pattern {pat!r} matched in {path.name}",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)

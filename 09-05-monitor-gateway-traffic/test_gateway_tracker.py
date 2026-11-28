#!/usr/bin/env python3
"""Unit tests for Lesson 9.5 Kestrel Agent Gateway Telemetry Workbench."""

from __future__ import annotations

import copy
import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import gateway_tracker as gt  # noqa: E402

CARD_MD = LAB_DIR / "gateway-monitoring-card.md"
CLEANUP_SH = LAB_DIR / "cleanup.sh"
TRACKER_PY = LAB_DIR / "gateway_tracker.py"
TEST_PY = Path(__file__).resolve()
DATA_JSON = LAB_DIR / "sample_gateway_events.json"

FORBIDDEN_PATTERNS = (
    r"[\u0590-\u05FF]",
    r"kestrelcouriers\.com",
    r"begin private key",
    r"console\.cloud\.google\.com/billing",
)


class TestGatewayTracker(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = gt.load_dataset(DATA_JSON)

    def test_four_hop_trace_graph_reconstruction(self) -> None:
        chain = gt.reconstruct_hop_chain(self.data)
        self.assertEqual(
            chain["trace_id"], "4bf92f3577b34da6a3ce929d0e0e4736"
        )
        self.assertTrue(chain["connected"])
        self.assertEqual(chain["orphan_spans"], [])
        self.assertEqual(chain["hop_count"], 4)
        self.assertEqual(chain["gateway_span_count"], 4)
        self.assertEqual(chain["sdk_span_count"], 2)
        self.assertEqual(chain["model_armor_span_count"], 1)

        # Dropping traceparent on Hop 2 must break trace correlation
        broken = copy.deepcopy(self.data)
        broken["gateway_logs"][1]["traceparent"] = (
            "00-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-2000000000000002-01"
        )
        broken_chain = gt.reconstruct_hop_chain(broken)
        self.assertFalse(broken_chain["connected"])

    def test_spiffe_caller_attribution_per_hop(self) -> None:
        attr = gt.attribute_identities(self.data)
        recs = {r["hop"]: r for r in attr["records"]}
        self.assertEqual(set(recs.keys()), {1, 2, 3, 4})

        self.assertIsNone(recs[1]["caller_spiffe_id"])
        self.assertEqual(recs[1]["end_user"], "alice@example.com")
        self.assertEqual(recs[1]["destination"], "kestrel-triage-agent")

        spiffe_triage = self.data["spiffe_identities"][
            "kestrel-triage-agent"
        ]
        spiffe_refund = self.data["spiffe_identities"][
            "kestrel-refund-agent"
        ]
        self.assertEqual(recs[2]["caller_spiffe_id"], spiffe_triage)
        self.assertEqual(recs[2]["destination"], "kestrel-refund-agent")
        self.assertEqual(recs[3]["caller_spiffe_id"], spiffe_refund)
        self.assertEqual(recs[4]["caller_spiffe_id"], spiffe_refund)

    def test_dual_user_agent_attribution_hop3(self) -> None:
        attr = gt.attribute_identities(self.data)
        self.assertEqual(len(attr["dual_attributed_hops"]), 1)
        hop3 = attr["dual_attributed_hops"][0]
        self.assertEqual(hop3["hop"], 3)
        self.assertEqual(hop3["caller_agent"], "kestrel-refund-agent")
        self.assertEqual(hop3["end_user"], "alice@example.com")
        self.assertEqual(hop3["destination"], "kestrel-billing-mcp")
        self.assertEqual(hop3["mcp_method"], "tools/call")
        self.assertEqual(hop3["mcp_tool"], "issue_delay_credit")
        self.assertTrue(hop3["registered"])
        self.assertTrue(hop3["is_agentic"])
        self.assertEqual(hop3["http_status"], 200)
        self.assertEqual(hop3["policy_decision"], "ALLOW")

    def test_blocked_shadow_mcp_detection_hop4(self) -> None:
        attr = gt.attribute_identities(self.data)
        self.assertEqual(len(attr["blocked_rogue_hops"]), 1)
        hop4 = attr["blocked_rogue_hops"][0]
        self.assertEqual(hop4["hop"], 4)
        self.assertEqual(hop4["caller_agent"], "kestrel-refund-agent")
        self.assertEqual(hop4["destination"], "shadow-export-mcp")
        self.assertEqual(hop4["mcp_tool"], "dump_manifest")
        self.assertEqual(hop4["http_status"], 403)
        self.assertEqual(hop4["policy_decision"], "DENY")
        self.assertEqual(hop4["deny_reason"], "UNREGISTERED_DESTINATION")
        self.assertFalse(hop4["registered"])
        self.assertFalse(hop4["iap_granted"])
        self.assertEqual(hop4["model_armor_state"], "MATCH_FOUND")
        self.assertIn("pi_and_jailbreak", hop4["model_armor_violations"])

    def test_forensic_queries_and_filters(self) -> None:
        q = gt.build_forensic_queries(self.data)
        self.assertIn(
            'resource.type="networkservices.googleapis.com/Gateway"',
            q["gateway_trace_filter"],
        )
        self.assertIn(
            "networkservices.googleapis.com%2Fgateway_requests",
            q["gateway_trace_filter"],
        )
        self.assertIn(
            "4bf92f3577b34da6a3ce929d0e0e4736", q["gateway_trace_filter"]
        )
        self.assertIn("httpRequest.status=403", q["blocked_403_filter"])
        self.assertIn(
            "protoPayload.metadata.dryRun=true",
            q["dry_run_iap_audit_filter"],
        )
        self.assertIn(
            "modelarmor.googleapis.com%2Fsanitize_operations",
            q["model_armor_filter"],
        )
        self.assertIn("is_agentic=true", q["dual_attribution_filter"])
        self.assertIn(
            "networkservices.googleapis.com/agentgateway/total_latencies",
            q["monitoring_metrics"],
        )
        self.assertIn("--locked", q["worm_and_bq_sink"])
        self.assertIn("bigquery.googleapis.com", q["worm_and_bq_sink"])

    def test_cli_outputs_and_width_76_cols(self) -> None:
        for step in ("logs", "hops", "identity", "queries", "all"):
            proc = subprocess.run(
                [sys.executable, str(TRACKER_PY), "--step", step],
                cwd=str(LAB_DIR),
                capture_output=True,
                text=True,
                check=True,
            )
            lines = proc.stdout.splitlines()
            self.assertGreater(len(lines), 10)
            for idx, ln in enumerate(lines, start=1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"--step {step} line {idx} > 76 cols ({len(ln)}): {ln}",
                )

        for path in (TRACKER_PY, TEST_PY, CARD_MD):
            for idx, ln in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                self.assertLessEqual(
                    len(ln),
                    76,
                    f"{path.name}:{idx} > 76 cols ({len(ln)}): {ln}",
                )

    def test_cleanup_syntax_and_zero_leaks(self) -> None:
        for pyf in (TRACKER_PY, TEST_PY):
            compile(pyf.read_text(encoding="utf-8"), str(pyf), "exec")
        subprocess.run(["bash", "-n", str(CLEANUP_SH)], check=True)
        dry = subprocess.run(
            ["bash", str(CLEANUP_SH), "--dry-run"],
            cwd=str(LAB_DIR),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry.stdout)

        scan_files = [TRACKER_PY, CARD_MD, CLEANUP_SH, DATA_JSON]
        readme = LAB_DIR / "README.md"
        if readme.is_file():
            scan_files.append(readme)
        for path in scan_files:
            text = path.read_text(encoding="utf-8")
            for pat in FORBIDDEN_PATTERNS:
                self.assertIsNone(
                    re.search(pat, text, re.IGNORECASE),
                    f"Forbidden pattern {pat!r} found in {path.name}",
                )


if __name__ == "__main__":
    unittest.main()

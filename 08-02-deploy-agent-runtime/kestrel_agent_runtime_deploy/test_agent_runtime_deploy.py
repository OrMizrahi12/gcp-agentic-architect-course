#!/usr/bin/env python3
"""Local verification tests for Lesson L8.2 — Deploy to Agent Runtime.

Runs cleanly under BOTH plain stdlib `python3 -m unittest` AND
`uv run --with google-adk==2.15.1 --with google-cloud-agentplatform==2.10.0`.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
PKG_DIR = LAB_DIR / "kestrel_dispatch"
CFG_PATH = PKG_DIR / ".agent_engine_config.json"
REQ_PATH = PKG_DIR / "requirements.txt"
AGENT_PY = PKG_DIR / "agent.py"
INIT_PY = PKG_DIR / "__init__.py"
QUERY_PY = LAB_DIR / "query_deployed_agent.py"
DEPLOY_SH = LAB_DIR / "deploy_and_query.sh"
CLEANUP_SH = LAB_DIR / "cleanup.sh"
CARD_MD = LAB_DIR / "agent-runtime-deploy-card.md"

sys.path.insert(0, str(LAB_DIR))
import query_deployed_agent as qda  # noqa: E402


class TestAgentRuntimeDeploy(unittest.TestCase):
    def test_01_config_schema_and_bounds(self) -> None:
        cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(qda.validate_runtime_config(cfg), [])
        self.assertEqual(cfg["identity_type"], "AGENT_IDENTITY")
        self.assertEqual(cfg["min_instances"], 0)
        self.assertEqual(cfg["max_instances"], 5)
        self.assertEqual(cfg["container_concurrency"], 8)
        self.assertEqual(cfg["resource_limits"], {"cpu": "2", "memory": "4Gi"})

        # Verify bounds rejection
        bad = dict(cfg, min_instances=10, max_instances=5)
        self.assertTrue(any("exceed" in e for e in qda.validate_runtime_config(bad)))
        priv_bad = dict(cfg, max_instances=150)
        self.assertEqual(qda.validate_runtime_config(priv_bad, private_network=False), [])
        self.assertTrue(
            any("100" in e for e in qda.validate_runtime_config(priv_bad, private_network=True))
        )

        # If google-cloud-agentplatform is installed, validate against real Pydantic model
        if importlib.util.find_spec("agentplatform") is not None:
            import warnings

            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                from agentplatform import types as ap_types

            model = ap_types.AgentRuntimeConfig(**cfg)
            self.assertEqual(model.min_instances, 0)
            self.assertEqual(model.max_instances, 5)
            self.assertEqual(model.container_concurrency, 8)
            self.assertEqual(model.identity_type, ap_types.IdentityType.AGENT_IDENTITY)

    def test_02_adk_agent_packaging_and_tools(self) -> None:
        src = AGENT_PY.read_text(encoding="utf-8")
        for token in (
            "PreloadMemoryTool",
            "lookup_parcel",
            "check_delay_credit",
            "persist_turn_to_memory",
            "after_agent_callback",
            "gemini-3.8-flash",
            "root_agent",
        ):
            self.assertIn(token, src)

        reqs = REQ_PATH.read_text(encoding="utf-8")
        self.assertIn("google-adk==2.15.1", reqs)
        self.assertIn("google-cloud-agentplatform[adk]==2.10.0", reqs)

        has_adk = (
            importlib.util.find_spec("google") is not None
            and importlib.util.find_spec("google.adk") is not None
        )
        if has_adk:
            from kestrel_dispatch import root_agent
            from kestrel_dispatch.agent import check_delay_credit, lookup_parcel

            self.assertEqual(root_agent.name, "kestrel_dispatch")
            self.assertEqual(root_agent.model, "gemini-3.8-flash")
            self.assertIsNotNone(root_agent.after_agent_callback)
            self.assertEqual(len(root_agent.tools), 3)

            parcel = lookup_parcel("kst-4082")
            self.assertEqual(parcel["status"], "DELAYED")
            self.assertEqual(parcel["delay_hours"], 26)

            credit = check_delay_credit("KST-4082")
            self.assertTrue(credit["eligible"])
            self.assertEqual(credit["credit_usd"], 25.0)
            self.assertTrue(credit["auto_approved"])

            on_time = check_delay_credit("KST-7719")
            self.assertFalse(on_time["eligible"])

    def test_03_scaling_cost_math(self) -> None:
        dev = qda.compute_scaling_cost(cpu=2, memory_gib=4, min_instances=0)
        self.assertEqual(dev["idle_hourly_usd"], 0.0)
        self.assertEqual(dev["idle_monthly_usd"], 0.0)

        prod = qda.compute_scaling_cost(cpu=2, memory_gib=4, min_instances=1)
        self.assertAlmostEqual(prod["idle_hourly_usd"], 0.206, places=4)
        self.assertAlmostEqual(prod["idle_monthly_usd"], 150.38, places=2)

        default_4c = qda.compute_scaling_cost(cpu=4, memory_gib=4, min_instances=1)
        self.assertAlmostEqual(default_4c["idle_hourly_usd"], 0.376, places=4)
        self.assertAlmostEqual(default_4c["idle_monthly_usd"], 274.48, places=2)

        with self.assertRaises(ValueError):
            qda.compute_scaling_cost(cpu=3, memory_gib=4, min_instances=1)

    def test_04_query_script_offline_and_error_classifier(self) -> None:
        term = qda.classify_stream_chunk(
            {"code": 429, "errorCode": "429", "errorMessage": "RESOURCE_EXHAUSTED"}
        )
        self.assertEqual(term[0], "TERMINAL_ERR")

        adk_err = qda.classify_stream_chunk(
            {"author": "kestrel_dispatch", "error_code": "TOOL_FAIL", "error_message": "boom"}
        )
        self.assertEqual(adk_err[0], "ADK_ERR")

        for flag in ("--offline-test", "--cost-report"):
            res = subprocess.run(
                [sys.executable, str(QUERY_PY), flag],
                cwd=str(LAB_DIR),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertTrue(res.stdout.strip())
            for ln in res.stdout.splitlines():
                self.assertLessEqual(
                    len(ln), 76, f"Line > 76 chars in {flag}: {ln!r}"
                )

    def test_05_syntax_and_shell_dry_runs(self) -> None:
        for pyf in (INIT_PY, AGENT_PY, QUERY_PY, Path(__file__)):
            compile(pyf.read_text(encoding="utf-8"), str(pyf), "exec")

        for shf in (DEPLOY_SH, CLEANUP_SH):
            chk = subprocess.run(["bash", "-n", str(shf)], capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, f"bash -n failed: {shf}: {chk.stderr}")

        dr = subprocess.run(
            ["bash", str(DEPLOY_SH), "--step", "all", "--dry-run"],
            cwd=str(LAB_DIR),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("AGENT_IDENTITY", dr.stdout)
        self.assertIn("Memory recall check: PASS", dr.stdout)
        self.assertIn("$150.38", dr.stdout)
        for ln in dr.stdout.splitlines():
            self.assertLessEqual(len(ln), 76, f"deploy dry-run line > 76 chars: {ln!r}")

        cl = subprocess.run(
            ["bash", str(CLEANUP_SH), "--dry-run"],
            cwd=str(LAB_DIR),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("?force=true", cl.stdout)
        self.assertIn("$0.00/hr", cl.stdout)

    def test_06_card_width_and_zero_leaks(self) -> None:
        card_lines = CARD_MD.read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(len(card_lines), 45)
        for idx, ln in enumerate(card_lines, 1):
            self.assertLessEqual(
                len(ln), 76, f"agent-runtime-deploy-card.md:{idx} exceeds 76 chars: {ln!r}"
            )

        forbidden_domain = "kestrel" + "couriers.com"
        leak_patterns = (
            re.compile(re.escape(forbidden_domain), re.I),
            re.compile(r"[\u0590-\u05ff]"),
            re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
        )
        for path in (INIT_PY, AGENT_PY, CFG_PATH, REQ_PATH, QUERY_PY, DEPLOY_SH, CLEANUP_SH, CARD_MD):
            body = path.read_text(encoding="utf-8")
            for pat in leak_patterns:
                self.assertIsNone(
                    pat.search(body), f"Leak/forbidden token {pat.pattern!r} in {path.name}"
                )


if __name__ == "__main__":
    unittest.main()

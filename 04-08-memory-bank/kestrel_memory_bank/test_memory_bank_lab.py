#!/usr/bin/env python3
"""Stdlib unit tests for Lesson 4.8 Kestrel Memory Bank starter assets.

Validates:
  1. Syntax (`py_compile` + `bash -n`) across all scripts.
  2. Strict scope validation (max 5 keys, no '*' wildcards, order-independent)
     and cross-tenant isolation (`cust-4082` vs `cust-9999` returns 0).
  3. Memory extraction + consolidation (SMS-only -> email-only replaces
     contradiction while preserving side-gate drop-off).
  4. `PreloadMemoryTool` vs `LoadMemoryTool` behavior (every-turn automatic
     preload vs model-decided on-demand calls skipping generic FAQ turns).
  5. TTL duration formatting (`30d` -> `2592000s`, `7d` -> `604800s`),
     `default_ttl` vs `granular_ttl` config payloads, and GDPR `purge`
     `force=False` staging vs `force=True` execution.
  6. Crisp `<= 76` char terminal output & decision card width, `cleanup.sh
     --dry-run` safety, and zero forbidden leak tokens.
"""

from __future__ import annotations

import datetime
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
DEMO_PY = LAB_DIR / "kestrel_memory_demo.py"
TTL_PY = LAB_DIR / "configure_memory_ttl.py"
CLEANUP_SH = LAB_DIR / "cleanup.sh"
CARD_MD = LAB_DIR / "memory-bank-decision-card.md"

sys.path.insert(0, str(LAB_DIR))
import configure_memory_ttl as ttl_mod  # noqa: E402
import kestrel_memory_demo as demo_mod  # noqa: E402

FORBIDDEN_TOKENS = (
    "kestrel" + "couriers.com",
    "flash" + "-tt" + "s",
    "sonic" + "-3",
    "bon" + "us",
)
HEBREW_RE = re.compile(r"[\u0590-\u05FF]")


class KestrelMemoryBankLabTests(unittest.TestCase):
    def test_python_and_shell_syntax(self) -> None:
        for py in (DEMO_PY, TTL_PY, Path(__file__)):
            res = subprocess.run(
                [sys.executable, "-m", "py_compile", str(py)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"py_compile failed: {res.stderr}")
        chk = subprocess.run(
            ["bash", "-n", str(CLEANUP_SH)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(chk.returncode, 0, f"bash -n failed: {chk.stderr}")

    def test_scope_validation_and_isolation(self) -> None:
        # Order-independent exact match
        s_a = {"app_name": "kestrel_dispatch", "user_id": "cust-4082"}
        s_b = {"user_id": "cust-4082", "app_name": "kestrel_dispatch"}
        self.assertEqual(demo_mod.scope_key(s_a), demo_mod.scope_key(s_b))

        # Reject wildcards and > 5 keys
        with self.assertRaises(ValueError):
            demo_mod.validate_scope({"user_id": "cust-*"})
        with self.assertRaises(ValueError):
            demo_mod.validate_scope({f"k{i}": f"v{i}" for i in range(6)})

        # Cross-tenant isolation: cust-9999 sees 0 memories from cust-4082
        mb = demo_mod.OfflineMemoryBankHarness()
        mb.generate_from_text(scope=s_a, text=demo_mod.SESSION_1_PROMPT)
        self.assertEqual(len(mb.list_scope(s_a)), 2)

        other_user = {"app_name": "kestrel_dispatch", "user_id": "cust-9999"}
        other_app = {"app_name": "other_app", "user_id": "cust-4082"}
        self.assertEqual(mb.retrieve(scope=other_user, query="SMS side-gate"), [])
        self.assertEqual(mb.retrieve(scope=other_app, query="SMS side-gate"), [])

    def test_consolidation_replaces_contradiction(self) -> None:
        mb = demo_mod.OfflineMemoryBankHarness()
        scope = {"app_name": "kestrel_dispatch", "user_id": "cust-4082"}
        a1 = mb.generate_from_text(scope=scope, text=demo_mod.SESSION_1_PROMPT)
        self.assertEqual([a["action"] for a in a1], ["CREATED", "CREATED"])

        a2 = mb.generate_from_text(scope=scope, text=demo_mod.CONSOLIDATE_PROMPT)
        self.assertEqual(a2[0]["action"], "UPDATED")
        facts = [r.fact for r in mb.list_scope(scope)]
        self.assertEqual(len(facts), 2)
        self.assertTrue(any("email-only" in f.lower() for f in facts))
        self.assertFalse(any("sms-only" in f.lower() for f in facts))
        self.assertTrue(any("side-gate" in f.lower() for f in facts))

    def test_preload_vs_load_and_dry_run_output_width(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "demo.json"
            res = subprocess.run(
                [
                    sys.executable,
                    str(DEMO_PY),
                    "--dry-run",
                    "--step",
                    "all",
                    "--json-out",
                    str(out_json),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            for line in res.stdout.splitlines():
                self.assertLessEqual(len(line), 76, f"Line > 76 chars: {line!r}")

            data = json.loads(out_json.read_text(encoding="utf-8"))
            cmp_data = data["steps"]["session2_compare"]
            self.assertEqual(cmp_data["preload"]["model_tool_calls"], 0)
            self.assertGreaterEqual(cmp_data["preload"]["retrieved_count"], 2)
            self.assertEqual(cmp_data["load"]["delivery_turn_tool_calls"], 1)
            self.assertEqual(cmp_data["load"]["faq_turn_tool_calls"], 0)
            self.assertTrue(data["steps"]["isolation"]["isolated"])

    def test_ttl_formatting_and_configs(self) -> None:
        self.assertEqual(ttl_mod.format_ttl_seconds(7), "604800s")
        self.assertEqual(ttl_mod.format_ttl_seconds(30), "2592000s")
        self.assertEqual(ttl_mod.format_ttl_seconds(365), "31536000s")
        with self.assertRaises(ValueError):
            ttl_mod.format_ttl_seconds(0)

        fixed_now = datetime.datetime(2026, 11, 26, 12, 0, 0, tzinfo=datetime.timezone.utc)
        exp = ttl_mod.compute_expire_time_utc(7, now=fixed_now)
        self.assertEqual(exp.strftime("%Y-%m-%dT%H:%M:%SZ"), "2026-12-03T12:00:00Z")

        default_cfg = ttl_mod.build_memory_bank_config(
            project="kestrel-paa-lab", location="us-central1", granular=False
        )
        self.assertEqual(default_cfg["ttl_config"]["default_ttl"], "2592000s")
        self.assertEqual(
            default_cfg["ttl_config"]["memory_revision_default_ttl"], "2592000s"
        )

        gran_cfg = ttl_mod.build_memory_bank_config(
            project="kestrel-paa-lab", location="us-central1", granular=True
        )
        self.assertEqual(gran_cfg["ttl_config"]["granular_ttl"]["create_ttl"], "604800s")
        self.assertEqual(
            gran_cfg["ttl_config"]["granular_ttl"]["generate_created_ttl"], "2592000s"
        )

    def test_purge_staging_vs_force_cli(self) -> None:
        f_expr = ttl_mod.build_purge_filter("cust-4082", app_name="kestrel_dispatch")
        self.assertEqual(
            f_expr, 'scope.app_name="kestrel_dispatch" AND scope.user_id="cust-4082"'
        )
        with self.assertRaises(ValueError):
            ttl_mod.build_purge_filter("cust-*")

        for extra_args in (
            ["--action", "setup", "--dry-run"],
            ["--action", "setup", "--granular", "--dry-run"],
            ["--action", "incident", "--dry-run"],
            ["--action", "purge", "--user", "cust-4082", "--dry-run"],
            ["--action", "purge", "--user", "cust-4082", "--force", "--dry-run"],
        ):
            res = subprocess.run(
                [sys.executable, str(TTL_PY), *extra_args],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"Failed {extra_args}: {res.stderr}")
            for line in res.stdout.splitlines():
                self.assertLessEqual(len(line), 76, f"Line > 76 chars: {line!r}")

    def test_cleanup_dry_run_and_zero_leaks(self) -> None:
        env = {**__import__("os").environ, "AGENT_ENGINE_ID": "987654321"}
        with tempfile.TemporaryDirectory() as tmp:
            res = subprocess.run(
                [
                    "bash",
                    str(CLEANUP_SH),
                    "--dry-run",
                    "--env-file",
                    str(Path(tmp) / "none.env"),
                ],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
            )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("$0.00/hr", res.stdout)
        self.assertIn("reasoningEngines/987654321", res.stdout)
        for line in res.stdout.splitlines():
            self.assertLessEqual(len(line), 76, f"Cleanup line > 76: {line!r}")

        for asset in (DEMO_PY, TTL_PY, CLEANUP_SH, CARD_MD):
            raw = asset.read_text(encoding="utf-8")
            low = raw.lower()
            for bad in FORBIDDEN_TOKENS:
                self.assertNotIn(bad, low, f"Forbidden token {bad!r} in {asset.name}")
            self.assertIsNone(HEBREW_RE.search(raw), f"Hebrew found in {asset.name}")

        for idx, line in enumerate(CARD_MD.read_text(encoding="utf-8").splitlines(), 1):
            self.assertLessEqual(
                len(line), 76, f"Decision card line {idx} > 76 chars: {line!r}"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)

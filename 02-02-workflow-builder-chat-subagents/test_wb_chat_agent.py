#!/usr/bin/env python3
"""Unit tests for Lesson L2.2 Kestrel Workflow Builder workbench.

Runs cleanly under both stdlib `unittest` and `uv run --with pytest`.
"""

from __future__ import annotations

import copy
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import wb_limits_validator as wb  # noqa: E402

WORKBENCH_FILES = (
    "kestrel_refund_desk_blueprint.json",
    "wb_limits_validator.py",
    "wb-chat-limits-card.md",
    "cleanup.sh",
    "test_wb_chat_agent.py",
)

HEBREW_RE = re.compile(r"[\u0590-\u05FF]")
LEAK_PATTERNS = (
    re.compile("billing." + "cloud.google.com", re.IGNORECASE),
    re.compile("console.cloud.google.com/" + "billing", re.IGNORECASE),
    re.compile(r"AIza[0-9A-Za-z\-_]{35}"),
)


class TestWorkflowBuilderChatAgent(unittest.TestCase):
    def setUp(self) -> None:
        self.bp = wb.load_blueprint()

    def test_blueprint_schema_and_kestrel_agents(self) -> None:
        root = self.bp["root_agent"]
        self.assertEqual(root["id"], "kestrel_refund_desk")
        self.assertEqual(root["depth"], 0)
        self.assertEqual(root["execution_mode"], "sequential")
        sub_ids = [s["id"] for s in root["sub_agents"]]
        self.assertEqual(sub_ids, ["policy_checker", "carrier_sla_advisor"])
        for sub in root["sub_agents"]:
            self.assertEqual(sub["depth"], 1)
            self.assertEqual(sub["sub_agents"], [])
        sop = root["knowledge_uploads"][0]
        self.assertEqual(sop["tokens"], 42_000)
        self.assertLessEqual(sop["tokens"], wb.MAX_KNOWLEDGE_TOKENS)
        self.assertTrue(root["connected_data_stores"][0]["acl_enabled"])

    def test_valid_depth_1_kestrel_passes(self) -> None:
        res = wb.validate_chat_agent(self.bp["root_agent"])
        self.assertEqual(res["status"], "PASS")
        self.assertEqual(res["codes"], [])
        self.assertEqual(res["metrics"]["max_depth"], 1)
        self.assertEqual(res["metrics"]["direct_subagents"], 2)
        self.assertEqual(res["metrics"]["knowledge_tokens"], 42_000)

    def test_depth_2_nested_subagent_fails(self) -> None:
        root_d2 = copy.deepcopy(self.bp["root_agent"])
        nested = self.bp["stress_scenarios"]["nested_depth_2"]
        for sub in root_d2["sub_agents"]:
            if sub["id"] == nested["child_under"]:
                sub["sub_agents"].append(nested["nested_sub_agent"])
        res = wb.validate_chat_agent(root_d2)
        self.assertEqual(res["status"], "FAIL")
        self.assertIn("EXCEEDS_SUBAGENT_DEPTH_1", res["codes"])
        self.assertIn("CX Agent Studio", res["recommendation"])
        self.assertIn("ADK", res["recommendation"])

    def test_parallel_and_count_limits_fail(self) -> None:
        par = wb.validate_chat_agent(
            self.bp["root_agent"], parallel_branches=2
        )
        self.assertEqual(par["status"], "FAIL")
        self.assertIn("SEQUENTIAL_SUBAGENTS_ONLY", par["codes"])
        self.assertIn("ADK", par["recommendation"])

        many = copy.deepcopy(self.bp["root_agent"])
        many["sub_agents"] = [
            {
                "id": f"s_{i}",
                "depth": 1,
                "skills_count": 1,
                "sub_agents": [],
            }
            for i in range(51)
        ]
        res_51 = wb.validate_chat_agent(many)
        self.assertEqual(res_51["status"], "FAIL")
        self.assertIn("EXCEEDS_50_SUBAGENTS", res_51["codes"])

    def test_knowledge_pass_vs_overflow_and_acl_fail(self) -> None:
        ok = wb.validate_knowledge_uploads(
            self.bp["root_agent"]["knowledge_uploads"]
        )
        self.assertEqual(ok["status"], "PASS")
        self.assertEqual(ok["combined_tokens"], 42_000)

        ov = self.bp["stress_scenarios"]["knowledge_overflow_acl"]
        bad = wb.validate_knowledge_uploads(
            ov["files"],
            requires_live_sync=ov["requires_live_sync"],
            requires_source_acls=ov["requires_source_acls"],
            session_and_history_tokens=ov["session_and_history_tokens"],
        )
        self.assertEqual(bad["status"], "FAIL")
        self.assertIn("USE_ENTERPRISE_DATA_STORE", bad["codes"])
        self.assertIn("EXCEEDS_800K_TOKENS", bad["codes"])
        self.assertIn("NO_LIVE_SYNC", bad["codes"])
        self.assertIn("MISSING_SOURCE_ACLS", bad["codes"])

        big_file = wb.validate_knowledge_uploads(
            [{"filename": "huge.pdf", "size_mb": 25.0, "tokens": 50_000}]
        )
        self.assertIn("EXCEEDS_20MB_FILE", big_file["codes"])

        too_many = wb.validate_knowledge_uploads(
            [{"filename": f"f{i}.txt", "size_mb": 0.1, "tokens": 100}
             for i in range(101)]
        )
        self.assertIn("EXCEEDS_100_FILES", too_many["codes"])

    def test_builder_boundary_verdicts(self) -> None:
        v_wb = wb.choose_build_surface(
            {"audience": "internal_employees", "subagent_depth": 1}
        )
        self.assertEqual(v_wb["winner"], "Workflow Builder")

        v_cx_ext = wb.choose_build_surface(
            {"audience": "external_customers", "subagent_depth": 1}
        )
        self.assertEqual(v_cx_ext["winner"], "CX Agent Studio")

        v_cx_flow = wb.choose_build_surface(
            {
                "audience": "internal_employees",
                "needs_pages_and_routes": True,
            }
        )
        self.assertEqual(v_cx_flow["winner"], "CX Agent Studio")

        v_cx_d2 = wb.choose_build_surface(
            {"audience": "internal_employees", "subagent_depth": 2}
        )
        self.assertEqual(v_cx_d2["winner"], "CX Agent Studio")

        v_adk = wb.choose_build_surface(
            {
                "audience": "internal_employees",
                "needs_parallel_fanout": True,
            }
        )
        self.assertEqual(v_adk["winner"], "Custom Code (ADK)")

    def test_cli_steps_and_76_column_widths(self) -> None:
        ok, _ = wb.check_all_layouts(self.bp)
        self.assertTrue(ok)

        for step in (
            "blueprint",
            "limits",
            "knowledge-vs-store",
            "boundary",
            "all",
        ):
            proc = subprocess.run(
                [sys.executable, str(HERE / "wb_limits_validator.py"),
                 "--step", step, "--no-color"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out_lines = proc.stdout.splitlines()
            self.assertGreater(len(out_lines), 5)
            for idx, ln in enumerate(out_lines, start=1):
                clean = wb.strip_ansi(ln)
                msg = f"CLI {step}:{idx} > {wb.MAX_COLS}: {clean!r}"
                self.assertLessEqual(len(clean), wb.MAX_COLS, msg)

        for fname in WORKBENCH_FILES:
            content = (HERE / fname).read_text(encoding="utf-8")
            for idx, ln in enumerate(content.splitlines(), start=1):
                msg = f"{fname}:{idx} > {wb.MAX_COLS} cols ({len(ln)})"
                self.assertLessEqual(len(ln), wb.MAX_COLS, msg)

    def test_cleanup_script_syntax_and_dry_run(self) -> None:
        script = HERE / "cleanup.sh"
        syntax = subprocess.run(
            ["bash", "-n", str(script)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)

        dry = subprocess.run(
            ["bash", str(script), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("$0.00/hr", dry.stdout)
        self.assertIn("PASS", dry.stdout)
        for idx, ln in enumerate(dry.stdout.splitlines(), start=1):
            msg = f"cleanup --dry-run:{idx} > {wb.MAX_COLS}: {ln!r}"
            self.assertLessEqual(len(ln), wb.MAX_COLS, msg)

    def test_zero_leaks_and_zero_hebrew(self) -> None:
        for fname in WORKBENCH_FILES:
            text = (HERE / fname).read_text(encoding="utf-8")
            self.assertIsNone(
                HEBREW_RE.search(text), f"Hebrew found in {fname}"
            )
            for pat in LEAK_PATTERNS:
                self.assertIsNone(
                    pat.search(text),
                    f"Forbidden pattern {pat.pattern!r} in {fname}",
                )


if __name__ == "__main__":
    unittest.main()

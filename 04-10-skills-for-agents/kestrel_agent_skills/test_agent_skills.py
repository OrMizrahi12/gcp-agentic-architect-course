#!/usr/bin/env python3
"""Local stdlib unit tests for Lesson L4.10 Kestrel runtime skills."""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SKILLS_DIR = BASE_DIR / "skills"
KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\Z")
MAX_LINE_LEN = 76
FORBIDDEN_TOKENS = (
    "kestrel" + "couriers.com",
    "aiza" + "sy",
    "sk-" + "ant-",
)

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import inspect_skill_disclosure as isd  # noqa: E402


class TestKestrelAgentSkills(unittest.TestCase):
    """Validate Agent Skills structure, progressive savings, and hygiene."""

    def test_01_valid_agent_skills_layout_and_frontmatter(self) -> None:
        expected = ("kestrel-refund-triage", "kestrel-hazmat-routing")
        for skill_name in expected:
            sdir = SKILLS_DIR / skill_name
            self.assertTrue((sdir / "SKILL.md").is_file())
            parsed = isd.parse_skill_folder_stdlib(sdir)
            self.assertEqual(parsed["name"], skill_name)
            self.assertLessEqual(len(parsed["name"]), 64)
            self.assertRegex(parsed["name"], KEBAB_RE)
            self.assertTrue(10 <= len(parsed["description"]) <= 1024)
            self.assertGreater(len(parsed["instructions"]), 400)

        ref_file = (
            SKILLS_DIR
            / "kestrel-refund-triage"
            / "references"
            / "sla-exceptions.md"
        )
        self.assertTrue(ref_file.is_file())
        ref_text = ref_file.read_text(encoding="utf-8")
        for code in ("EX-HUB-04", "EX-WTH-01", "EX-CST-02", "EX-PEK-03"):
            self.assertIn(code, ref_text)

    def test_02_progressive_disclosure_token_savings(self) -> None:
        m = isd.collect_level_metrics(SKILLS_DIR)
        self.assertEqual(m["skill_count"], 2)
        self.assertGreater(m["saved_turn1_pct"], 80.0)
        self.assertGreater(m["saved_refund_pct"], 25.0)
        self.assertLess(m["l1_xml_chars"], m["monolithic_chars"] * 0.20)
        self.assertLess(m["refund_turn_chars"], m["monolithic_chars"])

    def test_03_offline_inspect_cli_and_line_width(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(BASE_DIR / "inspect_skill_disclosure.py"),
                "--inspect-levels",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PROGRESSIVE DISCLOSURE", proc.stdout)
        self.assertIn("kestrel-refund-triage", proc.stdout)
        self.assertIn("kestrel-hazmat-routing", proc.stdout)
        self.assertIn("UNLOADED", proc.stdout)
        for idx, line in enumerate(proc.stdout.splitlines(), start=1):
            self.assertLessEqual(
                len(line),
                MAX_LINE_LEN,
                f"Output line {idx} exceeds {MAX_LINE_LEN} chars: {line!r}",
            )

    def test_04_py_compile_and_bash_syntax(self) -> None:
        py_files = (
            BASE_DIR / "kestrel_skill_agent" / "__init__.py",
            BASE_DIR / "kestrel_skill_agent" / "agent.py",
            BASE_DIR / "inspect_skill_disclosure.py",
            BASE_DIR / "test_agent_skills.py",
        )
        for path in py_files:
            res = subprocess.run(
                [sys.executable, "-m", "py_compile", str(path)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

        sh = subprocess.run(
            ["bash", "-n", str(BASE_DIR / "cleanup.sh")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(sh.returncode, 0, sh.stderr)

    def test_05_line_width_and_zero_leak_hygiene(self) -> None:
        checked = [
            BASE_DIR / "kestrel_skill_agent" / "__init__.py",
            BASE_DIR / "kestrel_skill_agent" / "agent.py",
            BASE_DIR / "inspect_skill_disclosure.py",
            BASE_DIR / "test_agent_skills.py",
            BASE_DIR / "runtime-skills-and-agents-cli-card.md",
            BASE_DIR / ".env.example",
            BASE_DIR / "cleanup.sh",
            SKILLS_DIR / "kestrel-refund-triage" / "SKILL.md",
            SKILLS_DIR
            / "kestrel-refund-triage"
            / "references"
            / "sla-exceptions.md",
            SKILLS_DIR / "kestrel-hazmat-routing" / "SKILL.md",
        ]
        for path in checked:
            text = path.read_text(encoding="utf-8")
            for bad in FORBIDDEN_TOKENS:
                self.assertNotIn(bad, text.lower(), f"Leak in {path}")
            for lineno, line in enumerate(text.splitlines(), start=1):
                self.assertLessEqual(
                    len(line),
                    MAX_LINE_LEN,
                    f"{path.name}:{lineno} > {MAX_LINE_LEN} ch: {line!r}",
                )

    def test_06_live_adk_skill_toolset_when_installed(self) -> None:
        try:
            import google.adk  # noqa: F401
        except ImportError:
            self.skipTest("google-adk not installed in this Python env")

        from kestrel_skill_agent.agent import (
            dispatch_skills,
            lookup_parcel,
            root_agent,
        )

        parcel = lookup_parcel("KC-88412")
        self.assertEqual(parcel["cause"], "hub_sorting_failure")
        self.assertEqual(parcel["shipping_fee_usd"], 42.00)
        self.assertEqual(lookup_parcel("KC-00000")["status"], "not_found")
        self.assertEqual(len(dispatch_skills.skills), 2)
        self.assertEqual(root_agent.name, "kestrel_dispatch_skills")


if __name__ == "__main__":
    unittest.main()

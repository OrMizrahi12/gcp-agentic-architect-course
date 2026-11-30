"""Unit tests for Lesson 3.7 permission precedence, schema validation, and cleanup safety."""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

import verify_precedence as vp

KIT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = KIT_DIR / "settings.sandbox.json"
CLEANUP_PATH = KIT_DIR / "cleanup.sh"


class TestPermissionPrecedence(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        cls.perms = cls.config["permissions"]

    def test_settings_schema_validation_passes(self) -> None:
        vp.validate_settings(self.config)
        self.assertTrue(self.config["enableTerminalSandbox"])
        self.assertEqual(self.config["toolPermission"], "proceed-in-sandbox")
        self.assertFalse(self.config["allowNonWorkspaceAccess"])
        self.assertEqual(self.config["agentMode"], "")

    def test_invalid_rule_syntax_is_rejected(self) -> None:
        bad = {"permissions": {"allow": ["invalid_action(foo)"]}}
        with self.assertRaises(ValueError):
            vp.validate_settings(bad)

    def test_all_six_kestrel_verdicts(self) -> None:
        expected = [
            ("command", "git status", "ALLOW"),
            ("command", "git push origin main", "ASK"),
            ("command", "git push --force origin main", "DENY"),
            ("command", "git log $(whoami)", "ASK"),
            ("write_file", ".env", "DENY"),
            ("mcp", "kestrel-db/drop_table", "DENY"),
        ]
        for action, target, want in expected:
            res = vp.evaluate_request(self.perms, action, target)
            self.assertEqual(res["verdict"], want, f"{action}({target}) -> {res}")

    def test_regex_token_command_allow(self) -> None:
        self.assertEqual(
            vp.evaluate_request(self.perms, "command", "python3 -m pytest -q")["verdict"],
            "ALLOW",
        )
        self.assertEqual(
            vp.evaluate_request(self.perms, "command", "python3 -m unittest")["verdict"],
            "ALLOW",
        )

    def test_implicit_write_allows_read_and_deny_read_blocks_write(self) -> None:
        perms = {"allow": ["write_file(src/)"], "ask": [], "deny": ["read_file(.env)"]}
        read_src = vp.evaluate_request(perms, "read_file", "src/tracking_service.py")
        self.assertEqual(read_src["verdict"], "ALLOW")
        self.assertTrue(any("implicit" in n for n in read_src["notes"]))

        write_env = vp.evaluate_request(perms, "write_file", ".env")
        self.assertEqual(write_env["verdict"], "DENY")
        self.assertTrue(any("implicit" in n for n in write_env["notes"]))

    def test_shell_exact_match_guardrails(self) -> None:
        for dangerous in (
            "git log $(id)",
            "git status `whoami`",
            "git diff <(cat .env)",
            "git -c core.pager=sh log",
            "tar --to-command=sh -xf a.tar",
        ):
            self.assertTrue(vp.requires_exact_command_match(dangerous), dangerous)

    def test_domain_and_mcp_matching(self) -> None:
        self.assertEqual(
            vp.evaluate_request(self.perms, "read_url", "docs.cloud.google.com")["verdict"],
            "ALLOW",
        )
        self.assertEqual(
            vp.evaluate_request(self.perms, "read_url", "example.com")["verdict"],
            "ASK",
        )
        self.assertEqual(
            vp.evaluate_request(self.perms, "mcp", "kestrel-docs/search")["verdict"],
            "ALLOW",
        )
        self.assertEqual(
            vp.evaluate_request(self.perms, "mcp", "kestrel-db/query")["verdict"],
            "ASK",
        )

    def test_cleanup_script_syntax_and_dry_run(self) -> None:
        syntax = subprocess.run(["bash", "-n", str(CLEANUP_PATH)], capture_output=True, text=True)
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        dry = subprocess.run(["bash", str(CLEANUP_PATH), "--dry-run"], capture_output=True, text=True)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("$0.00/hr", dry.stdout)


if __name__ == "__main__":
    unittest.main()

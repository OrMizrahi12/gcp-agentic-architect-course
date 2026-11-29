#!/usr/bin/env python3
"""Unit tests for verify_vertex_claude_env.py (stdlib unittest, zero network)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from verify_vertex_claude_env import parse_env_file, validate_environment


class VerifyVertexClaudeEnvTests(unittest.TestCase):
    def _base_google_managed(self) -> dict[str, str]:
        return {
            "CLAUDE_CODE_USE_VERTEX": "1",
            "ANTHROPIC_VERTEX_PROJECT_ID": "kestrel-paa-lab",
            "CLOUD_ML_REGION": "global",
            "ANTHROPIC_MODEL": "claude-sonnet-5-5",
            "ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-sonnet-5-5",
            "ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-opus-5-5",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-haiku-5-5",
        }

    def test_valid_google_managed_env(self) -> None:
        res = validate_environment(self._base_google_managed(), check_adc_files=False)
        self.assertTrue(res.ok, res.errors)
        self.assertEqual(res.offering, "google-managed")
        self.assertEqual(res.warnings, [])

    def test_example_env_file_passes_preflight(self) -> None:
        env_file = Path(__file__).parent / "vertex-claude.env.example"
        parsed = parse_env_file(env_file)
        res = validate_environment(parsed, check_adc_files=False)
        self.assertTrue(res.ok, res.errors)
        self.assertEqual(res.warnings, [])

    def test_single_region_rejects_claude_5_5_models(self) -> None:
        env = self._base_google_managed()
        env["CLOUD_ML_REGION"] = "us-east5"
        res = validate_environment(env, check_adc_files=False)
        self.assertFalse(res.ok)
        self.assertTrue(any("NOT served on single-region" in e for e in res.errors))

    def test_single_region_accepts_pre_4_6_vertex_id(self) -> None:
        env = {
            "CLAUDE_CODE_USE_VERTEX": "1",
            "ANTHROPIC_VERTEX_PROJECT_ID": "kestrel-paa-lab",
            "CLOUD_ML_REGION": "us-east5",
            "ANTHROPIC_MODEL": "claude-sonnet-4-6",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-haiku-4-5@20251001",
        }
        res = validate_environment(env, check_adc_files=False)
        self.assertTrue(res.ok, res.errors)

    def test_shutdown_sonnet_4_5_flagged(self) -> None:
        env = self._base_google_managed()
        env["ANTHROPIC_DEFAULT_SONNET_MODEL"] = "claude-sonnet-4-5@20250929"
        res = validate_environment(env, check_adc_files=False)
        self.assertFalse(res.ok)
        self.assertTrue(any("2026-11-30" in e for e in res.errors))

    def test_hyphen_vs_at_date_mismatch_rejected(self) -> None:
        env = self._base_google_managed()
        env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = "claude-haiku-4-5-20251001"
        res = validate_environment(env, check_adc_files=False)
        self.assertFalse(res.ok)
        self.assertTrue(any("require '@'" in e for e in res.errors))

    def test_deprecated_small_fast_warns(self) -> None:
        env = self._base_google_managed()
        env["ANTHROPIC_SMALL_FAST_MODEL"] = "claude-haiku-5-5"
        res = validate_environment(env, check_adc_files=False)
        self.assertTrue(res.ok)
        self.assertTrue(any("deprecated" in w.lower() for w in res.warnings))

    def test_valid_anthropic_managed_env(self) -> None:
        env = {
            "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD": "1",
            "ANTHROPIC_GOOGLE_CLOUD_PROJECT": "kestrel-paa-lab",
            "ANTHROPIC_GOOGLE_CLOUD_WORKSPACE_ID": "wrkspc_kestrelprod01",
            "ANTHROPIC_MODEL": "claude-sonnet-5-5",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-haiku-4-5-20251001",
        }
        res = validate_environment(env, check_adc_files=False)
        self.assertTrue(res.ok, res.errors)
        self.assertEqual(res.offering, "anthropic-managed")

    def test_adc_file_check_with_temp_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            res_missing = validate_environment(
                self._base_google_managed(), check_adc_files=True, home=home
            )
            self.assertFalse(res_missing.ok)
            adc = home / ".config" / "gcloud" / "application_default_credentials.json"
            adc.parent.mkdir(parents=True)
            adc.write_text("{}", encoding="utf-8")
            res_ok = validate_environment(
                self._base_google_managed(), check_adc_files=True, home=home
            )
            self.assertTrue(res_ok.ok, res_ok.errors)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Unit tests for Kestrel Dispatch SDP + Model Armor starter pack.

Passes under both stdlib `python3 -m unittest` and `uv run --with pytest`.
"""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import sdp_lab  # noqa: E402

FORBIDDEN_LEAK_RE = re.compile(
    r"kestrelcouriers\.com|begin private key|"
    r"console\.cloud\.google\.com/billing|[\u0590-\u05ff]",
    re.IGNORECASE,
)


class TestKestrelSdpPack(unittest.TestCase):
    def test_json_specs_valid_and_consistent(self) -> None:
        in_spec = sdp_lab.load_json(sdp_lab.INSPECT_JSON)
        de_spec = sdp_lab.load_json(sdp_lab.DEID_JSON)
        ma_spec = sdp_lab.load_json(sdp_lab.MA_JSON)

        icfg = in_spec["inspectTemplate"]["inspectConfig"]
        self.assertEqual(icfg["minLikelihood"], "LIKELY")
        in_types, de_types = sdp_lab.template_infotypes(in_spec, de_spec)
        for req in (
            "EMAIL_ADDRESS",
            "PHONE_NUMBER",
            "CREDIT_CARD_NUMBER",
            "US_SOCIAL_SECURITY_NUMBER",
            "KESTREL_INTERNAL_TOKEN",
            "KESTREL_RECIPIENT_ID",
        ):
            self.assertIn(req, in_types)
        # Model Armor intersection rule: deid infoTypes <= inspect infoTypes
        self.assertTrue(de_types.issubset(in_types))

        adv = ma_spec["filterConfig"]["sdpSettings"]["advancedConfig"]
        self.assertIn("/locations/us-central1/", adv["inspectTemplate"])
        self.assertIn("/locations/us-central1/", adv["deidentifyTemplate"])

    def test_inspect_catches_all_pii_and_custom_token_with_exclusion(
        self,
    ) -> None:
        in_spec = sdp_lab.load_json(sdp_lab.INSPECT_JSON)
        findings, excluded = sdp_lab.inspect_text(
            sdp_lab.SAMPLE_TICKET, in_spec
        )
        found_types = {f.info_type for f in findings}
        expected = {
            "EMAIL_ADDRESS",
            "PHONE_NUMBER",
            "CREDIT_CARD_NUMBER",
            "US_SOCIAL_SECURITY_NUMBER",
            "KESTREL_INTERNAL_TOKEN",
            "KESTREL_RECIPIENT_ID",
        }
        self.assertEqual(found_types, expected)
        self.assertEqual(
            [e.quote for e in excluded], ["support@example.org"]
        )

    def test_deidentify_preserves_last_4_and_replaces_ssn(self) -> None:
        in_spec = sdp_lab.load_json(sdp_lab.INSPECT_JSON)
        de_spec = sdp_lab.load_json(sdp_lab.DEID_JSON)
        scrubbed, _ = sdp_lab.deidentify_text(
            sdp_lab.SAMPLE_TICKET, in_spec, de_spec
        )
        self.assertIn("************4242", scrubbed)
        self.assertNotIn("4111-1111-1111-4242", scrubbed)
        self.assertIn("[US_SOCIAL_SECURITY_NUMBER]", scrubbed)
        self.assertNotIn("123-45-6789", scrubbed)
        self.assertIn("[EMAIL_ADDRESS]", scrubbed)
        self.assertNotIn("alice.patel@example.com", scrubbed)
        self.assertIn("[PHONE_NUMBER]", scrubbed)
        self.assertIn("[KESTREL_INTERNAL_TOKEN]", scrubbed)
        self.assertIn("KESTREL_RECIPIENT_TOKEN(", scrubbed)
        # Excluded Kestrel desk address stays intact.
        self.assertIn("support@example.org", scrubbed)

    def test_deterministic_surrogate_and_reidentify(self) -> None:
        tok1 = sdp_lab.crypto_deterministic_tokenize(
            "alice.patel@example.com", "EMAIL_TOKEN"
        )
        tok2 = sdp_lab.crypto_deterministic_tokenize(
            "alice.patel@example.com", "EMAIL_TOKEN"
        )
        self.assertEqual(tok1, tok2)
        self.assertNotIn("alice.patel", tok1)
        self.assertTrue(tok1.startswith("EMAIL_TOKEN("))

        restored = sdp_lab.crypto_deterministic_reidentify(
            tok1, sdp_lab.DEMO_KMS_KEY
        )
        self.assertEqual(restored, "alice.patel@example.com")

        with self.assertRaises(PermissionError):
            sdp_lab.crypto_deterministic_reidentify(tok1, sdp_lab.WRONG_KEY)

    def test_region_mismatch_rejected_and_same_region_passes(self) -> None:
        ma_spec = sdp_lab.load_json(sdp_lab.MA_JSON)
        adv = ma_spec["filterConfig"]["sdpSettings"]["advancedConfig"]
        ok, msg = sdp_lab.check_model_armor_region(
            "us-central1", adv["inspectTemplate"], adv["deidentifyTemplate"]
        )
        self.assertTrue(ok)
        self.assertIn("PASS", msg)

        bad_in = adv["inspectTemplate"].replace("us-central1", "us-east1")
        ok_bad, msg_bad = sdp_lab.check_model_armor_region(
            "us-central1", bad_in, adv["deidentifyTemplate"]
        )
        self.assertFalse(ok_bad)
        self.assertIn("ERROR: REGION_MISMATCH", msg_bad)

    def test_shell_scripts_syntax_and_dry_run(self) -> None:
        for script_name in ("setup_sdp.sh", "cleanup.sh"):
            path = LAB_DIR / script_name
            chk = subprocess.run(
                ["bash", "-n", str(path)], capture_output=True, text=True
            )
            self.assertEqual(chk.returncode, 0, msg=chk.stderr)
            dry = subprocess.run(
                ["bash", str(path), "--dry-run"],
                cwd=str(LAB_DIR),
                capture_output=True,
                text=True,
            )
            self.assertEqual(dry.returncode, 0, msg=dry.stderr)
            self.assertIn("[dry-run]", dry.stdout)

    def test_cli_outputs_bounds_and_card_width_and_clean_hygiene(
        self,
    ) -> None:
        for step in (
            "hero",
            "inspect",
            "deid",
            "token",
            "model-armor",
            "traps",
        ):
            out = sdp_lab.run_step(step)
            lines = out.splitlines()
            self.assertLessEqual(
                len(lines), 24, msg=f"{step} exceeds 24 rows ({len(lines)})"
            )
            for idx, ln in enumerate(lines, 1):
                self.assertLessEqual(
                    len(ln),
                    76,
                    msg=f"{step} L{idx} > 76 cols ({len(ln)}): {ln!r}",
                )

        all_out = sdp_lab.run_step("all")
        for idx, ln in enumerate(all_out.splitlines(), 1):
            self.assertLessEqual(
                len(ln), 76, msg=f"all L{idx} > 76 cols ({len(ln)}): {ln!r}"
            )

        for path in sorted(LAB_DIR.iterdir()):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            if path.name != "README.md":
                for idx, ln in enumerate(text.splitlines(), 1):
                    self.assertLessEqual(
                        len(ln),
                        76,
                        msg=f"{path.name}:L{idx} > 76 cols ({len(ln)}): "
                        f"{ln!r}",
                    )
            if path.name != "test_sdp_lab.py":
                self.assertIsNone(
                    FORBIDDEN_LEAK_RE.search(text),
                    msg=f"Disallowed pattern found in {path.name}",
                )


if __name__ == "__main__":
    unittest.main()

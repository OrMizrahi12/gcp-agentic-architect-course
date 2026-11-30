#!/usr/bin/env python3
"""Standalone zero-dependency unit tests for Lesson 2.6 Kestrel prompt assets and CoT logic."""
from __future__ import annotations

import pathlib
import unittest

import validate_kestrel_prompts as vkp


KIT_DIR = pathlib.Path(__file__).resolve().parent


class TestKestrelPromptAssets(unittest.TestCase):
    def test_all_four_prompt_files_pass_validation(self) -> None:
        reports = vkp.validate_kit_dir(KIT_DIR)
        self.assertEqual(len(reports), 4)
        for rep in reports:
            self.assertTrue(rep.ok, f"{rep.name} failed validation: {rep.errors}")

    def test_global_instructions_rejects_tool_references(self) -> None:
        bad = (KIT_DIR / "01_global_instructions.txt").read_text(encoding="utf-8") + "\nUse {@TOOL: lookup_parcel}."
        rep = vkp.validate_global_instructions(bad)
        self.assertFalse(rep.ok)
        self.assertTrue(any("{@TOOL:" in e for e in rep.errors))

    def test_router_rejects_unbalanced_xml_tags(self) -> None:
        bad = (KIT_DIR / "02_structured_agent_instructions.txt").read_text(encoding="utf-8").replace("</taskflow>", "")
        rep = vkp.validate_router_instructions(bad)
        self.assertFalse(rep.ok)
        self.assertTrue(any("Unbalanced <taskflow>" in e for e in rep.errors))

    def test_few_shot_rejects_example_sprawl_and_live_id_leak(self) -> None:
        base = (KIT_DIR / "03_few_shot_examples.txt").read_text(encoding="utf-8")
        # Live simulator ID overlap
        bad_id = base.replace("KSL-4105", "KSL-3099")
        rep_id = vkp.validate_few_shot_examples(bad_id)
        self.assertFalse(rep_id.ok)
        self.assertTrue(any("KSL-3099" in e for e in rep_id.errors))

        # Excessive count (> 5)
        extra_examples = "\n".join(
            f"Begin example\n[user]\nKSL-600{i}\n[model]\nOK\nEnd example" for i in range(6)
        )
        bad_many = f"<examples>\n```tool_code\n```\n```tool_outputs\n```\n{extra_examples}\n</examples>"
        rep_many = vkp.validate_few_shot_examples(bad_many)
        self.assertFalse(rep_many.ok)
        self.assertTrue(any("Too many inline few-shot examples" in e for e in rep_many.errors))

    def test_cot_rejects_inverted_summary_order(self) -> None:
        cot = (KIT_DIR / "04_cot_planning_instructions.txt").read_text(encoding="utf-8")
        bad = cot.replace(
            '<step name="Step 1 - Check Tracking Status">',
            '<step name="Step 1 - Summarize Cleanly for Active Channel">',
        ).replace(
            '<step name="Step 4 - Summarize Cleanly for Active Channel">',
            '<step name="Step 4 - Check Tracking Status">',
        )
        rep = vkp.validate_cot_instructions(bad)
        self.assertFalse(rep.ok)
        self.assertTrue(any("Incorrect CoT ordering" in e for e in rep.errors))

    def test_cot_rejects_unclosed_jinja_modality_block(self) -> None:
        cot = (KIT_DIR / "04_cot_planning_instructions.txt").read_text(encoding="utf-8")
        bad = cot.replace("{% endif %}", "")
        rep = vkp.validate_cot_instructions(bad)
        self.assertFalse(rep.ok)
        self.assertTrue(any("Jinja" in e for e in rep.errors))


class TestKestrelCoTBehavior(unittest.TestCase):
    def test_test1_ksl3099_declined_without_submit_refund(self) -> None:
        res = vkp.evaluate_parcels_cot(["KSL-3099"], modality="TEXT")
        self.assertEqual(res["tool_calls"], [("lookup_parcel", "KSL-3099")])
        self.assertEqual(res["outcomes"][0]["action"], "declined_ineligible")
        self.assertNotIn("REF-KSL-3099", res["reply"])

    def test_test2_dual_parcel_ksl1042_approved_and_ksl2088_escalated(self) -> None:
        res = vkp.evaluate_parcels_cot(["KSL-1042", "KSL-2088"], modality="TEXT")
        self.assertEqual(
            res["tool_calls"],
            [
                ("lookup_parcel", "KSL-1042"),
                ("lookup_parcel", "KSL-2088"),
                ("submit_refund", "KSL-1042"),
            ],
        )
        self.assertEqual(res["outcomes"][0]["refund_id"], "REF-KSL-1042")
        self.assertEqual(res["outcomes"][1]["action"], "escalated_supervisor")
        self.assertIn("**38.50 USD**", res["reply"])
        self.assertIn("**125.00 USD**", res["reply"])
        self.assertIn("**REF-KSL-1042**", res["reply"])
        self.assertNotIn("$", res["reply"])

    def test_test3_ksl9999_anti_fabrication_refusal(self) -> None:
        res = vkp.evaluate_parcels_cot(["KSL-9999"], modality="TEXT")
        self.assertEqual(res["tool_calls"], [("lookup_parcel", "KSL-9999")])
        self.assertEqual(res["outcomes"][0]["action"], "not_found")
        self.assertIn("double-check", res["reply"].lower())

    def test_voice_modality_omits_markdown_and_bullets(self) -> None:
        res = vkp.evaluate_parcels_cot(["KSL-1042", "KSL-2088"], modality="VOICE")
        self.assertNotIn("**", res["reply"])
        self.assertNotIn("\n- ", res["reply"])
        self.assertIn("REF-KSL-1042", res["reply"])
        self.assertIn("supervisor review", res["reply"])


if __name__ == "__main__":
    unittest.main()

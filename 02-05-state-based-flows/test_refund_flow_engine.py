#!/usr/bin/env python3
"""Zero-dependency unit tests for Lesson 2.5 Kestrel Refund Verification Flow kit."""

from __future__ import annotations

from pathlib import Path
import unittest

from refund_flow_engine import (
    END_SESSION,
    RefundVerificationFlow,
    Route,
    run_cx_agent_studio_handoff,
)

KIT_DIR = Path(__file__).resolve().parent


class TestRefundVerificationFlow(unittest.TestCase):
    def test_happy_path_approved_under_50(self) -> None:
        flow = RefundVerificationFlow()
        t1 = flow.send("Start refund")
        self.assertEqual(t1.active_page, "Collect Order Info")
        self.assertIn("KSL-1042", t1.responses[-1])

        t2 = flow.send("KSL-1042")
        self.assertIn("order amount", t2.responses[-1].lower())

        t3 = flow.send("38.50")
        self.assertIn("reason for the refund", t3.responses[-1].lower())

        t4 = flow.send("late")
        self.assertTrue(t4.session_ended)
        self.assertEqual(t4.active_page, END_SESSION)
        self.assertEqual(t4.session_params["refund_decision"], "approved")
        self.assertEqual(t4.session_params["escalation_required"], "false")
        self.assertTrue(any("REF-KSL-1042" in r for r in t4.responses))

    def test_regex_reprompt_and_over_50_escalation(self) -> None:
        flow = RefundVerificationFlow()
        flow.send("Start refund")

        bad = flow.send("12345")
        self.assertFalse(bad.session_ended)
        self.assertEqual(bad.active_page, "Collect Order Info")
        self.assertIn("phase3:matched:param:tracking_id:sys.no-match-1", bad.execution_steps)
        self.assertIn("KSL followed by four digits", bad.responses[0])

        flow.send("KSL-2088")
        flow.send("125")
        final = flow.send("damaged")
        self.assertTrue(final.session_ended)
        self.assertEqual(final.session_params["refund_decision"], "escalated")
        self.assertEqual(final.session_params["escalation_required"], "true")
        self.assertIn("enter:Escalate to Human", final.execution_steps)

    def test_second_invalid_tracking_escalates_via_no_match_2(self) -> None:
        flow = RefundVerificationFlow()
        flow.send("Start refund")
        flow.send("12345")
        second_bad = flow.send("99999")
        self.assertTrue(second_bad.session_ended)
        self.assertIn("phase3:matched:param:tracking_id:sys.no-match-2", second_bad.execution_steps)
        self.assertEqual(second_bad.session_params["refund_decision"], "escalated")
        self.assertEqual(second_bad.session_params["escalation_required"], "true")

    def test_handler_evaluation_order_page_intent_beats_flow_intent(self) -> None:
        flow = RefundVerificationFlow()
        flow.send("Start refund")
        flow.send("KSL-1042")

        res = flow.send("Cancel this refund")
        self.assertTrue(res.session_ended)
        self.assertEqual(res.active_page, END_SESSION)
        self.assertIn("phase1:matched:page:Collect Order Info:refund.cancel", res.execution_steps)
        self.assertNotIn("phase1:matched:flow:refund.cancel", res.execution_steps)
        self.assertEqual(res.session_params["refund_decision"], "cancelled")
        self.assertEqual(res.session_params["escalation_required"], "false")
        self.assertIn("Nothing was submitted", res.responses[0])

    def test_flow_condition_route_is_start_page_only(self) -> None:
        sentinel_fired: list[str] = []

        def sentinel_cond(s: dict, p: dict) -> bool:
            sentinel_fired.append("evaluated")
            return True

        extra = [
            Route(
                name="flow:sentinel_condition",
                scope="flow",
                condition=sentinel_cond,
                response="Should never run on non-start pages",
            )
        ]
        flow = RefundVerificationFlow(extra_flow_condition_routes=extra)
        flow.send("Start refund")
        # On Start Page, flow:true transitions immediately to Collect Order Info;
        # on Collect Order Info and Verify Eligibility, flow condition routes are out of scope.
        sentinel_fired.clear()
        flow.send("KSL-1042")
        flow.send("38.50")
        flow.send("late")
        self.assertEqual(sentinel_fired, [])

    def test_webhook_timeout_fires_only_without_transition_target(self) -> None:
        # Without transition target: page-level webhook.error.timeout fires and escalates
        flow_ok = RefundVerificationFlow(
            initial_session_params={"tracking_id": "KSL-1042", "order_amount": 38.5},
            simulate_verify_webhook_timeout=True,
            verify_webhook_has_target=False,
        )
        flow_ok.send("Start refund")
        res_ok = flow_ok.send("late")
        self.assertIn("phase3:matched:page:Verify Eligibility:webhook.error.timeout", res_ok.execution_steps)
        self.assertEqual(res_ok.session_params["refund_decision"], "escalated")

        # With transition target on the failing route: webhook error handler does NOT fire
        flow_silent = RefundVerificationFlow(
            initial_session_params={"tracking_id": "KSL-1042", "order_amount": 38.5},
            simulate_verify_webhook_timeout=True,
            verify_webhook_has_target=True,
        )
        flow_silent.send("Start refund")
        res_silent = flow_silent.send("late")
        self.assertIn("webhook_error_swallowed:route_had_target", res_silent.execution_steps)
        self.assertNotIn("phase3:matched:page:Verify Eligibility:webhook.error.timeout", res_silent.execution_steps)

    def test_cx_agent_studio_black_box_handoff_prefill(self) -> None:
        cx_vars = {"tracking_id": "KSL-1042", "order_amount": 38.5}
        updated, history = run_cx_agent_studio_handoff(
            cx_variables=cx_vars,
            user_turns=["It arrived two days late, please refund it", "late"],
        )
        # Turn 1 must pre-fill tracking_id & order_amount and skip straight to refund_reason
        self.assertIn("prefill:tracking_id=KSL-1042", history[0].execution_steps)
        self.assertIn("prefill:order_amount=38.5", history[0].execution_steps)
        self.assertEqual(history[0].execution_steps[-1], "prompt:refund_reason")
        # Turn 2 finishes at END_SESSION and returns mapped outputs
        self.assertTrue(history[-1].session_ended)
        self.assertEqual(updated["refund_reason"], "late")
        self.assertEqual(updated["refund_decision"], "approved")
        self.assertEqual(updated["escalation_required"], "false")

    def test_spec_and_kit_files_present_and_accurate(self) -> None:
        spec = (KIT_DIR / "kestrel_refund_flow_spec.md").read_text(encoding="utf-8")
        self.assertIn("roles/dialogflow.client", spec)
        self.assertIn("@gcp-sa-ces.iam.gserviceaccount.com", spec)
        self.assertIn("KSL-[0-9]{4}", spec)
        self.assertIn('$page.params.status = "FINAL"', spec)
        self.assertIn("END_SESSION", spec)
        self.assertTrue((KIT_DIR / "README.md").is_file())
        self.assertTrue((KIT_DIR / "setup_iam.sh").is_file())
        self.assertTrue((KIT_DIR / "cleanup.sh").is_file())


if __name__ == "__main__":
    unittest.main()

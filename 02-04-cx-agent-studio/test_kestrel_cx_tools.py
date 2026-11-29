#!/usr/bin/env python3
"""Unit tests for Kestrel Couriers CX Agent Studio tools, callback, and kit assets."""
from __future__ import annotations

import pathlib
import types
import unittest
from dataclasses import dataclass, field
from typing import Any

KIT_DIR = pathlib.Path(__file__).resolve().parent


@dataclass
class FakeTool:
    name: str


@dataclass
class FakeToolContext:
    state: dict[str, Any] = field(default_factory=dict)


@dataclass
class FakeCallbackContext:
    variables: dict[str, Any] = field(default_factory=dict)


def _exec_kit_file(filename: str, extra_globals: dict[str, Any] | None = None) -> dict[str, Any]:
    ns: dict[str, Any] = {}
    if extra_globals:
        ns.update(extra_globals)
    code = (KIT_DIR / filename).read_text(encoding="utf-8")
    exec(compile(code, str(KIT_DIR / filename), "exec"), ns)
    return ns


class TestKestrelCxTools(unittest.TestCase):
    def test_lookup_parcel_known_delayed(self) -> None:
        ctx = FakeToolContext()
        ns = _exec_kit_file("04_tool_lookup_parcel.py", {"context": ctx})
        res = ns["lookup_parcel"]("  ksl-1042 ")
        self.assertEqual(res["tracking_id"], "KSL-1042")
        self.assertEqual(res["status"], "delayed")
        self.assertEqual(res["hub"], "Denver Regional Hub")
        self.assertEqual(res["order_amount_usd"], 38.50)
        self.assertTrue(res["refund_eligible"])
        self.assertEqual(ctx.state["tracking_id"], "KSL-1042")
        self.assertEqual(ctx.state["order_amount"], 38.50)

    def test_lookup_parcel_known_damaged_over_cap(self) -> None:
        ctx = FakeToolContext()
        ns = _exec_kit_file("04_tool_lookup_parcel.py", {"context": ctx})
        res = ns["lookup_parcel"]("KSL-2088")
        self.assertEqual(res["status"], "damaged_in_transit")
        self.assertEqual(res["order_amount_usd"], 125.00)
        self.assertEqual(ctx.state["order_amount"], 125.00)

    def test_lookup_parcel_unknown_leaves_state_unchanged(self) -> None:
        ctx = FakeToolContext()
        ns = _exec_kit_file("04_tool_lookup_parcel.py", {"context": ctx})
        res = ns["lookup_parcel"]("KSL-9999")
        self.assertEqual(res["status"], "not_found")
        self.assertEqual(ctx.state, {})

    def test_submit_refund_formats_confirmation(self) -> None:
        ns = _exec_kit_file("05_tool_submit_refund.py")
        res = ns["submit_refund"]("ksl-1042", 38.5, " delayed_delivery ")
        self.assertEqual(res["status"], "approved")
        self.assertEqual(res["refund_id"], "REF-KSL-1042")
        self.assertEqual(res["amount_usd"], 38.50)
        self.assertEqual(res["reason"], "delayed_delivery")
        self.assertIn("$38.50", res["message"])

    def test_callback_allows_under_and_at_fifty_dollar_cap(self) -> None:
        ns = _exec_kit_file(
            "06_callback_refund_cap.py",
            {"Tool": FakeTool, "CallbackContext": FakeCallbackContext},
        )
        cb = ns["before_tool_callback"]
        cb_ctx = FakeCallbackContext(variables={"tracking_id": "KSL-1042", "order_amount": 38.50})
        self.assertIsNone(cb(FakeTool("submit_refund"), {"tracking_id": "KSL-1042", "amount": 38.50}, cb_ctx))
        self.assertIsNone(cb(FakeTool("submit_refund"), {"tracking_id": "KSL-1042", "amount": 50.00}, cb_ctx))

    def test_callback_blocks_over_fifty_dollars(self) -> None:
        ns = _exec_kit_file(
            "06_callback_refund_cap.py",
            {"Tool": FakeTool, "CallbackContext": FakeCallbackContext},
        )
        cb = ns["before_tool_callback"]
        cb_ctx = FakeCallbackContext(variables={"tracking_id": "KSL-2088", "order_amount": 125.00})
        blocked = cb(FakeTool("submit_refund"), {"tracking_id": "KSL-2088", "amount": 125.00}, cb_ctx)
        self.assertIsInstance(blocked, dict)
        self.assertEqual(blocked["status"], "blocked_by_policy")
        self.assertEqual(blocked["tracking_id"], "KSL-2088")
        self.assertEqual(blocked["requested_usd"], 125.00)
        self.assertEqual(blocked["max_self_service_usd"], 50.0)
        self.assertEqual(blocked["escalation_queue"], "kestrel-refund-supervisors")

    def test_callback_falls_back_to_session_variables_and_ignores_other_tools(self) -> None:
        ns = _exec_kit_file(
            "06_callback_refund_cap.py",
            {"Tool": FakeTool, "CallbackContext": FakeCallbackContext},
        )
        cb = ns["before_tool_callback"]
        cb_ctx = FakeCallbackContext(variables={"tracking_id": "KSL-2088", "order_amount": 125.00})
        blocked = cb(FakeTool("submit_refund"), {}, cb_ctx)
        self.assertEqual(blocked["status"], "blocked_by_policy")
        self.assertEqual(blocked["tracking_id"], "KSL-2088")
        self.assertIsNone(cb(FakeTool("lookup_parcel"), {"tracking_id": "KSL-2088"}, cb_ctx))

    def test_instruction_tags_and_openapi_session_context(self) -> None:
        router = (KIT_DIR / "01_instructions_root_router.txt").read_text(encoding="utf-8")
        tracker = (KIT_DIR / "02_instructions_parcel_tracker.txt").read_text(encoding="utf-8")
        refund = (KIT_DIR / "03_instructions_refund_specialist.txt").read_text(encoding="utf-8")
        openapi = (KIT_DIR / "08_kestrel_parcel_openapi.yaml").read_text(encoding="utf-8")

        self.assertIn("{@AGENT: Parcel Tracker}", router)
        self.assertIn("{@AGENT: Refund Specialist}", router)
        self.assertIn("{tracking_id}", router)
        self.assertIn("{@TOOL: lookup_parcel}", tracker)
        self.assertIn("{@TOOL: submit_refund}", refund)
        self.assertIn("blocked_by_policy", refund)
        self.assertIn("x-ces-session-context: $context.session_id", openapi)


if __name__ == "__main__":
    unittest.main()

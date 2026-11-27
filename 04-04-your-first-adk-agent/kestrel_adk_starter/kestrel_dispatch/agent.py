"""Kestrel Couriers Dispatch — your first ADK agent (Lesson 4.4)."""

from __future__ import annotations

from google.adk.agents.llm_agent import Agent

PARCEL_LEDGER: dict[str, dict] = {
    "KC-88412": {
        "hub": "Hub 4 - Chicago",
        "service_tier": "Cold-Chain",
        "status_code": "DELAYED_HUB",
        "delay_hours": 9,
        "base_shipping_usd": 90.0,
        "eta_window": "2026-11-26 18:00 UTC",
    },
    "KC-77204": {
        "hub": "Hub 2 - Newark",
        "service_tier": "Cold-Chain",
        "status_code": "DELAYED_WEATHER",
        "delay_hours": 14,
        "base_shipping_usd": 160.0,
        "eta_window": "2026-11-27 09:00 UTC",
    },
    "KC-90318": {
        "hub": "Hub 1 - Dallas",
        "service_tier": "Standard",
        "status_code": "OUT_FOR_DELIVERY",
        "delay_hours": 0,
        "base_shipping_usd": 28.0,
        "eta_window": "2026-11-26 15:00 UTC",
    },
}

AUTO_APPROVE_CAP_USD = 50.0


def lookup_parcel(tracking_id: str) -> dict:
    """Look up live parcel status, hub, and delay hours by tracking ID.

    Args:
        tracking_id: Kestrel parcel tracking number (format KC-#####).

    Returns:
        Structured dictionary with status ("ok" or "error") and parcel
        fields (tracking_id, status_code, hub, service_tier, delay_hours,
        base_shipping_usd, eta_window) or an error_message if not found.
    """
    norm_id = tracking_id.strip().upper()
    record = PARCEL_LEDGER.get(norm_id)
    if record is None:
        return {
            "status": "error",
            "tracking_id": norm_id,
            "error_message": (
                f"No parcel found for '{norm_id}'. Ask the customer "
                "to verify the tracking ID (format KC-#####)."
            ),
        }
    return {
        "status": "ok",
        "tracking_id": norm_id,
        "status_code": record["status_code"],
        "hub": record["hub"],
        "service_tier": record["service_tier"],
        "delay_hours": record["delay_hours"],
        "base_shipping_usd": record["base_shipping_usd"],
        "eta_window": record["eta_window"],
    }


def check_delay_credit(tracking_id: str, delay_hours: int) -> dict:
    """Evaluate Kestrel delay credit eligibility and approval requirement.

    Cold-Chain parcels delayed 6+ hours qualify for a 50% base shipping
    credit; Standard parcels delayed 24+ hours qualify for 25%. Credits
    above $50.00 require human supervisor approval.

    Args:
        tracking_id: Kestrel parcel tracking number (format KC-#####).
        delay_hours: Non-negative integer delay duration in whole hours.

    Returns:
        Structured dictionary with status ("ok" or "error"), tracking_id,
        delay_hours, eligible, credit_usd, requires_human_approval, and
        policy_note (or error_message if the input is invalid).
    """
    norm_id = tracking_id.strip().upper()
    record = PARCEL_LEDGER.get(norm_id)
    if record is None:
        return {
            "status": "error",
            "tracking_id": norm_id,
            "error_message": (
                f"Cannot compute credit: '{norm_id}' is not in the "
                "Kestrel parcel ledger."
            ),
        }
    if delay_hours < 0:
        return {
            "status": "error",
            "tracking_id": norm_id,
            "error_message": "delay_hours must be zero or positive.",
        }

    tier = record["service_tier"]
    base = float(record["base_shipping_usd"])
    if tier == "Cold-Chain" and delay_hours >= 6:
        eligible = True
        credit_usd = round(base * 0.50, 2)
        policy_note = "Cold-Chain SLA (>=6h delay): 50% shipping credit."
    elif tier == "Standard" and delay_hours >= 24:
        eligible = True
        credit_usd = round(base * 0.25, 2)
        policy_note = "Standard SLA (>=24h delay): 25% shipping credit."
    else:
        eligible = False
        credit_usd = 0.0
        policy_note = f"{tier} SLA threshold not met at {delay_hours}h."

    requires_human_approval = credit_usd > AUTO_APPROVE_CAP_USD
    return {
        "status": "ok",
        "tracking_id": norm_id,
        "delay_hours": delay_hours,
        "eligible": eligible,
        "credit_usd": credit_usd,
        "requires_human_approval": requires_human_approval,
        "policy_note": policy_note,
    }


DISPATCH_INSTRUCTION = """You are Dispatch, Kestrel Couriers' support agent.

Follow these rules on every turn:
1. Always call `lookup_parcel` before stating status, hub, or delay.
2. When a customer asks about a refund or delay credit, call
   `check_delay_credit` using the tracking_id and delay_hours returned
   by `lookup_parcel`.
3. Never invent tracking numbers, hubs, or dollar amounts. If a tool
   returns status "error", relay the error_message clearly and ask the
   customer to verify their tracking ID.
4. When `requires_human_approval` is true, state the exact credit_usd
   and explain that credits above $50.00 require Dispatch supervisor
   approval.
5. Keep replies concise, factual, and grounded in tool output.
"""

root_agent = Agent(
    name="kestrel_dispatch",
    model="gemini-3.8-flash",
    description=(
        "Handles Kestrel Couriers parcel tracking and delay credit "
        "eligibility checks."
    ),
    instruction=DISPATCH_INSTRUCTION,
    tools=[lookup_parcel, check_delay_credit],
)

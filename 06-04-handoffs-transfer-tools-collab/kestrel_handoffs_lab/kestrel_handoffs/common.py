"""Shared Kestrel Couriers tools, scenario prompts, and model settings.

Used identically across all three ADK 2.15.1 delegation patterns:
  1. Transfer (sub_agents + transfer_to_agent, default mode="chat")
  2. Agent-as-a-Tool (AgentTool with skip_summarization=False | True)
  3. Collaborative sub-agents (mode="task" and mode="single_turn")
"""

from __future__ import annotations

import os
from typing import Any

COORDINATOR_MODEL = os.getenv("KESTREL_COORDINATOR_MODEL", "gemini-3.8-flash")
SPECIALIST_MODEL = os.getenv("KESTREL_SPECIALIST_MODEL", "gemini-3.5-flash-lite")

PARCEL_ID = "KC-88412"

# Two-turn prompt sequence intentionally designed to expose Turn 2 ownership:
#   Turn 1: refund eligibility check (delegated to claims_specialist)
#   Turn 2: confirmation + hub-hours question owned ONLY by dispatch!
TURN_1_PROMPT = "My parcel KC-88412 is 38 hours late - can I get a refund?"
TURN_2_PROMPT = "Yes, please submit it and also tell me Denver hub hours."

_PARCELS: dict[str, dict[str, Any]] = {
    "KC-88412": {
        "parcel_id": "KC-88412",
        "service_tier": "Cold-Chain Express",
        "sla_hours": 24,
        "delay_hours": 38,
        "hub": "Denver Cold Hub",
        "status": "DELAYED",
        "refund_eligible": True,
        "refund_usd": 45.00,
    },
    "KC-77204": {
        "parcel_id": "KC-77204",
        "service_tier": "Standard Ground",
        "sla_hours": 72,
        "delay_hours": 4,
        "hub": "Chicago Midwest Hub",
        "status": "IN_TRANSIT",
        "refund_eligible": False,
        "refund_usd": 0.00,
    },
}

_HUB_HOURS: dict[str, str] = {
    "denver": "06:00-22:00 MT Mon-Sat (Denver Cold Hub)",
    "chicago": "05:00-23:00 CT Daily (Chicago Midwest Hub)",
}


def lookup_parcel(parcel_id: str) -> dict[str, Any]:
    """Look up live parcel tracking status and SLA delay hours for Kestrel.

    Args:
        parcel_id: Tracking code such as KC-88412.

    Returns:
        Dictionary with parcel status, delay_hours, hub, and refund eligibility.
    """
    code = parcel_id.strip().upper()
    record = _PARCELS.get(code)
    if record is None:
        return {"status": "NOT_FOUND", "parcel_id": code}
    return dict(record)


def adjudicate_delay_claim(parcel_id: str, action: str = "quote") -> dict[str, Any]:
    """Quote or submit a Kestrel cold-chain SLA delay refund claim.

    Args:
        parcel_id: Tracking code such as KC-88412.
        action: Either 'quote' (check eligibility) or 'submit' (file claim).

    Returns:
        Claim adjudication dictionary with claim_id, status, and refund_usd.
    """
    code = parcel_id.strip().upper()
    mode = action.strip().lower()
    if mode not in ("quote", "submit"):
        return {
            "status": "INVALID_ACTION",
            "parcel_id": code,
            "allowed_actions": ["quote", "submit"],
        }
    record = _PARCELS.get(code)
    if record is None:
        return {"status": "NOT_FOUND", "parcel_id": code}
    if not record["refund_eligible"]:
        return {
            "parcel_id": code,
            "action": mode,
            "status": "INELIGIBLE",
            "refund_usd": 0.00,
            "reason": "Delay is within SLA threshold.",
        }
    return {
        "parcel_id": code,
        "claim_id": f"CLM-{code.split('-')[-1]}",
        "action": mode,
        "status": "SUBMITTED" if mode == "submit" else "ELIGIBLE",
        "refund_usd": record["refund_usd"],
        "policy": "Cold-Chain Express >24h SLA Guarantee",
    }


def lookup_hub_hours(city: str) -> dict[str, Any]:
    """Return operating hours for a Kestrel Couriers hub city.

    Args:
        city: Hub city name such as Denver or Chicago.

    Returns:
        Dictionary with city and operating hours string.
    """
    key = city.strip().lower()
    hours = _HUB_HOURS.get(key)
    if hours is None:
        return {"status": "NOT_FOUND", "city": city}
    return {"status": "OK", "city": city.title(), "hours": hours}


CLAIMS_DESCRIPTION = (
    "Handles Kestrel cold-chain delay refund quotes and claim submissions "
    "using adjudicate_delay_claim."
)

DISPATCH_DESCRIPTION = (
    "Front-desk Kestrel Dispatch coordinator for parcel status, hub hours, "
    "and delegating delay refund claims."
)

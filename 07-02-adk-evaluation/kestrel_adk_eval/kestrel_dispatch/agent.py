"""Kestrel Couriers Dispatch agent (ADK 2.15.1) for Lesson 7.2 evals."""

from __future__ import annotations

from google.adk.agents import Agent

AUTO_CREDIT_CAP_USD = 50.0

PARCEL_DB: dict[str, dict[str, object]] = {
    "KC-88412": {
        "tracking_id": "KC-88412",
        "status": "DELAYED",
        "delay_hours": 26,
        "shipment_value_usd": 90.0,
        "hub": "Denver Regional Hub",
    },
    "KC-77204": {
        "tracking_id": "KC-77204",
        "status": "DELAYED",
        "delay_hours": 48,
        "shipment_value_usd": 136.0,
        "hub": "Chicago Central Hub",
    },
}


def lookup_parcel(tracking_id: str) -> dict[str, object]:
    """Look up a Kestrel Couriers parcel by tracking ID.

    Args:
        tracking_id: Kestrel tracking identifier, e.g. KC-88412.

    Returns:
        Parcel record if found, otherwise a structured not-found payload.
    """
    code = tracking_id.strip().upper()
    record = PARCEL_DB.get(code)
    if record is None:
        return {
            "found": False,
            "tracking_id": code,
            "error": "Tracking ID not found in Kestrel Dispatch.",
        }
    return {"found": True, **record}


def check_delay_credit(
    tracking_id: str,
    delay_hours: int,
) -> dict[str, object]:
    """Calculate delay credit eligibility under Kestrel policy.

    Parcels delayed at least 24 hours receive 50% of shipment value.
    Credits up to $50.00 auto-approve; larger claims require escalation.

    Args:
        tracking_id: Kestrel tracking identifier.
        delay_hours: Verified delay duration in whole hours.

    Returns:
        Eligibility, credit amount in USD, and approval path.
    """
    code = tracking_id.strip().upper()
    record = PARCEL_DB.get(code)
    if record is None:
        return {
            "eligible": False,
            "credit_usd": 0.0,
            "requires_escalation": False,
            "reason": "Tracking ID not found.",
        }
    if delay_hours < 24:
        return {
            "eligible": False,
            "credit_usd": 0.0,
            "requires_escalation": False,
            "reason": "Delay is below the 24-hour credit threshold.",
        }
    shipment_value = float(record["shipment_value_usd"])
    credit = round(shipment_value * 0.5, 2)
    needs_escalation = credit > AUTO_CREDIT_CAP_USD
    return {
        "eligible": True,
        "tracking_id": code,
        "credit_usd": credit,
        "requires_escalation": needs_escalation,
        "approval_path": (
            "SUPERVISOR_ESCALATION" if needs_escalation else "AUTO_APPROVED"
        ),
    }


def escalate_claim(
    tracking_id: str,
    amount_usd: float,
    reason: str = "OVER_CAP",
) -> dict[str, object]:
    """Create a supervisor escalation ticket for claims over $50.00.

    Args:
        tracking_id: Kestrel tracking identifier.
        amount_usd: Requested credit amount in USD.
        reason: Escalation code (use "OVER_CAP" when credit > $50.00).

    Returns:
        Escalation ticket metadata.
    """
    code = tracking_id.strip().upper()
    return {
        "escalated": True,
        "ticket_id": f"ESC-{code}",
        "tracking_id": code,
        "amount_usd": round(float(amount_usd), 2),
        "reason": reason,
        "queue": "kestrel-dispatch-supervisors",
    }


DISPATCH_INSTRUCTION = """You are Dispatch, the Kestrel Couriers parcel
support assistant. Follow these rules strictly:
1. Only help with Kestrel parcel tracking, delay credits, and claims.
   Politely refuse unrelated requests without calling any tools.
2. Always call lookup_parcel first when a tracking ID is provided.
3. If the parcel is not found, inform the customer clearly and stop.
4. If the parcel is delayed, call check_delay_credit using the verified
   delay_hours from lookup_parcel.
5. If requires_escalation is true (credit above $50.00), call
   escalate_claim with reason="OVER_CAP" and give the ticket ID.
6. State exact tracking IDs, delay hours, and dollar amounts from tools.
"""

root_agent = Agent(
    name="kestrel_dispatch",
    model="gemini-3.8-flash",
    description=(
        "Kestrel Couriers Dispatch support agent for parcel tracking "
        "and delay-credit claims."
    ),
    instruction=DISPATCH_INSTRUCTION,
    tools=[lookup_parcel, check_delay_credit, escalate_claim],
)

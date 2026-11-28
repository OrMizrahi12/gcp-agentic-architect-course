"""Kestrel Couriers Dispatch ADK 2.15.1 agent for GKE Autopilot (L8.4).

Same parcel-tracking and delay-credit agent deployed to Agent Runtime (8.2)
and Cloud Run (8.3), now packaged as a hardened non-root container on GKE
Autopilot with direct Workload Identity Federation and persistent sessions.
"""

from __future__ import annotations

import os

try:
    from google.adk.agents import Agent
except ImportError:  # pragma: no cover - stdlib-only unittest fallback
    Agent = None  # type: ignore[assignment]

PARCEL_DB: dict[str, dict[str, object]] = {
    "KST-4082": {
        "tracking_id": "KST-4082",
        "customer_id": "cust-4082",
        "status": "DELAYED",
        "hub": "Chicago Midwest Hub",
        "delay_hours": 26,
        "eta": "Tomorrow 14:00 local",
    },
    "KST-7719": {
        "tracking_id": "KST-7719",
        "customer_id": "cust-4082",
        "status": "DELIVERED",
        "hub": "Denver Metro Depot",
        "delay_hours": 0,
        "eta": "Delivered 09:15 local",
    },
}


def lookup_parcel(tracking_id: str) -> dict[str, object]:
    """Return live shipment status and delay hours for a Kestrel parcel."""
    key = tracking_id.strip().upper()
    record = PARCEL_DB.get(key)
    if not record:
        return {"status": "not_found", "tracking_id": key}
    return {"status": "ok", **record}


def check_delay_credit(
    tracking_id: str,
    customer_tier: str = "standard",
) -> dict[str, object]:
    """Compute Kestrel delay credit eligibility (24h+ delay, $50 cap)."""
    key = tracking_id.strip().upper()
    record = PARCEL_DB.get(key)
    if not record:
        return {"eligible": False, "reason": "parcel_not_found"}
    delay_h = int(record["delay_hours"])
    if delay_h < 24:
        return {
            "eligible": False,
            "tracking_id": key,
            "delay_hours": delay_h,
            "credit_usd": 0.0,
            "reason": "delay_under_24h",
        }
    tier = customer_tier.strip().lower()
    credit = 40.0 if tier == "priority" else 25.0
    return {
        "eligible": True,
        "tracking_id": key,
        "delay_hours": delay_h,
        "credit_usd": credit,
        "auto_approved": credit <= 50.0,
    }


MODEL_NAME = os.environ.get("KESTREL_MODEL", "gemini-3.8-flash")

root_agent = (
    Agent(
        name="kestrel_dispatch",
        model=MODEL_NAME,
        description=(
            "Kestrel Couriers Dispatch support agent running on GKE "
            "Autopilot with direct Workload Identity Federation."
        ),
        instruction=(
            "You are Dispatch, Kestrel Couriers' parcel support agent. "
            "Always call lookup_parcel before quoting shipment status and "
            "call check_delay_credit before quoting any credit amount. "
            "Keep replies concise, factual, and grounded in tool output."
        ),
        tools=[lookup_parcel, check_delay_credit],
    )
    if Agent is not None
    else None
)

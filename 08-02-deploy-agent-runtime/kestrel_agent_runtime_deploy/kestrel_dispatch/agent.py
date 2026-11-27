"""Kestrel Couriers Dispatch ADK 2.15.1 agent for Agent Runtime (L8.2).

Uses Agent Runtime's built-in Sessions and Memory Bank automatically when
deployed (GOOGLE_CLOUD_AGENT_ENGINE_ID is injected by the managed runtime).
"""

from __future__ import annotations

import os

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.tools.preload_memory_tool import PreloadMemoryTool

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
    """Compute Kestrel delay credit eligibility (24h+ delay, max $50 auto)."""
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


async def persist_turn_to_memory(
    callback_context: CallbackContext,
) -> None:
    """Save recent turn events to Agent Runtime's built-in Memory Bank."""
    recent = list(callback_context.session.events[-4:])
    if not recent:
        return None
    try:
        await callback_context.add_events_to_memory(
            events=recent,
            custom_metadata={"wait_for_completion": True},
        )
    except ValueError:
        # Local unit tests without a wired memory service skip cleanly.
        return None
    return None


def route_gemini_global(
    callback_context: CallbackContext,
    llm_request: object,
) -> None:
    """Route Gemini 3.x inference to global while runtime stays regional."""
    del callback_context, llm_request
    os.environ["GOOGLE_CLOUD_LOCATION"] = "global"
    return None


root_agent = Agent(
    name="kestrel_dispatch",
    model="gemini-3.8-flash",
    description=(
        "Kestrel Couriers Dispatch support agent with managed Sessions "
        "and long-term Memory Bank on Agent Runtime."
    ),
    instruction=(
        "You are Dispatch, Kestrel Couriers' parcel support agent. "
        "Always call lookup_parcel before quoting shipment status and "
        "call check_delay_credit before quoting any credit amount. "
        "Respect any customer delivery or notification preferences "
        "preloaded from memory. Reply in 2 short plain-text sentences "
        "without markdown bullets."
    ),
    tools=[lookup_parcel, check_delay_credit, PreloadMemoryTool()],
    before_model_callback=route_gemini_global,
    after_agent_callback=persist_turn_to_memory,
)

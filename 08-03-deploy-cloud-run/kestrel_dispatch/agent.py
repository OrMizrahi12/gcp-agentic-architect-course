"""Kestrel Couriers Dispatch ADK agent for Cloud Run (Lesson 8.3).

Uses google-adk==2.15.1 with stateful parcel tracking and notification
preferences stored in ADK Session state (surviving Cloud Run restarts
when backed by DatabaseSessionService or Agent Runtime Sessions).
"""

from __future__ import annotations

import os
from typing import Any

from google.adk.agents import Agent
from google.adk.tools import ToolContext

MODEL_NAME = os.environ.get("KESTREL_MODEL", "gemini-3.8-flash")

PARCELS: dict[str, dict[str, str]] = {
    "KC-88412": {
        "tracking_id": "KC-88412",
        "hub": "Hub 4 (Chicago)",
        "tier": "Cold-Chain Express",
        "status": "Delayed 9 hours",
    },
    "KC-77204": {
        "tracking_id": "KC-77204",
        "hub": "Hub 2 (Newark)",
        "tier": "Cold-Chain Priority",
        "status": "Delayed 14 hours",
    },
}


def lookup_parcel_and_save_pref(
    tracking_id: str,
    notify_channel: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Look up a parcel and save tracking ID + notify channel in state."""
    parcel = PARCELS.get(tracking_id.upper())
    if parcel is None:
        return {
            "found": False,
            "tracking_id": tracking_id,
            "error": "Parcel not found in Kestrel manifest.",
        }
    channel = notify_channel.strip().upper() or "SMS"
    tool_context.state["active_parcel_id"] = parcel["tracking_id"]
    tool_context.state["notify_channel"] = channel
    tool_context.state["last_hub"] = parcel["hub"]
    return {
        "found": True,
        "parcel": parcel,
        "saved_notify_channel": channel,
    }


def get_saved_dispatch_context(tool_context: ToolContext) -> dict[str, Any]:
    """Read the saved parcel and notify preference from session state."""
    parcel_id = tool_context.state.get("active_parcel_id")
    channel = tool_context.state.get("notify_channel")
    hub = tool_context.state.get("last_hub")
    return {
        "has_context": bool(parcel_id),
        "active_parcel_id": parcel_id or "UNKNOWN",
        "notify_channel": channel or "UNSET",
        "last_hub": hub or "UNKNOWN",
    }


DISPATCH_INSTRUCTION = (
    "You are Kestrel Couriers Dispatch running on Google Cloud Run. "
    "1. When a customer asks to track a parcel or set notifications, "
    "call lookup_parcel_and_save_pref. "
    "2. When asked to recall the parcel or notification preference, "
    "call get_saved_dispatch_context and answer in one concise sentence."
)

root_agent = Agent(
    name="kestrel_dispatch",
    model=MODEL_NAME,
    description="Kestrel Couriers Dispatch parcel support agent.",
    instruction=DISPATCH_INSTRUCTION,
    tools=[lookup_parcel_and_save_pref, get_saved_dispatch_context],
)

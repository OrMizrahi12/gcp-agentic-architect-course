"""Kestrel Dispatch tools reading and writing all four ADK state scopes."""

from __future__ import annotations

from typing import Any

from google.adk.tools.tool_context import ToolContext

DEFAULT_REFUND_CAP_USD = 50.0
ALLOWED_CHANNELS = ("sms", "push", "phone")

PARCEL_LEDGER: dict[str, dict[str, Any]] = {
    "KC-88412": {
        "hub": "Hub 4 - Chicago",
        "service_tier": "Cold-Chain",
        "status_code": "DELAYED_HUB",
        "delay_hours": 9,
        "base_shipping_usd": 90.0,
        "suggested_credit_usd": 45.0,
    },
    "KC-64210": {
        "hub": "Hub 2 - Newark",
        "service_tier": "Cold-Chain",
        "status_code": "DELAYED_WEATHER",
        "delay_hours": 11,
        "base_shipping_usd": 136.0,
        "suggested_credit_usd": 68.0,
    },
    "KC-90318": {
        "hub": "Hub 1 - Dallas",
        "service_tier": "Standard",
        "status_code": "OUT_FOR_DELIVERY",
        "delay_hours": 0,
        "base_shipping_usd": 28.0,
        "suggested_credit_usd": 0.0,
    },
}

# Track executed refunds in-process so tests prove short-circuit skips tool.
REFUND_LEDGER: list[dict[str, Any]] = []


def lookup_and_store_state(
    tracking_id: str,
    notify_channel: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Look up a Kestrel parcel and save details across all four scopes.

    Args:
        tracking_id: Kestrel parcel tracking number (format KC-#####).
        notify_channel: Alert preference; must be sms, push, or phone.

    Returns:
        Structured dict with status, parcel fields, refund_cap_usd, and
        scopes_written (or error_message if inputs are invalid).
    """
    norm_id = tracking_id.strip().upper()
    channel = notify_channel.strip().lower()
    record = PARCEL_LEDGER.get(norm_id)
    if record is None:
        return {
            "status": "error",
            "tracking_id": norm_id,
            "error_message": (
                f"Unknown parcel '{norm_id}'. Use format KC-#####."
            ),
        }
    if channel not in ALLOWED_CHANNELS:
        return {
            "status": "error",
            "notify_channel": channel,
            "error_message": (
                f"Unsupported channel '{channel}'. "
                "Choose sms, push, or phone."
            ),
        }

    # 1) Session scope (no prefix): current conversation only
    tool_context.state["tracking_id"] = norm_id
    tool_context.state["last_parcel_hub"] = record["hub"]
    # 2) User scope (user:): shared across this user's sessions
    tool_context.state["user:notify_channel"] = channel
    # 3) App scope (app:): shared across all users and sessions
    cap_usd = float(
        tool_context.state.get("app:refund_cap_usd", DEFAULT_REFUND_CAP_USD)
    )
    tool_context.state["app:refund_cap_usd"] = cap_usd
    # 4) Temp scope (temp:): current invocation only, discarded after turn
    tool_context.state["temp:lookup_source"] = "kestrel_ledger_v2"
    tool_context.state["temp:raw_lookup_ms"] = 4

    return {
        "status": "ok",
        "tracking_id": norm_id,
        "hub": record["hub"],
        "service_tier": record["service_tier"],
        "status_code": record["status_code"],
        "delay_hours": record["delay_hours"],
        "suggested_credit_usd": record["suggested_credit_usd"],
        "refund_cap_usd": cap_usd,
        "notify_channel": channel,
        "scopes_written": ["session", "user:", "app:", "temp:"],
    }


def issue_refund(
    tracking_id: str,
    amount_usd: float,
    reason: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Issue a delay refund credit for a Kestrel parcel.

    The $50.00 deterministic cap is enforced in before_tool_callback so
    calls above app:refund_cap_usd are blocked before this tool runs.

    Args:
        tracking_id: Kestrel parcel tracking number (format KC-#####).
        amount_usd: Refund amount in US dollars (must be positive).
        reason: Short factual reason for the shipping credit.

    Returns:
        Structured dict with status, tracking_id, issued_usd, and
        approval_mode (or error_message for invalid inputs).
    """
    norm_id = tracking_id.strip().upper()
    if norm_id not in PARCEL_LEDGER:
        return {
            "status": "error",
            "tracking_id": norm_id,
            "error_message": f"Parcel '{norm_id}' not found in ledger.",
        }
    if amount_usd <= 0:
        return {
            "status": "error",
            "tracking_id": norm_id,
            "error_message": "amount_usd must be greater than zero.",
        }

    rounded = round(float(amount_usd), 2)
    entry = {
        "tracking_id": norm_id,
        "amount_usd": rounded,
        "reason": reason.strip(),
        "source": tool_context.state.get("temp:lookup_source", "direct"),
    }
    REFUND_LEDGER.append(entry)
    tool_context.state["last_refund_status"] = "ISSUED"
    tool_context.state["last_refund_usd"] = rounded
    return {
        "status": "ok",
        "tracking_id": norm_id,
        "issued_usd": rounded,
        "approval_mode": "AUTO_APPROVED",
        "reason": entry["reason"],
    }


def snapshot_state_scopes(state: dict[str, Any]) -> dict[str, dict]:
    """Partition a combined ADK state dictionary into its four scopes."""
    buckets: dict[str, dict[str, Any]] = {
        "session": {},
        "user": {},
        "app": {},
        "temp": {},
    }
    for key, value in sorted(state.items()):
        if key.startswith("user:"):
            buckets["user"][key] = value
        elif key.startswith("app:"):
            buckets["app"][key] = value
        elif key.startswith("temp:"):
            buckets["temp"][key] = value
        else:
            buckets["session"][key] = value
    return buckets

"""Starter tools for Kestrel Triage timed Part 2 rehearsal.

Complete the TODOs below to satisfy Requirement R2:
- lookup_parcel (read-only, require_confirmation=False)
- needs_credit_approval (True strictly when amount_usd > 50.0)
- issue_delay_credit (idempotent by idempotency_key)
- build_triage_tools (wraps both tools in ADK FunctionTool)
"""

from __future__ import annotations

from typing import Any

AUTO_APPROVE_LIMIT_USD = 50.0

PARCEL_CATALOG: dict[str, dict[str, Any]] = {
    "KC-91024": {
        "parcel_id": "KC-91024",
        "status": "DELAYED_WEATHER",
        "delay_hours": 28,
        "eligible_credit_usd": 35.0,
    },
    "KC-91088": {
        "parcel_id": "KC-91088",
        "status": "DELAYED_CUSTOMS",
        "delay_hours": 52,
        "eligible_credit_usd": 75.0,
    },
}


def lookup_parcel(parcel_id: str) -> dict[str, Any]:
    """TODO(R2): Return parcel status dict or NOT_FOUND."""
    raise NotImplementedError("TODO(R2): implement lookup_parcel")


def needs_credit_approval(
    parcel_id: str,
    amount_usd: float,
    reason: str,
    idempotency_key: str = "",
) -> bool:
    """TODO(R2): Require manager confirmation strictly above $50."""
    raise NotImplementedError("TODO(R2): implement needs_credit_approval")


def issue_delay_credit(
    parcel_id: str,
    amount_usd: float,
    reason: str,
    idempotency_key: str = "",
) -> dict[str, Any]:
    """TODO(R2): Record an idempotent delay credit in the ledger."""
    raise NotImplementedError("TODO(R2): implement issue_delay_credit")


def build_triage_tools() -> list[Any]:
    """TODO(R2): Wrap lookup_parcel and issue_delay_credit."""
    return []

"""Typed Kestrel Triage tools with conditional HITL confirmation (> $50).

Satisfies Requirement R2 for Lesson L10.1 on google-adk==2.15.1:
- lookup_parcel: read-only, FunctionTool(..., require_confirmation=False)
- needs_credit_approval: dynamic predicate returning True when > $50.00
- issue_delay_credit: idempotent credit writer wrapped with predicate HITL
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

try:
    from google.adk.tools import FunctionTool

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib offline fallback
    HAS_ADK = False

    @dataclass
    class FunctionTool:  # type: ignore[no-redef]
        """Minimal offline descriptor mirroring ADK FunctionTool."""

        func: Any
        require_confirmation: Any = False

        @property
        def name(self) -> str:
            return str(getattr(self.func, "__name__", "tool"))


AUTO_APPROVE_LIMIT_USD = 50.0

PARCEL_CATALOG: dict[str, dict[str, Any]] = {
    "KC-91024": {
        "parcel_id": "KC-91024",
        "tier": "standard",
        "status": "DELAYED_WEATHER",
        "delay_hours": 28,
        "eligible_credit_usd": 35.0,
    },
    "KC-91088": {
        "parcel_id": "KC-91088",
        "tier": "priority",
        "status": "DELAYED_CUSTOMS",
        "delay_hours": 52,
        "eligible_credit_usd": 75.0,
    },
    "KC-91140": {
        "parcel_id": "KC-91140",
        "tier": "standard",
        "status": "IN_TRANSIT",
        "delay_hours": 14,
        "eligible_credit_usd": 0.0,
    },
}


@dataclass
class CreditLedger:
    """In-memory billing ledger proving idempotent at-least-once resume."""

    entries: list[dict[str, Any]] = field(default_factory=list)
    _seen_keys: dict[str, dict[str, Any]] = field(default_factory=dict)

    def reset(self) -> None:
        self.entries.clear()
        self._seen_keys.clear()

    def record_credit(
        self,
        parcel_id: str,
        amount_usd: float,
        reason: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if idempotency_key in self._seen_keys:
            replayed = dict(self._seen_keys[idempotency_key])
            replayed["replayed"] = True
            return replayed
        entry = {
            "status": "EXECUTED",
            "parcel_id": parcel_id,
            "amount_usd": round(float(amount_usd), 2),
            "reason": reason,
            "idempotency_key": idempotency_key,
            "replayed": False,
        }
        self.entries.append(entry)
        self._seen_keys[idempotency_key] = entry
        return entry


LEDGER = CreditLedger()


def lookup_parcel(parcel_id: str) -> dict[str, Any]:
    """Read-only parcel status lookup (never gated by confirmation)."""
    record = PARCEL_CATALOG.get(parcel_id)
    if record is None:
        return {"status": "NOT_FOUND", "parcel_id": parcel_id}
    return {"status": "OK", "parcel": dict(record)}


def needs_credit_approval(
    parcel_id: str,
    amount_usd: float,
    reason: str,
    idempotency_key: str = "",
) -> bool:
    """Dynamic ADK HITL predicate: pause only when amount_usd > $50."""
    _ = (parcel_id, reason, idempotency_key)
    return float(amount_usd) > AUTO_APPROVE_LIMIT_USD


def issue_delay_credit(
    parcel_id: str,
    amount_usd: float,
    reason: str,
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Issue a delay credit idempotently for ADK at-least-once resume."""
    amt = round(float(amount_usd), 2)
    key = idempotency_key or f"credit:{parcel_id}:{amt:.2f}"
    return LEDGER.record_credit(parcel_id, amt, reason, key)


def build_triage_tools() -> list[Any]:
    """Build ADK FunctionTool bindings with tiered HITL enforcement."""
    lookup_tool = FunctionTool(lookup_parcel, require_confirmation=False)
    credit_tool = FunctionTool(
        issue_delay_credit,
        require_confirmation=needs_credit_approval,
    )
    return [lookup_tool, credit_tool]

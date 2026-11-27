"""Broken customs tools (Bug 1: raw cents string + silent empty {}).

Inherited unfamiliar code with two realistic contract defects:
  1) lookup_customs_hold returns duty_cents as a raw string ("4500")
     instead of typed float amount_usd (45.0), causing 100x drift.
  2) Unknown parcel IDs return bare {} instead of an explicit
     NOT_FOUND / PARCEL_UNKNOWN payload, inviting hallucination.
"""

from __future__ import annotations

from typing import Any

_CUSTOMS_HOLDS: dict[str, dict[str, str]] = {
    "KC-44102": {
        "parcel_id": "KC-44102",
        "duty_cents": "4500",
        "currency": "USD",
        "hs_code": "6109.10",
        "hold_state": "CUSTOMS_HOLD",
    },
    "KC-55210": {
        "parcel_id": "KC-55210",
        "duty_cents": "12000",
        "currency": "USD",
        "hs_code": "8517.13",
        "hold_state": "CUSTOMS_HOLD",
    },
}

_TARIFF_RATES: dict[str, float] = {
    "6109.10": 0.12,
    "8517.13": 0.05,
}


def lookup_customs_hold(parcel_id: str) -> dict[str, Any]:
    """Look up customs duty hold for a Kestrel parcel ID."""
    record = _CUSTOMS_HOLDS.get(parcel_id)
    if record is None:
        # BUG 1B: Silent empty dict causes LLM hallucination.
        return {}
    # BUG 1A: Returns raw string duty_cents instead of float amount_usd.
    return dict(record)


def fetch_tariff_schedule(hs_code: str) -> dict[str, Any]:
    """Return duty rate for a harmonized system tariff code."""
    rate = _TARIFF_RATES.get(hs_code)
    if rate is None:
        return {}
    return {"status": "OK", "hs_code": hs_code, "duty_rate": rate}


def poll_broker_clearance(parcel_id: str) -> dict[str, Any]:
    """Poll customs broker API (transient wait triggers Bug 2 loop)."""
    return {
        "status": "PENDING_BROKER_SYNC",
        "parcel_id": parcel_id,
        "retry_after_s": 1,
    }


def release_customs_hold(
    parcel_id: str, amount_usd: float
) -> dict[str, Any]:
    """Non-idempotent write: authorize customs duty release payment."""
    return {
        "status": "RELEASED",
        "parcel_id": parcel_id,
        "charged_usd": float(amount_usd),
        "receipt_id": f"REL-{parcel_id}",
    }

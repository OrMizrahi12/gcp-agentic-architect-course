"""Fixed customs tools (Bug 1: typed amount_usd + explicit NOT_FOUND).

Surgical contract fixes:
  1) lookup_customs_hold returns typed float amount_usd (45.0, 120.0)
     instead of raw string cents ("4500"), eliminating 100x drift.
  2) Unknown parcel IDs return explicit status NOT_FOUND and error_code
     PARCEL_UNKNOWN so the LLM abstains cleanly instead of inventing data.
"""

from __future__ import annotations

from typing import Any

_CUSTOMS_HOLDS: dict[str, dict[str, Any]] = {
    "KC-44102": {
        "status": "OK",
        "parcel_id": "KC-44102",
        "amount_usd": 45.0,
        "currency": "USD",
        "hs_code": "6109.10",
        "hold_state": "CUSTOMS_HOLD",
    },
    "KC-55210": {
        "status": "OK",
        "parcel_id": "KC-55210",
        "amount_usd": 120.0,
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
    """Look up customs duty hold; returns amount_usd float or NOT_FOUND."""
    record = _CUSTOMS_HOLDS.get(parcel_id)
    if record is None:
        return {
            "status": "NOT_FOUND",
            "error_code": "PARCEL_UNKNOWN",
            "parcel_id": parcel_id,
            "error_message": (
                "Parcel not found. Abstain and ask the customer to "
                "verify the tracking ID."
            ),
        }
    return dict(record)


def fetch_tariff_schedule(hs_code: str) -> dict[str, Any]:
    """Return duty rate for a harmonized system tariff code."""
    rate = _TARIFF_RATES.get(hs_code)
    if rate is None:
        return {
            "status": "NOT_FOUND",
            "error_code": "HS_CODE_UNKNOWN",
            "hs_code": hs_code,
        }
    return {"status": "OK", "hs_code": hs_code, "duty_rate": rate}


def poll_broker_clearance(parcel_id: str) -> dict[str, Any]:
    """Poll customs broker API (read-only; bounded by loop breaker)."""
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

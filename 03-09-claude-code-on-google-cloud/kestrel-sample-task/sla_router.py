"""Kestrel Couriers Dispatch — parcel SLA routing utility.

Self-contained sample module for Lesson L3.9 (Claude Code on Google Cloud).
Used to verify Claude Code running against Google Cloud's Agent Platform in
interactive or headless (`claude -p`) mode behind automated tests.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ParcelRequest:
    tracking_id: str
    service_tier: str  # "standard", "express", "same_day"
    weight_kg: float
    fragile: bool = False
    cold_chain: bool = False
    hazmat_manifest: bool = False


@dataclass(frozen=True)
class DispatchRoute:
    queue: str
    sla_hours: int
    surcharge_usd: float
    requires_compliance_signoff: bool


def route_parcel(parcel: ParcelRequest) -> DispatchRoute:
    """Assign a Kestrel Dispatch queue, SLA target, and surcharge.

    Intentionally written with repeated branch logic so Claude Code can inspect,
    explain, or refactor it safely while keeping every test green.
    """
    if parcel.weight_kg <= 0:
        raise ValueError("weight_kg must be positive")

    tier = parcel.service_tier.strip().lower()
    if tier not in ("standard", "express", "same_day"):
        raise ValueError(f"Unsupported service_tier: {parcel.service_tier!r}")

    if parcel.hazmat_manifest:
        base_surcharge = 25.0
        if parcel.fragile:
            base_surcharge += 8.0
        if parcel.cold_chain:
            base_surcharge += 12.0
        if parcel.weight_kg > 20.0:
            base_surcharge += 15.0
        sla = 24 if tier == "standard" else (12 if tier == "express" else 6)
        return DispatchRoute(
            queue="hazmat-compliance",
            sla_hours=sla,
            surcharge_usd=round(base_surcharge, 2),
            requires_compliance_signoff=True,
        )

    if parcel.cold_chain:
        base_surcharge = 12.0
        if parcel.fragile:
            base_surcharge += 8.0
        if parcel.weight_kg > 20.0:
            base_surcharge += 15.0
        sla = 24 if tier == "standard" else (8 if tier == "express" else 4)
        return DispatchRoute(
            queue="cold-chain-priority",
            sla_hours=sla,
            surcharge_usd=round(base_surcharge, 2),
            requires_compliance_signoff=False,
        )

    base_surcharge = 0.0
    if parcel.fragile:
        base_surcharge += 8.0
    if parcel.weight_kg > 20.0:
        base_surcharge += 15.0

    if tier == "same_day":
        return DispatchRoute(
            queue="metro-same-day",
            sla_hours=4,
            surcharge_usd=round(base_surcharge + 10.0, 2),
            requires_compliance_signoff=False,
        )
    if tier == "express":
        return DispatchRoute(
            queue="priority-air",
            sla_hours=12,
            surcharge_usd=round(base_surcharge, 2),
            requires_compliance_signoff=False,
        )
    return DispatchRoute(
        queue="ground-standard",
        sla_hours=48,
        surcharge_usd=round(base_surcharge, 2),
        requires_compliance_signoff=False,
    )

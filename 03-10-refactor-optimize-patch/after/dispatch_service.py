"""Refactored, optimized, and hardened Kestrel Couriers dispatch service.

Applies all three Section 2.1 engineering changes behind regression tests:
1. Decomposed validation, pricing/routing, and formatting helpers.
2. O(1) dictionary pre-indexing for customer tiers and hub rules.
3. Parameterized SQLite lookup and canonical Path containment for exports.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

VALID_STATUSES = frozenset(
    (
        "label_created",
        "in_transit",
        "out_for_delivery",
        "delivered",
        "exception",
    )
)
BASE_DISPATCH_FEE_USD = 4.50
PER_KG_RATE_USD = 1.25
HEAVY_PARCEL_KG = 25.0


def _validate_parcel(parcel: dict[str, Any]) -> tuple[str, str, float]:
    """Return (tracking_id, status, weight_kg) or raise ValueError."""
    tid = str(parcel.get("tracking_id", "")).strip().upper()
    if not tid or not tid.startswith("KSL-"):
        raise ValueError(f"Invalid tracking_id: {tid!r}")
    status = str(parcel.get("status", "")).strip().lower()
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid status: {status!r}")
    weight = float(parcel.get("weight_kg", 0.0))
    if weight <= 0:
        raise ValueError(f"Non-positive weight for {tid}")
    return tid, status, weight


def _index_customer_tiers(
    customer_tiers: list[dict[str, Any]],
) -> dict[str, tuple[str, float]]:
    """Build an O(1) lookup map keeping first-match semantics per account."""
    index: dict[str, tuple[str, float]] = {}
    for row in customer_tiers:
        account_id = row["account_id"]
        if account_id not in index:
            index[account_id] = (row["tier"], float(row["discount_pct"]))
    return index


def _index_hub_rules(
    hub_rules: list[dict[str, Any]],
) -> dict[str, tuple[str, float]]:
    """Build an O(1) lookup map keeping first-match semantics per hub."""
    index: dict[str, tuple[str, float]] = {}
    for rule in hub_rules:
        hub_code = rule["hub_code"]
        if hub_code not in index:
            index[hub_code] = (rule["lane"], float(rule["surcharge_usd"]))
    return index


def _format_dispatch_row(
    parcel: dict[str, Any],
    tier_index: dict[str, tuple[str, float]],
    hub_index: dict[str, tuple[str, float]],
) -> dict[str, Any]:
    """Validate, route, price, and format a single parcel record."""
    tid, status, weight = _validate_parcel(parcel)
    account_id = str(parcel.get("account_id", "")).strip().upper()
    hub_code = str(parcel.get("last_hub", "")).strip().upper()

    tier_name, discount = tier_index.get(account_id, ("standard", 0.0))
    lane, surcharge = hub_index.get(hub_code, ("GROUND-STD", 0.0))

    subtotal = BASE_DISPATCH_FEE_USD + weight * PER_KG_RATE_USD + surcharge
    base_fee = round(subtotal, 2)
    if tier_name == "priority":
        lane = f"EXPRESS-{lane}"
    final_fee = round(base_fee * (1.0 - discount / 100.0), 2)

    return {
        "tracking_id": tid,
        "account_id": account_id,
        "tier": tier_name,
        "hub": hub_code,
        "lane": lane,
        "fee_usd": final_fee,
        "needs_review": status == "exception" or weight > HEAVY_PARCEL_KG,
    }


def process_manifest_batch(
    parcels: list[dict[str, Any]],
    customer_tiers: list[dict[str, Any]],
    hub_rules: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Validate, price, route, and format a Kestrel manifest batch in O(N)."""
    tier_index = _index_customer_tiers(customer_tiers)
    hub_index = _index_hub_rules(hub_rules)
    return [_format_dispatch_row(p, tier_index, hub_index) for p in parcels]


def find_parcel_note(
    conn: sqlite3.Connection,
    tracking_id: str,
) -> list[tuple[str, str]]:
    """Look up support desk notes using a parameterized SQLite query."""
    query = "SELECT tracking_id, note FROM parcel_notes WHERE tracking_id = ?"
    return list(conn.execute(query, (tracking_id,)).fetchall())


def export_receipt(
    export_dir: str,
    receipt_name: str,
    payload: str,
) -> str:
    """Write a receipt inside export_dir after canonical path validation."""
    if not receipt_name or "/" in receipt_name or "\\" in receipt_name:
        raise ValueError(f"Invalid receipt filename: {receipt_name!r}")
    base_dir = Path(export_dir).resolve()
    target = (base_dir / receipt_name).resolve()
    if target == base_dir or not target.is_relative_to(base_dir):
        raise ValueError(f"Receipt path escapes export_dir: {receipt_name!r}")
    target.write_text(payload, encoding="utf-8")
    return str(target)

"""Legacy Kestrel Couriers dispatch service (before refactoring).

Intentionally preserves three realistic maintenance issues for Lab 3.10:
1. Monolithic nested loop mixing validation, routing, and formatting.
2. O(N^2) linear scans over tiers and hub rules inside the parcel loop.
3. Application-layer vulnerabilities: SQL injection and path traversal.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

VALID_STATUSES = (
    "label_created",
    "in_transit",
    "out_for_delivery",
    "delivered",
    "exception",
)


def process_manifest_batch(
    parcels: list[dict[str, Any]],
    customer_tiers: list[dict[str, Any]],
    hub_rules: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Validate, price, route, and format a Kestrel manifest batch."""
    results: list[dict[str, Any]] = []
    for parcel in parcels:
        tid = str(parcel.get("tracking_id", "")).strip().upper()
        if not tid or not tid.startswith("KSL-"):
            raise ValueError(f"Invalid tracking_id: {tid!r}")
        status = str(parcel.get("status", "")).strip().lower()
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status: {status!r}")
        weight = float(parcel.get("weight_kg", 0.0))
        if weight <= 0:
            raise ValueError(f"Non-positive weight for {tid}")

        account_id = str(parcel.get("account_id", "")).strip().upper()
        tier_name = "standard"
        discount = 0.0
        for row in customer_tiers:
            if row["account_id"] == account_id:
                tier_name = row["tier"]
                discount = float(row["discount_pct"])
                break

        hub_code = str(parcel.get("last_hub", "")).strip().upper()
        lane = "GROUND-STD"
        surcharge = 0.0
        for rule in hub_rules:
            if rule["hub_code"] == hub_code:
                lane = rule["lane"]
                surcharge = float(rule["surcharge_usd"])
                break

        base_fee = round(4.50 + weight * 1.25 + surcharge, 2)
        if tier_name == "priority":
            lane = f"EXPRESS-{lane}"
        final_fee = round(base_fee * (1.0 - discount / 100.0), 2)
        needs_review = status == "exception" or weight > 25.0

        results.append(
            {
                "tracking_id": tid,
                "account_id": account_id,
                "tier": tier_name,
                "hub": hub_code,
                "lane": lane,
                "fee_usd": final_fee,
                "needs_review": needs_review,
            }
        )
    return results


def find_parcel_note(
    conn: sqlite3.Connection,
    tracking_id: str,
) -> list[tuple[str, str]]:
    """Look up support desk notes for a parcel (VULNERABLE: SQL injection)."""
    query = (
        "SELECT tracking_id, note FROM parcel_notes "
        f"WHERE tracking_id = '{tracking_id}'"
    )
    return list(conn.execute(query).fetchall())


def export_receipt(
    export_dir: str,
    receipt_name: str,
    payload: str,
) -> str:
    """Write a text receipt to export_dir (VULNERABLE: path traversal)."""
    target_path = os.path.join(export_dir, receipt_name)
    with open(target_path, "w", encoding="utf-8") as handle:
        handle.write(payload)
    return target_path

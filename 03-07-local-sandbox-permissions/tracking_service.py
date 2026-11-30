"""Kestrel Couriers legacy parcel tracking service (Module 3 starter module).

Provides simple lookup, status updates, and daily exception reporting backed by
an in-memory ledger. Later Module 3 lessons use coding agents to test, refactor,
optimize, and harden this service.
"""

from __future__ import annotations

VALID_STATUSES = (
    "label_created",
    "in_transit",
    "out_for_delivery",
    "delivered",
    "exception",
)

# Legacy global mutable state kept intentionally for Module 3 refactoring labs.
PARCEL_LEDGER: dict[str, dict] = {
    "KSL-1042": {
        "tracking_id": "KSL-1042",
        "status": "delivered",
        "last_hub": "DEN-HUB-01",
        "declared_value_usd": 42.0,
        "history": ["label_created@ORD-HUB-02", "delivered@DEN-HUB-01"],
    },
    "KSL-2088": {
        "tracking_id": "KSL-2088",
        "status": "exception",
        "last_hub": "LAX-HUB-04",
        "declared_value_usd": 125.0,
        "history": ["label_created@SFO-HUB-01", "exception@LAX-HUB-04"],
    },
    "KSL-3105": {
        "tracking_id": "KSL-3105",
        "status": "in_transit",
        "last_hub": "DAL-HUB-02",
        "declared_value_usd": 68.5,
        "history": ["label_created@ATL-HUB-01", "in_transit@DAL-HUB-02"],
    },
}


def lookup_parcel(tracking_id: str) -> dict | None:
    """Return a shallow copy of the parcel record, or None if not found."""
    key = tracking_id.strip().upper()
    record = PARCEL_LEDGER.get(key)
    if record is None:
        return None
    return {**record, "history": list(record["history"])}


def update_status(tracking_id: str, new_status: str, hub: str) -> dict:
    """Validate and apply a status transition for an existing parcel."""
    key = tracking_id.strip().upper()
    if key not in PARCEL_LEDGER:
        raise KeyError(f"Unknown tracking_id: {key}")
    if new_status not in VALID_STATUSES:
        raise ValueError(f"Invalid status '{new_status}'; expected one of {VALID_STATUSES}")
    clean_hub = hub.strip().upper()
    if not clean_hub:
        raise ValueError("Hub code must be non-empty.")

    record = PARCEL_LEDGER[key]
    record["status"] = new_status
    record["last_hub"] = clean_hub
    record["history"].append(f"{new_status}@{clean_hub}")
    return {**record, "history": list(record["history"])}


def summary_report() -> dict:
    """Summarize parcel counts by status and list parcels currently in exception."""
    counts = {status: 0 for status in VALID_STATUSES}
    exceptions: list[str] = []
    for parcel_id, record in PARCEL_LEDGER.items():
        status = record["status"]
        counts[status] = counts.get(status, 0) + 1
        if status == "exception":
            exceptions.append(parcel_id)
    return {
        "total_parcels": len(PARCEL_LEDGER),
        "by_status": counts,
        "exceptions": sorted(exceptions),
    }

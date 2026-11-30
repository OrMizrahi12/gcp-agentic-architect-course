"""Characterization tests locking down Kestrel dispatch behavior.

Run against before/ (default) or after/ via KESTREL_TARGET=after.
Both versions must pass every characterization test identically.
"""

from __future__ import annotations

import importlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path


def _load_service():
    target = os.environ.get("KESTREL_TARGET", "before").strip().lower()
    if target not in ("before", "after"):
        raise ValueError(f"Unsupported KESTREL_TARGET: {target!r}")
    return importlib.import_module(f"{target}.dispatch_service")


class TestDispatchCharacterization(unittest.TestCase):
    def setUp(self) -> None:
        self.svc = _load_service()
        self.tiers = [
            {
                "account_id": "ACCT-001",
                "tier": "priority",
                "discount_pct": 10,
            },
            {"account_id": "ACCT-002", "tier": "standard", "discount_pct": 0},
        ]
        self.hubs = [
            {
                "hub_code": "DEN-HUB-01",
                "lane": "WEST-AIR",
                "surcharge_usd": 3,
            },
            {
                "hub_code": "LAX-HUB-04",
                "lane": "COAST-AIR",
                "surcharge_usd": 2.5,
            },
        ]

    def test_priority_and_exception_routing(self) -> None:
        parcels = [
            {
                "tracking_id": "ksl-1042",
                "account_id": "acct-001",
                "status": "delivered",
                "last_hub": "den-hub-01",
                "weight_kg": 4.0,
            },
            {
                "tracking_id": "KSL-2088",
                "account_id": "ACCT-002",
                "status": "exception",
                "last_hub": "LAX-HUB-04",
                "weight_kg": 2.0,
            },
        ]
        out = self.svc.process_manifest_batch(parcels, self.tiers, self.hubs)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["tracking_id"], "KSL-1042")
        self.assertEqual(out[0]["lane"], "EXPRESS-WEST-AIR")
        self.assertEqual(out[0]["fee_usd"], 11.25)
        self.assertFalse(out[0]["needs_review"])
        self.assertEqual(out[1]["lane"], "COAST-AIR")
        self.assertEqual(out[1]["fee_usd"], 9.5)
        self.assertTrue(out[1]["needs_review"])

    def test_heavy_parcel_and_unknown_defaults(self) -> None:
        parcels = [
            {
                "tracking_id": "KSL-3105",
                "account_id": "ACCT-NEW",
                "status": "in_transit",
                "last_hub": "DAL-HUB-02",
                "weight_kg": 30.0,
            }
        ]
        out = self.svc.process_manifest_batch(parcels, self.tiers, self.hubs)
        self.assertEqual(out[0]["tier"], "standard")
        self.assertEqual(out[0]["lane"], "GROUND-STD")
        self.assertEqual(out[0]["fee_usd"], 42.0)
        self.assertTrue(out[0]["needs_review"])

    def test_invalid_inputs_raise_value_error(self) -> None:
        cases = [
            [{"tracking_id": "BAD-1", "status": "delivered", "weight_kg": 1}],
            [{"tracking_id": "KSL-1", "status": "lost", "weight_kg": 1}],
            [{"tracking_id": "KSL-1", "status": "delivered", "weight_kg": 0}],
        ]
        for payload in cases:
            with self.assertRaises(ValueError):
                self.svc.process_manifest_batch(
                    payload, self.tiers, self.hubs
                )

    def test_valid_note_lookup_and_receipt_export(self) -> None:
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE parcel_notes (tracking_id TEXT, note TEXT)"
        )
        conn.execute(
            "INSERT INTO parcel_notes VALUES (?, ?)",
            ("KSL-1042", "Left at front loading dock"),
        )
        rows = self.svc.find_parcel_note(conn, "KSL-1042")
        self.assertEqual(rows, [("KSL-1042", "Left at front loading dock")])
        self.assertEqual(self.svc.find_parcel_note(conn, "KSL-0000"), [])

        with tempfile.TemporaryDirectory() as tmp:
            path = self.svc.export_receipt(tmp, "KSL-1042.txt", "PAID 11.25")
            text = Path(path).read_text(encoding="utf-8")
            self.assertEqual(text, "PAID 11.25")


if __name__ == "__main__":
    unittest.main()

"""Unit tests for Kestrel Couriers' legacy parcel tracking service."""

from __future__ import annotations

import copy
import unittest

import tracking_service


class TestTrackingService(unittest.TestCase):
    def setUp(self) -> None:
        self._snapshot = copy.deepcopy(tracking_service.PARCEL_LEDGER)

    def tearDown(self) -> None:
        tracking_service.PARCEL_LEDGER.clear()
        tracking_service.PARCEL_LEDGER.update(self._snapshot)

    def test_lookup_normalizes_case_and_whitespace(self) -> None:
        parcel = tracking_service.lookup_parcel("  ksl-2088 ")
        self.assertIsNotNone(parcel)
        assert parcel is not None
        self.assertEqual(parcel["tracking_id"], "KSL-2088")
        self.assertEqual(parcel["status"], "exception")
        self.assertEqual(parcel["declared_value_usd"], 125.0)

    def test_lookup_returns_none_for_unknown_parcel(self) -> None:
        self.assertIsNone(tracking_service.lookup_parcel("KSL-9999"))

    def test_update_status_records_hub_and_history(self) -> None:
        updated = tracking_service.update_status("KSL-3105", "out_for_delivery", "aus-hub-03")
        self.assertEqual(updated["status"], "out_for_delivery")
        self.assertEqual(updated["last_hub"], "AUS-HUB-03")
        self.assertEqual(updated["history"][-1], "out_for_delivery@AUS-HUB-03")

    def test_update_status_rejects_invalid_status_and_unknown_id(self) -> None:
        with self.assertRaises(ValueError):
            tracking_service.update_status("KSL-3105", "lost_forever", "DAL-HUB-02")
        with self.assertRaises(KeyError):
            tracking_service.update_status("KSL-0000", "delivered", "DAL-HUB-02")

    def test_summary_report_counts_statuses_and_flags_exceptions(self) -> None:
        report = tracking_service.summary_report()
        self.assertEqual(report["total_parcels"], 3)
        self.assertEqual(report["by_status"]["delivered"], 1)
        self.assertEqual(report["by_status"]["exception"], 1)
        self.assertEqual(report["by_status"]["in_transit"], 1)
        self.assertEqual(report["exceptions"], ["KSL-2088"])


if __name__ == "__main__":
    unittest.main()

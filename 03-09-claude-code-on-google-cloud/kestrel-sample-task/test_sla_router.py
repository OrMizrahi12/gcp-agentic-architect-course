"""Test suite for Kestrel Dispatch parcel SLA router."""

from __future__ import annotations

import unittest

from sla_router import ParcelRequest, route_parcel


class SlaRouterTests(unittest.TestCase):
    def test_standard_ground_parcel(self) -> None:
        route = route_parcel(ParcelRequest("KC-1001", "standard", 3.5))
        self.assertEqual(route.queue, "ground-standard")
        self.assertEqual(route.sla_hours, 48)
        self.assertEqual(route.surcharge_usd, 0.0)
        self.assertFalse(route.requires_compliance_signoff)

    def test_express_fragile_heavy_parcel(self) -> None:
        route = route_parcel(
            ParcelRequest("KC-1002", "express", 24.0, fragile=True)
        )
        self.assertEqual(route.queue, "priority-air")
        self.assertEqual(route.sla_hours, 12)
        self.assertEqual(route.surcharge_usd, 23.0)
        self.assertFalse(route.requires_compliance_signoff)

    def test_same_day_metro_surcharge(self) -> None:
        route = route_parcel(ParcelRequest("KC-1003", "same_day", 2.0))
        self.assertEqual(route.queue, "metro-same-day")
        self.assertEqual(route.sla_hours, 4)
        self.assertEqual(route.surcharge_usd, 10.0)

    def test_cold_chain_express(self) -> None:
        route = route_parcel(
            ParcelRequest("KC-1004", "express", 5.0, fragile=True, cold_chain=True)
        )
        self.assertEqual(route.queue, "cold-chain-priority")
        self.assertEqual(route.sla_hours, 8)
        self.assertEqual(route.surcharge_usd, 20.0)
        self.assertFalse(route.requires_compliance_signoff)

    def test_hazmat_overrides_cold_chain_with_compliance_signoff(self) -> None:
        route = route_parcel(
            ParcelRequest(
                "KC-1005",
                "same_day",
                25.0,
                fragile=True,
                cold_chain=True,
                hazmat_manifest=True,
            )
        )
        self.assertEqual(route.queue, "hazmat-compliance")
        self.assertEqual(route.sla_hours, 6)
        self.assertEqual(route.surcharge_usd, 60.0)
        self.assertTrue(route.requires_compliance_signoff)

    def test_rejects_invalid_weight_and_tier(self) -> None:
        with self.assertRaises(ValueError):
            route_parcel(ParcelRequest("KC-1006", "standard", 0.0))
        with self.assertRaises(ValueError):
            route_parcel(ParcelRequest("KC-1007", "overnight", 1.5))


if __name__ == "__main__":
    unittest.main()

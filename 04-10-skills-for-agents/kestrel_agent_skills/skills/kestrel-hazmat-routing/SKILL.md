---
name: kestrel-hazmat-routing
description: >-
  Validate dangerous-goods declarations, lithium-battery UN3481 limits,
  dry-ice UN1845 ventilation labels, and ground-only carrier routing for
  hazardous Kestrel parcels.
license: Apache-2.0
---

# Kestrel Couriers — Hazardous-Goods Routing Playbook

Use this playbook ONLY when a shipment contains regulated hazardous goods,
lithium batteries, dry ice, compressed aerosols, or biological samples.

## 1. Classification Gate

1. Verify the four-digit UN identification number on the shipper manifest:
   - `UN3481`: Lithium-ion batteries packed with or contained in equipment.
   - `UN3480`: Standalone lithium-ion cells (prohibited on passenger air).
   - `UN1845`: Solid carbon dioxide (dry ice) refrigerant packages.
   - `UN3373`: Biological substance, Category B diagnostic specimens.
2. Confirm gross weight per outer fiberboard box:
   - `UN3481` net battery mass must not exceed `5.0 kg` for air express.
   - `UN1845` net dry-ice mass must not exceed `200 kg` per vented parcel.
   - Standalone `UN3480` above `30%` state of charge is rejected at intake.

## 2. Mandatory Labeling & Packaging Checks

- Every `UN3481` parcel needs the lithium battery handling mark with a
  reachable emergency telephone number printed in >= 12 mm border width.
- Every `UN1845` container must use a pressure-vented outer carton so gas
  sublimation cannot rupture the seal during transit altitude changes.
- Inner packaging must survive a 1.2-meter drop test without terminal short
  circuits or conductive contact between cells.

## 3. Carrier Mode Routing

- Route `UN3480` and damaged-battery returns strictly to `HAZMAT_GROUND`
  line-haul lanes; block air-hub induction automatically.
- Route compliant `UN3481` (<= 5.0 kg) and `UN1845` to cargo-only air hubs
  with a signed Shipper's Declaration attached to the manifest record.
- Escalate any undeclared hazmat alert to Kestrel Safety Compliance within
  15 minutes and quarantine the parcel at the intake bay.

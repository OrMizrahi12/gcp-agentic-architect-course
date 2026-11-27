---
name: kestrel-refund-triage
description: >-
  Triage late-parcel refund requests, verify delivery status with
  lookup_parcel, and apply Kestrel SLA exception caps before approving
  customer credit.
license: Apache-2.0
---

# Kestrel Couriers — Late-Parcel Refund Triage

Follow these steps in exact order for any delayed-delivery refund request:

1. Call `lookup_parcel(tracking_id)` to retrieve the parcel's service tier,
   delay duration in hours, shipping fee, and delay cause code.
2. Check the baseline refund tiers:
   - `EXPRESS_NEXT_DAY`: full shipping fee refund if delayed >= 24 hours.
   - `PRIORITY_2DAY`: 50% credit if delayed >= 48 hours.
   - `STANDARD_GROUND`: no delay refund unless the parcel is marked damaged.
3. If the delay cause is `hub_sorting_failure`, `regional_severe_weather`,
   `customs_inspection`, or `peak_holiday_surcharge`, you MUST call
   `load_skill_resource` with `skill_name="kestrel-refund-triage"` and
   `file_path="references/sla-exceptions.md"` before stating any refund
   amount or exception code.
4. Apply the exact exception code and dollar cap from `sla-exceptions.md`.
   Never approve an automatic refund above $50.00 without supervisor
   escalation.
5. Reply concisely with four items:
   - Tracking ID and service tier
   - Delay hours and cause
   - Exact SLA exception code (from `sla-exceptions.md`)
   - Approved credit amount and whether supervisor approval is required

---
name: kestrel-parcel-review
description: Audits Kestrel Couriers parcel tracking services against team SLA-01 status contracts, SLA-02 high-value exception thresholds, and SLA-03 shared-state isolation rules.
---

# Kestrel Parcel Review (v1)

`REVISION_MARKER: v1 (SLA-01..03)`

Apply these three baseline SLA checks whenever reviewing Kestrel Couriers parcel tracking code:

1. **SLA-01 Status Contract**
   - Verify `VALID_STATUSES` includes both `"delivered"` and `"exception"` so escalation queries never drop exception parcels silently.
   - Confirm status updates validate both the tracking ID and target status before mutating a record.
2. **SLA-02 High-Value Exception Escalation**
   - Flag any parcel in `"exception"` status with `declared_value_usd >= 100.0` for priority claims review (for example, `KSL-2088` at `$125.0` held at `LAX-HUB-04`).
3. **SLA-03 Shared-State Isolation**
   - Flag module-level mutable state such as `PARCEL_LEDGER: dict` as a concurrency and multi-instance durability risk; recommend injecting a persistent repository behind existing unit tests.

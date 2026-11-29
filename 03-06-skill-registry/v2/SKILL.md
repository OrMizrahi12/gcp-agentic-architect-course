---
name: kestrel-parcel-review
description: Audits Kestrel Couriers parcel tracking services against team SLA-01..03 rules plus SLA-04 hazardous-goods manifest verification for multi-team compliance.
---

# Kestrel Parcel Review (v2)

`REVISION_MARKER: v2 (SLA-01..04)`

Apply all four compliance checks whenever reviewing Kestrel Couriers parcel tracking or hub-routing code across engineering teams:

1. **SLA-01 Status Contract**
   - Verify `VALID_STATUSES` includes both `"delivered"` and `"exception"` so escalation queries never drop exception parcels silently.
   - Confirm status updates validate both the tracking ID and target status before mutating a record.
2. **SLA-02 High-Value Exception Escalation**
   - Flag any parcel in `"exception"` status with `declared_value_usd >= 100.0` for priority claims review (for example, `KSL-2088` at `$125.0` held at `LAX-HUB-04`).
3. **SLA-03 Shared-State Isolation**
   - Flag module-level mutable state such as `PARCEL_LEDGER: dict` as a concurrency and multi-instance durability risk; recommend injecting a persistent repository behind existing unit tests.
4. **SLA-04 Hazardous-Goods Manifest Verification (Added in v2)**
   - Require explicit `hazmat_class` validation and carrier air-restriction checks before clearing any parcel flagged with hazardous contents for hub handoff.
   - Emit an audit warning if a service accepts a hazmat flag without recording an immutable inspection timestamp.

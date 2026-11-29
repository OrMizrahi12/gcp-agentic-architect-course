# Kestrel Couriers — Parcel Tracking SLA Checklist

Apply these three operational checks to every change touching Kestrel Couriers'
legacy parcel tracking service (`tracking_service.py`):

## 1. Status Contract (`SLA-01`)
- `VALID_STATUSES` must include both `"delivered"` and `"exception"` so support
  escalation queries never drop exception parcels silently.
- Status transitions must validate both the tracking ID and the target status
  before mutating a record.

## 2. High-Value Exception Escalation (`SLA-02`)
- Any parcel in `"exception"` status with `declared_value_usd >= 100.0` requires
  priority claims review (for example, `KSL-2088` at `$125.0` held at `LAX-HUB-04`).
- Flag every high-value exception parcel explicitly in the review summary.

## 3. Shared-State Isolation (`SLA-03`)
- Module-level mutable state such as `PARCEL_LEDGER: dict` breaks concurrency
  and cross-instance durability when the service moves to a cloud runtime.
- Flag global mutable state as a high-priority refactoring target and recommend
  injecting a repository or database-backed store behind the existing unit tests.

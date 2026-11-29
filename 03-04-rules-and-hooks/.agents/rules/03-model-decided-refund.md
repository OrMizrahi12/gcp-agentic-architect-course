---
trigger: model_decision
description: "Apply whenever reviewing or changing Kestrel parcel refunds, high-value exceptions ($100+ USD), or billing policy logic."
---

# Kestrel Refund & High-Value Exception Rules

- Flag any parcel in `exception` status with `declared_value_usd >= 100.0` (such as `KSL-2088` at `$125.0`) for supervisor approval before issuing a credit.
- Never hardcode refund thresholds inside `tracking_service.py`; read approved thresholds from `fixtures/billing_policy.json`.
- Record the tracking ID, declared value, and last hub in every refund eligibility summary.

# Kestrel Couriers — SLA Exception Matrix (L3 Reference)

Load this reference on demand when a delayed parcel includes an exception
cause code. Cite the exact code in every customer resolution.

| Cause Code | Exception | Credit Policy | Auto Cap |
|---|---|---|---|
| `hub_sorting_failure` | `EX-HUB-04` | 100% fee refund | `$50.00` |
| `regional_severe_weather` | `EX-WTH-01` | Voucher, 0% cash | `$35.00` |
| `customs_inspection` | `EX-CST-02` | No auto refund | `$0.00` |
| `peak_holiday_surcharge` | `EX-PEK-03` | 25% fee refund | `$25.00` |

## Escalation Rules

- Any calculated refund above `$50.00` requires supervisor approval even on
  `EX-HUB-04` (`hub_sorting_failure`).
- For `EX-WTH-01` (`regional_severe_weather`), issue a shipping voucher up
  to `$35.00` only if the origin or destination airport closed > 48 hours;
  otherwise offer expedited re-routing with no cash refund.
- Never combine `EX-PEK-03` with a baseline 100% refund on the same parcel.
- Always record the exception ID verbatim so downstream audit logs can
  reconcile credit volume by root cause.

---
name: kestrel-parcel-review
description: >-
  Reviews Kestrel Couriers parcel tracking code against team SLA rules,
  high-value exception handling, and shared-state risks. Use when auditing
  tracking_service.py or reviewing parcel tracking changes.
---

# Kestrel Parcel SLA Review (Plugin)

Follow this checklist whenever reviewing Kestrel Couriers parcel tracking code:

1. Begin your response with the exact marker line:
   `SKILL_ORIGIN: PLUGIN (kestrel-toolkit:kestrel-parcel-review)`
2. Read `references/sla-checklist.md` inside this skill folder to load Kestrel's three SLA invariants.
3. Treat `scripts/check_sla_fields.py` as a black box: when shell execution is permitted, run `--help` first and execute it on the target Python file instead of reading its source code; when shell execution is restricted (such as inside a read-only subagent), evaluate the target file directly against the checklist.
4. Report three concise bullets covering:
   - Status contract (`VALID_STATUSES` includes `delivered` and `exception`)
   - High-value exception exposure (`declared_value_usd >= 100.0` in `exception` status)
   - Shared-state isolation risk (module-level mutable `PARCEL_LEDGER`)

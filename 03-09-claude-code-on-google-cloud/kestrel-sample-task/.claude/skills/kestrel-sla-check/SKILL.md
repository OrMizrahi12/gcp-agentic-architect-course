---
name: kestrel-sla-check
description: Verifies Kestrel Dispatch parcel SLA routing logic and compliance rules before merging changes.
---

# Kestrel SLA Check

1. Inspect `sla_router.py` for duplicated surcharge math or missing `hazmat_manifest` signoff.
2. Run `python3 -m unittest discover -s . -v` to confirm every SLA contract passes.
3. Report queue, SLA hours, surcharge totals, and compliance status concisely.

# Kestrel Couriers Core Invariants (Plugin Always-On Rule)

- Normalize parcel tracking IDs to uppercase (`KSL-XXXX`) and require non-empty hub codes.
- Keep the five statuses in `VALID_STATUSES` unchanged: `label_created`, `in_transit`, `out_for_delivery`, `delivered`, and `exception`.
- Run `python3 -m unittest -v` after any Python code edit and include the passing test count in your summary.
- Keep `rules/AGENTS.md` concise because always-on rules share the 20,000-token aggregate rules budget.

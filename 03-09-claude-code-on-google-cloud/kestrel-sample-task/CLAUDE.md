# Kestrel Dispatch — Claude Code Workspace Rules (`CLAUDE.md`)

- Run `python3 -m unittest discover -s . -v` (or `pytest -q`) after any edit to `sla_router.py`.
- Keep `route_parcel()` pure and deterministic with zero external dependencies.
- Never use real customer domains or placeholder external domains in tests or docs; use Kestrel Dispatch tracking IDs (`KC-xxxx`).
- Preserve exact surcharge totals and `requires_compliance_signoff=True` for `hazmat_manifest=True`.

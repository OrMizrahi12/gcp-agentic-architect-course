# Kestrel Couriers Toolkit

Shareable Antigravity plugin packaging all five customization primitives for Kestrel Couriers' parcel tracking repositories:

- **Skill (`skills/kestrel-parcel-review/`)**: On-demand SLA review checklist and static AST helper (`kestrel-toolkit:kestrel-parcel-review`).
- **Rules (`rules/`)**: Always-on core invariants (`AGENTS.md`), Python glob rules (`python-standards.md`), and model-decided refund rules (`refund-policy.md`).
- **Lifecycle Hooks (`hooks.json` + `scripts/guard_hook.py`)**: Deterministic `PreToolUse` guard returning `allow`, `ask`, or `deny`.
- **MCP Server (`mcp_config.json` + `scripts/kestrel_local_mcp.py`)**: Local stdio parcel tracker (`kestrel-toolkit_kestrel-tracker`) with `purge_test_ledger` disabled and `lookup_parcel` eager.
- **Custom Subagent (`agents/kestrel-security-auditor.md`)**: Isolated read-only security auditor (`model: pro`, `commandExecutionPolicy: off`, `inheritMcp: false`).

## Validate and Install

```bash
agy plugin validate --strict ./kestrel-toolkit
agy plugin install ./kestrel-toolkit
agy plugin list --json
```

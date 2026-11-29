# Lesson 3.5 — Subagents and Plugins

This folder contains the standalone read-only custom subagent definition, complete 5-primitive **Google Antigravity** plugin bundle (`kestrel-toolkit/`), sample legacy Gemini CLI extension (`sample-gemini-extension/kestrel-legacy-ext/`), Kestrel Couriers legacy parcel tracker and unit tests, Section `2.2` four-way plugin/extension disambiguation card, and cleanup verification script for **Lesson 3.5: Subagents and plugins** in the *Google Cloud Certified Professional Agentic Architect* course (Exam Guide Section `2.2`).

All subagent paths, YAML frontmatter keys, plugin v1 schema fields, `<plugin>:<skill>` / `<plugin>_<server>` namespaces, path-variable rules (`${PLUGIN_ROOT}` vs. relative `hooks.json` paths), `agy plugin import` conversion flows, and the four-way "plugin / extension" disambiguation matrix were verified against official documentation on **November 25, 2026**.

## Files in this kit

- [`.agents/agents/kestrel-security-auditor.md`](.agents/agents/kestrel-security-auditor.md) — Workspace-scoped read-only custom subagent (`tools: [view_file, grep_search, find_by_name, send_message]`, `subagent: true`, `mainAgent: false`, `model: pro`, quoted `commandExecutionPolicy: "off"`, `inheritMcp: false`, `skills: [skills/kestrel-parcel-review]`).
- [`.agents/skills/kestrel-parcel-review/`](.agents/skills/kestrel-parcel-review/SKILL.md) — Workspace skill referenced by the subagent (`SKILL.md`, `references/sla-checklist.md`, `scripts/check_sla_fields.py`).
- [`kestrel-toolkit/`](kestrel-toolkit/plugin.json) — Complete versioned 5-primitive Antigravity plugin bundle (`plugin.json` v1 schema, `README.md`, `assets/logo.svg`, `skills/kestrel-parcel-review/`, `rules/AGENTS.md` + `python-standards.md` + `refund-policy.md`, `hooks.json` with relative `./scripts/guard_hook.py`, `mcp_config.json` with `${PLUGIN_ROOT}/scripts/kestrel_local_mcp.py`, and `agents/kestrel-security-auditor.md` — stored in `agents/`, never `subagents/`).
- [`sample-gemini-extension/kestrel-legacy-ext/`](sample-gemini-extension/kestrel-legacy-ext/gemini-extension.json) — Legacy Gemini CLI extension (`gemini-extension.json`, `commands/check-exceptions.toml`, `GEMINI.md`, `kestrel_local_mcp.py`) ready to stage under `~/.gemini/extensions/` and convert with `agy plugin import gemini`.
- [`tracking_service.py`](tracking_service.py) — Kestrel Couriers' legacy parcel tracking service (`lookup_parcel`, `update_status`, `summary_report`, global mutable `PARCEL_LEDGER`, and high-value exception `KSL-2088`).
- [`test_tracking.py`](test_tracking.py) — Five unit tests (`unittest` / `pytest` compatible) protecting `tracking_service.py`.
- [`fixtures/billing_policy.json`](fixtures/billing_policy.json) — Protected billing policy fixture (`high_value_exception_usd: 100.0`) inspected by `kestrel-security-auditor`.
- [`four-plugins-disambiguation-card.md`](four-plugins-disambiguation-card.md) — Exam-facts card covering custom subagents, 5-primitive Antigravity plugins, the four different things called "plugins" or "extensions" (Antigravity Plugin, IDE Extension, ADK `BasePlugin`, CLI / Tool Extension), named Section `2.2` exam traps, and teardown steps.
- [`cleanup.sh`](cleanup.sh) — Local cleanup check (`--dry-run` default, `--apply` to remove local `__pycache__` / `.pytest_cache`) verifying uninstalled plugins, removed temporary legacy extension, unset ADC shell variables, workspace files, and **`$0.00/hr` idle** cost.

## Prerequisites

- Python `>= 3.11` (standard library `unittest` and `tomllib` run all offline checks with zero extra installs)
- [`uv`](https://docs.astral.sh/uv/) (optional, for running `pytest` without a global install)
- Antigravity CLI (`agy`) for plugin validation, installation, extension import, and optional live subagent delegation (Google Cloud Pay-As-You-Go ADC is only needed for the single live `agy -p` audit)

## Quick start (offline & local, `$0.00`)

```bash
# 1. Inspect the workspace read-only subagent and 5-primitive plugin layout
cat .agents/agents/kestrel-security-auditor.md
find kestrel-toolkit -maxdepth 3 | sort

# 2. Run the bundled SLA helper script (--help first, then inspect tracking_service.py)
python3 -B kestrel-toolkit/skills/kestrel-parcel-review/scripts/check_sla_fields.py --help
python3 -B kestrel-toolkit/skills/kestrel-parcel-review/scripts/check_sla_fields.py tracking_service.py

# 3. Verify the Kestrel Couriers legacy tracker baseline (5/5 tests pass)
python3 -B -m unittest discover -v

# Or run with pytest via uv
uv run --with pytest pytest -q

# 4. Review the four-way "plugin / extension" disambiguation & exam-traps card
cat four-plugins-disambiguation-card.md

# 5. Run the cleanup verification check ($0.00/hr idle)
./cleanup.sh --dry-run
```

## Live subagent, plugin & extension-conversion lab (`agy` CLI)

```bash
# 1. (Optional) Live read-only subagent audit via headless ADC Pay As You Go
export PROJECT_ID="$(gcloud config get-value project)"
export AGY_ADC_AUTH=true
export GOOGLE_CLOUD_QUOTA_PROJECT="$PROJECT_ID"
export GOOGLE_CLOUD_LOCATION="global"

agy -p "Delegate a read-only security and SLA audit of tracking_service.py to kestrel-security-auditor using invoke_subagent. Do not edit files." \
  --output-format stream-json

# 2. Validate, install, and inspect the 5-primitive Antigravity plugin ($0.00 local)
agy plugin validate --strict ./kestrel-toolkit
agy plugin install ./kestrel-toolkit
agy plugin list --json

# 3. Stage the legacy Gemini CLI extension and convert it with one command ($0.00 local)
mkdir -p ~/.gemini/extensions
cp -r sample-gemini-extension/kestrel-legacy-ext ~/.gemini/extensions/kestrel-legacy-ext
agy plugin import gemini

# 4. Verify the converted native plugin alongside kestrel-toolkit
find ~/.gemini/config/plugins/kestrel-legacy-ext -maxdepth 3 | sort
agy plugin list

# 5. Clean up installed test plugins, temporary legacy extension, and shell auth variables
agy plugin uninstall kestrel-legacy-ext
agy plugin uninstall kestrel-toolkit
rm -r ~/.gemini/extensions/kestrel-legacy-ext
unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_CLOUD_LOCATION
python3 -B -m unittest discover -v
./cleanup.sh --dry-run
```

## Cost & cleanup

- **Local files, subagent definition, `agy plugin validate`/`install`/`import`, and unit tests:** `$0.00`.
- **Optional live subagent audit:** One short `agy -p` run on Gemini 4 Hydrogen (`global`) costs **under `$0.01`**.
- **Idle cost:** **`$0.00/hr`** — this lesson provisions zero persistent cloud infrastructure. Run `./cleanup.sh --apply` to remove any local Python cache directories.

## Official documentation (verified 2026-11-25)

- Custom subagents: https://antigravity.google/docs/subagents/
- Plugins overview & CLI: https://antigravity.google/docs/plugins/
- Build plugins & path variables: https://antigravity.google/docs/build-plugins/
- Plugin v1 JSON schema: https://antigravity.google/schemas/v1/plugin.json
- Customization discovery & namespaces: https://antigravity.google/docs/customization-discovery/
- Migrating from Gemini CLI: https://antigravity.google/docs/cli/gcli-migration/
- Antigravity IDE extensions: https://antigravity.google/docs/ide/extensions/
- Antigravity SDK subagents: https://antigravity.google/docs/sdk/subagents/
- ADK Plugins (`BasePlugin`): https://google.github.io/adk-docs/plugins/
- Agents CLI Extensions: https://google.github.io/agents-cli/guide/extensions/

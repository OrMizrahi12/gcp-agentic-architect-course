# Lesson 3.2 — Connecting MCP Servers to a Coding Agent

This folder contains the standalone local stdio MCP server, workspace MCP configuration, scoped CLI permissions template, Kestrel Couriers legacy tracker baseline and unit tests, Section `2.1` governance cheat sheet, and cleanup verification script for **Lesson 3.2: Connecting MCP servers to a coding agent** in the *Google Cloud Certified Professional Agentic Architect* course (Exam Guide Section `2.1`).

All Antigravity MCP config paths, Streamable HTTP rules, Google Cloud managed MCP endpoints, IAM roles (`roles/mcp.toolUser` + product roles), tool filtering precedence, lazy tool loading cache paths, and Gemini Enterprise admin allowlist schemas were verified against official Google Antigravity and Google Cloud documentation on **November 25, 2026**.

## Files in this kit

- [`kestrel_local_mcp.py`](kestrel_local_mcp.py) — Zero-dependency Python standard library JSON-RPC 2.0 local **stdio** MCP server exposing three tools against Kestrel's parcel ledger: `lookup_parcel` (read-only, promoted to `"eager": true` in workspace config), `check_sla_risk` (read-only, lazy-loaded by default), and `purge_test_ledger` (destructive fixture reset hidden via `disabledTools`). Writes all diagnostics strictly to `stderr` so `stdout` stays valid newline-delimited JSON-RPC 2.0.
- [`tracking_service.py`](tracking_service.py) — Kestrel Couriers' legacy parcel tracking service (`lookup_parcel`, `update_status`, `summary_report`, and in-memory `PARCEL_LEDGER` with `KSL-1042`, `KSL-2088`, and `KSL-3105`), imported by `kestrel_local_mcp.py` when present in the same directory.
- [`test_tracking.py`](test_tracking.py) — Five unit tests (`unittest` / `pytest` compatible) verifying parcel lookup normalization, unknown tracking IDs, status transitions, input validation errors, and exception reporting.
- [`mcp_config_workspace.json`](mcp_config_workspace.json) — Ready-to-stage workspace MCP configuration (copy to `.agents/mcp_config.json`) wiring both:
  - `kestrel-tracker` (local `stdio`, `disabledTools: ["purge_test_ledger"]`, selective `tools.lookup_parcel.eager: true`), and
  - `gcp-bigquery` (remote **Streamable HTTP** `https://bigquery.googleapis.com/mcp`, `"authProviderType": "google_credentials"` over ADC, and `enabledTools` allowlisting the five read-only tools while hiding `execute_sql`).
- [`settings.json`](settings.json) — Scoped Antigravity CLI permissions template (`~/.gemini/antigravity-cli/settings.json`) granting `mcp(kestrel-tracker/*)` and `mcp(gcp-bigquery/*)` so headless `agy -p` runs do not soft-deny unconfigured MCP tools (which default to `Ask` mode).
- [`mcp-governance-cheat-sheet.md`](mcp-governance-cheat-sheet.md) — Section `2.1` quick-reference card covering workspace vs. global vs. plugin config scopes, stdio vs. Streamable HTTP rules, Google Cloud managed MCP IAM (`roles/mcp.toolUser` + product roles), tool filtering vs. lazy/eager loading, Gemini Enterprise Admin Allowlist JSON (`local_servers` / `remote_servers`), four recurring exam decision rules and named traps, and lab cost/cleanup commands.
- [`cleanup.sh`](cleanup.sh) — Safe local cleanup check (`--dry-run` default, `--apply` to remove local `__pycache__` / `.pytest_cache`) verifying `.agents/mcp_config.json` removal, unset ADC shell variables, and **`$0.00/hr` idle** cloud cost.

## Prerequisites

- Python `>= 3.10` (standard library alone runs `kestrel_local_mcp.py` and all five unit tests)
- `jq` (optional, for pretty-printing JSON-RPC and headless CLI output)
- [`uv`](https://docs.astral.sh/uv/) (optional, for running `pytest`)
- Antigravity CLI (`agy`), Google Cloud SDK (`gcloud`), and a Google Cloud project with `bigquery.googleapis.com` enabled, Application Default Credentials configured, `roles/mcp.toolUser`, `roles/bigquery.jobUser`, and `roles/bigquery.dataViewer` (only needed for the live headless dual-MCP run)

## Quick start (offline & local, `$0.00`)

```bash
# 1. Verify the Kestrel Couriers legacy tracker baseline (5/5 tests pass)
python3 -B -m unittest discover -v

# Or run with pytest via uv
uv run --with pytest pytest -q

# 2. Test the local stdio MCP server directly over stdin/stdout JSON-RPC 2.0
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"check","version":"1"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"check_sla_risk","arguments":{"tracking_id":"KSL-2088"}}}' \
  | KESTREL_ENV=lab python3 -B ./kestrel_local_mcp.py \
  | tail -n 1 | jq -r '.result.content[0].text' | jq .

# 3. Inspect the Section 2.1 MCP governance cheat sheet and exam traps
cat mcp-governance-cheat-sheet.md

# 4. Run the cleanup verification check ($0.00/hr idle)
./cleanup.sh --dry-run
```

## Live dual-MCP verification with Antigravity CLI & BigQuery MCP

```bash
# 1. Confirm BigQuery API and Application Default Credentials (never print ADC JSON)
export PROJECT_ID="$(gcloud config get-value project)"
gcloud services enable bigquery.googleapis.com --project="$PROJECT_ID"
gcloud auth application-default login
gcloud auth application-default set-quota-project "$PROJECT_ID"

# Ensure your principal holds:
#   - roles/mcp.toolUser        (grants mcp.tools.call)
#   - roles/bigquery.jobUser
#   - roles/bigquery.dataViewer

# 2. Stage workspace MCP config and scoped Antigravity CLI tool permissions
mkdir -p .agents ~/.gemini/antigravity-cli
cp mcp_config_workspace.json .agents/mcp_config.json
cp settings.json ~/.gemini/antigravity-cli/settings.json

# 3. Configure headless ADC authentication (zero static API keys)
export AGY_ADC_AUTH=true
export GOOGLE_CLOUD_QUOTA_PROJECT="$PROJECT_ID"
export GOOGLE_CLOUD_LOCATION="global"

# 4. Run a single headless dual-MCP check across local stdio + remote BigQuery MCP
agy -p "Use kestrel-tracker for KSL-2088 SLA risk, use gcp-bigquery to list dataset IDs in $PROJECT_ID, and confirm if purge_test_ledger or execute_sql exist. 3 bullets." \
  --output-format json | jq '{status, duration_seconds, usage, response}'

# 5. Inspect default lazy-loaded tool schemas cached on disk (filtered tools are absent)
ls -1 ~/.gemini/antigravity-cli/mcp/kestrel-tracker ~/.gemini/antigravity-cli/mcp/gcp-bigquery
cat ~/.gemini/antigravity-cli/mcp/kestrel-tracker/check_sla_risk.json

# 6. Clean up temporary workspace config, unset ADC vars, and re-verify
rm -f .agents/mcp_config.json
unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_CLOUD_LOCATION
python3 -B -m unittest discover -v
./cleanup.sh --dry-run
```

## Cost & cleanup

- **Local unit tests & stdio JSON-RPC checks:** `$0.00`.
- **BigQuery MCP metadata (`list_dataset_ids`):** `$0.00`.
- **Live headless `agy -p` dual-MCP check:** Well under `$0.01` at Gemini 4 Hydrogen `global` rates (`$1.50` / 1M input tokens, `$7.50` / 1M output tokens).
- **Idle cost:** **`$0.00/hr`** — this lesson provisions zero persistent cloud infrastructure. Run `./cleanup.sh --apply` to remove any local Python cache directories.

## Official documentation (verified 2026-11-25)

- Antigravity MCP Servers & Config Schema: https://antigravity.google/docs/mcp/
- Antigravity SDK MCP Support: https://antigravity.google/docs/sdk/mcp/
- Antigravity Customization Discovery: https://antigravity.google/docs/customization-discovery/
- Antigravity Permissions & Headless Mode: https://antigravity.google/docs/permissions/ and https://antigravity.google/docs/cli/headless/
- Google Cloud MCP Servers Overview: https://docs.cloud.google.com/mcp/overview
- Google Cloud MCP Supported Products: https://docs.cloud.google.com/mcp/supported-products
- Authenticate to Google Cloud MCP Servers: https://docs.cloud.google.com/mcp/authenticate-mcp
- Control MCP Use with IAM (`roles/mcp.toolUser` & Deny Policies): https://docs.cloud.google.com/mcp/control-mcp-use-iam
- Use the BigQuery MCP Server: https://docs.cloud.google.com/bigquery/docs/use-bigquery-mcp
- Gemini Enterprise AI Developer Tools Settings (Admin Allowlist): https://docs.cloud.google.com/gemini/enterprise/docs/ai-developer-tools-settings

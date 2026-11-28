# Lesson 5.6 — Google Cloud MCP Servers

This folder contains the standalone Kestrel Couriers `Dispatch` ADK `2.15.1` agent (`kestrel_mcp_agent/`), BigQuery dataset and Dual-Gate IAM setup script (`setup_bigquery_mcp.sh`), live & offline MCP tool-catalog and query inspector (`inspect_mcp_tools.py`), Exam Section `3.2` quick-reference card (`gcp-managed-mcp-card.md`), stdlib unit test suite (`7` tests), and mandatory cloud teardown script (`cleanup.sh` -> `$0.00/hr` idle) for **Lesson 5.6: Google Cloud MCP servers** in the *Google Cloud Certified Professional Agentic Architect* course.

All managed remote MCP endpoints (`https://bigquery.googleapis.com/mcp`, `https://sqladmin.googleapis.com/mcp` and `/mcp/readonly`, `https://firestore.googleapis.com/mcp`, `https://spanner.googleapis.com/mcp`, `https://alloydb.googleapis.com/mcp`, `https://redis.googleapis.com/mcp`, `https://storage.googleapis.com/storage/mcp`, `https://mapstools.googleapis.com/mcp`), stateless MCP `2026-07-28` over Streamable HTTP, March 17, 2026 enablement (`gcloud services enable` replacing preview enablement and the retired `gcp.managed.allowedMCPServices` org policy), Dual-Gate IAM (`roles/mcp.toolUser` + underlying service roles + IAM Deny Policies on `mcp.googleapis.com/tools.call`), BigQuery MCP limits (`3`-minute runtime, `3,000`-row cap, `goog-mcp-server:true` job label), and `google-adk[mcp]==2.15.1` (`McpToolset`, `StreamableHTTPConnectionParams`, `tool_filter`, dynamic `header_provider`) were verified live against official Google Cloud and ADK documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_mcp_agent/`](kestrel_mcp_agent/) — Synchronous ADK `2.15.1` agent (`kestrel_dispatch_mcp`):
  - [`kestrel_mcp_agent/agent.py`](kestrel_mcp_agent/agent.py) — Defines `READONLY_BQ_TOOLS` (`5`-tool allowlist keeping `execute_sql_readonly` and stripping `execute_sql` / `cancel_job`), `DynamicGcpTokenProvider` (`header_provider` refreshing ADC OAuth 2.0 bearer tokens + `x-goog-user-project` on demand), `build_bigquery_toolset()`, `build_cloudsql_readonly_toolset()` (`/mcp/readonly` server-side toolset URL), and synchronous `root_agent`.
  - [`kestrel_mcp_agent/__init__.py`](kestrel_mcp_agent/__init__.py) — Package export for `root_agent`.
- [`setup_bigquery_mcp.sh`](setup_bigquery_mcp.sh) — Idempotent workflow script supporting `--step enable-mcp | dataset | iam | all`, `--project`, `--member`, and offline `--dry-run`. Enables `bigquery.googleapis.com`, creates `kestrel_ops.parcel_delays` (6 Kestrel parcel delay rows), and grants `roles/mcp.toolUser` + `roles/bigquery.jobUser` + `roles/bigquery.dataViewer` (omitting `roles/bigquery.dataEditor`).
- [`inspect_mcp_tools.py`](inspect_mcp_tools.py) — Stdlib JSON-RPC over Streamable HTTP client supporting `--compare` (live unauthenticated `tools/list` comparing BigQuery `9 -> 5` via `tool_filter` and Cloud SQL `15 -> 6` via `/mcp/readonly`), `--check-iam` (Dual-Gate IAM diagnostic matrix), `--query` (live `execute_sql_readonly` hub delay summary), and `--offline-test`.
- [`gcp-managed-mcp-card.md`](gcp-managed-mcp-card.md) — One-page Exam Section `3.2` reference card covering verified managed MCP endpoints, March 2026 enablement and Dual-Gate IAM rules, server-side toolsets vs ADK `tool_filter`, the three-way architecture boundary (Managed MCP vs MCP Toolbox for Databases vs Custom Cloud Run MCP), and four named exam traps.
- [`test_gcp_mcp_lab.py`](test_gcp_mcp_lab.py) — `7` pure-stdlib unit tests verifying the `5`-tool read-only allowlist, dynamic OAuth token expiry refresh (`refresh_count` `1 -> 1 -> 2`), Dual-Gate IAM matrix (`403` on missing Gate 1 or Gate 2, least privilege, non-Cloud Maps server), verified endpoints, terminal width (`<= 76` chars), script syntax & dry-run, and hygiene checks.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default; `--apply` deletes `kestrel_ops`, keeps `bigquery.googleapis.com` enabled at `$0.00/hr` idle unless `--disable-api` is passed, and confirms zero idle fees).

## Quick start (offline, `$0.00/hr`)

Works out of the box with Python 3 standard library only (no Google Cloud project or billing required):

```bash
# 1. Run all 7 offline unit tests
python3 test_gcp_mcp_lab.py

# 2. Preview catalog comparison, Dual-Gate IAM matrix, and setup/cleanup offline
python3 inspect_mcp_tools.py --offline-test
./setup_bigquery_mcp.sh --step all --dry-run
./cleanup.sh --dry-run

# 3. Review the Exam Section 3.2 reference card
cat gcp-managed-mcp-card.md
```

## Live Google Cloud run (Python 3.12+, `google-adk[mcp]==2.15.1`)

Authenticate with `gcloud auth login` and `gcloud auth application-default login`, then set `PROJECT_ID` to your Google Cloud lab project:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "google-adk[mcp]==2.15.1"

export PROJECT_ID="<your-project-id>"

# 1. Enable BigQuery API (automatically activates https://bigquery.googleapis.com/mcp)
./setup_bigquery_mcp.sh --step enable-mcp --project "$PROJECT_ID"

# 2. Create kestrel_ops.parcel_delays (6 rows)
./setup_bigquery_mcp.sh --step dataset --project "$PROJECT_ID"

# 3. Inspect live unauthenticated tools/list (BigQuery 9->5, Cloud SQL 15->6)
python3 inspect_mcp_tools.py --compare

# 4. Bind Dual-Gate least-privilege IAM roles (MCP Tool User + BigQuery Job User & Data Viewer)
./setup_bigquery_mcp.sh --step iam --project "$PROJECT_ID"
python3 inspect_mcp_tools.py --check-iam --project "$PROJECT_ID"

# 5. Execute a live read-only query over https://bigquery.googleapis.com/mcp
python3 inspect_mcp_tools.py --query --project "$PROJECT_ID"

# 6. Mandatory teardown: delete kestrel_ops -> $0.00/hr idle cost
./cleanup.sh --dry-run --project "$PROJECT_ID"
./cleanup.sh --apply --project "$PROJECT_ID"
```

## Cleanup & cost notes

- Google Cloud managed remote MCP endpoints carry **`$0.00/hr` idle fees** — you pay only for underlying Google Cloud API usage (such as BigQuery query bytes scanned).
- Running `./cleanup.sh --apply` deletes the `kestrel_ops` BigQuery dataset so no storage remains in your lab project. Pass `--disable-api` if you also want to disable `bigquery.googleapis.com`.

## Official documentation (verified 2026-11-26)

- **Google Cloud MCP Overview:** https://docs.cloud.google.com/mcp/overview
- **Supported MCP Products & Endpoints:** https://docs.cloud.google.com/mcp/supported-products
- **MCP Release Notes (Mar 17, 2026 enablement & org policy update):** https://docs.cloud.google.com/mcp/release-notes
- **Enable and Disable MCP Servers:** https://docs.cloud.google.com/mcp/enable-disable-mcp-servers
- **MCP Access Control (Dual-Gate IAM):** https://docs.cloud.google.com/mcp/access-control
- **Control MCP Use with IAM Allow/Deny Policies:** https://docs.cloud.google.com/mcp/control-mcp-use-iam
- **Prevent Read-Write Tool Use (`tool.isReadOnly`):** https://docs.cloud.google.com/mcp/prevent-read-write-tool-use
- **Control MCP Use with VPC Service Controls:** https://docs.cloud.google.com/mcp/control-mcp-use-vpc-sc-perimeter
- **Use BigQuery Remote MCP Server:** https://docs.cloud.google.com/bigquery/docs/use-bigquery-mcp
- **Use Cloud SQL Remote MCP Server & Toolsets:** https://docs.cloud.google.com/sql/docs/postgres/use-cloudsql-mcp
- **Use Firestore Remote MCP Server:** https://docs.cloud.google.com/firestore/native/docs/use-firestore-mcp
- **Use Cloud Storage Remote MCP Server (`/storage/mcp`):** https://docs.cloud.google.com/storage/docs/use-cloud-storage-mcp
- **ADK MCP Tools (`google-adk[mcp]`):** https://adk.dev/tools-custom/mcp-tools/index.md
- **ADK MCP Production Deployment (`header_provider` & sync agents):** https://adk.dev/tools-custom/mcp-tools/deployment/index.md

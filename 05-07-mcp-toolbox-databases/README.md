# Lesson 5.7 — MCP Toolbox for Databases

This folder contains the standalone Kestrel Couriers `Dispatch` MCP Toolbox for Databases lab (`tools.yaml` v1.18.0 flat multi-document configuration, `tools_auth_example.yaml` multi-tenant OIDC & `secure: true` reference, `schema_and_seed.sql` synthetic PostgreSQL 16 schema and seed data, `deploy_toolbox_cloud_run.sh` private Cloud Run deployment script, `kestrel_toolbox_agent/` ADK 2.15.1 client with all three Python paths plus live SQL injection probe, `mcp-toolbox-decision-card.md` Section 3.2 quick-reference card, `test_toolbox_lab.py` 7-test local suite, and mandatory `cleanup.sh` Cloud SQL teardown script back to `$0.00/hr`) for **Lesson 5.7: MCP Toolbox for Databases** in the *Google Cloud Certified Professional Agentic Architect* course.

All APIs (`googleapis/mcp-toolbox v1.18.0`, `google-adk 2.15.1`, `toolbox-adk 1.4.0`, `toolbox-core 1.4.0`), flat multi-document `tools.yaml` syntax (`--config`, removal of legacy `--tools_file`, default disabling of `/api`), Cloud SQL Go Connector mTLS pooling, `readOnly: true` session locking, OIDC `Authenticated Parameters` (`authServices` JWT `sub` claim binding), `secure: true` out-of-band parameters under MCP `2026-07-28`, private Cloud Run deployment (`--no-allow-unauthenticated`, `--min-instances=0`), Managed Cloud SQL MCP (`sqladmin.googleapis.com/mcp`) boundaries, and Cloud SQL idle IPv4 pricing were verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`tools.yaml`](tools.yaml) — Deployable `v1.18.0` flat multi-document MCP Toolbox configuration (`---` separated) defining `kind: source` (`cloud-sql-postgres` with `${ENV}` substitution), three parameterized `$1..$3` `postgres-sql` tools (`lookup_parcel_by_tracking`, `list_delayed_parcels_by_hub`, `log_refund_escalation`), and two role-scoped `kind: toolset` bundles (`dispatch_readonly` vs `dispatch_supervisor`).
- [`tools_auth_example.yaml`](tools_auth_example.yaml) — Exam Section 3.2 multi-tenant security reference demonstrating `readOnly: true` engine locks, `kind: authService` (`type: google`), `authRequired`, OIDC `Authenticated Parameters` (`authServices` `field: sub` into `$1`), and `secure: true` parameters hidden from the LLM schema (`secure_params`).
- [`schema_and_seed.sql`](schema_and_seed.sql) — Idempotent PostgreSQL 16 DDL (`parcels` and `refund_requests`) plus six synthetic Kestrel Couriers parcels (`KC-88412`, `KC-88452`, etc.; zero PII, zero real domains).
- [`kestrel_toolbox_agent/`](kestrel_toolbox_agent/) — ADK `2.15.1` Dispatch agent package:
  - [`kestrel_toolbox_agent/agent.py`](kestrel_toolbox_agent/agent.py) — Implements all three Python integration paths (`ToolboxSyncClient`, ADK native `ToolboxToolset` with `CredentialStrategy.workload_identity`, and standard `McpToolset` targeting `/mcp/dispatch_readonly`), plus `--probe` (least-privilege + SQL injection test) and `--query` live runner.
  - [`kestrel_toolbox_agent/__init__.py`](kestrel_toolbox_agent/__init__.py) — Package export.
- [`deploy_toolbox_cloud_run.sh`](deploy_toolbox_cloud_run.sh) — Idempotent deployment workflow supporting `--step sql | secret | deploy | test | cleanup | all`, `--dry-run`, and `--local-pg` for private Cloud Run (`--no-allow-unauthenticated`, `--add-cloudsql-instances`, Secret Manager mounts, official Artifact Registry image `us-central1-docker.pkg.dev/database-toolbox/toolbox/toolbox:latest`).
- [`mcp-toolbox-decision-card.md`](mcp-toolbox-decision-card.md) — One-page Exam Section 3.2 reference comparing Managed Cloud SQL MCP (`L5.6`) vs MCP Toolbox (`L5.7`) vs Custom Cloud Run MCP (`L5.8`), `tools.yaml` anatomy, Cloud Run security/cost posture, and four named Section 3.2 exam traps.
- [`test_toolbox_lab.py`](test_toolbox_lab.py) — `7` local unit tests (`unittest` + PyYAML) validating v1.18.0 flat multi-doc schema, prepared-statement `$1` SQL safety, least-privilege toolset split, OIDC/secure auth reference YAML, seed SQL, script syntax & dry runs, and formatting hygiene.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default; `--apply` deletes Cloud Run Toolbox, Secret Manager secrets, the dedicated `kestrel-toolbox-sa` service account, and the Cloud SQL instance via `gcloud sql instances delete` to return idle cost to `$0.00/hr`).

## Quick start (offline, `$0.00/hr`)

Requires Python 3.10+ and `PyYAML` (no Google Cloud project or billing required):

```bash
# 1. Run all 7 local unit tests
python3 -m unittest test_toolbox_lab.py -v

# 2. Preview all deployment steps offline
./deploy_toolbox_cloud_run.sh --step all --dry-run

# 3. Preview local PostgreSQL dry run and cleanup dry run
./deploy_toolbox_cloud_run.sh --local-pg --dry-run
./cleanup.sh --dry-run
```

## Live Google Cloud run (Python 3.12+, `google-adk[toolbox]`)

Authenticate with `gcloud auth login` and `gcloud auth application-default login`, set `PROJECT_ID`, and enable `sqladmin.googleapis.com`, `run.googleapis.com`, `secretmanager.googleapis.com`, and `iam.googleapis.com`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "google-adk[toolbox]" pyyaml

export PROJECT_ID="<your-project-id>"
export REGION="us-central1"

# 1. Provision Cloud SQL Postgres 16 (db-f1-micro) and seed schema_and_seed.sql (~9 min)
./deploy_toolbox_cloud_run.sh --step sql

# 2. Create dedicated kestrel-toolbox-sa (cloudsql.client + secretAccessor) & Secret Manager secrets
./deploy_toolbox_cloud_run.sh --step secret

# 3. Deploy MCP Toolbox privately on Cloud Run (--no-allow-unauthenticated, --min-instances=0)
./deploy_toolbox_cloud_run.sh --step deploy
source .toolbox_deploy.env

# 4. Run the least-privilege and SQL injection probe (KC-88412' OR '1'='1 -> null)
python3 -m kestrel_toolbox_agent.agent --probe

# 5. Query live Cloud SQL through ADK ToolboxToolset (Gemini 3.8 Flash)
python3 -m kestrel_toolbox_agent.agent --mode toolset \
  --query "Check status of parcel KC-88412 and list ORD-HUB parcels delayed 10 hours or more; also file a refund escalation for KC-88412."

# 6. Mandatory teardown: delete Cloud Run, secrets, SA, and Cloud SQL back to $0.00/hr
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cleanup & cost hygiene

- **Do not merely stop Cloud SQL:** Cloud Run Toolbox scales to `$0.00/hr` idle (`--min-instances=0`), but a **stopped** Cloud SQL `db-f1-micro` instance continues billing SSD storage (`~$0.17/GiB-mo`) plus `$0.01/hr` for its idle public IPv4 address. Always run `./cleanup.sh --apply` (which executes `gcloud sql instances delete`) when finished with the lab.

## Official documentation (verified 2026-11-26)

- **MCP Toolbox for Databases (GitHub & Releases):** https://github.com/googleapis/mcp-toolbox
- **MCP Toolbox Configuration Reference:** https://mcp-toolbox.dev/documentation/configuration/
- **Cloud SQL for PostgreSQL Source Integration:** https://mcp-toolbox.dev/integrations/cloud-sql-pg/source/
- **PostgreSQL SQL Tool (`postgres-sql`):** https://mcp-toolbox.dev/integrations/postgres/tools/postgres-sql/
- **Connect via MCP Client (Streamable HTTP):** https://mcp-toolbox.dev/documentation/connect-to/mcp-client/
- **ADK Integration — MCP Toolbox for Databases:** https://adk.dev/integrations/mcp-toolbox-for-databases/
- **Google Cloud Managed MCP Supported Products:** https://docs.cloud.google.com/mcp/supported-products
- **Cloud SQL for PostgreSQL Managed MCP Reference:** https://docs.cloud.google.com/sql/docs/postgres/reference/mcp/postgres/mcp
- **Host MCP Servers on Cloud Run:** https://docs.cloud.google.com/run/docs/host-mcp-servers
- **Cloud SQL Pricing:** https://cloud.google.com/sql/pricing

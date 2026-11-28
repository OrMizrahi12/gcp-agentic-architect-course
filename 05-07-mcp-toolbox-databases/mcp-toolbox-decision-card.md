# Exam Section 3.2 Decision Card: MCP Toolbox for Databases (L5.7)
# Verified 2026-11-26: googleapis/mcp-toolbox v1.18.0, toolbox-adk 1.4.0,
# toolbox-core 1.4.0, google-adk 2.15.1, Cloud SQL MCP (2026-11-24).

## 1. Choose the Right Integration Layer (L5.6 vs L5.7 vs L5.8)

| Constraint          | Managed MCP 5.6  | Toolbox (5.7)   | Custom (5.8) |
|---------------------|------------------|-----------------|--------------|
| Hosting & ops       | Google (0 ops)   | Self (CloudRun) | Self (Run)   |
| Cloud SQL scope     | Admin + raw SQL  | Curated $1 SQL  | Custom code  |
| Blocks LLM raw SQL  | No (execute_sql) | YES (tools.yaml)| Manual       |
| Central DB pool     | No (Data API)    | YES (Go Conn)   | Manual       |
| OIDC Auth Params    | No               | YES (JWT -> $1) | Manual       |
| Secure hidden param | No               | YES (secure)    | Manual       |
| Engine readOnly     | readonly tool    | YES (session)   | Manual       |
| Supported backends  | GCP APIs only    | 30+ DBs         | Any API      |
| Best exam fit       | Ad-hoc ops/BQ    | Prod DB layer   | Internal API |

Note: Agent Runtime CANNOT host custom MCP servers. Host MCP Toolbox and
custom Streamable HTTP MCP servers on Cloud Run or GKE (never stdio on Run).

## 2. tools.yaml v1.18.0 Anatomy & ADK Client Options

- Multi-document flat YAML (separated by `---`, loaded via `--config`):
  1. `kind: source` (`type: cloud-sql-postgres` via Go Connector mTLS +
     `roles/cloudsql.client`, or `type: postgres`, BigQuery, AlloyDB,
     Spanner, Firestore, Redis, Neo4j, Looker, Snowflake -- 30+ sources).
  2. `kind: authService` (`type: google` or `generic` OIDC clientId).
  3. `kind: tool` (`type: postgres-sql`, prepared statement `$1`, `$2`,
     `annotations.readOnlyHint`, `authRequired`, `authServices` JWT claim
     mapping, or `secure: true` hidden from LLM `inputSchema`).
  4. `kind: toolset` (or `kind: group`): least-privilege bundles such as
     `dispatch_readonly` vs `dispatch_supervisor`.
- Legacy `/api` is disabled by default in v1.0+; all SDKs speak MCP
  Streamable HTTP (`2026-07-28`) at `/mcp` or `/mcp/{toolset_name}`:
  - ADK native (`google-adk[toolbox]`): `ToolboxToolset(server_url=...,`
    `toolset_name="dispatch_readonly", credentials=CredentialStrategy.`
    `workload_identity(target_audience=...))`
  - Core SDK (`toolbox-core 1.4.0`): `ToolboxSyncClient(url, ...)`
    `.load_toolset("dispatch_readonly")`
  - Generic MCP (`McpToolset`): `StreamableHTTPConnectionParams` ->
    `https://<run-url>/mcp/dispatch_readonly` (note: native Toolbox
    Authenticated Parameters / Authorized Invocations require Toolbox SDKs).

## 3. Cloud Run Deployment Security & Cost Posture

- Official Artifact Registry image (in `us-central1`):
  `database-toolbox/toolbox/toolbox:latest`
- Private Cloud Run (`--no-allow-unauthenticated`, `--min-instances=0`):
  - Callers need `roles/run.invoker` + Google OIDC ID token.
  - Toolbox SA needs ONLY `roles/cloudsql.client` +
    `roles/secretmanager.secretAccessor` (zero DB passwords in agents!).
  - Cloud Run listens on `--port=8080`; harden with `--allowed-hosts` and
    `--allowed-origins`. Cloud Run IAP is currently unsupported by Toolbox.
  - Built-in OpenTelemetry (`--telemetry-otlp` / SDK `telemetry_enabled`).
- Cost trap: Cloud Run Toolbox scales to `$0.00/hr`, but Cloud SQL
  `db-f1-micro` bills `$0.0105/hr` + SSD (`~$0.17/GiB-mo`) + `$0.01/hr`
  idle IPv4 EVEN WHEN STOPPED. Always `gcloud sql instances delete`!

## 4. Four Named Exam Section 3.2 Traps

- TRAP 1 -- Letting the LLM pass `customer_id` as a normal string param:
  Prompt injection can swap another customer's ID. Bind `customer_id` from
  a verified OIDC JWT claim (`authServices: [{name: ..., field: sub}]`) or
  out-of-band `secure: true` (`secure_params`), never model arguments.
- TRAP 2 -- Confusing Cloud SQL Managed MCP with MCP Toolbox for prod apps:
  `sqladmin.googleapis.com/mcp` exposes admin ops and raw LLM-written SQL
  (`execute_sql`), with no curated `tools.yaml` contracts, no connection
  pooling across 50 agent replicas, and no OIDC parameter binding.
- TRAP 3 -- Using `templateParameters` (`{{.col}}`) for user values or
  giving agents direct DB credentials / raw `postgres-execute-sql`:
  `templateParameters` bypass prepared-statement escaping (SQLi risk!),
  and direct DB pools in 50 stateless replicas exhaust `max_connections`.
- TRAP 4 -- Deploying Toolbox with `--allow-unauthenticated` or only
  stopping Cloud SQL after a lab:
  Public Toolbox exposes internal SQL tools without `roles/run.invoker`,
  and a stopped Cloud SQL instance still bills SSD storage + idle IPv4.

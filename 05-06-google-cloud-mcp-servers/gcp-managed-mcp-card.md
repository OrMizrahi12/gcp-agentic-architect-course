# Exam Card 5.6 — Google Cloud Managed MCP Servers (Section 3.2)

Verified against official Google Cloud and ADK documentation on **2026-11-26**.

## 1. Verified Managed Remote MCP Endpoints (MCP 2026-07-28, Streamable HTTP)

| Product | Managed Remote MCP Endpoint | Scope / Notes (live check 2026-11-26) |
|---|---|---|
| **BigQuery** | `https://bigquery.googleapis.com/mcp` | 9 tools (`execute_sql_readonly`, `execute_sql`, `list_dataset_ids`, `get_dataset_info`, `list_table_ids`, `get_table_info`, `get_query_results`, `get_job`, `cancel_job`). Jobs tagged `goog-mcp-server:true`; 3 min timeout; 3,000 row cap. |
| **Cloud SQL** | `https://sqladmin.googleapis.com/mcp` | 15 tools full catalog; **server-side toolsets**: `/mcp/readonly` (6 tools), `/mcp/instance_manage` (7), `/mcp/query_execution` (6). OAuth/IAM only (no API keys). |
| **Firestore** | `https://firestore.googleapis.com/mcp` | 23 tools (documents, collections, databases, indexes, backups). |
| **Spanner** | `https://spanner.googleapis.com/mcp` | 16 tools (`execute_sql_readonly`, `execute_sql`, DDL, instances, sessions). |
| **AlloyDB for PostgreSQL** | `https://alloydb.googleapis.com/mcp` | 17 tools (`execute_sql_read_only`, `execute_sql`, clusters, backups). Regional preview: `https://alloydb.REGION.rep.googleapis.com/mcp`. |
| **Memorystore** | `https://redis.googleapis.com/mcp` | 25 tools (Redis & Redis Cluster). Valkey uses `https://memorystore.googleapis.com/mcp`. |
| **Cloud Storage** | `https://storage.googleapis.com/storage/mcp` | 10 tools. **Watch the `/storage/mcp` path!** |
| **Agent Platform** | `https://aiplatform.googleapis.com/mcp/<toolset>` | Server-side toolsets (`/models`, `/retrieval`, `/evaluation`, `/generate`, `/endpoints`, etc.). |
| **Maps Grounding Lite** | `https://mapstools.googleapis.com/mcp` | **Google (non-Cloud) MCP server**: API key auth; does **NOT** use `roles/mcp.toolUser` or IAM allow/deny policies. |

- **Stateless core (MCP 2026-07-28, GA May 1, 2026):** Self-describing HTTP POST requests; no `initialize` handshake or `Mcp-Session-Id`. `tools/list` requires no authentication.

## 2. Enablement & Dual-Gate IAM Security

### Service Enablement (March 17, 2026 change!)
```bash
gcloud services enable bigquery.googleapis.com --project="$PROJECT_ID"
```
- **Since March 17, 2026:** Enabling the product API automatically enables its managed remote MCP server. The older preview `gcloud beta services mcp enable` command is no longer needed.
- **Org Policy deprecated (March 17, 2026):** `gcp.managed.allowedMCPServices` is deprecated and no longer works. Restrict MCP services and tools with **IAM Allow/Deny Policies** on `mcp.googleapis.com/tools.call`.

### Dual-Gate IAM (Both Gates Required!)
1. **Gate 1 — MCP Endpoint Layer:** `roles/mcp.toolUser` (`mcp.tools.call` on the project).
2. **Gate 2 — Underlying Service Layer:** Least-privilege data/job roles for that product:
   - BigQuery read-only: `roles/bigquery.jobUser` (`bigquery.jobs.create`) + `roles/bigquery.dataViewer` (`bigquery.tables.getData`). Do **not** grant `roles/bigquery.dataEditor` for read-only agents.
   - Firestore read-only: `roles/datastore.viewer` (or `roles/datastore.user` for read-write).
   - Cloud SQL read-only: `roles/cloudsql.viewer` (+ `roles/cloudsql.StudioUser` for SQL queries).

### IAM Governance Attributes (for `mcp.tools.call`)
- **IAM Deny Policy attributes:** `resource.service`, `tool.name`, `api.getAttribute('mcp.googleapis.com/tool.isReadOnly', false) == false`, `request.auth.oauth.client_id`.
- **IAM Allow Policy attributes:** `resource.service`, `tool.name` (managed via `gcloud`, not Console).
- **VPC Service Controls:** `api.mcp.is_mcp`, `api.mcp.tool.is_read_only`.
- **Model Armor floor settings:** `--add-integrated-services=GOOGLE_MCP_SERVER` scans tool calls and responses.

## 3. Limiting Tools: Server-Side Toolsets vs Client-Side ADK `tool_filter`

- **Server-side toolsets (virtual MCP server URLs):** Point `StreamableHTTPConnectionParams(url=...)` at a narrow endpoint like `https://sqladmin.googleapis.com/mcp/readonly` (15 -> 6 tools before ADK even sees the catalog).
- **Client-side ADK `tool_filter`:** Pass an explicit allowlist to `McpToolset(tool_filter=[...])` when the server exposes one catalog (BigQuery `/mcp`: 9 -> 5 read-only tools, stripping `execute_sql` and `cancel_job`).
- **Dynamic credentials (`header_provider`):** Install `google-adk[mcp]`, define `McpToolset` **synchronously** in `agent.py`, and pass `header_provider` to refresh OAuth 2.0 bearer tokens + `x-goog-user-project` on every turn.

## 4. Architecture Boundary (L5.6 vs L5.7 vs L5.8)

| Need | Choose | Why |
|---|---|---|
| Standard Google Cloud APIs (BigQuery, Cloud SQL, Firestore, Spanner, Storage) with zero server ops, Google-managed IAM/Audit/VPC-SC/Model Armor | **Google Cloud Managed MCP Servers (L5.6)** | Zero hosting/ops; native IAM Dual-Gate and toolsets. |
| Pre-authored, parameterized SQL queries (never letting the LLM write free-form SQL) with connection pooling against Cloud SQL / AlloyDB / Spanner | **MCP Toolbox for Databases (L5.7)** | Curated SQL tools + pooling instead of ad-hoc `execute_sql`. |
| Custom internal business API or proprietary service outside Google's catalog | **Custom MCP server on Cloud Run (L5.8)** | Streamable HTTP (not stdio); Agent Runtime does not host custom MCP servers. |

## 5. Four Named Section 3.2 Exam Traps

1. **Single-Gate IAM trap:** Granting only `roles/mcp.toolUser` without `roles/bigquery.dataViewer` + `roles/bigquery.jobUser` (or vice versa) still returns HTTP `403`. Both gates are checked.
2. **Stale OAuth header trap:** Putting `headers={"Authorization": f"Bearer {creds.token}"}` inside `StreamableHTTPConnectionParams` freezes a 1-hour token at import time. Use `header_provider` (or `auth_scheme` + `auth_credential`) so tokens refresh dynamically.
3. **Deprecated Org Policy / Preview Enablement trap:** Answers recommending `gcp.managed.allowedMCPServices` org policy or a separate preview MCP-enable toggle are outdated since March 17, 2026; use `gcloud services enable` + **IAM Deny Policies** on `mcp.googleapis.com/tools.call`.
4. **IAM Deny vs Tool Discovery trap:** An IAM deny policy blocks `tools/call`, **not** `tools/list`. The model still wastes context on blocked write tools unless you also scope with a server-side toolset URL or ADK `tool_filter` — and remember non-Cloud Google MCP servers (Maps) do not use `roles/mcp.toolUser` or IAM policies at all.

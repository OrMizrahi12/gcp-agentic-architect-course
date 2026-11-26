# Section 3.2 Elimination Sheet: Knowledge, Permissions & Tools

Course : Google Cloud Certified Professional Agentic Architect (Exam Prep)
Module : Module 5 · Lesson 5.11 (Exam Guide Section 3.2 · part of ~33%)
Checked: 2026-11-26 against primary Google Cloud, ADK 2.15.1 & MCP docs

Run the interactive terminal drill locally (no cloud account required):
  python3 work/section3_2_drill.py
  python3 work/section3_2_drill.py --auto-preview --delay 0.8

============================================================================
1. SECTION 3.2 QUICK REF — PILLAR 1 (KNOWLEDGE & RETRIEVAL, L5.1-L5.4)
============================================================================
EMBEDDINGS & RANKING (L5.1)
----------------------------------------------------------------------------
gemini-embedding-2 | GA Apr 22 2026, 8192 tok | Auto-L2-norm MRL (<3072d);
  vs -001 & Ranker | RETRIEVAL_DOC / _QUERY   | -001 manual L2; Rank <100ms
SIX-WAY RETRIEVAL ELIMINATION ORDER (L5.2-L5.4)
----------------------------------------------------------------------------
1. Memory Bank     | Evolving per-user facts  | NEVER static doc catalogs!
2. Relational SQL  | Live ACID (stock > 0)    | Cloud SQL pgvector / AlloyDB
   (pgvector/ScaNN)| + existing PG / Spanner  | ScaNN / Spanner ANN (0 lag)
3. Agent Search    | SharePoint/Drive + ACLs  | Per-user source ACLs; low op
4. RAG Engine      | Managed 6-stage pipeline | Spanner Basic/Scaled (CMEK)
   (Knowledge Eng) | VertexAiRagRetrieval     | vs Serverless (no sparse!);
                   | -> wrap in AgentTool!    | 1-tool limit on native RAG!
5. Agent Retrieval | Unified JSON + vectors + | Auto-embed + RRF+VertexRank
   (VS 2.0)        | Hybrid + 0 serving VMs   | (needs Discovery Engine API)
6. Vector Search 1 | Billion-vec <10ms BYOE   | Always-on VMs (~$68+/mo);
   (MatchingEngine)| + existing payload DB    | ID-only; undeploy_index 1st!
============================================================================

============================================================================
2. SECTION 3.2 QUICK REF — PILLARS 2 & 3 (IDENTITY, MCP & REGISTRY)
============================================================================
PILLAR 2 — AGENT IDENTITY & LEAST PRIVILEGE (L5.5)
----------------------------------------------------------------------------
Agent Identity URI | org-ORG_ID OR orgless    | spec.effectiveIdentity omits
  (SPIFFE X.509)   | proj-NUM (PAB needs Org) | principal://! Prepend it!
Lifecycle & Roles  | PATCH keeps ID; delete + | No legacy GCS bucket roles!
  (No shared SA!)  | redeploy = NEW ID (403)! | Prune orphaned IAM bindings!
PILLAR 3 — MCP, TOOLBOX, CUSTOM RUN, SAAS, APIGEE & REGISTRY (L5.6-L5.10)
----------------------------------------------------------------------------
Managed GCP MCP    | gcloud services enable   | Dual: roles/mcp.toolUser
  (Mar 2026+ auto) | + IAM Deny tools.call    | + svc role (no org policy)
MCP Toolbox (DBs)  | tools.yaml $1 SQL + pool | v1.18.0 (mcp-toolbox.dev);
  (Cloud Run)      | + OIDC authenticatedPar. | ToolboxToolset (no raw SQL)
Custom Cloud Run   | fastmcp 4.2.6 stateless  | Services ONLY (no Jobs/AR);
  MCP Server       | HTTP; internal=404/proxy | OIDC ID token (access->401)
SaaS, Apigee &     | Connectors .integEditor  | Apigee <ParsePayload> quota;
  Agent Registry   | (NOT .integInvoker 403!) | Registry $0: global GCP MCP,
                   | Service -> Agent/MCP/EP  | agents=.viewer + invoke role
============================================================================

---

## 3. Section 3.2 Three-Pillar Reference Tables

### Pillar 1 — Embeddings, Similarity, Reranking & 6-Way Retrieval (`L5.1–L5.4`)

| Service / Component | Former / Alt Name | Deciding Constraint | Key Gotcha (`2026-11-26`) |
|---|---|---|---|
| **`gemini-embedding-2`** | *(new GA Apr 22 2026)* | Multimodal / long-context (`8,192` tok) MRL up to `3,072d` | **Auto-L2-normalizes** truncated MRL dims; **`gemini-embedding-001`** (`2,048` tok) requires **manual L2 normalization** on `< 3072d`! Pair `RETRIEVAL_DOCUMENT` + `RETRIEVAL_QUERY`; use `DOT_PRODUCT_DISTANCE + UNIT_L2_NORM`. |
| **Discovery Engine Ranking API** | Agent Platform Ranking API | Fast cross-encoder Stage-2 reranking (`< 100 ms`) | `semantic-ranker-default@latest` (`-005`), `$1.00 / 1k queries` (`1 query = up to 100 docs`; `80k` free/30d via `VertexRanker`); requires **`discoveryengine.googleapis.com`** enabled! |
| **Memory Bank** | Agent Platform Memory Bank (formerly Agent Engine) | Evolving per-user facts/preferences across sessions | **NEVER** store static product catalogs or policy handbooks here. |
| **Relational DB Vectors** | Cloud SQL `pgvector` / AlloyDB ScaNN / Spanner ANN | Single-SQL **ACID joins** with live predicates (`stock > 0`, tenant IDs) & zero sync lag | Use AlloyDB ScaNN for high-QPS PostgreSQL; Spanner ANN for global multi-region active writes. |
| **Agent Search** | Vertex AI Search / Discovery Engine | Turnkey SaaS connectors (SharePoint, Confluence, Drive, Jira) + **per-user document ACLs** | Best for low-ops enterprise search enforcing source ACLs; **not** zero-lag transactional ACID SQL. |
| **RAG Engine** | ADK "Knowledge Engine" | Managed 6-stage file pipeline (`create_corpus`, chunking, Layout/LLM parsers, 6 pluggable DBs) | **Spanner mode** (`Basic`/`Scaled`/`Unprovisioned`) supports CMEK; **Serverless mode** (`us-central1` Preview) has **NO CMEK and NO sparse/hybrid field**. **`VertexAiRagRetrieval`** has a **single-tool-per-agent limit** — wrap in **`AgentTool`** or a custom function tool! |
| **Agent Retrieval** | Vector Search 2.0 | Unified JSON `Collection` + `DataObjects`, auto-embed, native **Hybrid + RRF + `VertexRanker`**, 0 serving VMs | Python package **`google-cloud-vectorsearch` (`0.11.6`)**; `VertexRanker` fails `FAILED_PRECONDITION` if `discoveryengine.googleapis.com` is disabled. |
| **Vector Search (1.0)** | `MatchingEngineIndex` | Billion-vector `< 10 ms` custom BYOE ScaNN + PSC/VPC + existing external payload DB | Always-on serving VMs (`~$68+/mo`/node @ 0 QPS); returns bare IDs only; must **`undeploy_index`** before deleting endpoint. |

### Pillar 2 — Agent Identity URI Formats & Lifecycle Rules (`L5.5`)

| Scenario | Verified Rule (`2026-11-26`) |
|---|---|
| **With Organization** | `principal://agents.global.org-ORGANIZATION_ID.system.id.goog/resources/aiplatform/projects/PROJECT_NUMBER/locations/LOCATION/reasoningEngines/AGENT_ENGINE_ID` |
| **Orgless Project** | `principal://agents.global.proj-PROJECT_NUMBER.system.id.goog/resources/aiplatform/projects/PROJECT_NUMBER/locations/LOCATION/reasoningEngines/AGENT_ENGINE_ID` *(Agent Identity works without an Org; only **Principal Access Boundary [PAB]** requires an Org!)* |
| **`spec.effectiveIdentity` Gotcha** | API / `gcloud` returns the string **without** `principal://` — always prepend `principal://` when binding IAM (`--member="principal://${EFFECTIVE_IDENTITY}"`). |
| **Update vs Delete+Redeploy** | In-place `PATCH` (`runtimes.update`) **preserves** `AGENT_ENGINE_ID` & IAM bindings. **Delete + redeploy** (even with identical display name & code) mints a **NEW** `AGENT_ENGINE_ID` & `principal://` URI → immediate **`403`** until IAM is rebound, and leaves the old binding orphaned until pruned! |
| **Unsupported GCS Roles** | Legacy GCS bucket roles (`roles/storage.legacyBucketReader`, `Writer`, `Owner`) are **rejected** for Agent Identities — grant modern resource-scoped roles like `roles/storage.objectViewer`. |

### Pillar 3 — MCP Hosting, SaaS Connectors, Apigee & Three-Way Catalog Split (`L5.6–L5.10`)

| Layer / Service | When to Pick It | Critical Exam Guardrails (`2026-11-26`) |
|---|---|---|
| **Google Cloud Managed MCP** (`L5.6`) | Standard Google Cloud service access (`bigquery.googleapis.com/mcp`, `sqladmin.googleapis.com/mcp`, etc.) with zero MCP hosting | Auto-enabled via **`gcloud services enable`** since Mar 2026. **Dual-Gate IAM:** `roles/mcp.toolUser` + underlying service role. **IAM Deny** on `mcp.googleapis.com/tools.call` (`tool.isReadOnly == false`) replaces deprecated `gcp.managed.allowedMCPServices` org policy. |
| **MCP Toolbox for Databases** (`L5.7`) | Curated parameterized **`$1` SQL** contracts, connection pooling across replicas, OIDC `authenticatedParameters`, 30+ DBs | Repo **`googleapis/mcp-toolbox` (`v1.18.0`)**, docs **`mcp-toolbox.dev`**, ADK **`ToolboxToolset`**. Never let LLMs write raw SQL over `sqladmin` when curated business queries & pooling are required. |
| **Custom Cloud Run MCP** (`L5.8`) | Proprietary internal APIs / custom business logic exposed over MCP | **`fastmcp 4.2.6`** stateless **Streamable HTTP** (`stateless_http=True`, `/mcp`). **Cloud Run Services ONLY** (NOT Cloud Run Jobs, NOT Agent Runtime, NOT `stdio`). Auth uses **OIDC ID token** (`aud = base service URL`, `roles/run.invoker`) — an OAuth2 access token returns **HTTP `401`**. **`--ingress=internal`** returns **HTTP `404` before IAM**, and `gcloud run services proxy` **cannot** bypass it from outside the VPC. |
| **SaaS Connectors & Apigee** (`L5.9`) | 100+ enterprise SaaS/ERP systems (Salesforce, SAP, ServiceNow) & central API/MCP governance | **`ApplicationIntegrationToolset`** requires **`roles/integrations.integrationEditor`** (NOT `.integrationInvoker` → `403` on Agent Runtime). **`APIHubToolset`** + **Apigee MCP Discovery Proxy** (`<ParsePayload>`) enforce central per-tool quotas, spike arrest & OAuth mediation (MCP alone is a protocol, not an API gateway). |
| **Agent Registry** (`L5.10`) | Central **`$0.00 Always`** catalog for discovering & governing MCP servers, A2A agents & endpoints without hardcoded URLs | GA **`agentregistry.googleapis.com/v1`**: writable **`Service`** projects read-only **`Agent`**, **`McpServer`**, **`Endpoint`**. Auto-discovered Google Cloud MCP servers live in **`global` ONLY**. Runtime agents get **`roles/agentregistry.viewer`** (NEVER `.admin`/`.editor`) + target invoke role. Distinct from **Skill Registry** (`SKILL.md` ZIPs, Preview) & **Apigee API Hub** (OpenAPI lifecycle, syncs MCP metadata to Agent Registry). |

---

## 4. Five Named Section 3.2 Exam Traps

1. **Trap 1 — Agent Retrieval vs. Vector Search 1.0 VMs, RAG Serverless Sparse Gap & Memory Bank (L5.1–L5.4).**
   **Agent Retrieval** (formerly Vector Search 2.0, `google-cloud-vectorsearch 0.11.6`) stores JSON payloads + vectors together with auto-embeddings (`gemini-embedding-2` auto-L2-normalizes truncated MRL dims, unlike `gemini-embedding-001` which requires manual L2 norm on `< 3072d`), native Hybrid + RRF + **`VertexRanker`** (requires **`discoveryengine.googleapis.com`** enabled or fails `FAILED_PRECONDITION`), and zero VM ops. Classic **Vector Search 1.0** runs always-on serving VMs (`~$68+/mo`/node), returns bare IDs only, and requires `undeploy_index` before deleting endpoints. **RAG Engine Serverless** (`us-central1` Preview) has **no sparse field** (no native hybrid) and **no CMEK**. **Memory Bank** is strictly for evolving per-user facts, never static product catalogs.
2. **Trap 2 — Relational ACID Joins vs. Agent Search ACLs & `VertexAiRagRetrieval` Single-Tool Limit (L5.2, L5.4).**
   When a scenario requires real-time transactional predicates (`stock > 0`, tenant ACL rows) in one atomic read inside PostgreSQL, pick **Cloud SQL `pgvector`** (or **AlloyDB ScaNN** for high QPS / **Spanner ANN** for global multi-region writes). Pick **Agent Search** (formerly Vertex AI Search) for turnkey SharePoint/Confluence/Drive search with **per-user source document ACLs**, never zero-lag relational ACID joins. And never attach **`VertexAiRagRetrieval`** directly beside other tools on one Gemini agent — wrap it in an **`AgentTool`** or call `rag.retrieval_query` in a custom function tool.
3. **Trap 3 — Agent Identity Delete+Redeploy `403`, Missing `principal://` Prefix & Legacy GCS Roles (L5.5).**
   Deleting and redeploying an Agent Runtime instance with the exact same name and code mints a **brand-new `AGENT_ENGINE_ID` and `principal://` URI** (whereas in-place `PATCH` preserves the ID), causing immediate **`403`** errors until IAM is rebound and leaving the old binding orphaned. `spec.effectiveIdentity` **omits `principal://`** — always prepend it. Agent Identity works cleanly in **orgless projects** (`proj-PROJECT_NUMBER`); only **Principal Access Boundary (PAB)** requires an Organization. Legacy GCS bucket roles (`roles/storage.legacyBucketReader`) are rejected for Agent Identities.
4. **Trap 4 — Managed MCP vs. MCP Toolbox `$1` SQL vs. Custom Cloud Run MCP Auth & Internal Ingress (L5.6–L5.8).**
   Use **MCP Toolbox for Databases** (`googleapis/mcp-toolbox v1.18.0`, `mcp-toolbox.dev`, `ToolboxToolset`) on Cloud Run for curated parameterized `$1` SQL, connection pooling, and OIDC `authenticatedParameters` — never Managed Cloud SQL MCP (`sqladmin.googleapis.com/mcp`, raw SQL/admin requiring `roles/mcp.toolUser`). Host custom internal MCP servers on **Cloud Run Services** (never Cloud Run Jobs, never Agent Runtime, never `stdio`) using stateless **`fastmcp 4.2.6` Streamable HTTP** authenticated with an **OIDC ID token** (`aud = service_url`, `roles/run.invoker`) — sending an OAuth2 access token returns **`401`**. Under **`--ingress=internal`**, traffic outside the VPC gets **`404` before IAM** and **`gcloud run services proxy` cannot bypass it**. Also remember `gcp.managed.allowedMCPServices` org policy is **deprecated** — use IAM Deny on `mcp.googleapis.com/tools.call`.
5. **Trap 5 — `.integrationInvoker` `403`, Protocol vs. Apigee Gateway, `global` GCP MCPs & Registry Least Privilege (L5.9–L5.10).**
   `ApplicationIntegrationToolset` on Agent Runtime requires **`roles/integrations.integrationEditor`** (granting only `.integrationInvoker` throws `403`). MCP is a **protocol**, not an API management gateway — use **Apigee MCP Discovery Proxy** (`<ParsePayload>`) + **API Hub** (`APIHubToolset`) for central per-tool quotas, spike arrest, and token mediation. In **Agent Registry** (`$0.00 Always`, writable `Service` → read-only `Agent`/`McpServer`/`Endpoint`), auto-discovered Google Cloud MCP servers exist in **`global` ONLY** (`us-central1` returns `NOT_FOUND`), runtime agents must receive **`roles/agentregistry.viewer`** (never `.admin`/`.editor`) plus the target invoke role, and **Skill Registry** stores `SKILL.md` ZIP packages (not MCP/A2A endpoints).

---

## 5. Five Original Section 3.2 Scenarios & Complete Elimination Key

### Q1 (Guide 3.2 · Trap 1) — Hybrid Retrieval & Reranking
**Scenario:** Meridian Retail needs exact SKU matching AND semantic paraphrase search over structured product JSON with auto-embeddings, native RRF + reranking, and zero serving-VM management.
**Deciding constraint:** Structured JSON + exact SKU/semantic hybrid (RRF + rerank) + auto-embed + 0 VMs.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** RAG Engine Serverless (`us-central1`) with `RagManagedVertexVectorSearch` | Eliminated | **Trap 1:** Serverless VS 2.0 collection has **no sparse vector field** (no native hybrid search) and **no CMEK**, and is built for file ingestion pipelines rather than structured JSON hybrid lookups. |
| **B.** Vector Search 1.0 (`MatchingEngineIndex`) on `e2-standard-2` VMs | Eliminated | Runs always-on serving VMs (`~$68+/mo`/node even at 0 QPS), returns bare IDs + distances only (requiring an external payload DB), and requires `undeploy_index` before endpoint deletion. |
| **C.** Agent Retrieval (`Collection`, `gemini-embedding-2`, RRF + `VertexRanker`) | **Verified Answer** | Unified JSON `DataObjects` + vectors, auto-embeddings (`gemini-embedding-2` GA Apr 22 2026, `8,192` tok, auto-L2-normalized MRL; `RETRIEVAL_DOCUMENT`/`RETRIEVAL_QUERY`; `DOT_PRODUCT_DISTANCE + UNIT_L2_NORM`), native `SemanticSearch` + `TextSearch` + RRF + `VertexRanker` (`semantic-ranker-default@latest` / `-005`, `<100 ms`, `80k` free/30d, requires `discoveryengine.googleapis.com`), zero VM management. |
| **D.** Load the 200K product JSON catalog into Memory Bank scopes | Eliminated | Memory Bank dynamically extracts and consolidates evolving per-user conversation facts only — **never** static product catalogs or document corpora. |

**Official docs (checked 2026-11-26):**
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/overview`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search-2/query-search/reranking`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/embedding-2`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/rag-engine/serverless-mode`

---

### Q2 (Guide 3.2 · Trap 2) — Relational ACID vs. Agent Search
**Scenario:** Kestrel `Dispatch` searches packaging specs in its existing Cloud SQL PostgreSQL DB and must filter live `stock > 0` and tenant rows in one atomic ACID query alongside two function tools.
**Deciding constraint:** Single-SQL ACID join (`stock > 0` + tenant) in PostgreSQL + multi-tool ADK.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Cloud SQL `pgvector` (or AlloyDB ScaNN) single-SQL join + function tool | **Verified Answer** | Storing embeddings beside transactional PostgreSQL rows enforces live `stock > 0` and tenant predicates in one atomic SQL query with zero sync lag (scale to AlloyDB ScaNN for high QPS or Spanner ANN for global writes) and composes cleanly beside other ADK function tools. |
| **B.** Sync rows periodically into Agent Search (Vertex AI Search) | Eliminated | **Trap 2:** Periodic sync introduces stale stock lag and breaks ACID consistency; **Agent Search** is the right answer for turnkey SharePoint/Confluence/Drive search with **per-user source document ACLs**, not live SQL inventory joins. |
| **C.** Attach `VertexAiRagRetrieval` directly beside the two ADK tools | Eliminated | Decouples vector lookup from transactional `stock > 0` AND triggers **`VertexAiRagRetrieval`'s native single-tool-per-agent limit** on Gemini (must wrap in `AgentTool` or call `retrieval_query` in a custom function tool). |
| **D.** Store live warehouse inventory SKUs inside Memory Bank scopes | Eliminated | Memory Bank stores evolving per-user conversation memories, never live relational inventory tables. |

**Official docs (checked 2026-11-26):**
- `https://docs.cloud.google.com/sql/docs/postgres/generate-manage-vector-embeddings`
- `https://docs.cloud.google.com/alloydb/docs/ai/create-scann-index`
- `https://docs.cloud.google.com/generative-ai-app-builder/docs/data-source-access-control`
- `https://adk.dev/integrations/knowledge-engine/`

---

### Q3 (Guide 3.2 · Trap 3) — Agent Identity & Redeploy `403`
**Scenario:** Kestrel deletes and redeploys its `Dispatch` Agent Runtime instance (Agent Identity enabled) with the same display name in an orgless project. It instantly gets HTTP `403` reading its GCS policy bucket.
**Deciding constraint:** Delete + redeploy minted a new Agent Identity URI (orgless OK) → `403` until rebound.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Blame the missing Organization and revert to the shared Service Account | Eliminated | Agent Identity works cleanly in orgless projects via `principal://agents.global.proj-PROJECT_NUMBER.system.id.goog/...`; only **Principal Access Boundary (PAB)** requires a Google Cloud Organization. |
| **B.** Bind `roles/storage.objectViewer` to `principal://<new effectiveIdentity>`; prune orphan | **Verified Answer** | Delete + redeploy mints a **new `AGENT_ENGINE_ID`** and SPIFFE principal URI (whereas in-place `PATCH` keeps the ID & bindings). Prepending `principal://` to the new `spec.effectiveIdentity` restores least-privilege access, and pruning removes the orphaned binding left behind on delete. |
| **C.** Bind `--member="<spec.effectiveIdentity>"` without `principal://` | Eliminated | **Trap 3:** `spec.effectiveIdentity` returned by the API and `gcloud` **omits `principal://`**, so IAM rejects the binding until you prepend `principal://`. |
| **D.** Grant `roles/storage.legacyBucketReader` to the new agent principal | Eliminated | Cloud Storage **legacy bucket roles** (`legacyBucketReader`, `Writer`, `Owner`) are explicitly unsupported and rejected for Agent Identities. |

**Official docs (checked 2026-11-26):**
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-identity`
- `https://docs.cloud.google.com/iam/docs/agent-identity-overview`
- `https://docs.cloud.google.com/iam/docs/compare-agent-identity-service-accounts`

---

### Q4 (Guide 3.2 · Trap 4) — MCP Toolbox vs. Custom Cloud Run MCP
**Scenario:** Kestrel's 20-replica ADK fleet needs curated, SQL-injection-safe Cloud SQL order queries (pooled connections + OIDC user-scoped params) AND an internal custom Customs MCP API hosted privately.
**Deciding constraint:** Curated `$1` SQL + DB connection pool + private stateless custom MCP + OIDC ID token.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Managed Cloud SQL MCP + host the custom MCP on Agent Runtime | Eliminated | **Trap 4:** Managed Cloud SQL MCP (`sqladmin.googleapis.com/mcp`, auto-enabled via `gcloud services enable`, dual-gate `roles/mcp.toolUser` + DB role) exposes generic raw SQL/admin without curated `tools.yaml` pooling or OIDC `authenticatedParameters`, and **Agent Runtime cannot host custom MCP servers**. |
| **B.** Stateful SSE Cloud Run Job + OAuth2 access token auth header | Eliminated | Only **Cloud Run Services** host MCP servers (**Jobs cannot**); multi-replica scaling requires **stateless Streamable HTTP** (`fastmcp 4.2.6` `stateless_http=True`); and Cloud Run IAM rejects OAuth2 access tokens with **HTTP `401`** (requires an **OIDC ID token** with `aud = service_url`). |
| **C.** MCP Toolbox (`$1` SQL + OIDC) + stateless Cloud Run MCP + OIDC ID token | **Verified Answer** | **MCP Toolbox for Databases** (`googleapis/mcp-toolbox v1.18.0`, `mcp-toolbox.dev`, `ToolboxToolset`) on Cloud Run enforces parameterized `$1` prepared SQL, pools connections across 20 replicas, and binds OIDC `authenticatedParameters`. The internal Customs server runs stateless `fastmcp` Streamable HTTP on a private **Cloud Run Service** (`--no-allow-unauthenticated`, `roles/run.invoker`) called with a dynamically refreshed **OIDC ID token** (`aud = base service URL`). |
| **D.** Cloud Run `--ingress=internal` + laptop `services proxy` + `allowedMCPServices` | Eliminated | `--ingress=internal` rejects traffic outside the VPC with **HTTP `404` before IAM**, and `gcloud run services proxy` **cannot bypass internal ingress from outside the VPC**. Also, `gcp.managed.allowedMCPServices` org policy is **deprecated** — use IAM Deny on `mcp.googleapis.com/tools.call`. |

**Official docs (checked 2026-11-26):**
- `https://mcp-toolbox.dev/documentation/configuration/`
- `https://docs.cloud.google.com/run/docs/host-mcp-servers`
- `https://docs.cloud.google.com/run/docs/authenticating/service-to-service`
- `https://docs.cloud.google.com/mcp/release-notes`

---

### Q5 (Guide 3.2 · Trap 5) — SaaS Connectors, Apigee & Agent Registry
**Scenario:** Helios Freight needs managed OAuth for Salesforce and SAP, central per-tool MCP quotas and spike arrest, and one central catalog to resolve MCP servers and A2A agents dynamically.
**Deciding constraint:** Prebuilt SaaS OAuth + central per-tool quotas/spike arrest + one zero-hardcoding catalog.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** `ApplicationIntegrationToolset` (`.integrationInvoker`) + Skill Registry | Eliminated | **Trap 5:** `ApplicationIntegrationToolset` on Agent Runtime requires **`roles/integrations.integrationEditor`** (not `.integrationInvoker`, which throws `403`), and **Skill Registry** (Preview) stores `SKILL.md` ZIP packages — not live MCP servers or A2A agent endpoints. |
| **B.** Query `us-central1` Agent Registry for GCP MCPs + grant `.admin` | Eliminated | Auto-discovered Google Cloud MCP servers exist in **`global` ONLY** (`us-central1` returns `NOT_FOUND`), and runtime agents must receive **`roles/agentregistry.viewer`** (never `.admin` or `.editor`) plus the target's invoke role. |
| **C.** Put SaaS creds in `OpenAPIToolset`; rely on MCP alone for quotas | Eliminated | Hand-wiring SaaS OAuth skips managed connectors, and **MCP is a protocol, not an API management gateway** — it does not enforce central per-tool rate limits or spike arrest. |
| **D.** Integration Connectors + Apigee MCP Proxy/API Hub + Agent Registry | **Verified Answer** | `ApplicationIntegrationToolset` (100+ prebuilt SaaS/ERP connectors with `.integrationEditor`) handles managed OAuth, **Apigee MCP Discovery Proxy** (`<ParsePayload>`) + **API Hub** (`APIHubToolset`) enforce per-tool quotas/spike arrest and sync MCP metadata, and **Agent Registry** (`agentregistry.googleapis.com/v1`, `$0.00 Always`, writable `Service` → read-only `Agent`/`McpServer`/`Endpoint`) dynamically resolves tools and A2A agents via `roles/agentregistry.viewer` + target invoke role. |

**Official docs (checked 2026-11-26):**
- `https://adk.dev/integrations/application-integration/`
- `https://docs.cloud.google.com/apigee/docs/api-platform/apigee-mcp/manage-mcp-tool-access`
- `https://docs.cloud.google.com/agent-registry/overview`
- `https://docs.cloud.google.com/agent-registry/roles-permissions`

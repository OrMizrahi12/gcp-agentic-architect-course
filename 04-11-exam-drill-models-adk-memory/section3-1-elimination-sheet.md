# Section 3.1 Elimination Sheet: Models, ADK, Sessions & Memory

Course : Google Cloud Certified Professional Agentic Architect (Exam Prep)
Module : Module 4 · Lesson 4.11 (Exam Guide Section 3.1 · part of ~33%)
Checked: 2026-11-26 against primary Google Cloud, ADK 2.15.1 & Agents CLI

Run the interactive terminal drill locally (no cloud account required):
  python3 section3_1_drill.py
  python3 section3_1_drill.py --auto-preview --delay 0.8

============================================================================
1. SECTION 3.1 QUICK REF — LAYERS 1 & 2 (MODELS, HOSTING & ADK)
============================================================================
LAYER 1 — MODEL TIER, THINKING, CACHING & HOSTING (L4.1-L4.3)
----------------------------------------------------------------------------
Managed Gemini 4/3 | Least ops, VPC-SC, spiky | thinking_level (budget=400)
  (Agent Platform) | no custom weights        | G4: 95% impl only; API-only
Cloud Run GPU      | Spiky private open model | --ingress=internal (404),
  (gemma-4-E4B-it) | scales to $0/hr idle     | 1 GPU/inst, --no-gpu-zonal
Agent Platform PSC | Steady VPC open weights  | ~$593/mo 1x L4; VPC-SC OK;
  vs GKE Multi-GPU | vs >1 GPU/pod tensor par | dedic. public = NO VPC-SC!

LAYER 2 — ADK 2.15.1 TOOLS, STATE, CALLBACKS & PLUGINS (L4.4-L4.6)
----------------------------------------------------------------------------
App(plugins=[...]) | Global guard ALL agents  | Runs FIRST; non-None (even
  BasePlugin       | & sub-agents             | {}) short-circuits call!
OpenAPIToolset     | REST API -> RestApiTool  | tool_filter blocks DELETE;
  + AgentTool      | caller keeps control     | allow_private_net=False
Built-in + State   | "", user:, app:, temp:   | Wrap Search in AgentTool;
  (safe writes)    | temp: strips after turn  | never edit session.state!
============================================================================

============================================================================
2. SECTION 3.1 QUICK REF — LAYERS 3 & 4 (SESSIONS, MEMORY & SKILLS)
============================================================================
LAYER 3 — SESSIONS & MEMORY BANK (L4.7-L4.8)
----------------------------------------------------------------------------
VertexAiSessionSvc | Cloud Run/GKE least ops  | agentengine://<id>; 365d
  (Agent Platform) | (no URI -> InMemory!)    | TTL; get_user_state() NIE!
DatabaseSessionSvc | Existing VPC Cloud SQL / | postgresql+asyncpg:// req;
  (SQLAlchemy)     | AlloyDB SQL requirement  | 5 tables, FOR UPDATE locks
VertexAiMemoryBank | Cross-session long-term  | NO default TTL (set cfg!);
  (scope <= 5 kv)  | semantic facts & prefs   | Preload!=Load; force=True!

LAYER 4 — DATA STORES & RUNTIME SKILLS (L4.9-L4.10)
----------------------------------------------------------------------------
Cloud Storage +    | 5 MB blobs + WORM Lock + | GcsArtifactService avoids
  Cloud SQL (ACID) | transactional ACID rows  | Firestore 1 MiB doc cap!
Memorystore / BQ / | Sub-ms cache / OLAP logs | RAM evicts (not ledger!);
  Firestore        | / JSON + live UI sync    | BQ = OLAP (never OLTP!)
SkillToolset (ADK) | Runtime agent playbooks  | L1->L2->L3; LAZY default;
  vs agents-cli    | vs build-time coding CLI | agents-cli setup = coding!
============================================================================

---

## 3. Exam Guide 3.1 "Plugins" Three-Layer Map & State Prefix Rules

### The Three Layers Called "Plugins" in Section 3.1

| Layer | Where it lives | What it actually does |
|---|---|---|
| **1. Repo Skill-Bundle Manifests** | `plugin.json` (`agent-plugins.org`), `.claude-plugin/plugin.json`, `gemini-extension.json` | Packages Agents CLI's 7 coding-agent skills for installation into Antigravity, Claude Code, or Gemini CLI (`uvx google-agents-cli setup`). Build-time only. |
| **2. Agents CLI Extensions (`v1alpha1`, Experimental)** | `agents-cli-extension.yaml` (`agents-cli extension add\|list\|update\|remove`) | Overrides or adds lifecycle commands (`deploy`, `eval.run`); cannot override core commands (`info`, `login`, `setup`, `update`, `install`, `extension`). |
| **3. ADK Runtime `BasePlugin`** | Python `App(name=..., root_agent=..., plugins=[...])` | Intercepts every agent, model, and tool call globally at runtime before per-agent callbacks (e.g., custom PII/audit plugin, `ModelArmorPlugin`, `BigQueryAgentAnalyticsPlugin`). |

### ADK Four State Prefixes & Safe Write Rule

| Prefix | Scope | Persistence & Caveats |
|---|---|---|
| *(none)* | Current session only | Persisted by `DatabaseSessionService` / `VertexAiSessionService`; lost on `InMemorySessionService` restart. |
| `user:` | All sessions for `user_id` in `app_name` | Requires persistent `SessionService`; note `VertexAiSessionService.get_user_state()` raises `NotImplementedError` (use Memory Bank for cross-session recall). |
| `app:` | All users & sessions of `app_name` | Shared app config; requires persistent `SessionService`. |
| `temp:` | Current invocation only | Shared across sub-agents during one turn, then stripped by `BaseSessionService.append_event` before persistence. |

**Safe write paths only:** `ToolContext.state`, `CallbackContext.state`, `LlmAgent(output_key=...)`, or `Event(actions=EventActions(state_delta={...}))` via `append_event()`. Never mutate `retrieved_session.state[k] = v` directly outside a context/event.

---

## 4. Five Named Section 3.1 Exam Traps

1. **Trap 1 — Gemini 4 `thinking_budget` HTTP 400, Implicit-Only Caching, Dedicated Public VPC-SC & API-Only Rule (L4.1–L4.3).**
   Gemini 3+ models use `ThinkingConfig(thinking_level=...)` (`gemini-3.5-flash-lite` supports `MINIMAL/LOW/MEDIUM/HIGH`; `gemini-3.8-flash` and Gemini 4 drop `MINIMAL`; `thoughts_token_count` bills at the output token rate). Passing deprecated `thinking_budget` on Gemini 4 throws **`400: INVALID_ARGUMENT`**. Gemini 4 (`argon`/`hydrogen`/`carbon`/`neon`) supports **implicit caching only** (`95%` off, durable up to `24h`, `4,096`-token min, `$0` storage) — explicit `client.caches.create` (`90%` off + `$1/1M tok-hr` storage) is for Gemini 3.x only. On hosting: **Gemini is API-only and can never run on Cloud Run or GKE**; one-click **dedicated public endpoints do NOT support VPC-SC** (use managed Gemini API or an Agent Platform PSC private endpoint at `~$593/mo` 1x L4 for steady VPC open weights, **Cloud Run GPU** with `--ingress=internal` [HTTP 404 before IAM] + `--no-gpu-zonal-redundancy` [`$0/hr` idle, max 1 GPU/instance] for spiky private open weights, or **GKE** for multi-GPU tensor parallelism).
2. **Trap 2 — Prompt-Only Guards, Per-Agent Callbacks, `sub_agents` Transfer, Built-In Tool Limit & `{}` Short-Circuit (L4.4–L4.6).**
   Enforce cross-cutting PII and audit rules once via **`App(plugins=[BasePlugin])`** (`Runner(plugins=...)` is deprecated in Python) — plugins execute **before** every per-agent callback, and returning any non-`None` value (even an empty `{}` in `before_tool_callback`!) short-circuits execution. Narrow REST specs with `OpenAPIToolset(tool_filter=...)` (keep `allow_private_network_access=False` in production to block SSRF against `169.254.169.254` / RFC1918). Use **`AgentTool`** when the caller must keep conversation control (or to wrap a built-in tool like `google_search`, or opt into `GoogleSearchTool(bypass_multi_tools_limit=True)`), versus `sub_agents` when transferring control. Never mutate `session.state` directly outside a context or event, and never deploy `adk web` in production.
3. **Trap 3 — Cloud Run/GKE `InMemorySessionService` Fallback, Session Affinity & `temp:` State (L4.7).**
   Deploying ADK to Cloud Run (`K_SERVICE`) or GKE (`KUBERNETES_SERVICE_HOST`) without `--session_service_uri` or `GOOGLE_CLOUD_AGENT_ENGINE_ID` automatically falls back to **`InMemorySessionService`**, causing `SessionNotFoundError` or blank sessions across replicas. Session affinity breaks on container recycles/deploys; `temp:` state strips after every turn; local container SQLite is ephemeral per replica; and BigQuery is OLAP, never OLTP sessions. Use **`VertexAiSessionService`** (`--session_service_uri=agentengine://<id>`, 365-day default TTL, custom `session_id` supported since Apr 22, 2026, `$0/hr` idle empty parent instance; note `get_user_state()` raises `NotImplementedError`) for least ops, or **`DatabaseSessionService`** (`postgresql+asyncpg://...`) for existing VPC Cloud SQL / AlloyDB.
4. **Trap 4 — Memory Bank Has NO Default TTL, `PreloadMemoryTool` vs. `LoadMemoryTool`, Exact Scope & `purge(force=False)` (L4.8).**
   Agent Platform Sessions default to a 365-day TTL (and Memory Bank *revisions* default to 365 days), **but Memory Bank memories have NO default TTL** — you must explicitly configure `ttl_config` (`default_ttl` or `granular_ttl`) or per-memory `ttl`. Use **`PreloadMemoryTool`** when facts must be injected on **every** turn (mandatory accessibility/safety rules); `LoadMemoryTool` is model-decided and can be skipped. Isolate tenants strictly via immutable exact-match **`scope`** (`{"app_name": ..., "user_id": ...}`, max 5 keys, no `*`, reinforced with IAM Conditions on `memoryScope`). For GDPR deletion, `memories.purge(filter=...)` defaults to **`force=False`** (dry-run count only) — pass **`force=True`** to delete.
5. **Trap 5 — Firestore `1 MiB` Cap, Volatile Memorystore RAM, BigQuery OLAP & Runtime `SkillToolset` vs. Build-Time `agents-cli setup` (L4.9–L4.10).**
   Never store multi-MB binaries in Firestore Native (`1 MiB` doc cap) or inline session JSON — offload to **Cloud Storage** via **`GcsArtifactService`** (`--artifact_service_uri=gs://...`, WORM Bucket Lock / Object Retention Lock). Never make **Memorystore** (volatile RAM) the sole durable ACID ledger — use **Cloud SQL** (or AlloyDB for HTAP/ScaNN, Spanner for global multi-region active writes). Stream LLM token/cost telemetry asynchronously to **BigQuery** via **`BigQueryAgentAnalyticsPlugin`** (`v_llm_response`, Storage Write API). For large domain playbooks loaded by a deployed agent at runtime, use ADK **`SkillToolset`** (`SkillDiscoveryMode.LAZY` default for large catalogs, L1 metadata → L2 `load_skill` → L3 `load_skill_resource`, optional `GCPSkillRegistry`) — never confuse it with `uvx google-agents-cli setup`, which installs 7 build-time lifecycle skills into your coding agent (default non-interactive **agent mode** vs. `-i` **human mode**).

---

## 5. Five Original Section 3.1 Scenarios & Complete Elimination Key

### Q1 (Guide 3.1 · Trap 1) — Model Tier, Caching & Hosting
**Scenario:** Northstar Claims runs a spiky internal agent (40K req/mo) with a repeated 15K-token SOP inside VPC Service Controls. They need least operational overhead, reasoning controls, and cached SOP reads — with no custom model weights.
**Deciding constraint:** Spiky traffic + 15K SOP cache + VPC-SC + least ops (no fine-tuning).

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Gemini 4 Argon with `thinking_budget=2048` + `client.caches.create` | Eliminated | **Trap 1:** Passing `thinking_budget` on Gemini 4 throws **`400: INVALID_ARGUMENT`** (use `thinking_level`), and Gemini 4 supports **implicit caching only** (no `client.caches.create`). |
| **B.** Self-deploy Gemma 4 on a 1-click dedicated public endpoint (1x L4) | Eliminated | Dedicated public endpoints **do not support VPC-SC** (require PSC private endpoint), and a 24/7 L4 costs `~$593/mo` on spiky 40K traffic with no custom-weight requirement. |
| **C.** Managed Gemini 4 Argon (`thinking_level`, 95% durable implicit cache) | **Verified Answer** | Least ops overhead inside VPC-SC (`aiplatform.googleapis.com`), valid `ThinkingConfig(thinking_level=...)`, and automatic `95%`-off durable implicit caching (up to 24h, `$0` storage) on the 15K SOP. |
| **D.** Host Gemini 3.8 Flash on Cloud Run GPU (`--no-gpu-zonal-redundancy`) | Eliminated | **Gemini is API-only and can never be hosted on Cloud Run or GKE.** Cloud Run internal GPU (`--ingress=internal`, `$0/hr` idle) is for spiky self-hosted open models like `google/gemma-4-E4B-it`. |

**Official docs (checked 2026-11-26):**
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/thinking`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/context-cache/context-cache-overview`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/machine-learning/general/vpc-service-controls`
- `https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components`

---

### Q2 (Guide 3.1 · Trap 2) — ADK Tools, Callbacks & Plugins
**Scenario:** Kestrel's multi-agent `Dispatch` app needs one app-wide PII and audit guard across every agent, a read-only OpenAPI subset blocking `DELETE`, and a refund specialist where `Dispatch` retains user conversation control.
**Deciding constraint:** App-wide guard + filtered OpenAPI (no `DELETE`) + caller keeps control.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Put PII rules in root prompt, load full OpenAPI spec, use `sub_agents` | Eliminated | **Trap 2:** Prompts are probabilistic (not hard guards), an unfiltered OpenAPI spec exposes `DELETE`, and `sub_agents` transfers conversation control away from `Dispatch`. |
| **B.** `App(plugins=[BasePlugin])`, `OpenAPIToolset(tool_filter)`, `AgentTool` | **Verified Answer** | App-level `BasePlugin` runs globally before every local callback across all agents, `tool_filter` exposes only read routes (keeping `allow_private_network_access=False`), and `AgentTool` returns results to `Dispatch`. |
| **C.** Attach per-agent callbacks and mutate retrieved `session.state` directly | Eliminated | Per-agent callbacks must be duplicated and miss newly added sub-agents; mutating `retrieved_session.state` directly outside a context/event bypasses `state_delta` and persistence. |
| **D.** Put built-in search on a `sub_agent` + return `{}` to continue tool | Eliminated | Built-in tools cannot mix freely inside `sub_agents` without `AgentTool` or `bypass_multi_tools_limit=True`, and returning any non-`None` value (even `{}`) in `before_tool_callback` **skips** the tool. |

**Official docs (checked 2026-11-26):**
- `https://adk.dev/plugins/`
- `https://adk.dev/tools-custom/openapi-tools/`
- `https://adk.dev/tools/limitations/`
- `https://adk.dev/sessions/state/`

---

### Q3 (Guide 3.1 · Trap 3) — Multi-Replica Cloud Run Sessions
**Scenario:** Kestrel deploys `Dispatch` on Cloud Run with 8 autoscaling replicas and no session URI. Mid-chat users hit `SessionNotFoundError` or lose context. The team needs least ops overhead plus Agent Platform readiness.
**Deciding constraint:** Stateless Cloud Run replicas + least ops + Agent Platform integration.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Turn on Cloud Run session affinity and keep turns in `temp:` state | Eliminated | **Trap 3:** Session affinity breaks on container restarts, scale-down, or new revisions, and `temp:` state is stripped after every single turn. |
| **B.** Use local `SqliteSessionService` (`.adk/session.db`) in containers | Eliminated | Cloud Run container filesystems are per-replica and ephemeral (and ADK auto-falls back to `InMemorySessionService` on `K_SERVICE` without a session URI); replicas cannot share local SQLite. |
| **C.** Store live multi-turn session events directly in BigQuery tables | Eliminated | BigQuery is a columnar OLAP warehouse with seconds-scale query latency, never an OLTP per-turn session store. |
| **D.** `VertexAiSessionService` via `--session_service_uri=agentengine://` | **Verified Answer** | Agent Platform Sessions shares durable history across all replicas with zero DB operations, 365-day default TTL, custom `session_id` support, and seamless Agent Platform / Memory Bank integration. *(Choose `DatabaseSessionService` with `postgresql+asyncpg://` on Cloud SQL only when an existing VPC SQL database is required.)* |

**Official docs (checked 2026-11-26):**
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/sessions/manage-with-adk`
- `https://adk.dev/sessions/session/`
- `https://adk.dev/deploy/cloud-run/`

---

### Q4 (Guide 3.1 · Trap 4) — Memory Bank Scope, TTL & GDPR
**Scenario:** MedGrid's multi-tenant assistant must recall user accessibility rules on EVERY turn across sessions, enforce mandatory 30-day expiry, isolate tenants strictly, and execute GDPR deletion.
**Deciding constraint:** Every-turn recall + exact-match scope + 30-day `ttl_config` + forced GDPR purge.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Memory Bank: `PreloadMemoryTool`, exact scope, 30d TTL, `force=True` | **Verified Answer** | `PreloadMemoryTool` injects scoped memories automatically on every turn, `scope={"app_name", "user_id"}` prevents cross-tenant leaks, explicit `ttl_config` enforces 30-day expiry, and `memories.purge(..., force=True)` deletes matching records. |
| **B.** Rely on Memory Bank 365d default TTL + `LoadMemoryTool` on turns | Eliminated | **Trap 4:** Unlike Sessions, **Memory Bank memories have NO default TTL** (they persist until configured), and `LoadMemoryTool` is model-decided so the LLM may skip calling it. |
| **C.** Call `memories.purge(filter=...)` with default `force=False` (GDPR) | Eliminated | `force=False` (the default) only stages a dry-run returning `purge_count` without deleting any memories. |
| **D.** Share one app-wide scope across tenants + filter IDs in prompt | Eliminated | Prompt filtering risks cross-tenant leakage; Memory Bank requires immutable exact-match `scope` dicts (max 5 keys, no `*`), optionally hardened with CEL IAM Conditions on `memoryScope`. |

**Official docs (checked 2026-11-26):**
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/setup`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/use-with-adk`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/api-quickstart`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/iam-conditions`

---

### Q5 (Guide 3.1 · Trap 5) — Data Stores & Runtime Skills
**Scenario:** Kestrel `Dispatch` handles 5 MB parcel damage photos, 20 large carrier playbooks, an ACID refund ledger, and LLM token cost analytics. Choose the storage architecture and runtime skill loader.
**Deciding constraint:** 5 MB binaries + 20 on-demand playbooks + ACID ledger + OLAP token logs.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Save 5 MB photos in Firestore; paste all 20 playbooks in prompt | Eliminated | **Trap 5:** Firestore Native caps documents at **`1 MiB`**, and pasting 20 large playbooks into the base system prompt bloats every turn's context window and token bill. |
| **B.** Use Memorystore as sole ACID ledger + `agents-cli setup` at runtime | Eliminated | Memorystore is volatile in-memory RAM (eviction risk; never the sole durable financial ledger), and `uvx google-agents-cli setup` installs build-time coding-agent skills, not runtime ADK user-turn skills. |
| **C.** `GcsArtifactService` + `SkillToolset(LAZY)` + Cloud SQL + BQ Plugin | **Verified Answer** | Cloud Storage (`GcsArtifactService`) offloads 5 MB binaries (with optional WORM Bucket Lock), `SkillToolset` in `LAZY` mode loads L1/L2/L3 playbooks on demand, Cloud SQL guarantees ACID refunds, and `BigQueryAgentAnalyticsPlugin` streams token telemetry asynchronously. |
| **D.** Run ACID ledger in BigQuery + `EAGER`-load all 20 skills at start | Eliminated | BigQuery is an OLAP warehouse (not an ACID transactional ledger), and `EAGER` mode injects all 20 skill metadata blocks into every prompt instead of scaling cleanly with `LAZY` `list_skills` (or `GCPSkillRegistry`). |

**Official docs (checked 2026-11-26):**
- `https://adk.dev/artifacts/`
- `https://adk.dev/skills/`
- `https://adk.dev/integrations/bigquery-agent-analytics/`
- `https://google.github.io/agents-cli/cli/`

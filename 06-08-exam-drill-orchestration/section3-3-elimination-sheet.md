# Section 3.3 Elimination Sheet: Multi-Agent Orchestration

Course : Google Cloud Certified Professional Agentic Architect (Exam Prep)
Module : Module 6 · Lesson 6.8 (Exam Guide Section 3.3 · closes Sec 3 ~33%)
Checked: 2026-11-26 against MCP 2026-07-28, A2A v1.0.1, ADK 2.15.1 & GCP

Run the interactive terminal drill locally (no cloud account required):
  python3 section3_3_drill.py
  python3 section3_3_drill.py --auto-preview --delay 0.8

============================================================================
1. SECTION 3.3 QUICK REF — LAYERS 1 & 2 (PROTOCOLS & HANDOFFS, L6.1-L6.4)
============================================================================
LAYER 1 — PROTOCOLS: MCP vs A2A vs LOCAL SUB-AGENT (L6.1-L6.3)
----------------------------------------------------------------------------
MCP (2026-07-28)   | Stateless POST /mcp +    | stdio=local ONLY (logs->err)
  Vertical: Tools  | server/discover + PKCE   | RFC 9728 + RFC 8707 aud;
                   | S256 (HTTP+SSE deprec.)  | Token Passthrough FORBIDDEN!
A2A (v1.0.1)       | /.well-known/agent-card  | INPUT_REQUIRED->same taskId;
  Horizontal: Peer | .json (agent.json=404);  | COMPLETED=-32004 (new taskId
  Opaque Agents    | HTTP+JSON on Agent Run.  | + referenceTaskIds); local
                   | Persistent task_store!   | state ONLY; engine query/get
LAYER 2 — DELEGATION & HANDOFF MODES IN ADK 2.15.1 (L6.4)
----------------------------------------------------------------------------
mode="chat" (def.) | AutoFlow transfer; Turn2 | disallow_transfer_to_parent+
  + .clone() rule  | stays on specialist      | peers -> Turn2 root fallback
mode="task"        | Leaf asks user + auto    | Isolated branch; leaf only;
  (finish_task)    | returns inside Turn 2    | no parallel; not in Workflow
mode="single_turn" | Inline parallel calls;   | Recommended over AgentTool
  vs AgentTool     | AgentTool=nested session | (skip_summarization, 1-tool)
============================================================================

============================================================================
2. SECTION 3.3 QUICK REF — LAYERS 3 & 4 (CONTROL FLOW & FLEET, L6.5-L6.7)
============================================================================
LAYER 3 — WORKFLOW AGENTS vs ADK 2.0 GRAPH WORKFLOWS (L6.5-L6.6)
----------------------------------------------------------------------------
SequentialAgent    | Strict order, 0 router   | {key} raises KeyError if
  (Template, depr) | LLMs; output_key chain   | missing; use {key?} optional
ParallelAgent      | Isolated _BranchPath +   | Distinct output_key/branch!
  + outer Seq      | shared state (LWW race!) | Wrap in outer Sequential!
LoopAgent          | max_iterations defaults  | Always set hard cap + stop
  (Bounded refine) | None (UNBOUNDED!)        | via actions.escalate=True
ADK 2.0 Workflow   | google.adk.workflow DAG; | Agent drops in (0 wrapper);
  (JoinNode+HITL)  | JoinNode + Event(route)  | RequestInput HITL rehydrates
                   | + DEFAULT_ROUTE + retry  | (rerun_on_resume=False)!
LAYER 4 — FLEET GOVERNANCE & EXACT IAM EVALUATION ORDER (L6.7)
----------------------------------------------------------------------------
1. Org-level PAB   | Org ONLY! Attaches to    | Hard-blocks out-of-boundary
                   | principal sets           | EVEN WITH IAM Allow granted!
2. IAM/UAP Deny    | mcp.googleapis.com/      | tool.isReadOnly==false stops
                   | tools.call CEL override  | writes (tools/list sees all)
3. Resource Allow  | Custom engine query/get  | agentregistry.viewer=lookup
   + 4. Org/GW     | + Run OIDC ID (aud=URL)  | ONLY (never invoke; no URN!)
============================================================================

---

## 3. Section 3.3 Four-Layer Reference Tables

### Layer 1 — Protocols: MCP vs. A2A vs. Local Sub-Agent (`L6.1–L6.3`)

| Layer / Protocol | Deciding Constraint | Live-Verified Specs & Guardrails (`2026-11-26`) |
|---|---|---|
| **MCP (`2026-07-28` Stateless Core)** (`L6.1`) | Vertical: connect one agent to deterministic **Tools, Resources, Prompts** (APIs, DBs, SaaS) | Latest spec **`2026-07-28`** removed mandatory `initialize` and `MCP-Session-Id`, added **`server/discover`** and stateless **`POST /mcp`** Streamable HTTP (Google Cloud managed MCP implements `2026-07-28`; dual-era `2025-11-25` still runs `initialize` + optional session; **`2024-11-05` HTTP+SSE is deprecated**). Local **`stdio`** is subprocess-only and MUST log exclusively to **`stderr`** (`stdout` bytes corrupt JSON-RPC). HTTP auth uses **OAuth 2.1 Resource Server** + **PKCE `S256`** + **RFC 9728** (`401` + `WWW-Authenticate` → `/.well-known/oauth-protected-resource`) + **RFC 8707 `resource` (`aud`) binding**; **Token Passthrough is strictly forbidden** (confused-deputy defense — exchange for downstream token). |
| **A2A (`v1.0.1` / `a2a-sdk 1.3.1`)** (`L6.2–L6.3`) | Horizontal: connect **independent, opaque peer agents** across teams, services, orgs, or frameworks | Discovery URI is **`GET /.well-known/agent-card.json`** (`200`; legacy **`/.well-known/agent.json` returns `404`**) advertising `supportedInterfaces[]`, `capabilities.extendedAgentCard`, and `skills`. Interrupted states (**`TASK_STATE_INPUT_REQUIRED`**, `AUTH_REQUIRED`) resume on the **SAME `taskId` + `contextId`**. Terminal states (**`TASK_STATE_COMPLETED`**, `FAILED`, `CANCELED`, `REJECTED`) are immutable and reject messages with JSON-RPC **`-32004 UNSUPPORTED_OPERATION`** — follow-up refinements open a **new `taskId`** under the same `contextId` with **`referenceTaskIds`**. |
| **Remote A2A on Agent Runtime & ADK** (`L6.3`) | Hosting and calling a remote peer agent across team boundaries with strict isolation and least privilege | Agent Runtime **`A2aAgent`** (`agentplatform 2.10.0`) enforces **`HTTP+JSON` v1.0** + **authenticated cards only** (`.../a2a/v1/card`) and defaults to **`InMemoryTaskStore()`** (loses tasks across replicas unless a persistent **`task_store_builder`** is wired!). ADK **`RemoteA2aAgent`** (`use_legacy=False`, `a2a_client_factory`) enforces **local-only `session.state`** (`"Ignoring a session state delta from a remote A2A peer"`). Caller IAM: custom resource-level **`aiplatform.reasoningEngines.query` + `.get`** bound per target engine with OAuth 2.0 access token + `X-Goog-User-Project` (**never** project-wide `roles/aiplatform.user`), vs private Cloud Run **`roles/run.invoker`** + **OIDC ID token** (`aud = service URL`). |
| **Local Sub-Agent** (`L6.3–L6.4`) | Same application process, zero network overhead, shared memory, latency-critical internal decomposition | In-process Python/Go/TS ADK `sub_agents` or `AgentTool`; no network boundary or external Agent Card needed. |

### Layer 2 — Delegation & Handoff Modes in ADK `2.15.1` (`L6.4`)

| Pattern | Turn 2 Owner | History / Isolation | Return Mechanism | Key Exam Constraints (`2026-11-26`) |
|---|---|---|---|---|
| **Transfer (`mode="chat"`, default)** | **Specialist** (unless `disallow_transfer_to_parent=True` + `disallow_transfer_to_peers=True` triggers router fallback to `root_agent`) | Shared root history (`branch=None`) | Manual `transfer_to_agent('dispatch')` | Best for full conversational takeover; reusing one `BaseAgent` instance under two parents throws Pydantic **`ValidationError`** unless you call **`.clone()`**. |
| **Collaborative `mode="task"`** | Specialist on Turn 2 → **auto-returns to Parent inside Turn 2** | Isolated sub-branch (`<agent>@<id>`) | Auto-injected **`_TaskAgentTool`** + **`FinishTaskTool` (`finish_task`)** | **Sub-agents only** (never root); **must be a leaf** (no child sub-agents); cannot run in parallel; **disabled in ADK 2.0 `Workflow` graphs**. |
| **Collaborative `mode="single_turn"`** | **Parent** (inline parallel-capable) | Isolated per-call sub-branch | Auto-injected **`_SingleTurnAgentTool`** | No direct user conversation; **recommended by ADK `2.15.1` Python** over manual `AgentTool` for standard inline delegation. |
| **`AgentTool`** | **Parent** (parallel tool calls) | Fresh ephemeral **`_NestedRunner`** (`InMemorySessionService`) | Tool return (`skip_summarization=True` skips parent LLM re-synthesis) | Isolates Gemini built-in single-tool limits (`google_search`, `VertexAiSearchTool`, `VertexAiRagRetrieval`) and enables model tiering. |

### Layer 3 — Deterministic Workflow Agents vs. ADK 2.0 Graph `Workflow` (`L6.5–L6.6`)

| Primitive | Engine / Determinism | State, Concurrency & Exit Contract (`2026-11-26`) |
|---|---|---|
| **`SequentialAgent`** (`L6.5`) | Template workflow (deprecated in ADK 2.0, still works & tested); 0 router LLMs | Runs `sub_agents` in strict order sharing `session.state` + `output_key`. **`{key}` raises `KeyError`** if missing; **`{key?}`** substitutes `""`. |
| **`ParallelAgent`** (`L6.5`) | Template workflow; `asyncio.TaskGroup()` concurrent fan-out | Isolated **`_BranchPath`** histories + **ONE shared `session.state`**. Sharing one `output_key` causes a **last-writer-wins race** — assign **distinct `output_key`s** and wrap inside an **outer `SequentialAgent` + synthesizer**! |
| **`LoopAgent`** (`L6.5`) | Template workflow; deterministic iteration | **`max_iterations` defaults to `None` (unbounded!)** — always set a hard cap and exit early via **`tool_context.actions.escalate = True`** (`exit_loop` also sets `skip_summarization = True`). |
| **ADK 2.0 `Workflow`** (`L6.6`) | **`google.adk.workflow`** DAG (`Workflow`, `JoinNode`, `@node(retry_config=..., timeout=...)`, `START`, `DEFAULT_ROUTE`) | **`BaseAgent` subclasses `BaseNode`** — `Agent` drops straight in (**no `AgentNode` or `HumanInputNode` class in Python!**). Tuple fan-out + **`JoinNode`** barrier (`_requires_all_predecessors=True`; unjoined parallel terminal outputs raise `WorkflowConfigurationError`; unconditional cycles fail build-time validation) → **`Event(route=...)`** deterministic edges → human input generator yielding **`google.adk.events.RequestInput`** (`rerun_on_resume=False` default rehydrates upstream nodes from persisted session events with **0 upstream re-runs**!). Multi-hour pauses require **`VertexAiSessionService`** or **`DatabaseSessionService`** (**never `InMemorySessionService`**!). |

### Layer 4 — Cross-Team Fleet Governance & Exact IAM Evaluation Order (`L6.7`)

| Stage / Pillar | Resource Scope & Purpose | Live-Verified Exam Rule (`2026-11-26`) |
|---|---|---|
| **Stage 1: Principal Access Boundary (PAB)** | **Organization-level ONLY** (`organizations/ORG_ID/...`), attached to **principal sets** (`//agents.global.org-ORG_ID.system.id.goog/attribute.container/projects/PROJECT_NUMBER`) | **Evaluates FIRST** — hard-blocks out-of-boundary destinations **even when IAM Allow was accidentally granted!** Agent Identity works in orgless projects (`proj-`), whereas **PAB strictly requires an Organization**. |
| **Stage 2: IAM Deny / UAP Deny** | Up to 500 deny policies per resource; **always overrides IAM Allow** | Blocks all write/destructive managed MCP tool calls via **`mcp.googleapis.com/tools.call`** with CEL **`api.getAttribute('mcp.googleapis.com/tool.isReadOnly', false) == false`** (`tools/list` still returns all tools). |
| **Stage 3: Resource-Level IAM Allow** | Narrow resource-scoped grants (never project-wide `roles/aiplatform.user`) | Custom `aiplatform.reasoningEngines.query`+`.get` per target engine (OAuth 2.0 access token), `roles/run.invoker` for Cloud Run (OIDC ID token `aud=URL`), **`roles/agentregistry.viewer` = discovery ONLY** (never invoke; never bind `urn:agent:...` in IAM!). |
| **Layer 4: Org Policies & Agent Gateway** | Platform-wide guardrails & runtime traffic enforcement | `constraints/vertexai.allowedModels` restricts models fleet-wide; **Agent Gateway** enforces UAPs (`DRY_RUN` → enforce), Registry allowlists, Model Armor, token exchange, and L7/L8 observability. Debug order: **`1. Registry -> 2. Runtime/Token -> 3. Identity -> 4. Policy Gates`**. |

---

## 4. Five Named Section 3.3 Exam Traps

1. **Trap 1 — MCP `2024-11-05` HTTP+SSE, `stdio` `stdout` Corruption & Token Passthrough (L6.1).**
   Autoscaling Cloud Run remote MCP servers MUST use **stateless Streamable HTTP (`POST /mcp`, MCP `2026-07-28`, `server/discover`, `MCP-Protocol-Version`)** — **`2024-11-05` HTTP+SSE (`/sse` + `/messages`) is deprecated**, **`2026-07-28` removed `MCP-Session-Id`**, and **`stdio` is local subprocess only** where printing logs to `stdout` corrupts JSON-RPC framing (log to **`stderr`** only). For user-delegated HTTP auth, act as an **OAuth 2.1 Resource Server** with **PKCE `S256`**, **RFC 9728** (`401` + `/.well-known/oauth-protected-resource`), **RFC 8707 `resource` (`aud`) validation**, and **token exchange** — **Token Passthrough is explicitly forbidden** (confused-deputy attack).
2. **Trap 2 — A2A Legacy Card `404`, Terminal `-32004`, Local-Only State & `InMemoryTaskStore` (L6.2–L6.3).**
   Autonomous opaque peer agents communicate over **A2A `v1.0.1`** (horizontal), not MCP (vertical tools). Discovery uses **`/.well-known/agent-card.json`** (`/.well-known/agent.json` returns `404`). Resume **`TASK_STATE_INPUT_REQUIRED`** on the **SAME `taskId` + `contextId`**, never a **`TASK_STATE_COMPLETED`** task (immutable — rejects with JSON-RPC **`-32004 UNSUPPORTED_OPERATION`**; refinements open a new `taskId` with `referenceTaskIds`). Agent Runtime **`A2aAgent`** enforces **`HTTP+JSON`** + authenticated cards only and needs a persistent **`task_store_builder`** across multiple instances (default `InMemoryTaskStore` loses tasks). ADK **`RemoteA2aAgent`** keeps **`session.state` strictly local** (ignores remote state deltas), and callers receive custom resource-level **`aiplatform.reasoningEngines.query`+`.get`** (not project-wide `roles/aiplatform.user`).
3. **Trap 3 — `mode="chat"` Turn-2 Stranding, `mode="single_turn"` User-Chat Myth & Uncloned Reuse (L6.4).**
   When a specialist must ask the customer a clarifying question and then **automatically hand control back** to the coordinator inside Turn 2, use ADK 2.x **`mode="task"`** (auto-injects `_TaskAgentTool` + `finish_task` on an isolated sub-branch; leaf-only; disabled in `Workflow`). Default **`mode="chat"`** leaves Turn 2 stranded on the specialist unless manually transferred back (or `disallow_transfer_to_parent=True` + `disallow_transfer_to_peers=True` triggers router fallback to root). Neither **`mode="single_turn"`** nor **`AgentTool`** holds direct user conversations. Reusing one `BaseAgent` instance under two parents raises **`ValidationError`** — always call **`.clone()`**.
4. **Trap 4 — `ParallelAgent` Shared `output_key` Race, Unbounded `LoopAgent` & `InMemorySessionService` HITL Loss (L6.5–L6.6).**
   `ParallelAgent` branches share ONE `session.state` (assign **distinct `output_key`s** + wrap inside an outer `SequentialAgent` synthesizer), `SequentialAgent` raises **`KeyError`** on missing `{key}` (use `{key?}`), and `LoopAgent` defaults **`max_iterations=None`** (unbounded unless capped + `actions.escalate = True`). For concurrent fan-out joined deterministically before conditional routing and multi-hour human approval, use ADK 2.0 **`Workflow`** (`google.adk.workflow`) + **`JoinNode`** + **`Event(route=...)`** + generator yielding **`RequestInput`** (`rerun_on_resume=False` rehydrates upstream nodes from persisted session events with **0 upstream re-runs**!) backed by **`VertexAiSessionService`** or **`DatabaseSessionService`** (never `InMemorySessionService`). Note Python ADK 2.0 has **no `AgentNode` or `HumanInputNode` classes**.
5. **Trap 5 — Stage 1 Org PAB > Stage 2 IAM Deny > Stage 3 Allow & `roles/agentregistry.viewer` Myth (L6.7).**
   Google Cloud evaluates **Stage 1: Organization-level PAB** (blocks ineligible destinations even if IAM Allow was accidentally granted; **requires an Org**, unlike Agent Identity which works orgless via `proj-`) → **Stage 2: IAM Deny / UAP Deny** (`mcp.googleapis.com/tools.call` CEL `tool.isReadOnly == false` blocks write/delete MCP calls even with Allow) → **Stage 3: Resource-level IAM Allow**. **`roles/agentregistry.viewer`** grants **catalog discovery ONLY** (never invoke), Registry **`urn:agent:...`** URNs are never IAM principals, and prompt instructions never enforce security boundaries.

---

## 5. Five Original Section 3.3 Scenarios & Complete Elimination Key

### Q1 (Guide 3.3 · Trap 1) — MCP Transport & OAuth 2.1 Auth
**Scenario:** Northstar Logistics deploys an autoscaling Cloud Run remote MCP server for user-delegated SaaS queries across replicas. Security bans forwarding client bearer tokens verbatim downstream.
**Deciding constraint:** Stateless Streamable HTTP + OAuth 2.1 RS (RFC 9728 / RFC 8707) + token exchange.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Deprecated `2024-11-05` HTTP+SSE (`/sse`) + forward token verbatim | Eliminated | **Trap 1:** `2024-11-05` HTTP+SSE (`/sse` + `/messages`) is deprecated and breaks horizontal autoscaling; **Token Passthrough is explicitly forbidden** by MCP security rules (confused-deputy risk). |
| **B.** Stateless Streamable HTTP (`/mcp`) + OAuth 2.1 RS + RFC 9728/8707 | **Verified Answer** | MCP **`2026-07-28`** stateless Streamable HTTP (`POST /mcp`, `MCP-Protocol-Version`, `server/discover`) scales across Cloud Run replicas with zero sticky state, while acting as an **OAuth 2.1 Resource Server** (PKCE `S256`, RFC 9728 `/.well-known/oauth-protected-resource`, RFC 8707 `aud` validation, and downstream token exchange). |
| **C.** Expose `stdio` MCP over TCP sockets and write debug logs to `stdout` | Eliminated | **`stdio`** is strictly for local client-launched subprocesses, never remote TCP services, and any non-MCP bytes on **`stdout`** corrupt JSON-RPC framing (log to **`stderr`** only). |
| **D.** Require stateful `MCP-Session-Id` sticky replicas; skip `aud` checks | Eliminated | MCP `2026-07-28` removed protocol sessions and `MCP-Session-Id` (SEP-2567) for stateless scaling, and skipping **RFC 8707 `resource` (`aud`)** validation allows cross-server token replay. |

**Official docs (checked 2026-11-26):**
- `https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http`
- `https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio`
- `https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization`
- `https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices`

---

### Q2 (Guide 3.3 · Trap 2) — A2A Lifecycle, Opacity & Auth
**Scenario:** Kestrel `Dispatch` calls another team's multi-instance `Claims` agent on Agent Runtime that pauses for missing invoices, hides internal state, and enforces least-privilege caller IAM.
**Deciding constraint:** A2A v1.0 HTTP+JSON + persistent store + same `taskId` + engine-scoped IAM.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Model `Claims` as an MCP server and fetch `/.well-known/agent.json` | Eliminated | Autonomous peer agents across teams use **A2A** (horizontal), not MCP (vertical tools); A2A v1.0 discovery path is **`/.well-known/agent-card.json`** (legacy `/.well-known/agent.json` returns **HTTP `404`**). |
| **B.** Read remote `session.state` deltas and resume a `COMPLETED` `taskId` | Eliminated | **Trap 2:** ADK **`RemoteA2aAgent`** enforces opaque boundaries and keeps **`session.state` strictly local** (ignoring remote deltas); **`TASK_STATE_COMPLETED`** is immutable and rejects messages with JSON-RPC **`-32004 UNSUPPORTED_OPERATION`** (only interrupted states like `TASK_STATE_INPUT_REQUIRED` resume on the same `taskId`+`contextId`; refinements start a new `taskId` with `referenceTaskIds`). |
| **C.** `RemoteA2aAgent` + persistent `task_store` + engine `query`/`get` role | **Verified Answer** | Agent Runtime **`A2aAgent`** exposes A2A `v1.0.1` **`HTTP+JSON`** with authenticated cards (`.../a2a/v1/card`) and a persistent **`task_store_builder`** surviving across instances; `Dispatch` consumes it via **`RemoteA2aAgent`** (`use_legacy=False`), resumes `TASK_STATE_INPUT_REQUIRED` on the same `taskId`+`contextId`, and authenticates with custom resource-level **`aiplatform.reasoningEngines.query`+`.get`** (OAuth 2.0 access token; Cloud Run peers use `roles/run.invoker` + OIDC ID token). |
| **D.** Default `InMemoryTaskStore` + project-wide `roles/aiplatform.user` | Eliminated | Agent Runtime's default **`InMemoryTaskStore()`** loses paused tasks across replicas, and Google Cloud explicitly advises **against** project-wide `roles/aiplatform.user` for Agent Identities (bind narrow custom `query`+`.get` per target engine). |

**Official docs (checked 2026-11-26):**
- `https://a2a-protocol.org/latest/topics/life-of-a-task/`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/use-an-a2a-agent`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-identity`
- `https://adk.dev/a2a/intro/`

---

### Q3 (Guide 3.3 · Trap 3) — Delegation & Handoff Modes
**Scenario:** Kestrel `Dispatch` delegates a specialist to ask the customer for a claim code on Turn 2, then automatically return control to `Dispatch` for hub hours — and VIP desk also reuses it.
**Deciding constraint:** User follow-up + auto-return inside Turn 2 + `.clone()` for 2nd root.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** `mode="task"` leaf sub-agent (`finish_task`) + `.clone()` for VIP desk | **Verified Answer** | ADK `2.15.1` **`mode="task"`** (sub-agent leaf only) auto-injects **`_TaskAgentTool`** and **`FinishTaskTool` (`finish_task`)** on an isolated sub-branch, allowing Turn-2 clarifying questions with the user and **automatic return** to `Dispatch` inside Turn 2; calling **`.clone()`** gives VIP desk its own instance without violating ADK's single-parent rule. |
| **B.** Default `mode="chat"` transfer shared directly across both parents | Eliminated | **Trap 3:** Default **`mode="chat"`** hands Turn 2 to the specialist (stranding follow-ups unless manually transferred back or blocked via `disallow_transfer_to_parent=True` + `disallow_transfer_to_peers=True`), and sharing one uncloned `BaseAgent` across two parents raises Pydantic **`ValidationError`**. |
| **C.** `mode="single_turn"` sub-agent to interview the customer on Turn 2 | Eliminated | **`mode="single_turn"`** (`_SingleTurnAgentTool`) allows no direct user interaction — it executes inline (parallel-capable) and returns immediately to the parent, making it the recommended Python replacement for inline `AgentTool`, not user interviews. |
| **D.** `AgentTool(skip_summarization=True)` to run a 2-turn user chat | Eliminated | **`AgentTool`** runs inside a fresh ephemeral **`_NestedRunner`** session with no direct multi-turn user chat (`skip_summarization=True` merely skips parent LLM re-synthesis of the returned tool output). |

**Official docs (checked 2026-11-26):**
- `https://adk.dev/workflows/collaboration/`
- `https://adk.dev/workflows/patterns/`
- `https://adk.dev/tools-custom/function-tools/#agent-as-a-tool`

---

### Q4 (Guide 3.3 · Trap 4) — Workflow Agents vs. Graph DAG
**Scenario:** Kestrel `Claims` must query 3 APIs concurrently, join all results before a deterministic `$50` route, and pause hours for supervisor approval without re-running the 3 APIs on resume.
**Deciding constraint:** Parallel fan-out + `JoinNode` + `$50` route + `RequestInput` + persistent session.

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** `ParallelAgent` writing one `output_key` + `InMemorySessionService` | Eliminated | **Trap 4:** `ParallelAgent` shares ONE `session.state` across isolated `_BranchPath` histories, so writing one shared `output_key` triggers a **last-writer-wins race** (always assign distinct `output_key`s + wrap inside an outer `SequentialAgent` synthesizer); **`InMemorySessionService`** drops multi-hour HITL pause checkpoints on container restart. |
| **B.** `LoopAgent` with default `max_iterations` waiting for human approval | Eliminated | **`LoopAgent.max_iterations` defaults to `None`** (an unbounded loop until `actions.escalate = True`!), and polling in a loop is not a zero-compute durable HITL pause. |
| **C.** `SequentialAgent` with `{missing_key}` and prompt-only `$50` routing | Eliminated | Running 3 independent APIs sequentially discards concurrent speedup, unguarded **`{missing_key}` raises `KeyError`** (use `{missing_key?}` for optional keys), and **determinism comes from graph code (`Event(route=...)`), not prompt text**. |
| **D.** `Workflow` + `JoinNode` + `RequestInput` + `VertexAiSessionService` | **Verified Answer** | ADK 2.0 **`google.adk.workflow.Workflow`** fans out 3 async `@node(retry_config=...)` branches concurrently, joins them deterministically at **`JoinNode`**, dispatches the `$50` policy via **`Event(route=...)`** + **`DEFAULT_ROUTE`**, and pauses via a generator yielding **`google.adk.events.RequestInput`** (`rerun_on_resume=False` rehydrates upstream nodes from persisted **`VertexAiSessionService`** / **`DatabaseSessionService`** events with **0 upstream re-runs** — and `Agent` drops straight in with no `AgentNode`/`HumanInputNode` classes). |

**Official docs (checked 2026-11-26):**
- `https://adk.dev/graphs/routes/`
- `https://adk.dev/graphs/human-input/`
- `https://adk.dev/agents/workflow-agents/parallel-agents/`
- `https://adk.dev/agents/workflow-agents/loop-agents/`

---

### Q5 (Guide 3.3 · Trap 5) — Fleet Governance & Policy Order
**Scenario:** Summit FinTech's ops team accidentally granted `Dispatch` IAM Allow on a Finance project; Compliance must block Finance egress AND deny all write/delete MCP tool calls fleet-wide.
**Deciding constraint:** Org PAB (Stage 1 > Allow) + IAM Deny `tool.isReadOnly == false` (Stage 2).

| Option | Verdict | Architectural reason |
|---|---|---|
| **A.** Grant `roles/agentregistry.viewer` and add a prompt blocking writes | Eliminated | **Trap 5:** **`roles/agentregistry.viewer`** grants **catalog discovery ONLY** (never invoke), and natural-language prompt instructions are advisory — never an enforceable IAM security boundary. |
| **B.** Attach Org PAB to ops agents + IAM Deny on `mcp` `tools.call` writes | **Verified Answer** | Google Cloud evaluates **Stage 1: Organization-level PAB** on `//agents.global.org-ORG_ID...` FIRST, hard-blocking Finance egress **even when IAM Allow was accidentally granted**; **Stage 2: IAM Deny** on **`mcp.googleapis.com/tools.call`** (`api.getAttribute('mcp.googleapis.com/tool.isReadOnly', false) == false`) blocks every write/delete MCP call fleet-wide above IAM Allow (while `roles/agentregistry.viewer` handles discovery, Org Policies constrain models, and Agent Gateway inspects runtime traffic). |
| **C.** Create a Principal Access Boundary inside an orgless project | Eliminated | **PAB strictly requires a Google Cloud Organization** (`organizations/ORG_ID/...`); only Agent Identity itself works in orgless projects via the `proj-PROJECT_NUMBER` trust domain. |
| **D.** Rely on resource IAM Allow + bind Registry `urn:agent` in IAM | Eliminated | Resource-level **IAM Allow** (Stage 3) cannot override an accidental Allow grant elsewhere on Finance, and Agent Registry **`urn:agent:...`** identifiers are **catalog-only** (never accepted as IAM principals). |

**Official docs (checked 2026-11-26):**
- `https://docs.cloud.google.com/iam/docs/policy-types`
- `https://docs.cloud.google.com/iam/docs/principal-access-boundary-policies`
- `https://docs.cloud.google.com/mcp/prevent-read-write-tool-use`
- `https://docs.cloud.google.com/gemini-enterprise-agent-platform/govern/policies/iam-overview-uap`

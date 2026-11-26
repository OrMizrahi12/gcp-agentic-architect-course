# Section 4.2 Deploy & Operate Selector Card (Module 8)
# Google Cloud Certified Professional Agentic Architect
# Verified against live official docs & SDKs on 2026-11-26.

============================================================================
QUICK REFERENCE: RUNTIME & RELEASE SELECTOR (LINES 9-28)
============================================================================

PLATFORM                  USE WHEN                       HARD CEILING / TRAP
----------------------------------------------------------------------------
Agent Runtime             Managed ADK/container agents,  0 GPUs, 0 custom
(adk deploy agent_engine) built-in Sessions & Memory     MCP; VPC-SC max 100
                          Bank, Agent Identity, $0 idle  CMEK single-region!
----------------------------------------------------------------------------
Cloud Run Services        Private HTTP agents, custom    60m (3600s) cap;
(--session_service_uri)   Streamable HTTP MCP, <=1 GPU   affinity != memory;
                          (L4/RTX 6000), scale-to-zero   needs DB/AE session
----------------------------------------------------------------------------
Cloud Run Jobs /          Jobs: batch <=168h (7d) CPU    Jobs: no HTTP/MCP;
Worker Pools              Pools: non-HTTP Pub/Sub/Kafka  Gemini is API-only!
----------------------------------------------------------------------------
GKE Autopilot/Standard    Multi-GPU/TPU open models,     Highest ops; never
(WIF + Inference GW)      gVisor, StatefulSets, mesh     self-host Gemini!
----------------------------------------------------------------------------
Safe Release & OTel       @sha256 + Cloud Deploy         releaser/operator
(Cloud Deploy + Trace)    Target.requireApproval +       omit approve;
                          --to-revisions + --otel        NO_CONTENT default!
============================================================================

============================================================================
QUICK REFERENCE: TROUBLESHOOTING & SIX CONSUMPTION OPTIONS (LINES 34-55)
============================================================================

NEED                      RIGHT CONTROL / TIER           EXAM TRAP TO CUT
----------------------------------------------------------------------------
Stop reasoning loop       RunConfig(max_llm_calls>0) +   Alert NEVER stops
in-flight                 App(plugins=[BasePlugin]) +    loops; <=0 turns
                          LoopAgent(max_iterations=...)  off; Runner() old
----------------------------------------------------------------------------
403 vs 429 & Drift        VPC-SC rule (uniqueId) vs      IAM ignores VPC-SC;
(L8.7 - L8.8)             IAM; global+backoff 429;       DSQ has no QIR;
                          generate_loss_clusters(global) fix tool not prompt
----------------------------------------------------------------------------
Steady baseline +         Provisioned Throughput (GSU)   Peak PT wastes GSU;
instant burst SLA         + Priority PayGo (1.8x, 10/50M Standard 1.0x tiers
                          TPM, zero ramp-up)             need ramp/smoothing
----------------------------------------------------------------------------
Async / low-cost 0.5x     Batch Inference (0.5x, EU/reg, Flex skips Gemini 4
workloads (Gemini 4!)     97.5% cached!) or Deferred     & global-only;
                          Tier (0.5x, 7d, global-only)   Deferred = global!
----------------------------------------------------------------------------
Cache, Compaction &       Static-first prefix + ADK      Dynamic prefix bust
Thinking (Gemini 4)       EventsCompactionConfig +       thinking_budget=400
                          thinking_level (LOW..XHIGH)    no MINIMAL on 4/3.8
============================================================================

## Five Named Module 8 Exam Traps (Section 4.2)

1. **Trap 1 -- Cloud Run Ephemeral RAM, 60-Min Cap & Runtime Limits:**
   Omitting `--session_service_uri` defaults to `InMemorySessionService`
   (lost on scale-to-zero/restarts); `--session-affinity` does NOT save
   RAM state. Cloud Run Services cap at `60 min` (`3600 s`, HTTP `504`) vs
   Jobs `168 h` (`7 d`) and Worker Pools (non-HTTP pull). Agent Runtime has
   `0 GPUs`, cannot host custom MCP servers, caps `max_instances=100` under
   VPC-SC/PSC-I, and rejects regional CMEK on `global`/`us`/`eu`. Gemini is
   API-only and can NEVER be self-hosted on Cloud Run or GKE.
2. **Trap 2 -- Safe Release, Legacy CLI Name & Observability Defaults:**
   Promoting `:latest` drifts across stages; pin `@sha256:` digests. On
   Cloud Deploy, `Target.requireApproval: true` requires
   `roles/clouddeploy.approver` (both `releaser` and `operator` omit
   `approve`). Roll back Cloud Run zero-rebuild via `--to-revisions=P=100`.
   CLI stays `adk deploy agent_engine` (`--staging_bucket` deprecated);
   `DELETE ?force=true` wipes Sessions/Memory/SPIFFE. Use `--otel_to_cloud`
   (not deprecated `--trace_to_cloud`), opt into `EVENT_ONLY` for payloads,
   correlate JSON `logging.googleapis.com/trace`, and separate `call_llm`
   from `execute_tool` spans before swapping models.
3. **Trap 3 (Marquee) -- Duration Alert != Loop Breaker, VPC-SC & 429:**
   A Cloud Monitoring alert on request duration NEVER stops a reasoning
   loop. Enforce in-flight bounds via `RunConfig(max_llm_calls>0)` (`<=0`
   disables!), `BasePlugin` on `App(plugins=[...])` (`Runner(plugins=...)`
   deprecated), and `LoopAgent(max_iterations=...)`. Never auto-retry
   non-idempotent write tools on `504`/`429`. VPC-SC `403`
   (`vpcServiceControlsUniqueIdentifier`) ignores IAM roles; Standard PayGo
   (formerly DSQ) `429` has no fixed QIR (use `global` + jitter backoff).
4. **Trap 4 -- Anecdotal Prompt Hacks vs Global Loss Clusters & Pinning:**
   `Evals.generate_loss_clusters` runs in `global` ONLY. Fix unit/schema
   drift at the tool layer, add explicit abstention on empty tool dicts,
   filter stale RAG policies via metadata, and pin stable GA model IDs
   (e.g. `gemini-3.8-flash`) rather than auto-updated aliases. Missing
   `context` collapses `grounding_v2` to `0`.
5. **Trap 5 -- Six Consumption Tiers, Cache Prefix & Gemini 4 Thinking:**
   Flex PayGo (`0.5x`, `<=30m`, global-only) supports Gemini 3.8 Flash and
   earlier ONLY (NOT Gemini 4). Deferred Tier (`0.5x`, `7 d`) supports
   Gemini 4 but is global-only (regional = HTTP `400`). Batch Inference
   (`0.5x`) supports regional residency + Gemini 4 and stacks with implicit
   caching up to `97.5%` off. Cover steady baseline with PT and spill bursts
   to Priority PayGo (`1.8x`, `10M`/`50M` TPM). Put static prefix first,
   compact with `EventsCompactionConfig`, and use `thinking_level`
   (`thinking_budget` returns HTTP `400` on Gemini 4; no `MINIMAL`).

---

## Complete 5-Question Section 4.2 Elimination Key (100% Original)

Answer key: **Q1=B · Q2=D · Q3=A · Q4=C · Q5=B** (all four letters A-D)

### Q1 -- Runtime Limits, Sessions & Workload Fit (Answer: B)
- **Constraint:** Cloud Run Service + `--session_service_uri` + Jobs
  (`<=168h`) + custom Streamable HTTP MCP.
- **X A (Trap 1):** `--session-affinity` never saves ephemeral RAM state;
  Cloud Run Services hard-cap at `60 min` (`3600 s`).
- **X C:** Agent Runtime supports `0` custom MCP servers and `0` GPUs;
  Gemini is API-only.
- **X D:** Gemini can NEVER be self-hosted on GKE or Cloud Run; GKE adds
  unneeded cluster operations overhead.
- **OK B:** Add `--session_service_uri` (`DatabaseSessionService` via
  `google-adk[db]` or `agentengine://`), host custom Streamable HTTP MCP on
  Cloud Run Service, and move the 4-hour batch to Cloud Run Jobs (`<=168h`).

### Q2 -- Safe Release, Cloud Deploy Approvals & OTel Spans (Answer: D)
- **Constraint:** `@sha256:` digest + `Target.requireApproval` /
  `roles/clouddeploy.approver` + `--to-revisions=PREV=100` + OTel spans.
- **X A (Trap 2):** `:latest` drifts; `releaser`/`operator` both omit
  `clouddeploy.rollouts.approve`; `--trace_to_cloud` is deprecated.
- **X B:** `2.8 s` sits in `execute_tool` (not `call_llm`); `DELETE
  ?force=true` wipes Sessions/Memory/SPIFFE; plain `stdout` drops trace IDs.
- **X C:** CLI still uses `adk deploy agent_engine`; `NO_CONTENT` default
  redacts prompt/response payloads (`EVENT_ONLY` needed to inspect).
- **OK D:** Pin `@sha256:`, enforce `roles/clouddeploy.approver`, roll back
  zero-rebuild via `--to-revisions=PREV=100`, and use `--otel_to_cloud` +
  structured `logging.googleapis.com/trace` separating `execute_tool`.

### Q3 -- Reasoning Loops, VPC-SC 403 & Standard PayGo 429 (Answer: A)
- **Constraint:** `RunConfig(max_llm_calls)` + `App(plugins)` + VPC-SC
  perimeter rule + `global` endpoint & jitter backoff.
- **X B (Trap 3):** Cloud Monitoring duration alert never stops a loop
  in-flight; `max_llm_calls=0` disables enforcement completely.
- **X C:** IAM roles ignore VPC-SC `403` (`vpcServiceControlsUniqueId`);
  Standard PayGo (formerly DSQ) `429` has no fixed per-project quota QIR.
- **X D:** `Runner(plugins=...)` is deprecated in ADK 2.15.1 (register on
  `App`); auto-retrying non-idempotent write tools risks duplicate payouts.
- **OK A:** Bound `RunConfig(max_llm_calls>0)` + `BasePlugin` on `App` (and
  `LoopAgent(max_iterations)`), add VPC-SC rule, and use `global` + backoff.

### Q4 -- Drift, Hallucinations & Automatic Loss Analysis (Answer: C)
- **Constraint:** `generate_loss_clusters` (`global`) + fix tool/abstention
  /RAG metadata layers + pin stable GA model + golden CI regression.
- **X A (Trap 4):** Prompt math hacks regress legacy USD tools; unpinned
  auto-updated aliases keep drifting silently.
- **X B:** `Evals.generate_loss_clusters` supports `global` region ONLY;
  debugging one chat misses systemic cluster causes.
- **X D:** Disabling RAG filtering leaves stale 2025 chunks active; omitting
  `context` drops `grounding_v2` straight to `0`.
- **OK C:** Run `generate_loss_clusters` in `global`, normalize units in
  the tool, add explicit abstention + RAG metadata filter, and pin GA model.

### Q5 -- Cost, Caching, Compaction & Six Consumption Tiers (Answer: B)
- **Constraint:** Regional Batch (`97.5%` cached) + PT baseline + Priority
  `1.8x` bursts + static-first prefix + `EventsCompactionConfig`.
- **X A (Trap 5):** Flex PayGo skips Gemini 4 and is global-only; Deferred
  Tier is global-only (`400` in EU); `thinking_budget` = HTTP `400` on G4.
- **X C:** Leading dynamic timestamps bust left-to-right prefix caching
  every turn; peak-sized 1-yr PT wastes idle GSU spend.
- **X D:** Global Standard PayGo violates EU residency and forfeits the 50%
  Batch discount; Gemini 4 Neon does not support `thinking_level=MINIMAL`.
- **OK B:** Run EU audit on regional Batch Inference (`0.5x`, up to `97.5%`
  off cached + Gemini 4), cover baseline with PT + Priority `1.8x` bursts,
  keep static prefix first, and enable `EventsCompactionConfig`.

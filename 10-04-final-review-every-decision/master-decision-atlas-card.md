# Master Decision Atlas: Every Decision in One Pass (Verified 2026-11-26)

Google Cloud Certified Professional Agentic Architect · All 5 Exam Sections
Use this sheet for rapid constraint-first recall across Part 1 & Part 2.

============================================================================
1. SECTION 1 (~13%) · PLATFORM & BUILD SURFACE (Modules 2 & 9)
============================================================================
- Gemini Enterprise + Workflow Builder (formerly Agent Designer):
  * Internal employee hub; licences per PROJECT + LOCATION (Procure ->
    Distribute -> Assign; IAM never replaces a licence).
  * Hard caps: sub-agent depth=1 (sequential only); Knowledge uploads
    20 MB/file, 100 files/agent, 800K combined tokens (use Agent Search
    for large RAG + ACLs; aclEnabled=true at store creation).
  * Search For Data (per-action) vs Add Or Update Data (connector-level,
    needs search action or ENTITY_NOT_FOUND); HITL -> Needs Review.
  * Model Armor scans text + uploaded PDFs/images, blocks on SDP (no
    masking), and SKIPS custom ADK/A2A/Dialogflow agents.
- CX Agent Studio / CES (ces.googleapis.com):
  * External omnichannel customer contact center ($0.50/session, us/eu,
    no employee GE seat), multi-level sub-agents, Dialogflow CX flows
    (pages, transition routes, event handlers -> END_SESSION).
  * Python callbacks = public internet only (no PNA -> OpenAPI/MCP);
    dynamic {var} preserves cache; HITL = end_session(session_escalated).
- Application Integration: visual SaaS connectors; Approval (email +
  isApproved, roles/integrations.suspensionResolver) & Suspend (31d).
- Cloud Workflows: serverless API YAML; events.create_callback_endpoint
  + events.await_callback (zero polling cost, roles/workflows.invoker).
- ADK 2.15.1 pro-code: VPC/CMEK, parallel graphs, raw audio/video;
  Workflow + @node + JoinNode + RequestInput (SequentialAgent legacy).

============================================================================
2. SECTION 2 (~17%) · CODING AGENTS & DEV VELOCITY (Module 3)
============================================================================
- Google Antigravity (App / CLI agy [ex-Gemini CLI] / SDK / IDE ext
  [succeeding Gemini Code Assist]; standalone IDE NOT enterprise):
  * Project PAYG (roles/aiplatform.user, Cloud ToS, telemetry off) vs
    Gemini Enterprise (roles/discoveryengine.agentspaceUser required;
    .agentspaceAdmin alone cannot run tools; auto mode blocked in ent).
  * Rules (.agents/rules/*.md, 24KB/20K, probabilistic) != Skills
    (progressive disclosure) != PreToolUse Hooks (.agents/hooks.json,
    deterministic allow/ask/deny); Deny > Ask > Allow always.
  * Skill Registry (v1beta1 pinned revisions, 24h delete cooldown).
- Claude Code on Google Cloud (2 offerings):
  * Google-managed: CLAUDE_CODE_USE_VERTEX=1, aiplatform.googleapis.com,
    roles/aiplatform.user, sole-GCP VPC-SC/CMEK/FedRAMP High; pin GA
    5.5 models on global/us/eu (us-east5 = Claude 4.6 & earlier only!).
  * Anthropic-managed: CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD=1,
    claude.googleapis.com, roles/claude.user, wrkspc_..., CCUs ($0.01).
- Sandboxes:
  * Local OS sandbox = 1 laptop only (never central control).
  * Cloud Workstations = interactive VPC dev, /usr/local/bin +
    /etc/workstation-startup.d/ (>200), --idle-action=suspend,
    $0.20/hr cluster control-plane fee even when idle!
  * GKE Sandbox (gVisor) + Agent Sandbox WarmPool + default-deny NetPol
    (blocks 169.254.0.0/16) = ephemeral multi-tenant untrusted CI.
- Agents CLI v1.16.0: tool FOR coding agents (7 skills via uvx setup);
  default programmatic agent mode (exit 2 / -y / --json) vs -i human.

============================================================================
3. SECTION 3 (~33%) · MODELS, DATA, RETRIEVAL & PROTOCOLS (Modules 4-6)
============================================================================
- Gemini & Model Garden (HARD RULE: Gemini is API-ONLY; never CR/GKE!):
  * 3.5-flash-lite: MINIMAL..HIGH | 3.8-flash: NO MINIMAL (HTTP 400).
  * Gemini 4 (*): thinking_level ONLY (thinking_budget = HTTP 400!),
    unified 1M window, implicit-only 95% cache (4,096 min, $0 storage).
  * Thoughts bill at output rate; non-global adds +10% (required for
    residency & regional CMEK — CMEK barred on global!).
  * MaaS vs Self-Deployed Open (vLLM/SGLang): custom weights/LoRA,
    strict VPC (PSC/peering), or steady volume >802K-1.44M req/mo.
- 5 Core Data Stores + Sessions & Memory Bank:
  * Firestore (1 MiB Native / 16 MiB Ent, find_nearest <=2,048 dims),
    Cloud SQL (ACID + pgvector + DatabaseSessionService asyncpg) ->
    AlloyDB (HTAP/ScaNN) -> Spanner (global 99.999% TrueTime ANN),
    Memorystore (volatile sub-ms cache — NEVER sole record), BigQuery
    (BigQueryAgentAnalyticsPlugin async Write API — never OLTP),
    GCS (GcsArtifactService + Bucket/Object Retention Lock WORM).
  * Sessions: 365d default TTL, temp: stripped; Memory Bank: NO default
    TTL (set ttl_config!), <=5 exact scope keys, Preload vs LoadMemory.
- 6-Service Retrieval Tree (eliminate in order):
  1.Memory Bank (user facts) -> 2.SQL/AlloyDB/Spanner (ACID joins) ->
  3.Agent Search (SaaS + ACLs + Layout Parser) -> 4.RAG Engine (managed
  chunking + 6 vector DBs) -> 5.Agent Retrieval (VS 2.0: unified JSON,
  auto-embed, hybrid+RRF+Ranker, 0 VMs) -> 6.Vector Search 1.0 (VMs).
- Protocols & Catalog:
  * MCP 2026-07-28 (tools): Streamable HTTP (2024 HTTP+SSE retired),
    OAuth 2.1 + PKCE S256 + RFC 9728/8707 + Token Passthrough ban.
  * A2A v1.0.1 (opaque peers): /.well-known/agent-card.json (agent.json
    = 404), TASK_STATE_INPUT_REQUIRED (same taskId+contextId), -32004.
  * MCP Toolbox v1.18.0: tools.yaml $1 SQL, Cloud Run pool, authServices.
  * Agent Registry ($0.00 Always GA): GCP MCP auto-registers global only;
    .viewer = discovery only; urn:agent:... is never an IAM principal.

============================================================================
4. SECTION 4 (~22%) · EVAL, RUNTIME, RELEASE, OPS & PRICING (Modules 7-8)
============================================================================
- Eval: .test.json (1) vs .evalset.json (N); EXACT vs ANY_ORDER; ROUGE-1
  vs final_response_match_v2; GenAI Evals (GROUNDING, HALLUCINATION,
  SAFETY safety_v3 1=violated); Custom LLMMetric + flip + Cohen's kappa;
  IR (Recall@K/NDCG@K) vs CheckGrounding; CI agents-cli eval run
  --fail-under + keyless WIF; OnlineEvaluator (10-min loop, EVENT_ONLY,
  cap>0, avoid roles/aiplatform.user P4SA over-scoping).
- Runtimes:
  * Agent Runtime (adk deploy agent_engine): 0 GPUs, 0 custom MCPs,
    max_instances=100 w/ VPC-SC/PSC-I, single-region CMEK only.
  * Cloud Run: Services 60-min cap + --session_service_uri (else RAM!),
    custom HTTP MCP, max 1 GPU ($0 idle); Jobs 168h; Worker Pools pull.
  * GKE: multi-GPU/TPU, Inference Gateway, gVisor, StatefulSets.
- Release & Ops:
  * Cloud Deploy: @sha256: digests, Target.requireApproval, only roles/
    clouddeploy.approver approves, zero-rebuild rollback.
  * --otel_to_cloud + NO_CONTENT; stop loops in-flight with RunConfig
    (max_llm_calls) + App(plugins) (NEVER a duration alert!);
    client.evals.generate_loss_clusters (global region only!).
- 6 Consumption Options:
  PT (GSU SLA reg) | Priority (1.8x) | Standard (1.0x) | Flex (0.5x
  global, 3.8 & earlier ONLY!) | Deferred (0.5x G4, global ONLY!) |
  Batch (0.5x G4, regional residency + 97.5% cached read discount!).

============================================================================
5. SECTION 5 (~15%) · SECURE & GOVERN (Module 9)
============================================================================
- Identity & Access Stack (PAB -> IAM Deny -> IAM Allow -> VPC-SC):
  * Agent Identity (SPIFFE 24h mTLS+DPoP) != Shared SA; 2LO vs 3LO PKCE
    S256; Effective = User ACL n Tool Registered Scope n PAB; dual audit
    logs (is_agentic=true, DATA_READ, roles/logging.privateLogViewer).
  * PAB (org-level, enforcementVersion "4"): binds project principalSet
    ONLY (never single SPIFFE ID), caps resources, NEVER grants roles!
- Agent Gateway vs 4 Look-Alikes:
  * CLIENT_TO_AGENT vs AGENT_TO_ANYWHERE; DRY_RUN -> omit key to enforce;
    UAP V2 CEL (<1ms) -> Registry -> Model Armor + Semantic Gov (no str).
  * Disqualify: Cloud Armor, standalone SWP, Service Mesh, API Gateway.
- Model Armor, SDP & HITL:
  * Floors: roles/modelarmor.floorSettingsAdmin != admin; MCP skips
    tools/list; GE scans PDF/img (no masking, skips ADK); ADK Plugin.
  * SDP: Basic (inspect) vs Advanced (same-region + KMS) vs Standalone
    (at-rest profiling/ingestion).
  * 6 HITL Surfaces: ADK require_confirmation, RequestInput, AppInt
    Approval, Workflows await_callback, GE Needs Review, CES end_session.

============================================================================
6. 10-CONSTRAINT RAPID-FIRE RECALL KEY (ALL 5 SECTIONS)
============================================================================
#01 S1: Ext bot depth>1 + CX handoff  -> CX Agent Studio  (x WF Builder)
#02 S1: Emp hub + PDF/img MA + review -> GE + WF Builder  (x Workflows)
#03 S2: Claude VPC-SC/CMEK/FedRAMP    -> Claude (Vertex)  (x Anth-mgd)
#04 S2: 300 untrusted CI kernel iso   -> GKE gVisor Pool  (x Cloud WS)
#05 S3: Gemini 4 + 95% cache + CMEK   -> G4 Reg + level   (x budget/glb)
#06 S3: SaaS ACL + SQL + peer agent   -> AS+Toolbox+A2A   (x MB/VS1/MCP)
#07 S4: Custom MCP + 1 GPU vs 4xH100  -> Cloud Run / GKE  (x Agent Run)
#08 S4: Loop stop + EU 50% G4 + LC    -> RunCfg+Batch+LC  (x Alert/Flex)
#09 S5: Org agent cap + shadow MCP    -> PAB v4+Agent GW  (x 1-ID/WAF)
#10 S5: Org floor + KMS + dual audit  -> Floor+SDP+3LO    (x ma.admin)

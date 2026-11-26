# Section 5 Look-Alike & Security Control Selector Card (Module 9)
# Google Cloud Certified Professional Agentic Architect (5.1 & 5.2)
# Verified against live official docs & ADK 2.15.1 on 2026-11-26.

============================================================================
QUICK REFERENCE: LOOK-ALIKE DISQUALIFIER MATRIX (LINES 9-25)
============================================================================

LOOK-ALIKE PRODUCT        WHAT IT ACTUALLY DOES          WHY IT FAILS AGENTS
----------------------------------------------------------------------------
Cloud Armor               Edge L3/L4/L7 DDoS defense     Inbound WAF only;
                          & OWASP ModSecurity WAF        0 egress, MCP, Reg
----------------------------------------------------------------------------
Standalone Secure Web     Outbound VPC HTTP/S URL        Lacks Registry deny
Proxy (SWP)               and hostname proxy             MCP UAP, ModelArmor
----------------------------------------------------------------------------
Cloud Service Mesh        Envoy L7 mTLS microservice     Pod/VM mesh only;
                          routing & traffic splitting    0 MCP/Reg/Armor
----------------------------------------------------------------------------
API Gateway               Serverless OpenAPI 2.0         Inbound REST only;
                          REST frontend proxy            0 egress/MCP/A2A
----------------------------------------------------------------------------
Agent Registry (alone)    $0.00 Always GA catalog of     Catalog only; needs
                          agents, MCPs & endpoints       Gateway to enforce!
============================================================================

============================================================================
QUICK REFERENCE: SECTION 5 CONTROL-LAYER SELECTOR (LINES 31-47)
============================================================================

SECURITY NEED             RIGHT SECTION 5 CONTROL       EXAM TRAP TO CUT
----------------------------------------------------------------------------
Per-agent identity &      Agent Identity (SPIFFE) +     Shared SA keys; 2LO
user-delegated tools      3LO (PKCE S256) + Auth Mgr    breaks RLS; raw pass
----------------------------------------------------------------------------
Cap all project agents    Org PAB (v4) on project       PAB NEVER grants;
across org resources      principalSet + Deny + VPC-SC  rejects 1 SPIFFE ID
----------------------------------------------------------------------------
Default-deny egress &     Agent-to-Anywhere GW + Reg +  * wildcard -> 498;
per-tool MCP governance   UAP V2 CEL + DRY_RUN->omit    Semantic != stream
----------------------------------------------------------------------------
Org safety minimum &      Global Org Floor + GW/Reg +   FloorAdmin != admin
inline content guard      ADK App(ModelArmorPlugin)     MCP skips tools/list
----------------------------------------------------------------------------
Inline masking vs data    Same-region Adv SDP + KMS     Basic = 7 inspect;
at rest + HITL approvals  inline; Stand SDP rest; HITL  Resume != DB/Vertex
============================================================================

## Six Named Module 9 Exam Traps (Sections 5.1 & 5.2)

1. **Trap 1 -- Agent Identity vs SA, 2LO vs 3LO & Token Passthrough:**
   Agent Identity mints per-agent SPIFFE IDs (24h mTLS+DPoP, zero static
   keys, non-impersonable); Auth Manager is regional (`roles/agentidentity`
   `.user`). 2LO (`client_credentials`) acts as agent; 3LO (`authorization_`
   `code` + PKCE `S256`) delegates human ACLs and prevents BigQuery RLS
   `SESSION_USER()` tenant leaks. RFC 8693/8707 & MCP ban raw Token
   Passthrough (`401`). Effective access = `User ACL n Tool Scope n PAB`.
   `DATA_READ` audit logs are opt-in outside BigQuery (`mcp.googleapis.com`)
   and require `roles/logging.privateLogViewer` (not `logging.viewer`).
2. **Trap 2 -- PAB vs IAM Allow vs IAM Deny vs VPC-SC:**
   PAB (IAM v3) lives strictly on Organization (`enforcementVersion: "4"`),
   binds to project-wide agent `principalSet` (rejects single SPIFFE IDs),
   NEVER grants access, additive union; create needs `roles/iam.principal`
   `AccessBoundaryAdmin` (org), bind needs `principalAccessBoundaryUser`
   (org) + project IAM admin; delete bindings FIRST. IAM Deny always beats
   Allow; IAM Allow is the sole grant; VPC-SC is a network/data perimeter.
3. **Trap 3 -- Agent Gateway vs Agent Registry & Policy Modes:**
   Agent Registry (`$0.00 Always`) is catalog-only; Agent-to-Anywhere
   Gateway enforces default-deny. Allowlist exact platform hostnames (no
   `*.googleapis.com` wildcard, else `498`). Move from `iamEnforcementMode:`
   `"DRY_RUN"` to active enforcement by omitting the key in CLI/Terraform.
   UAP V2 CEL (`mcp_server.tool.name`, `read_only_hint`) runs in `<1 ms`;
   Semantic Governance supports non-streaming model paths ONLY. Forward W3C
   `traceparent` via OTel for multi-hop Cloud Trace correlation.
4. **Trap 4 (Marquee) -- Look-Alike Network Products:**
   Never pick Cloud Armor (edge DDoS/WAF), standalone Secure Web Proxy
   (VPC URL proxy lacking Registry/MCP/Model Armor), Cloud Service Mesh
   (Envoy microservice mesh), or API Gateway (OpenAPI 2.0 REST ingress) for
   an Agent Gateway governance job.
5. **Trap 5 -- Model Armor vs SDP, Templates vs Floors & Gaps:**
   Global Org Floor requires `roles/modelarmor.floorSettingsAdmin` (`admin`
   cannot update floors!), accepts `integratedServices` at project level
   ONLY, and skips SDP conformance. Model Armor MCP screening sanitizes
   `tools/call`, `prompts/get`, and tool errors while skipping `tools/list`,
   `resources/*`, `notifications/*`, and Streamable HTTP/SSE. Gemini
   Enterprise screens uploaded PDFs/images, skips custom ADK/A2A agents,
   and blocks instead of masking PII. ADK `2.15.1` registers built-in
   `ModelArmorPlugin` on `App(plugins=[...])` (`after_tool_callback`). Basic
   SDP = 7 fixed types inspect-only; Advanced SDP = same-region `inspect` +
   `deidentify` (intersection rule) + KMS `cryptoDeterministicConfig` (no
   `transient` keys); Standalone SDP scans BigQuery/GCS at rest.
6. **Trap 6 -- Human in the Loop Boundaries & Approval Fatigue:**
   ADK `FunctionTool(require_confirmation=predicate)` + `ResumabilityConfig`
   does NOT support `DatabaseSessionService` or `VertexAiSessionService`.
   ADK graphs yield `google.adk.events.RequestInput` (`HumanInputNode`
   does not exist); A2A maps pauses to `TASK_STATE_INPUT_REQUIRED`. Low-code
   map: Application Integration (`Approval` email/bool vs `Suspend` 31d),
   Cloud Workflows (`events.await_callback`), GE Workflow Builder (`Needs`
   `Review`), CX Agent Studio (`end_session(session_escalated=True)`). Gate
   only high-impact writes/thresholds to avoid approval fatigue.

---

## Complete 5-Question Section 5 Elimination Key (100% Original)

Answer key: **Q1=C · Q2=A · Q3=D · Q4=B · Q5=C** (all four letters A-D)

### Q1 -- Agent Gateway, Registry & Look-Alikes (Sec 5.1 · Answer: C)
- **Constraint:** Agent-to-Anywhere GW + Registry + UAP V2 `DRY_RUN` +
  exact platform hostnames + W3C `traceparent`.
- **X A (Trap 4):** Cloud Armor & API Gateway are inbound WAF/REST proxies;
  Agent Gateway bans `*` wildcards like `*.googleapis.com` (`498`).
- **X B (Trap 4):** Standalone SWP & Cloud Service Mesh lack Agent Registry
  default-deny allowlists and `mcp_server.tool.name` UAP V2 CEL rules.
- **X D (Trap 3):** Agent Registry is catalog-only (never blocks packets
  alone); Semantic Governance supports non-streaming paths only.
- **OK C:** Link Agent Registry to Agent-to-Anywhere Gateway, roll out UAP
  V2 CEL in `DRY_RUN` (omit key to enforce), allow exact hostnames, trace.

### Q2 -- Agent Identity & PAB vs Allow/Deny/VPC-SC (Sec 5.1 · Answer: A)
- **Constraint:** Agent Identity SPIFFE + Org PAB (`v4`) bound to project
  agent `principalSet`.
- **X B (Traps 1/2):** Shared SA static keys can be impersonated; PAB does
  not bind directly to individual agent SPIFFE IDs.
- **X C (Trap 2):** PAB NEVER grants permissions (caps eligible resources
  only); IAM Allow is the sole granting layer.
- **X D (Trap 2):** PAB lives on Organization (binding needs `PABUser` on
  org + project IAM admin); VPC-SC is a network/data perimeter.
- **OK A:** Per-agent SPIFFE Agent Identity (0 static keys) + Org PAB v4
  bound to project agent `principalSet` blocks HR/Finance even with Allow.

### Q3 -- Model Armor Floors, MCP Gap & ADK Plugin (Sec 5.1/5.2 · Answer: D)
- **Constraint:** Global Org Floor + Registry/GW (`tools/list`) + ADK
  `App(plugins=[ModelArmorPlugin])`.
- **X A (Trap 5):** `integratedServices` is project-only; updating floors
  requires `roles/modelarmor.floorSettingsAdmin` (not `modelarmor.admin`).
- **X B (Trap 5):** Model Armor MCP screening covers `tools/call` and
  `prompts/get` only -- it skips `tools/list` and `resources/*`!
- **X C (Trap 5):** Gemini Enterprise Model Armor skips custom ADK/A2A
  agents and blocks on SDP match rather than masking PII.
- **OK D:** Lock global Org Floor (`floorSettingsAdmin`), close `tools/list`
  with Agent Registry/Gateway, wire `ModelArmorPlugin` on ADK `App`.

### Q4 -- Model Armor SDP vs Standalone SDP (Sec 5.1/5.2 · Answer: B)
- **Constraint:** Same-region Advanced SDP (`us-central1`) + KMS inline +
  Standalone SDP (`dlp.googleapis.com`) for BigQuery/GCS at rest.
- **X A (Trap 5):** Basic SDP checks 7 fixed types, inspect-only (no custom
  regex, no masking), and never scans BigQuery or GCS at rest.
- **X C (Trap 5):** Advanced SDP requires exact same region (`us-central1`);
  `transient` keys cannot deterministically re-identify later.
- **X D (Trap 5):** Floor conformance skips SDP; Gemini Enterprise blocks
  entire turns rather than returning masked text.
- **OK B:** Wire `us-central1` Advanced SDP (`inspect` + `deidentify`
  intersection) with KMS `cryptoDeterministicConfig`; run standalone SDP
  discovery & scrubbing jobs across BigQuery and GCS at rest.

### Q5 -- 3LO Propagation, RLS, Audit Logs & HITL (Sec 5.2 · Answer: C)
- **Constraint:** 3LO PKCE `S256` + BigQuery RLS `SESSION_USER()` + opt-in
  `DATA_READ` / `privateLogViewer` + `FunctionTool` predicate + Resume.
- **X A (Trap 1):** RFC 8707/MCP bans raw Token Passthrough (`401`);
  reading Data Access audit logs requires `roles/logging.privateLogViewer`.
- **X B (Traps 1/6):** Shared 2LO SA leaks multi-tenant RLS rows;
  `HumanInputNode` does not exist (`RequestInput`); gating all tools causes
  approval fatigue.
- **X D (Trap 6):** ADK tool confirmation does not support
  `VertexAiSessionService` or `DatabaseSessionService`; `DATA_READ` logs are
  opt-in outside BigQuery (including `mcp.googleapis.com`).
- **OK C:** Propagate user identity via 3LO PKCE + RFC 8693/8707 (`User ACL`
  `n Tool Scope n PAB`) into BigQuery RLS `SESSION_USER()`, read dual logs
  with `privateLogViewer`, gate >$50 via predicate + `ResumabilityConfig`.

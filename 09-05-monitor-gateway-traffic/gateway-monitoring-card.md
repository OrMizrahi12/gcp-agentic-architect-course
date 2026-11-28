# Exam Section 5.1 Card: Monitor Traffic & Track Agents via Gateway
==========================================================================
1. GATEWAY TELEMETRY vs AGENT-SIDE SDK TELEMETRY (UNIFIED BY trace_id)
--------------------------------------------------------------------------
Dimension         | Agent Gateway (Choke Point) | Agent SDK (ADK / OTel)
------------------+-----------------------------+-------------------------
Bypassable?       | NO - network choke point    | YES - rogue/3P can omit
Works non-ADK/3P? | YES - framework agnostic    | Only if OTel configured
Caller proof      | SPIFFE ID (mTLS+DPoP) + 3LO | Self-reported attrs
Sees tools/dest?  | mcpInfo, Registry, A2A URL  | execute_tool local args
Sees policy/MA?   | ALLOW/DENY/DRY_RUN + MA     | No gateway verdict
Sees LLM tokens?  | No internal prompt/tokens*  | YES: gen_ai.usage.*
  (*unless token-management policy or joined to SDK spans via trace_id!)

2. W3C TRACE CONTEXT MULTI-HOP PROPAGATION (CLOUD TRACE)
--------------------------------------------------------------------------
Header : traceparent: 00-<32-hex-TRACE_ID>-<16-hex-PARENT_SPAN>-01
Vendor : tracestate (optional); prefer traceparent over X-Cloud-Trace-*
Rule   : Cloud Trace does NOT propagate headers - every agent MUST forward
         traceparent via OTel W3CTraceContextPropagator!
Policy : gcloud beta network-services telemetry-policies import ...
         Set parentBasedSampling.enabled: true (1.0) + samplingRate: 0.01
IAM    : Grant roles/cloudtrace.agent to Compute, Network Security, Agent
         Gateway service agents AND the calling agent's service account!
Model Armor span: apply_guardrail "Google Cloud Model Armor" (Req/Resp)
==========================================================================
3. EXACT CLOUD LOGGING STREAMS, FIELDS & METRICS
--------------------------------------------------------------------------
Monitored Res : networkservices.googleapis.com/Gateway (hybrid: AgentGw)
Gateway Logs  : .../logs/networkservices.googleapis.com%2Fgateway_requests
  jsonPayload : agentGatewayInfo, mcpInfo (method + toolName),
                agentRegistryResource (null = shadow!), serviceExtensions
IAP Auth Log  : .../logs/cloudaudit.googleapis.com%2Fdata_access
                (AuthorizeUser, iap.resources.egressViaIAP, dryRun=true)
Model Armor   : .../logs/modelarmor.googleapis.com%2Fsanitize_operations
Dual-Attr Key : is_agentic=true + SPIFFE ID + delegating end-user email
Freshness Tip : Widen CLI query to --freshness=1d if --freshness=6h empty
Dashboard Req : Upgrade _Default log bucket to Observability Analytics
Key Metrics   : networkservices.googleapis.com/agentgateway/total_latencies
                networkservices.googleapis.com/https/request_count (DENY)
WORM + SIEM   : Locked log bucket (1-3650d) + Org Log Router Sink -> BQ,
                Pub/Sub SIEM, or Google SecOps (default _Default = 30d!).

4. FOUR NAMED EXAM SECTION 5.1 TRAPS
--------------------------------------------------------------------------
Trap 1: Relying ONLY on agent SDK logs -> compromised/3P agents omit them.
Trap 2: Dropping traceparent or parentBasedSampling=false -> orphan traces.
Trap 3: Confusing gateway_requests traffic logs with Cloud Audit Logs
        (data_access records IAP AuthorizeUser, NOT full mcpInfo payload).
Trap 4: Hunting internal LLM token counts in gateway HTTP logs instead of
        linked OpenTelemetry SDK spans (gen_ai.usage.input/output_tokens).
==========================================================================

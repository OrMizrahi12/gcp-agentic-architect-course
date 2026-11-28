# Exam Section 5.1 Card: Agent Policies, Registry & Semantic Governance

## 1. Three-Layer Evaluation Stack on Agent Gateway (Agent-to-Anywhere)

```
Agent Request (mTLS + DPoP, SPIFFE principal://...)
  |
  +-> [Layer 1] Deterministic Access Policy (REQUEST_AUTHZ / IAP V2)
  |     PAB -> UAP DENY -> UAP ALLOW (CEL: tool.name / read_only_hint)
  |     Speed: < 1 ms | Tokens: 0 | 100% deterministic
  |
  +-> [Layer 2] Agent Registry Allowlist ($0.00 Always, up to 5,000/gw)
  |     Writable Service -> Agent / McpServer / Endpoint
  |     Unregistered shadow MCPs & A2A peers: DEFAULT-DENY
  |
  +-> [Layer 3] Deep Inspection (CONTENT_AUTHZ)
        3a. Model Armor: prompt injection, jailbreak, URLs, RAI, PII
        3b. Semantic Governance: NLC business rules + user intent (LLM)
```

## 2. Four-Way Comparison Table (Exam Section 5.1)

| Dim    | Access Policy  | Agent Registry | Semantic Gov | Model Armor  |
|---|---|---|---|---|
| Check  | Caller->tool?  | Approved host? | Intent+biz?  | Safe text?   |
| Engine | IAP + CEL      | Catalog + GW   | LLM Engine   | Safety/DLP   |
| Speed  | < 1 ms (0 tok) | < 1 ms (0 tok) | Higher (LLM) | Low/moderate |
| Stage  | egressViaIAP   | GA ($0 Always) | Preview      | GA on GW     |
| DryRun | iamEnforceMode | N/A (catalog)  | sgpEnforce   | INSPECT_ONLY |
| Scope  | Principal+tool | Approved svcs  | NLC + intent | PI/URL/RAI   |
| Limit  | No text reason | Catalog alone  | No streaming | No tools/lst |

(Full dry-run keys: `iamEnforcementMode: "DRY_RUN"` for UAP IAP extension;
`sgpEnforcementMode: "DRY_RUN"` for Semantic Governance extension.)

## 3. Verified CLI & CEL Quick Reference (2026-11-26)

```bash
# 1. Disable org constraint blocking IAM v3 UAP bindings (new orgs)
#    constraints/iam.managed.disableAccessPolicyBindings -> enforced: false

# 2. Create & bind IAM UAP (V2 recommended; DENY overrides ALLOW)
gcloud iam access-policies create kestrel-egress-uap \
  --details-rules=uap-rules.json --project=PROJECT_ID --location=global
gcloud iam policy-bindings create kestrel-egress-binding \
  --policy="projects/PROJECT_ID/locations/global/accessPolicies/POLICY" \
  --target-resource="//networkservices.googleapis.com/.../GATEWAY" \
  --project=PROJECT_ID --location=global

# 3. UAP V2 CEL attributes (legacy V1: mcp.toolName / isReadOnly)
#    destination.agent_registry.mcp_server.tool.name
#    destination.agent_registry.mcp_server.tool.annotations.read_only_hint
#    destination.is_registered  |  destination.unregistered.host

# 4. Create Semantic Governance policy (non-streaming models only!)
gcloud beta ai semantic-governance-policies create kestrel-credit-guard \
  --location=us-central1 --project=PROJECT_ID \
  --agent="projects/PROJECT_ID/locations/us-central1/agents/AGENT_ID" \
  --natural-language-constraint="Reject credits over $50..." \
  --agent-response-denial-message="Request denied by Kestrel policy."
```

## 4. Four Named Exam Section 5.1 Traps

1. **Semantic rule for a deterministic tool check:** Writing an NLC to block
   `issue_delay_credit` wastes LLM tokens/latency and is probabilistic; use
   UAP CEL (`tool.name` / `read_only_hint`) in `< 1 ms` with zero tokens.
2. **Registry without Gateway enforcement:** Registering a `Service` in
   Agent Registry ($0.00) does NOT block traffic until linked to an
   Agent-to-Anywhere Gateway + `AuthzPolicy`. Never grant `.admin`/`.editor`
   to agents!
3. **Conflating Semantic Governance with Model Armor:** Semantic Governance
   checks business rules + user intent (LLM, non-streaming); Model Armor
   screens prompt injection, jailbreaks, malicious URLs, RAI, and PII.
4. **Misunderstanding default-deny on unregistered targets:** Agent-to-
   Anywhere gateways default-deny unregistered shadow MCPs automatically. Do
   NOT add a blanket `DENY` on `destination.is_registered == false` (breaks
   `telemetry.mtls.googleapis.com`).

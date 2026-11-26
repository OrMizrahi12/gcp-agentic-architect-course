# Agent Threat Model Reference Card (Exam Sections 5.1 & 5.2)

Verified against official Google Cloud docs on 2026-11-26.
Grounded in Google SAIF and OWASP LLM (2025) / Agentic (2026) Top 10.

## 1. Threat -> Defense-in-Depth Control Map

```text
Threat (OWASP)              | Primary Controls           | Secondary
----------------------------+----------------------------+-----------------
1. Direct Prompt Injection  | Model Armor prompt filter  | Scoped tools +
   (LLM01 / ASI01)          | + org/proj floor settings  | response filter
2. Indirect Prompt Injection| Model Armor on Gateway/MCP | Data/prompt sep
   (LLM01 / ASI01)          | + Gateway Semantic Gov     | + HITL on writes
3. Tool Poisoning / Shadow  | Agent Registry allowlist + | Model Armor on
   MCP (ASI02 / ASI04)      | Gateway + UAP / SemGov     | tools/call errs
4. Excessive Agency /       | Agent Identity (SPIFFE) +  | IAM Allow/Deny +
   Confused Deputy (LLM06)  | 3LO OAuth + PAB + HITL     | dual audit logs
5. Data Leakage / Exfil     | SDP (inspect/de-identify)  | NO_CONTENT logs
   (LLM02 / ASI06)          | + Model Armor + VPC-SC     | + PAB boundary
```

## 2. Boundary Separation (Never Conflate on the Exam)

```text
Control         | Attached To     | Exact Job
----------------+-----------------+----------------------------------------
IAM Allow       | Resource        | Grants permissions on resources
IAM Deny        | Resource        | Overrides Allow; blocks named perms
PAB Policy      | Principal set   | Caps eligible resources (org-level)
VPC-SC          | Service perim.  | Blocks network/cross-org data exfil
Agent Registry  | Central catalog | Allowlist of approved MCP/agents/skills
Agent Gateway   | Traffic path    | Enforces UAP, PAB, Registry, MA, SemGov
Model Armor     | Serving path    | Screens prompts, responses, tools/call
SDP (DLP)       | Data & sources  | Discovers, classifies, masks/redacts
```

## 3. Look-Alike Distractors (Why Each Fails Agent Governance)

```text
Distractor           | Real Purpose                | Why It Fails Agents
---------------------+-----------------------------+-----------------------
Cloud Armor          | Edge L3/L4/L7 DDoS + WAF    | No MCP or PI screening
Secure Web Proxy*    | VPC HTTP/S URL egress proxy | No Registry / tool UAP
Cloud Service Mesh   | Microservice Envoy mTLS     | No MCP/intent policies
API Gateway          | Serverless REST ingress     | Not egress MCP control
Shared Service Acct  | Deterministic backend SA    | Shared keys; no 3LO
```

*Agent Gateway can use Secure Web Proxy as transport on GKE/Cloud Run,
but standalone Secure Web Proxy lacks Registry, mcp.toolName & SemGov.

## 4. Five Named Module 9 Exam Traps

1. **Relying on system prompt wording alone** to stop prompt injection.
   Prompts are probabilistic; enforce Model Armor, Agent Gateway, and HITL.
2. **Picking Cloud Armor, standalone Secure Web Proxy, Service Mesh, or
   API Gateway** instead of Agent Gateway (+ Agent Registry) for MCP/A2A.
3. **Confusing Model Armor with Sensitive Data Protection (SDP).** Model
   Armor screens serving prompts/outputs (and skips MCP `tools/list`!);
   SDP discovers/profiles data, protects ingestion sources, and provides
   advanced de-identification templates called by Model Armor.
4. **Conflating PAB with IAM Deny or VPC-SC.** PAB binds to principal sets
   (resource eligibility); Deny blocks permissions on resources; VPC-SC
   forms a network/service data-exfiltration perimeter.
5. **Using a shared service account or 2LO for user-scoped writes.** Use
   Agent Identity (per-agent SPIFFE ID, 24h mTLS/DPoP, no keys) + 3LO
   delegation (dual audit log) + HITL approval on irreversible actions.

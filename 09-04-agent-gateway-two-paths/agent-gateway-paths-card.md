# Exam Section 5.1 Card: Agent Gateway — The Two Paths (2026-11-26)

## 1. Two Governed Paths & Runtime Support
| Path | API Value & Default | Registry? | Supported Runtimes |
|---|---|---|---|
| Client-to-Agent | CLIENT_TO_AGENT (pass) | No | Runtime, GKE*, Run* |
| Agent-to-Anywhere | AGENT_TO_ANYWHERE (deny) | Yes (1 reg) | All + GE |
*GKE: Preview (ALB/SWP). Cloud Run & Cross-Cloud: Limited Preview.
Note: Gemini Enterprise supports Agent-to-Anywhere (egress) ONLY.

## 2. Agent Gateway vs Agent Registry & Dry-Run Lifecycle
| Component | API Service | Role & Idle Cost |
|---|---|---|
| Agent Gateway | networkservices.googleapis.com | Runtime enforcer |
| Agent Registry | agentregistry.googleapis.com | Catalog ($0 Always) |
- Billing: $0.085 / 15,000 Agent-to-Anywhere calls; $0.00/hr idle.
- DRY_RUN: iamEnforcementMode: "DRY_RUN" -> logs dryRun=true, granted=false
  in cloudaudit.googleapis.com/data_access without blocking live traffic.
- ENFORCE: Omit iamEnforcementMode in CLI/API/TF (or Console Enforce).
- Runtime binding change: needs trafficSplitAlwaysLatest; archives old revs.
- Delete order: Disassociate -> UAP -> AuthzPolicy -> AuthzExtension -> GW.

## 3. Look-Alike Network Products Elimination (Section 5.1 Trap)
| Product | What It Actually Does | Why It Fails Agent Gateway Job |
|---|---|---|
| Cloud Armor | L3-L7 DDoS & OWASP WAF | No MCP/A2A, no egress/Registry |
| Secure Web Proxy | URL/host egress proxy | Standalone lacks Registry/MCP |
| Cloud Service Mesh | L7 mTLS pod/VM mesh | No Agent Registry/Model Armor |
| API Gateway | OpenAPI 2.0 REST proxy | Inbound REST only, no MCP/UAP |
*Note: GKE/Run self-managed Agent Gateway composes SWP under the hood.

## 4. Four Named Exam Section 5.1 Traps
1. Gateway vs Registry: Registry catalogs (urn:agent:...); Gateway enforces.
2. Skip Dry-Run: Enforcing day-1 breaks unallowlisted APIs (498 errors!).
3. Inbound Only: Leaving Agent-to-Anywhere open ignores shadow MCP servers.
4. Wrong Proxy: Picking Cloud Armor/SWP/Mesh/API GW for MCP+Registry rules.

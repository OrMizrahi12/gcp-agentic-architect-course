# Fleet Governance Architecture Card (Exam Sections 3.3 & 5.1)

Quick-reference sheet for Lesson 6.7 (`Run a fleet: identity, registry,
runtime and policies together`). Facts re-verified live on `2026-11-26`
against Google Cloud documentation.

## 1. The Four-Pillar Cross-Team Fleet Stack

```text
+------------------------------------------------------------------------+
|  TEAM A: Dispatch Coordinator (Agent Runtime, VPC-SC, regional CMEK)   |
|  Identity: principal://agents.global.org-ORG.system.id.goog/resources/ |
|            aiplatform/projects/NUM/locations/LOC/reasoningEngines/ID   |
+-----------------------------------+------------------------------------+
                                    |  (1) Lookup ($0.00 Always)
                                    v
+------------------------------------------------------------------------+
|  AGENT REGISTRY (agentregistry.googleapis.com/v1, GA)                  |
|  - Approved A2A Agents, MCP Servers (Google MCP = global!), Endpoints  |
|  - roles/agentregistry.viewer = DISCOVERY ONLY (NEVER grants invoke!)  |
+-----------------------------------+------------------------------------+
                                    |  (2) Policy Gates (Evaluation Order)
                                    v
+------------------------------------------------------------------------+
|  STAGE 1: Principal Access Boundary (PAB — Org level ONLY, additive)   |
|  STAGE 2: IAM Deny Policies (and UAP Deny — always overrides Allow!)   |
|  STAGE 3: Resource IAM Allow (custom query+get OR run.invoker ONLY)    |
|  STAGE 4: Org Policies (vertexai.allowedModels / PartnerModelFeatures) |
|  BRIDGE : Agent Gateway (Preview -> Mod 9: UAP, Model Armor, Traces)   |
+-----------------------------------+------------------------------------+
                                    |  (3) Authenticated Call
                                    v
+------------------------------------------------------------------------+
|  TEAM B: Claims Agent (Agent Runtime A2A HTTP+JSON -> OAuth2 token)    |
|  TEAM C: Customs MCP  (Cloud Run private service   -> OIDC ID token)   |
+------------------------------------------------------------------------+
```

## 2. Four Policy Layers & Precedence Order

```text
LAYER             ATTACHED TO       SCOPE     ROLE IN CROSS-TEAM FLEET
--------------------------------------------------------------------------
1. Org PAB        Principal set     Org ONLY  Blast-radius ceiling; beats
                  (//agents.global            accidental Allow on other
                  .../container/...)          projects. Additive union.
2. IAM Deny       Org/Folder/Proj   Resource  Hard block (e.g. non-RO MCP
                  (IAM v2; UAP v3)  hierarchy tool.isReadOnly == false).
                                              Always overrides IAM Allow.
3. IAM Allow      Single resource   Resource  Least-privilege grant:
                  (1-to-1 binding)            aiplatform.reasoningEngines
                                              .query+.get OR run.invoker.
4. Org Policy &   Org/Folder/Proj   Platform  vertexai.allowedModels &
   Agent Gateway  + Network path    + Edge    allowedPartnerModelFeatures;
   (Preview)                                  Gateway dry-run -> enforce +
                                              Model Armor + Cloud Trace.
```

## 3. Four-Layer Cross-Team Diagnostic Order

Check failures in this exact sequence:
`1. Registry -> 2. Runtime/Token -> 3. Agent Identity -> 4. Policy Gates`

```text
HTTP ERROR        LAYER         ROOT CAUSE                   EXACT FIX
--------------------------------------------------------------------------
404 NOT_FOUND     1. Registry   Queried regional catalog     Query global
                                for Google Cloud MCP server  for GCP MCP.
401 UNAUTH        2. Runtime    Sent OAuth2 access token     Send OIDC ID
                                to private Cloud Run MCP     token aud=URL
403 DENIED        3. Identity   Delete+redeploy rotated      Use PATCH or
                                SPIFFE ID (orphaned grant)   rebind new ID
403 DENIED        4c. Allow     Only had agentregistry       Bind resource
                                .viewer (or bound URN ID)    invoker role.
403 DENIED        4a. Org PAB   Target project outside       Expected cap
                                Org PAB eligible resources   or expand PAB
403 DENIED        4b. IAM Deny  MCP write blocked by Deny    Use readonly
                                (tools/list still shows it)  tool/toolset.
```

## 4. Named Exam Traps (Sections 3.3 & 5.1)

1. **`roles/agentregistry.viewer` grants discovery ONLY — NEVER invoke.**
   Registry URN identifiers (`urn:agent:...`) are catalog keys, never IAM
   principals. Always grant resource-level Allow (`reasoningEngines.query`
   + `.get`, or `roles/run.invoker`) to the SPIFFE `principal://...` URI.
2. **Project IAM Allow can NEVER override Org PAB or IAM Deny.**
   Official IAM evaluation checks `1. PAB -> 2. IAM Deny / UAP Deny ->
   3. IAM Allow / UAP Allow`. Even `roles/storage.admin` fails if PAB
   makes the agent principal ineligible for that project.
3. **Agent Identity works orgless (`proj-`), but PAB requires an Org.**
   Never pick Principal Access Boundary in a scenario with a personal
   project that has no Google Cloud Organization.
4. **Delete + redeploy mints a brand-new Agent Identity principal.**
   In-place `PATCH` (`client.runtimes.update`) preserves the principal and
   bindings; deleting leaves orphaned IAM bindings and breaks cross-team
   calls with `403` until the new `AGENT_ENGINE_ID` is bound.
5. **Token mismatch across runtimes + regional vs `global` registry.**
   Agent Runtime A2A (`*.googleapis.com`) takes an OAuth 2.0 access token
   (+ `X-Goog-User-Project`); private Cloud Run takes an OIDC ID token
   with `aud = service URL` (otherwise `401`). Google Cloud managed MCP
   servers auto-register in `global` only (`404` in regional queries).

# Agent Identity vs Service Account — Exam Section 3.2 Cheat Sheet

Verified live against official Google Cloud docs (2026-11-26).

## 1. Agent Identity vs Service Account (Core Comparison)

| Dimension        | Service Account            | Agent Identity (GA)      |
|------------------|----------------------------|--------------------------|
| Binding model    | Shared across workloads    | 1-to-1 per agent engine  |
| Standard         | Service-account email      | SPIFFE + X.509 (24h rot) |
| Keys / replay    | Downloadable JSON keys     | No keys; mTLS+DPoP CAA   |
| Impersonation    | Allowed (can drift)        | Cannot be impersonated   |
| Audit logs       | SA only (obscures user)    | Agent ID (+ user in 3LO) |
| Org governance   | Project/SA IAM grants      | IAM + PAB + Agent Reg.   |
| Best fit         | Batch jobs, legacy APIs    | Autonomous AI agents     |

## 2. Exact Principal Identifier Formats (Verified Live)

Single agent (with Organization — preferred for PAB & org governance):
  principal://agents.global.org-ORG_ID.system.id.goog/resources/
    aiplatform/projects/PROJECT_NUMBER/locations/LOCATION/
    reasoningEngines/AGENT_ENGINE_ID

Single agent (project WITHOUT an Organization — still works!):
  principal://agents.global.proj-PROJECT_NUMBER.system.id.goog/resources/
    aiplatform/projects/PROJECT_NUMBER/locations/LOCATION/
    reasoningEngines/AGENT_ENGINE_ID

API gotcha: `spec.effectiveIdentity` OMITS `principal://`. Always prepend
`principal://` in `--member="principal://${EFFECTIVE_IDENTITY}"`.

Project-wide principalSet (baseline non-sensitive roles that survive
redeploy):
  principalSet://agents.global.org-ORG_ID.system.id.goog/
    attribute.platformContainer/aiplatform/projects/PROJECT_NUMBER

PAB target principal set (bridges to Lesson 9.3 — Org required!):
  //agents.global.org-ORG_ID.system.id.goog/
    attribute.container/projects/PROJECT_NUMBER

## 3. Lifecycle: Update vs Delete vs Redeploy

| Operation              | AGENT_ENGINE_ID | Existing IAM Bindings       |
|------------------------|-----------------|-----------------------------|
| In-place `update`/PATCH| SAME ID         | Stay active (200 OK)        |
| `delete` (`force=true`)| Destroyed       | Stay as ORPHANED grants!    |
| Delete + fresh deploy  | NEW ID minted   | Do NOT match -> 403 Denied! |
| Flip SA <-> Agent ID   | NOT in-place    | Must deploy a new engine    |

## 4. Enablement, Default Roles & Caveats

- SDK: `config={"identity_type": types.IdentityType.AGENT_IDENTITY}`
- Agents CLI: `agents-cli deploy --agent-identity` (default on new proj)
- ADK CLI: place `.agent_engine_config.json` in the agent folder with
  `{"identity_type": "AGENT_IDENTITY"}` before `adk deploy agent_engine`
- Auto-granted defaults: `roles/aiplatform.agentDefaultAccess` and
  `roles/aiplatform.agentContextEditor`. NEVER grant project-wide
  `roles/aiplatform.user` or `roles/aiplatform.expressUser` to agents!
- Secrets (`secret_env`): 2-step workflow — create engine first without
  secrets, grant `roles/secretmanager.secretAccessor` on that secret,
  then `update` the engine to attach `secret_env`.
- Restrict `aiplatform.reasoningEngines.update` tightly: anyone who can
  update the engine can run code as that agent's identity.

## 5. Four Named Section 3.2 Exam Traps

1. Delete + Redeploy 403 Trap: Redeploying with the same display name and
   code mints a brand-new `AGENT_ENGINE_ID` and principal URI. Prior
   resource bindings stay orphaned; re-bind dynamically via
   `spec.effectiveIdentity` (or use `principalSet://` for baseline roles).
2. No-Org vs PAB Trap: Agent Identity works WITHOUT an Organization via
   `agents.global.proj-PROJECT_NUMBER.system.id.goog`, whereas Principal
   Access Boundary (PAB) policies DO require an Organization (L1.7 / L9.3).
3. Legacy GCS Bucket Roles Trap: `roles/storage.legacyBucketReader`,
   `.legacyBucketWriter`, and `.legacyBucketOwner` CANNOT be granted to
   Agent Identities. Use standard roles like `roles/storage.objectViewer`.
4. Immutability & Default SA Trap: Omitting `identity_type` in the SDK
   falls back to the SHARED project Reasoning Engine service agent, and
   `SERVICE_ACCOUNT` <-> `AGENT_IDENTITY` cannot be flipped in-place.

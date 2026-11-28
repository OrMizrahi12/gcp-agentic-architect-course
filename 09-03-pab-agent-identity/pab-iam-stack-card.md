# Exam Section 5.1 Card: 4-Layer IAM Stack & Agent Identity vs SA
============================================================================
LAYER 1-4 ACCESS ENFORCEMENT STACK (ALL active layers must allow!)
----------------------------------------------------------------------------
Layer    | Attaches To     | Grants? | Blocks What            | Org Req?
---------+-----------------+---------+------------------------+-------------
1. PAB   | Principal set   | NEVER   | Resources outside list | YES (Org)
2. Deny  | Resource (tree) | NEVER   | Specific permissions   | No (proj OK)
3. Allow | Resource (tree) | YES     | Default deny if absent | No (proj OK)
4. VPC-SC| Service perim.  | NEVER   | Untrusted net / egress | YES (Org/sc)
----------------------------------------------------------------------------
- PAB (IAM v3): parent = Org; max 1000/org, 500 rules/res, 10 PABs/pset.
  Additive union; fail-closed; effect is ONLY "ALLOW"; pin version "4".
- IAM Deny (IAM v2): up to 500 policies/resource; always overrides Allow.
- IAM Allow: ONLY layer that grants access (1 Allow policy per resource).
- VPC-SC: independent network/data perimeter; add agentidentity APIs via
  restricted.googleapis.com.
============================================================================
AGENT IDENTITY vs SERVICE ACCOUNT (IAM Docs Verified 2026-11-26)
----------------------------------------------------------------------------
Dimension    | Agent Identity (SPIFFE)     | Service Account (Shared)
-------------+-----------------------------+--------------------------------
Scope        | 1-to-1 per deployed agent   | Shared across workloads
Credentials  | 24h X.509 mTLS+DPoP (CAA)   | Bearer tokens / static keys
Impersonation| Not supported (safer)       | Allowed (broad blast radius)
Audit trail  | Agent SPIFFE + 3LO user     | Generic SA email only
Orgless?     | YES (proj-NUM trust domain) | YES (project-scoped)
PAB binding  | Project agent principalSet  | Project/folder/org + CEL
----------------------------------------------------------------------------
EXACT PRINCIPAL URIs & ROLES
- Single agent (Allow/Deny ONLY, NOT direct PAB):
  principal://agents.global.org-ORG_ID.system.id.goog/resources/aiplatform/
    projects/NUM/locations/REGION/reasoningEngines/AGENT_ID
  (Note: spec.effectiveIdentity omits "principal://" — always prepend it!)
- All project agents (IAM Allow/Deny):
  principalSet://agents.global.org-ORG_ID.system.id.goog/
    attribute.platformContainer/aiplatform/projects/NUM
- All project agents (PAB --target-principal-set, parent = --project):
  //agents.global.org-ORG_ID.system.id.goog/attribute.container/projects/NUM
- PAB CEL condition attrs ONLY: principal.type, principal.subject
  (Agent type: "iam.googleapis.com/AgentPoolIdentity")
- Roles: Create PAB = roles/iam.principalAccessBoundaryAdmin (org).
  Bind project pset = roles/iam.principalAccessBoundaryUser (org)
  + roles/resourcemanager.projectIamAdmin & roles/iam.operationViewer (proj)
----------------------------------------------------------------------------
4 NAMED EXAM SECTION 5.1 TRAPS
1. Thinking PAB grants access without an IAM Allow policy (PAB caps ONLY).
2. Reusing a shared Service Account instead of per-agent Agent Identity.
3. Confusing PAB (principal resource cap) with VPC-SC (network perimeter).
4. Assuming PAB works orgless like Agent Identity (PAB requires an Org,
   and binds to project agent principal sets — never one agent directly).
============================================================================

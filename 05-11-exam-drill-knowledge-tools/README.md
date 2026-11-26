# Lesson 5.11 — Exam Drill: Knowledge, Permissions and Tools

Module 5 capstone drill covering **Exam Guide Section 3.2** (Enterprise Knowledge & Retrieval, Agent Identity & Least Privilege, Managed & Custom MCP Hosting, SaaS Connectors, Apigee Governance, and Agent Registry). All architectural rules, IAM roles, and API behaviors are verified against official Google Cloud, ADK 2.15.1, and MCP documentation (`2026-11-26`).

## Files in This Kit

- **`section3_2_drill.py`** — Self-contained Python 3 standard-library interactive terminal drill (no cloud account or external packages required). Walks through 5 original Section 3.2 scenarios across 6 structured elimination stages (`READ` → `CONSTRAINT` → `ELIM 1..3/3` → `VERIFIED`) plus a final `5 / 5` trap scorecard.
- **`section3-2-elimination-sheet.md`** — Printable and terminal-friendly three-pillar Section 3.2 quick reference, full service and IAM comparison tables (`L5.1–L5.10`), all five named Section 3.2 exam traps, and the complete 5-question / 20-option elimination rubric with primary-source documentation links.

## Running the Drill Locally

```bash
# Interactive mode (Enter/Space: next | b: back | 1-5: jump to question | s: scorecard | q: quit)
python3 section3_2_drill.py

# Non-interactive automated preview
python3 section3_2_drill.py --auto-preview --delay 0.8

# Print the terminal-sized quick-reference tables (<= 76 cols, 0 wraps)
sed -n '11,31p' section3-2-elimination-sheet.md   # Pillar 1 (Knowledge & Retrieval)
sed -n '33,53p' section3-2-elimination-sheet.md   # Pillars 2 & 3 (Identity, MCP & Registry)
```

## Three-Pillar Section 3.2 Elimination Grid

1. **Pillar 1 — Knowledge & Retrieval (`L5.1–L5.4`):** Lock down the six-way service boundary: **Memory Bank** (evolving per-user facts only, never static catalogs) → **Relational DB vectors** (Cloud SQL `pgvector` / AlloyDB ScaNN / Spanner ANN for live single-SQL ACID joins like `stock > 0`) → **Agent Search** (turnkey SharePoint/Confluence/Drive search with per-user document ACLs) → **RAG Engine** (Spanner `Basic`/`Scaled` + CMEK vs Serverless no sparse/no CMEK; wrap `VertexAiRagRetrieval` in `AgentTool` to avoid Gemini's single-tool cap) → **Agent Retrieval** (unified JSON + vectors, auto-embed `gemini-embedding-2` auto-L2 MRL vs `-001` manual L2, native RRF + `VertexRanker` requiring `discoveryengine.googleapis.com`, zero VMs) vs **Vector Search 1.0** (always-on VMs, bare IDs only, `undeploy_index` before endpoint delete).
2. **Pillar 2 — Agent Identity & Least Privilege (`L5.5`):** SPIFFE `principal://` URIs work in both Org (`org-ORG_ID`) and orgless (`proj-PROJECT_NUMBER`) projects (only Principal Access Boundary requires an Org). Always prepend `principal://` to `spec.effectiveIdentity`, avoid legacy Cloud Storage bucket roles, and remember in-place `PATCH` preserves the ID while delete + redeploy mints a new `AGENT_ENGINE_ID` (`403` until rebound and orphaned old binding pruned).
3. **Pillar 3 — MCP Hosting, SaaS Connectors, Apigee & Agent Registry (`L5.6–L5.10`):** Managed Google Cloud MCP (`gcloud services enable` auto-enable, dual-gate `roles/mcp.toolUser` + service role, IAM Deny on `mcp.googleapis.com/tools.call`) vs **MCP Toolbox for Databases** (`tools.yaml` `$1` prepared SQL, connection pooling, OIDC `authenticatedParameters`, `ToolboxToolset`) vs custom stateless `fastmcp` Streamable HTTP on **Cloud Run Services** only (OIDC ID token `aud = service_url` + `roles/run.invoker`, never OAuth2 access token `401`; `--ingress=internal` returns `404` before IAM). Pair **`ApplicationIntegrationToolset`** (`roles/integrations.integrationEditor`, not `.integrationInvoker` `403`) and **Apigee MCP Discovery Proxy** (`<ParsePayload>`) with always-free **Agent Registry** (`Service` projection, `global` Google Cloud MCPs, runtime `roles/agentregistry.viewer` + invoke role).

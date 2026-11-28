# Lesson 5.10 — Agent Registry: one catalog for agents and tools

This folder contains the standalone lab kit for **Lesson 5.10: Agent Registry: one catalog for agents and tools** in the *Google Cloud Certified Professional Agentic Architect* course (**Exam Section 3.2**, bridging to **Section 5.1 / 5.2** Agent Gateway allowlists in Module 9).

Using the Kestrel Couriers `Dispatch` scenario (`google-adk 2.15.1`, `gemini-3.8-flash`), this kit demonstrates how to:

1. **Register custom components through writable `Service` resources (`agentregistry/v1`, GA):** Register an A2A v1.0 specialist agent (`dispatch-refund-agent`), a Cloud Run MCP server (`kestrel-customs-mcp`) with `readOnlyHint` and `com.googleapis.iap/PolicyHints`, and an external REST endpoint (`kestrel-dispatch-endpoint`), letting Agent Registry automatically project read-only `Agent`, `McpServer`, and `Endpoint` discovery views.
2. **Search and filter across regional and `global` scopes:** Run `agents search` (`skills.tags:refunds`), `mcp-servers search`, `mcp-servers list --location=global` (showing why auto-registered Google Cloud MCP servers such as `bigquery.googleapis.com` live strictly in `global`), and `endpoints list --filter` (endpoints do not support `search`).
3. **Keep all four identifier layers separate:** Registry URNs (`urn:agent:...`, `urn:mcp:...`, `urn:endpoint:...`) for discovery only, Resource Names (`projects/{n}/locations/{l}/...`) for ADK and Agent Gateway, SPIFFE Agent Principals (`principal://...`) for IAM allow/deny policies, and `RuntimeReference` for compute topology.
4. **Dynamically resolve in `google-adk 2.15.1` with zero hardcoded URLs:** Resolve `McpToolset` (applying read-only `BaseToolset.tool_filter` after `get_mcp_toolset`) and `RemoteA2aAgent` (with explicit OAuth/OIDC `httpx_client` and `.clone()`), then run `gcloud agent-registry services update` to migrate `kestrel-customs-mcp` from `v1` to `v2` with **0 lines changed** in `agent.py`.
5. **Tear down cleanly back to `$0.00/hr`:** Delete all three test `Service` entries via `./cleanup.sh --apply`.

All `gcloud agent-registry` v1 GA commands, `google-adk 2.15.1` `AgentRegistry` signatures, IAM roles, pricing boundaries, and live resolution checks were verified against official documentation on **November 26–28, 2026**.

## Files in this kit

- [`specs/dispatch-refund-agent-card.json`](specs/dispatch-refund-agent-card.json) — A2A v1.0 Agent Card declaring `supportedInterfaces` (`JSONRPC`) and skills tagged `refunds` and `sla`.
- [`specs/kestrel-customs-toolspec.json`](specs/kestrel-customs-toolspec.json) — MCP tool manifest for Kestrel's three Customs tools (`lookup_customs_clearance`, `calculate_expedited_reroute`, `evaluate_refund_policy`) with `readOnlyHint` annotations and `_meta["com.googleapis.iap/PolicyHints"]` (`hitlMode: HITL_MODE_IF_UNSAFE`).
- [`register_kestrel_catalog.sh`](register_kestrel_catalog.sh) — Idempotent `gcloud agent-registry` workflow supporting `--step enable | register-agent | register-mcp | register-endpoint | search | update-demo | cleanup | all` and `--dry-run`.
- [`kestrel_registry_client/__init__.py`](kestrel_registry_client/__init__.py) & [`kestrel_registry_client/agent.py`](kestrel_registry_client/agent.py) — Zero-URL ADK `2.15.1` orchestrator using `google.adk.integrations.agent_registry.AgentRegistry`, `get_mcp_toolset` + `BaseToolset.tool_filter`, `get_remote_a2a_agent` + `TargetAwareGoogleAuth` (`httpx.AsyncClient`), and `.clone()`.
- [`resolve_from_registry.py`](resolve_from_registry.py) — CLI runner supporting `--offline-test` (contract-faithful local simulation, zero network) and `--live` (real `agentregistry/v1` resolution against your project).
- [`test_agent_registry_lab.py`](test_agent_registry_lab.py) — 7 stdlib unit tests verifying spec schemas, resource name vs URN separation, regional vs `global` MCP scoping, endpoint filtering, `tool_filter` + zero-code `v2` migration, zero hardcoded URLs in `agent.py`, shell dry-runs, and hygiene.
- [`agent-registry-catalog-card.md`](agent-registry-catalog-card.md) — Exam Section `3.2` / `5.1` quick-reference card covering the resource model, auto vs manual discovery, 4 identifier layers, 3-way catalog split (Skill Registry vs Apigee API hub vs Agent Registry), IAM least privilege, pricing, and 4 named exam traps.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default; pass `--apply` to delete all three Kestrel `Service` entries and local `.catalog_resources.env`).

## Quick start (offline, `$0.00/hr`, zero cloud setup)

```bash
# 1. Run all 7 stdlib unit tests (Python 3.12+, zero external packages)
python3 test_agent_registry_lab.py -v

# 2. Run the offline dynamic resolution & zero-code v2 migration check
python3 resolve_from_registry.py --offline-test

# 3. Preview all gcloud agent-registry commands without modifying cloud state
./register_kestrel_catalog.sh --step all --dry-run
./cleanup.sh --dry-run
```

## Live Google Cloud walkthrough (`$0.00/hr`)

### Prerequisites
- Active `gcloud` authentication targeting your lab governance project (`GOOGLE_CLOUD_PROJECT`, default `kestrel-paa-lab`) and `AGENT_REGISTRY_LOCATION` (default `us-central1`).
- Python `3.12+` with the verified ADK `2.15.1` extras (required because `google.adk.integrations.agent_registry` imports `a2a` and `agent_identity` at module scope):

```bash
pip install "google-adk[a2a,agent-identity,mcp]==2.15.1"
```

### Run live end to end

```bash
# 1. Enable Agent Registry API (v1, GA) and register all 3 Kestrel Services
./register_kestrel_catalog.sh --step enable
./register_kestrel_catalog.sh --step register-agent
./register_kestrel_catalog.sh --step register-mcp
./register_kestrel_catalog.sh --step register-endpoint

# 2. Project read-only resource paths (.catalog_resources.env), search regional
#    entries, list global Google Cloud MCP servers, and filter endpoints
./register_kestrel_catalog.sh --step search

# 3. Resolve live components in ADK 2.15.1 (v1 endpoint)
source .catalog_resources.env
python3 resolve_from_registry.py --live

# 4. Update kestrel-customs-mcp to v2 in Agent Registry and re-resolve (0 Python edits!)
./register_kestrel_catalog.sh --step update-demo
python3 resolve_from_registry.py --live

# 5. Clean up all 3 test Services back to $0.00/hr
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Least-privilege IAM & pricing notes

- **Runtime agent IAM:** Grant orchestrator identities only `roles/agentregistry.viewer` (never `.editor` or `.admin`, which would let a compromised agent alter `readOnlyHint` or enroll rogue servers). Registry roles never grant runtime invocation — pair `.viewer` with target invoker roles such as `roles/run.invoker`, `roles/aiplatform.user`, or `roles/iap.egressor`.
- **Pricing (verified 2026-11-26):** Baseline Agent Registry registration, storage, discovery, and search are **`$0.00` always**. Optional skill vulnerability scanning is `$0.00` through `2026-12-31` and bills `$8.00 / 1M input tokens` starting `2027-01-01`.

## Official documentation (verified 2026-11-26)

- **Agent Registry overview:** https://docs.cloud.google.com/agent-registry/overview
- **Agent Registry concepts:** https://docs.cloud.google.com/agent-registry/concepts
- **Agent Registry data model:** https://docs.cloud.google.com/agent-registry/data-model
- **Manual registration:** https://docs.cloud.google.com/agent-registry/manual-registration
- **Automatic registration:** https://docs.cloud.google.com/agent-registry/automatic-registration
- **Register MCP servers:** https://docs.cloud.google.com/agent-registry/register-mcp-servers
- **Register endpoints:** https://docs.cloud.google.com/agent-registry/register-endpoints
- **Search agents and tools:** https://docs.cloud.google.com/agent-registry/search-agents-and-tools
- **Manage endpoints:** https://docs.cloud.google.com/agent-registry/manage-endpoints
- **Identity and identifiers:** https://docs.cloud.google.com/agent-registry/identity-and-identifiers
- **IAM roles and permissions:** https://docs.cloud.google.com/agent-registry/roles-permissions
- **Resolve endpoints & build orchestrators:** https://docs.cloud.google.com/agent-registry/resolve-endpoints-and-build-orchestrators
- **Agent Registry pricing:** https://docs.cloud.google.com/agent-registry/pricing
- **`gcloud agent-registry` reference:** https://docs.cloud.google.com/sdk/gcloud/reference/agent-registry
- **ADK Agent Registry integration (`google-adk 2.15.1`):** https://adk.dev/integrations/agent-registry/

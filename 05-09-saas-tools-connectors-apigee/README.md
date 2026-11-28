# Lesson 5.9 — SaaS tools and APIs: remote MCP, OpenAPI, connectors, Apigee

This folder contains the standalone `google-adk[mcp]==2.15.1` Kestrel Couriers `Dispatch` integration lab covering all four Google Cloud SaaS and API connection tiers for **Lesson 5.9: SaaS tools and APIs: remote MCP, OpenAPI, connectors, Apigee** in the *Google Cloud Certified Professional Agentic Architect* course (**Exam Section 3.2**):

1. **Path 1 — Third-Party Remote MCP:** `McpToolset` + `StreamableHTTPConnectionParams` against a vendor-hosted Streamable HTTP MCP endpoint (`https://mcp.deepwiki.com/mcp`), protected by an explicit `tool_filter` allowlist (`3 -> 2` tools) and a dynamic `SecretTokenHeaderProvider`.
2. **Path 2 — Direct REST API:** `OpenAPIToolset` parsing an OpenAPI 3.0.3 YAML specification (`https://api.open-meteo.com`), `tool_filter` (`2 -> 1` operation), `token_to_scheme_credential`, and ADK `2.15.1`'s `allow_private_network_access=False` SSRF guard blocking `localhost`, RFC 1918, `*.internal`, and `169.254.169.254`.
3. **Path 3 — Prebuilt Integration Connectors:** Verified `ApplicationIntegrationToolset` configuration (`100+` managed SaaS/ERP connectors, same-region `ExecuteConnection`, `roles/integrations.integrationEditor` vs `integrationInvoker` `403` trap, explicit `entity_operations` lists, and `$0.70/hr` third-party node pricing boundary).
4. **Path 4 — Apigee API Hub & MCP Proxies:** Verified `APIHubToolset` configuration (`roles/apihub.viewer`, `service_account_json`, automatic **Agent Registry** sync), stateless MCP `2026-07-28` Discovery Proxy (`Apigee SaaS` and `Apigee hybrid 1.17.4+`), `<ParsePayload>` per-tool quota XML, and `$365/month/region` PAYG Base pricing boundary.

All ADK `2.15.1` constructor signatures, SSRF defaults, Integration Connectors IAM and pricing, Apigee MCP `2026-07-28` & `<ParsePayload>` policy details, and live endpoint tests were verified against official documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_saas_integrations/kestrel_saas_agent/__init__.py`](kestrel_saas_integrations/kestrel_saas_agent/__init__.py) — Standard ADK package export (`from .agent import root_agent`).
- [`kestrel_saas_integrations/kestrel_saas_agent/agent.py`](kestrel_saas_integrations/kestrel_saas_agent/agent.py) — Synchronous ADK `2.15.1` `root_agent` (`kestrel_saas_dispatch`, `gemini-3.8-flash`) uniting `McpToolset` (`SecretTokenHeaderProvider` + `tool_filter`) and `OpenAPIToolset` (`allow_private_network_access=False`), plus verified Path 3 (`ApplicationIntegrationToolset`) and Path 4 (`APIHubToolset`) configuration builders.
- [`kestrel_saas_integrations/kestrel_weather_openapi.yaml`](kestrel_saas_integrations/kestrel_weather_openapi.yaml) — OpenAPI 3.0.3 YAML specification targeting `https://api.open-meteo.com` with two operations (`getHubForecast` and `getHubElevation`) demonstrating ADK camelCase-to-snake_case conversion and `tool_filter` scoping.
- [`kestrel_saas_integrations/verify_remote_mcp_and_rest.py`](kestrel_saas_integrations/verify_remote_mcp_and_rest.py) — CLI runner supporting `--offline-test`, `--show-enterprise-code`, `--decide`, `--inspect-mcp`, `--call-rest`, and `--live-all`.
- [`kestrel_saas_integrations/test_saas_integrations.py`](kestrel_saas_integrations/test_saas_integrations.py) — 7 stdlib unit tests validating OpenAPI YAML structure, SSRF guard (`allow_private_network_access=False`, `169.254.169.254` and `metadata.google.internal` rejection), `tool_filter` allowlists, dynamic `header_provider` injection, 4-path decision selector logic, enterprise specs, and clean teardown hygiene.
- [`kestrel_saas_integrations/saas-integration-decision-card.md`](kestrel_saas_integrations/saas-integration-decision-card.md) — Exam Section `3.2` reference card: 4-way ASCII decision matrix, ADK `2.15.1` import & IAM table, pricing boundaries, and four named Section `3.2` exam traps.
- [`kestrel_saas_integrations/cleanup.sh`](kestrel_saas_integrations/cleanup.sh) — Safe teardown script (`--dry-run` default; pass `--apply` to remove local caches and confirm `$0.00/hr` idle cost).

## Quick start (offline, `$0.00/hr`)

```bash
cd kestrel_saas_integrations

# 1. Run all 7 unit tests (Python 3.12+ stdlib only, zero external packages)
python3 test_saas_integrations.py

# 2. Inspect Path 3 (Integration Connectors) & Path 4 (Apigee) code + 4-tier selector
python3 verify_remote_mcp_and_rest.py --offline-test
python3 verify_remote_mcp_and_rest.py --show-enterprise-code
python3 verify_remote_mcp_and_rest.py --decide

# 3. Preview local cleanup
./cleanup.sh --dry-run
```

## Live remote MCP & REST verification (`$0.00/hr` Google Cloud spend)

Both Path 1 (`https://mcp.deepwiki.com/mcp`) and Path 2 (`https://api.open-meteo.com`) are public read-only HTTPS endpoints requiring zero API keys and zero Google Cloud billing:

```bash
cd kestrel_saas_integrations

# Inspect third-party remote MCP filtering (3 tools -> 2 kept, 1 blocked) + live call
uv run --with "google-adk[mcp]==2.15.1" python3 verify_remote_mcp_and_rest.py --inspect-mcp

# Query live hub weather via ADK OpenAPIToolset (2 ops -> 1 op, SSRF guard False)
uv run --with "google-adk[mcp]==2.15.1" python3 verify_remote_mcp_and_rest.py --call-rest

# Run both live paths together
uv run --with "google-adk[mcp]==2.15.1" python3 verify_remote_mcp_and_rest.py --live-all

# Clean local caches back to spotless workspace
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- **Lab spend:** `$0.00/hr` at every step (live runs hit public read-only endpoints; Path 3 Integration Connectors `$0.70/hr` third-party nodes and Path 4 Apigee `$365/month/region` PAYG environments are inspected via verified ADK `2.15.1` configurations without provisioning paid hourly cloud infrastructure).
- Always run `./cleanup.sh --apply` when finished to remove local `__pycache__`, `.adk`, or `.lab-venv` directories.

## Official documentation (verified 2026-11-26)

- **ADK — MCP tools:** https://adk.dev/tools-custom/mcp-tools/
- **ADK — MCP deployment:** https://adk.dev/tools-custom/mcp-tools/deployment/
- **ADK — OpenAPI tools:** https://adk.dev/tools-custom/openapi-tools/
- **ADK — Application Integration & Integration Connectors:** https://adk.dev/integrations/application-integration/
- **ADK — Apigee API Hub tool:** https://adk.dev/integrations/apigee-api-hub/
- **Google Cloud Integration Connectors overview:** https://docs.cloud.google.com/integration-connectors/docs/overview
- **All Integration Connectors:** https://docs.cloud.google.com/integration-connectors/docs/all-integration-connectors
- **Application Integration & Integration Connectors pricing:** https://cloud.google.com/application-integration/pricing
- **Apigee API Hub overview:** https://docs.cloud.google.com/apigee/docs/apihub/what-is-api-hub
- **Model Context Protocol (MCP) in Apigee overview:** https://docs.cloud.google.com/apigee/docs/api-platform/apigee-mcp/apigee-mcp-overview
- **Manage MCP tool access with API products (`ParsePayload`):** https://docs.cloud.google.com/apigee/docs/api-platform/apigee-mcp/manage-mcp-tool-access
- **Manage Agent Registry integration in API Hub:** https://docs.cloud.google.com/apigee/docs/apihub/manage-agent-registry-integration
- **Apigee pricing:** https://cloud.google.com/apigee/pricing
- **Choose your agentic AI architecture components:** https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components

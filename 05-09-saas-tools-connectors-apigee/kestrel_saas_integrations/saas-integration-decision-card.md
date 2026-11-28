# Section 3.2 Decision Card: SaaS Tools, REST APIs, Connectors & Apigee

Checked against official ADK 2.15.1 and Google Cloud docs on `2026-11-26`.

## 1. Four-Way SaaS & API Integration Matrix

```text
+--------------------+--------------------------+--------------------------+
| Path & ADK Class   | Choose When              | Key Guardrails & Cost    |
+--------------------+--------------------------+--------------------------+
| 1. Remote MCP      | Vendor hosts Streamable  | Always set tool_filter   |
| McpToolset +       | HTTP MCP (GitHub,        | + dynamic header_provider|
| StreamableHTTP     | Linear, Stripe, docs).   | (OAuth 2.1 / Secret Mgr).|
| ConnectionParams   | Zero custom MCP server.  | Cost: vendor/free tier.  |
+--------------------+--------------------------+--------------------------+
| 2. Direct REST     | Clean OpenAPI 3.x spec,  | Set tool_filter + keep   |
| OpenAPIToolset     | 1-2 agents, no central   | allow_private_network_   |
| (spec_str / dict)  | quota or proxy needed.   | access=False (SSRF).     |
|                    |                          | Cost: $0 GCP overhead.   |
+--------------------+--------------------------+--------------------------+
| 3. Connectors      | Major enterprise SaaS or | Same region as App Int + |
| Application        | ERP (Salesforce, SAP,    | ExecuteConnection pub.   |
| IntegrationToolset | ServiceNow, Jira) with   | IAM: integrationEditor!  |
|                    | least ops overhead.      | Cost: $0.70/hr 3P node!  |
+--------------------+--------------------------+--------------------------+
| 4. Apigee Layer    | Central catalog, quotas, | ParsePayload extracts    |
| APIHubToolset +    | spike arrest, OAuth/JWT  | JSON-RPC MCP tool name;  |
| Apigee MCP Proxy   | mediation, PII/analytics,| API Products filter list.|
|                    | or REST -> MCP proxy.    | Cost: $365/mo+ PAYG env! |
+--------------------+--------------------------+--------------------------+
```

## 2. Verified ADK 2.15.1 Imports & IAM Requirements

| Path | Exact Python Import (`google-adk[mcp]==2.15.1`) | Required IAM / Auth |
|---|---|---|
| 1. Remote MCP | `from google.adk.tools.mcp_tool import McpToolset` | Scoped OAuth 2.1 / API token via `header_provider` or `auth_credential` |
| 2. Direct REST | `from google.adk.tools.openapi_tool import OpenAPIToolset` | `token_to_scheme_credential("apikey"\|"oauth2Token", ...)` + `header_provider` |
| 3. Connectors | `from google.adk.tools.application_integration_tool import ApplicationIntegrationToolset` | `roles/integrations.integrationEditor` (NOT `integrationInvoker` on Agent Runtime), `roles/connectors.invoker`, `roles/secretmanager.secretAccessor` |
| 4. Apigee API Hub | `from google.adk.tools.apihub_tool import APIHubToolset` | `roles/apihub.viewer` (`apihub.specs.get`); `service_account_json` in production |

## 3. Pricing & Operational Boundaries (`2026-11-26`)

- **Remote MCP & `OpenAPIToolset`:** `$0.00/hr` Google Cloud gateway overhead (you only pay underlying model tokens and any vendor SaaS fees).
- **Integration Connectors:** First 2 Google-service connection nodes are free, then `$0.35/hr/node`; **third-party SaaS/ERP connection nodes cost `$0.70/hr/node` (~$511/month if left idle 24/7)**; 20 GiB/month data free, then `$10/GiB`; Application Integration executions `$0.50` per 1,000 after free tier.
- **Apigee & API Hub:** Pay-as-you-go Base environment starts at **`$365/month/region`** (Standard API Proxy, includes API Monitoring & API Hub) + `$20` per 1M Standard calls; Intermediate `$1,460/month/region`; Comprehensive `$3,431/month/region`. Apigee MCP Discovery Proxy runs on managed Apigee SaaS and **Apigee hybrid `1.17.0+`** (`1.17.4+` for stateless MCP `2026-07-28`). API Hub auto-syncs MCP metadata to **Agent Registry** (Preview, on by default).

## 4. Four Named Section 3.2 Exam Traps

1. **Trap 1 — Hand-Rolling SaaS/ERP Boilerplate Instead of Integration Connectors:**
   If a scenario connects to Salesforce, SAP, ServiceNow, Jira, or Workday with *"least operational overhead"*, custom Python OAuth/pagination/retry wrappers are wrong; choose **Integration Connectors + `ApplicationIntegrationToolset`** (and remember `roles/integrations.integrationEditor`, NOT `integrationInvoker`, in the same region as `ExecuteConnection`!).
2. **Trap 2 — Confusing a Protocol (MCP) with an API Management Layer (Apigee):**
   *"An API management platform and a communication protocol like MCP solve different architectural problems."* MCP standardizes tool discovery and invocation; it does NOT provide per-agent quotas, spike arrest, token mediation, API analytics, or payload filtering — that requires **Apigee** (with `ParsePayload` + API Products) and **Apigee API Hub** (`APIHubToolset`).
3. **Trap 3 — Passing an Unfiltered Third-Party MCP Server or Raw OpenAPI Spec:**
   Skipping `tool_filter` floods the prompt with dozens of unused or destructive tools (context bloat + excessive agency). Always allowlist exact read/write operations — and watch out for empty lists in `entity_operations={"Case": []}`, which enable **ALL** operations on that entity!
4. **Trap 4 — Disabling SSRF Protection or Hardcoding Static Tokens:**
   ADK `2.15.1` defaults `allow_private_network_access=False` on `OpenAPIToolset`, `ApplicationIntegrationToolset`, and `APIHubToolset` to block loopback, private RFC1918, and cloud metadata (`169.254.169.254`) SSRF attacks. Never flip it to `True` for public SaaS APIs, and never hardcode static bearer tokens instead of a dynamic `header_provider` backed by Secret Manager.

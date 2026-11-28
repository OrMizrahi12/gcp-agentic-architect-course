"""Kestrel Dispatch ADK 2.15.1 agent: Remote MCP + OpenAPIToolset.

Demonstrates all four Section 3.2 SaaS/API integration patterns:
  1. Third-party Remote MCP (McpToolset + StreamableHTTPConnectionParams)
  2. Direct REST API (OpenAPIToolset + tool_filter + SSRF default guard)
  3. Enterprise Connectors (ApplicationIntegrationToolset reference)
  4. Apigee API Hub governance (APIHubToolset reference)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

SPEC_PATH = Path(__file__).resolve().parent.parent / (
    "kestrel_weather_openapi.yaml"
)

# Path 1: Third-party hosted Streamable HTTP remote MCP server (read-only)
REMOTE_MCP_URL = "https://mcp.deepwiki.com/mcp"

# Allowlist trims 3 remote tools down to 2 deterministic doc reads,
# blocking 'ask_wiki_question' to avoid unbudgeted nested LLM calls.
ALLOWED_REMOTE_MCP_TOOLS: list[str] = [
    "read_wiki_structure",
    "read_wiki_contents",
]

# Path 2: OpenAPIToolset allowlist (ADK converts operationId to snake_case)
# Keeps weather forecasts and excludes 'get_hub_elevation' from context.
ALLOWED_OPENAPI_TOOLS: list[str] = [
    "get_hub_forecast",
]

# ADK 2.15.1 SSRF guard: keep False unless explicitly targeting private VPC
ALLOW_PRIVATE_NETWORK_ACCESS: bool = False


class SecretTokenHeaderProvider:
    """Dynamic header_provider for third-party remote MCP auth.

    Reads a scoped bearer token (e.g. injected from Secret Manager) on
    each request instead of baking a static token into connection params.
    """

    def __init__(self, env_var: str = "REMOTE_MCP_TOKEN") -> None:
        self.env_var = env_var
        self.calls = 0

    def __call__(self, readonly_context: Any = None) -> dict[str, str]:
        self.calls += 1
        headers = {"X-Kestrel-Client": "dispatch-desk"}
        token = os.environ.get(self.env_var, "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers


def build_remote_mcp_toolset(
    url: str = REMOTE_MCP_URL,
    tool_filter: list[str] | None = None,
    header_provider: Any = None,
) -> Any:
    """Build a scoped third-party Streamable HTTP McpToolset."""
    from google.adk.tools.mcp_tool import McpToolset
    from google.adk.tools.mcp_tool.mcp_session_manager import (
        StreamableHTTPConnectionParams,
    )

    selected = ALLOWED_REMOTE_MCP_TOOLS if tool_filter is None else (
        tool_filter
    )
    provider = header_provider or SecretTokenHeaderProvider()
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=url,
            timeout=15.0,
        ),
        tool_filter=selected,
        header_provider=provider,
    )


def build_weather_openapi_toolset(
    spec_path: Path = SPEC_PATH,
    tool_filter: list[str] | None = None,
    partner_api_key: str | None = None,
    allow_private_network_access: bool = ALLOW_PRIVATE_NETWORK_ACCESS,
) -> Any:
    """Build an OpenAPIToolset from Kestrel's YAML spec with SSRF guard."""
    from google.adk.tools.openapi_tool import OpenAPIToolset
    from google.adk.tools.openapi_tool.auth.auth_helpers import (
        token_to_scheme_credential,
    )

    selected = ALLOWED_OPENAPI_TOOLS if tool_filter is None else tool_filter
    spec_text = spec_path.read_text(encoding="utf-8")
    kwargs: dict[str, Any] = {
        "spec_str": spec_text,
        "spec_str_type": "yaml",
        "tool_filter": selected,
        "allow_private_network_access": allow_private_network_access,
    }
    if partner_api_key:
        scheme, cred = token_to_scheme_credential(
            "apikey",
            "header",
            "X-Partner-Key",
            partner_api_key,
        )
        kwargs["auth_scheme"] = scheme
        kwargs["auth_credential"] = cred
    return OpenAPIToolset(**kwargs)


def build_enterprise_connector_spec(
    project: str = "kestrel-paa-lab",
    location: str = "us-central1",
    connection: str = "kestrel-salesforce-conn",
) -> dict[str, Any]:
    """Verified ADK 2.15.1 kwargs for ApplicationIntegrationToolset.

    Requires Application Integration in the SAME region plus published
    ExecuteConnection template and roles/integrations.integrationEditor.
    """
    return {
        "import": (
            "from google.adk.tools.application_integration_tool "
            "import ApplicationIntegrationToolset"
        ),
        "kwargs": {
            "project": project,
            "location": location,
            "connection": connection,
            "entity_operations": {
                "Case": ["LIST", "GET"],
                "Account": ["GET"],
            },
            "actions": [],
            "tool_name_prefix": "sf_",
            "allow_private_network_access": False,
        },
        "iam_roles": [
            "roles/integrations.integrationEditor",
            "roles/connectors.invoker",
            "roles/secretmanager.secretAccessor",
        ],
    }


def build_apigee_apihub_spec(
    project: str = "kestrel-paa-lab",
    location: str = "us-central1",
    api_id: str = "carrier-rates-v2",
) -> dict[str, Any]:
    """Verified ADK 2.15.1 kwargs for APIHubToolset.

    Pulls centrally governed, linted OpenAPI specs from Apigee API Hub.
    Requires roles/apihub.viewer (apihub.specs.get).
    """
    resource = (
        f"projects/{project}/locations/{location}/apis/{api_id}"
    )
    return {
        "import": (
            "from google.adk.tools.apihub_tool import APIHubToolset"
        ),
        "kwargs": {
            "name": "kestrel_carrier_rates",
            "description": "Governed carrier rates from Apigee API Hub",
            "apihub_resource_name": resource,
            "lazy_load_spec": True,
            "tool_filter": ["get_carrier_quote"],
            "allow_private_network_access": False,
        },
        "iam_roles": [
            "roles/apihub.viewer",
        ],
    }


def create_root_agent() -> Any:
    """Create Kestrel Dispatch synchronously for ADK 2.15.1 runtimes."""
    from google.adk.agents import LlmAgent

    return LlmAgent(
        model="gemini-3.8-flash",
        name="kestrel_saas_dispatch",
        description=(
            "Kestrel Dispatch desk wired to a scoped remote MCP server "
            "and a live OpenAPI hub-weather REST service."
        ),
        instruction=(
            "You assist Kestrel Couriers dispatchers. Use "
            "get_hub_forecast for freight hub weather checks, and use "
            "read_wiki_structure or read_wiki_contents for SDK docs."
        ),
        tools=[
            build_remote_mcp_toolset(),
            build_weather_openapi_toolset(
                partner_api_key=os.environ.get("PARTNER_API_KEY"),
            ),
        ],
    )


try:
    root_agent = create_root_agent()
except ImportError:
    root_agent = None

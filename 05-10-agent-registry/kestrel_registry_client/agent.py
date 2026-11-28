"""Kestrel Dispatch orchestrator with dynamic Google Cloud Agent Registry lookup.

Verified against google-adk 2.15.1 (`google.adk.integrations.agent_registry`):
  - Install: pip install "google-adk[a2a,agent-identity,mcp]"
  - Client:  AgentRegistry(project_id=..., location=...) -> agentregistry/v1
  - MCP:     toolset = registry.get_mcp_toolset(mcp_server_name=...)
             toolset.tool_filter = [...]  # BaseToolset attribute in ADK 2.15.1
  - A2A:     remote = registry.get_remote_a2a_agent(agent_name=..., httpx_client=...)
  - Notice:  ZERO hardcoded Cloud Run or REST endpoint URLs in this file!
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Any

DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_LOCATION = "us-central1"

# Least-privilege read-only subset applied to the resolved Customs MCP toolset.
READONLY_CUSTOMS_TOOLS: tuple[str, ...] = (
    "lookup_customs_clearance",
    "calculate_expedited_reroute",
)

DEFAULT_AGENT_SEARCH = "skills.tags:refunds"
DEFAULT_MCP_SEARCH = "customs"
DEFAULT_ENDPOINT_FILTER = 'displayName="Kestrel Carrier Rates Endpoint"'


@dataclass(frozen=True)
class ResolvedCatalogBundle:
    """Catalog resource names and runtime objects resolved from Agent Registry."""

    project_id: str
    location: str
    agent_resource_name: str
    agent_urn: str
    mcp_resource_name: str
    mcp_urn: str
    endpoint_resource_name: str
    endpoint_urn: str
    endpoint_url: str
    mcp_toolset: Any
    remote_a2a_agent: Any
    applied_tool_filter: tuple[str, ...]


def _extract_interface_url(resource: dict[str, Any]) -> str:
    """Extract the primary interface URL from a discovery resource dict."""
    for iface in resource.get("interfaces", []):
        if iface.get("url"):
            return str(iface["url"])
    for proto in resource.get("protocols", []):
        for iface in proto.get("interfaces", []):
            if iface.get("url"):
                return str(iface["url"])
    card_content = resource.get("card", {}).get("content")
    if isinstance(card_content, dict):
        for iface in card_content.get("supportedInterfaces", []):
            if iface.get("url"):
                return str(iface["url"])
    return ""


def _build_a2a_httpx_client(quota_project_id: str) -> Any:
    """Build an authenticated httpx.AsyncClient for A2A subagent calls.

    Agent Registry ADK docs note that get_remote_a2a_agent() does not attach
    caller tokens automatically unless an auth manager Binding is present.
    For *.googleapis.com targets we attach an OAuth 2.0 access token plus
    X-Goog-User-Project; for Cloud Run / IAP endpoints use an OIDC ID token.
    """
    import google.auth
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token
    import httpx

    class TargetAwareGoogleAuth(httpx.Auth):
        def __init__(self, project: str) -> None:
            self._project = project
            self._creds, _ = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )

        def auth_flow(self, request: httpx.Request):
            host = request.url.host or ""
            if host == "googleapis.com" or host.endswith(".googleapis.com"):
                if not self._creds.valid:
                    self._creds.refresh(Request())
                request.headers["Authorization"] = f"Bearer {self._creds.token}"
                request.headers["X-Goog-User-Project"] = self._project
            else:
                audience = f"https://{host}"
                try:
                    jwt = id_token.fetch_id_token(Request(), audience)
                    request.headers["Authorization"] = f"Bearer {jwt}"
                except Exception:
                    if not self._creds.valid:
                        self._creds.refresh(Request())
                    request.headers["Authorization"] = f"Bearer {self._creds.token}"
            yield request

    return httpx.AsyncClient(
        auth=TargetAwareGoogleAuth(quota_project_id),
        timeout=httpx.Timeout(60.0),
    )


def create_live_registry(
    project_id: str | None = None,
    location: str | None = None,
) -> Any:
    """Instantiate ADK 2.15.1 AgentRegistry client against agentregistry/v1."""
    from google.adk.integrations.agent_registry import AgentRegistry

    proj = project_id or os.environ.get("GOOGLE_CLOUD_PROJECT")
    loc = location or os.environ.get("AGENT_REGISTRY_LOCATION", DEFAULT_LOCATION)
    if not proj:
        raise ValueError("GOOGLE_CLOUD_PROJECT must be set to use AgentRegistry.")
    return AgentRegistry(project_id=proj, location=loc)


def resolve_kestrel_components(
    registry: Any,
    *,
    project_id: str,
    location: str = DEFAULT_LOCATION,
    agent_resource_name: str | None = None,
    mcp_resource_name: str | None = None,
    endpoint_resource_name: str | None = None,
    tool_filter: tuple[str, ...] = READONLY_CUSTOMS_TOOLS,
    httpx_client: Any | None = None,
) -> ResolvedCatalogBundle:
    """Search and dynamically resolve Kestrel's catalog entries with zero URLs.

    If explicit catalog resource names are not supplied via env/args, this
    queries Agent Registry by capability (skills.tags:refunds, customs) and
    endpoint displayName filter, then resolves the live ADK components.
    """
    # 1. Resolve A2A Refund Agent resource name via search or explicit name.
    if agent_resource_name:
        agent_info = registry.get_agent_info(agent_resource_name)
    else:
        found_agents = registry.search_agents(
            search_string=DEFAULT_AGENT_SEARCH
        ).get("agents", [])
        if not found_agents:
            raise LookupError(
                f"No registered agent matched search {DEFAULT_AGENT_SEARCH!r}"
            )
        agent_info = found_agents[0]
        agent_resource_name = agent_info["name"]

    # 2. Resolve Customs MCP Server resource name via search or explicit name.
    if mcp_resource_name:
        mcp_info = registry.get_mcp_server(mcp_resource_name)
    else:
        found_mcp = registry.search_mcp_servers(
            search_string=DEFAULT_MCP_SEARCH
        ).get("mcpServers", [])
        if not found_mcp:
            raise LookupError(
                f"No registered MCP server matched search {DEFAULT_MCP_SEARCH!r}"
            )
        mcp_info = found_mcp[0]
        mcp_resource_name = mcp_info["name"]

    # 3. Resolve External Carrier Endpoint via list --filter (endpoints have no search).
    if endpoint_resource_name:
        ep_info = registry.get_endpoint(endpoint_resource_name)
    else:
        found_eps = registry.list_endpoints(
            filter_str=DEFAULT_ENDPOINT_FILTER
        ).get("endpoints", [])
        if not found_eps:
            raise LookupError(
                f"No registered endpoint matched filter {DEFAULT_ENDPOINT_FILTER!r}"
            )
        ep_info = found_eps[0]
        endpoint_resource_name = ep_info["name"]

    # 4. Build ADK McpToolset dynamically from catalog (no hardcoded URL!).
    # In google-adk 2.15.1, get_mcp_toolset() returns AgentRegistrySingleMcpToolset
    # (a subclass of McpToolset -> BaseToolset). Tool filtering is set via the
    # inherited BaseToolset.tool_filter attribute rather than a kwarg.
    mcp_toolset = registry.get_mcp_toolset(mcp_server_name=mcp_resource_name)
    if tool_filter:
        mcp_toolset.tool_filter = list(tool_filter)

    # 5. Build ADK RemoteA2aAgent dynamically from catalog A2A Agent Card.
    remote_a2a_agent = registry.get_remote_a2a_agent(
        agent_name=agent_resource_name,
        httpx_client=httpx_client,
    )

    return ResolvedCatalogBundle(
        project_id=project_id,
        location=location,
        agent_resource_name=agent_resource_name,
        agent_urn=str(agent_info.get("agentId", "")),
        mcp_resource_name=mcp_resource_name,
        mcp_urn=str(mcp_info.get("mcpServerId", "")),
        endpoint_resource_name=endpoint_resource_name,
        endpoint_urn=str(ep_info.get("endpointId", "")),
        endpoint_url=_extract_interface_url(ep_info),
        mcp_toolset=mcp_toolset,
        remote_a2a_agent=remote_a2a_agent,
        applied_tool_filter=tuple(tool_filter),
    )


def build_dispatch_orchestrator(
    registry: Any | None = None,
    *,
    project_id: str | None = None,
    location: str | None = None,
    model: str = DEFAULT_MODEL,
    reuse_clone: bool = False,
) -> tuple[Any, ResolvedCatalogBundle]:
    """Compose Kestrel's Dispatch LlmAgent using dynamically resolved entries.

    Call once at startup (not per request) to avoid repeated registry round
    trips. Set reuse_clone=True when attaching the same RemoteA2aAgent to more
    than one parent LlmAgent (an ADK sub-agent can only have one parent).
    """
    os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
    os.environ.setdefault("GOOGLE_GENAI_USE_ENTERPRISE", "TRUE")
    # Gemini 3.8 Flash inference runs on Vertex AI global endpoint, cleanly
    # separated from regional Agent Registry (us-central1).
    os.environ["GOOGLE_CLOUD_LOCATION"] = os.environ.get(
        "GENAI_MODEL_LOCATION", "global"
    )

    from google.adk.agents.llm_agent import LlmAgent

    proj = project_id or os.environ.get("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab")
    loc = location or os.environ.get("AGENT_REGISTRY_LOCATION", DEFAULT_LOCATION)
    reg = registry or create_live_registry(project_id=proj, location=loc)

    httpx_client = _build_a2a_httpx_client(proj) if registry is None else None
    bundle = resolve_kestrel_components(
        reg,
        project_id=proj,
        location=loc,
        agent_resource_name=os.environ.get("KESTREL_REFUND_AGENT_RESOURCE") or None,
        mcp_resource_name=os.environ.get("KESTREL_CUSTOMS_MCP_RESOURCE") or None,
        endpoint_resource_name=os.environ.get("KESTREL_CARRIER_ENDPOINT_RESOURCE") or None,
        httpx_client=httpx_client,
    )
    sub_agent = (
        bundle.remote_a2a_agent.clone()
        if reuse_clone and hasattr(bundle.remote_a2a_agent, "clone")
        else bundle.remote_a2a_agent
    )
    orchestrator = LlmAgent(
        model=model,
        name="kestrel_dispatch_orchestrator",
        description="Kestrel Dispatch coordinator backed by Agent Registry.",
        instruction=(
            "You are Dispatch for Kestrel Couriers. Use your registered "
            "customs MCP tools for read-only clearance and reroute quotes, "
            "and delegate delay refund claims to the registered A2A refund "
            "sub-agent."
        ),
        tools=[bundle.mcp_toolset],
        sub_agents=[sub_agent],
    )
    return orchestrator, bundle

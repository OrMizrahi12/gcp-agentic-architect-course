"""Kestrel Dispatch coordinator wiring RemoteA2aAgent in ADK 2.15.1."""

from __future__ import annotations

import os
from typing import Any, Callable, Literal

from .auth import build_authenticated_httpx_client

DEFAULT_MODEL = "gemini-3.8-flash"

IntegrationPattern = Literal["LOCAL_SUB_AGENT", "MCP", "A2A"]


def build_remote_claims_agent(
    card_url: str,
    quota_project_id: str | None = None,
    httpx_client: Any = None,
    use_legacy: bool = False,
    token_provider: Callable[[], str] | None = None,
    name: str = "kestrel_claims_remote",
):
    """Build ADK 2.15.1 RemoteA2aAgent with dynamic auth + HTTP+JSON/RPC."""
    from a2a.client import ClientConfig, ClientFactory
    from a2a.utils.constants import TransportProtocol
    from google.adk.agents.remote_a2a_agent import RemoteA2aAgent

    client = httpx_client or build_authenticated_httpx_client(
        target_url=card_url,
        quota_project_id=quota_project_id,
        token_provider=token_provider,
    )
    factory = ClientFactory(
        ClientConfig(
            supported_protocol_bindings=[
                TransportProtocol.HTTP_JSON,
                TransportProtocol.JSONRPC,
            ],
            httpx_client=client,
        )
    )
    return RemoteA2aAgent(
        name=name,
        description=(
            "Remote Kestrel Claims Specialist reached over A2A for "
            "parcel delay adjudication and SLA credits."
        ),
        agent_card=card_url,
        a2a_client_factory=factory,
        use_legacy=use_legacy,
    )


def build_dispatch_coordinator(
    card_url: str,
    attachment: Literal["sub_agents", "agent_tool"] = "sub_agents",
    model: str = DEFAULT_MODEL,
    quota_project_id: str | None = None,
    httpx_client: Any = None,
    use_legacy: bool = False,
    token_provider: Callable[[], str] | None = None,
):
    """Build Kestrel Dispatch coordinator attaching RemoteA2aAgent.

    Supports both Section 3.3 patterns (bridging cleanly to L6.4):
      - 'sub_agents': LLM transfer delegation via sub_agents=[remote]
      - 'agent_tool': Explicit tool call via tools=[AgentTool(remote)]
    """
    from google.adk.agents import LlmAgent
    from google.adk.tools.agent_tool import AgentTool

    remote_claims = build_remote_claims_agent(
        card_url=card_url,
        quota_project_id=quota_project_id,
        httpx_client=httpx_client,
        use_legacy=use_legacy,
        token_provider=token_provider,
    )
    if attachment == "agent_tool":
        return LlmAgent(
            name="kestrel_dispatch_coordinator",
            model=model,
            description="Kestrel Dispatch coordinator (AgentTool mode).",
            instruction=(
                "You are Kestrel Dispatch. Call kestrel_claims_remote as "
                "a tool to adjudicate delay claims, then summarize the "
                "decision for the customer."
            ),
            tools=[AgentTool(agent=remote_claims)],
        )
    return LlmAgent(
        name="kestrel_dispatch_coordinator",
        model=model,
        description="Kestrel Dispatch coordinator (sub_agents mode).",
        instruction=(
            "You are Kestrel Dispatch. Delegate parcel delay claims "
            "to kestrel_claims_remote over A2A."
        ),
        sub_agents=[remote_claims],
    )


def build_registry_resolved_claims_agent(
    project_id: str,
    location: str,
    agent_resource_name: str,
    quota_project_id: str | None = None,
):
    """Resolve RemoteA2aAgent from Agent Registry (zero hardcoded URLs)."""
    from google.adk.integrations.agent_registry import AgentRegistry

    registry = AgentRegistry(project_id=project_id, location=location)
    client = build_authenticated_httpx_client(
        target_url=f"https://{location}-aiplatform.googleapis.com",
        quota_project_id=quota_project_id or project_id,
    )
    return registry.get_remote_a2a_agent(
        agent_name=agent_resource_name,
        httpx_client=client,
    )


def select_integration_pattern(
    *,
    is_autonomous_agent: bool,
    same_team_and_process: bool = False,
    needs_shared_session_state: bool = False,
    cross_org_or_framework: bool = False,
    deterministic_tool_or_data: bool = False,
) -> tuple[IntegrationPattern, str]:
    """Choose cleanly between LOCAL_SUB_AGENT, MCP, and A2A (Sec. 3.3)."""
    if deterministic_tool_or_data and not is_autonomous_agent:
        return (
            "MCP",
            "Vertical agent-to-tool/API/DB protocol (McpToolset).",
        )
    if not is_autonomous_agent:
        return (
            "MCP",
            "Stateless capability or data source belongs behind MCP.",
        )
    if cross_org_or_framework or not same_team_and_process:
        return (
            "A2A",
            "Horizontal peer agent across team/framework/IAM boundary.",
        )
    if needs_shared_session_state or same_team_and_process:
        return (
            "LOCAL_SUB_AGENT",
            "In-process ADK sub-agent shares state with zero hop cost.",
        )
    return ("A2A", "Independent remote autonomous agent over A2A.")


def default_local_card_url(port: int = 8002) -> str:
    """Return local well-known Agent Card URL using ADK constant."""
    try:
        from google.adk.agents.remote_a2a_agent import (
            AGENT_CARD_WELL_KNOWN_PATH,
        )
    except ImportError:
        AGENT_CARD_WELL_KNOWN_PATH = "/.well-known/agent-card.json"
    return f"http://127.0.0.1:{port}{AGENT_CARD_WELL_KNOWN_PATH}"


try:
    _card = os.getenv("CLAIMS_CARD_URL", default_local_card_url())
    _proj = os.getenv("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab")
    root_agent = build_dispatch_coordinator(
        card_url=_card,
        attachment="sub_agents",
        quota_project_id=_proj,
    )
except ImportError:  # Allows stdlib-only unit test execution without ADK
    root_agent = None

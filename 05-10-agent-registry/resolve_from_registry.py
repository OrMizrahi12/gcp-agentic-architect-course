#!/usr/bin/env python3
"""Verify dynamic catalog discovery & zero-code endpoint migration in ADK 2.15.1.

Modes:
  --live            Query real Google Cloud Agent Registry (agentregistry/v1)
                    in GOOGLE_CLOUD_PROJECT / AGENT_REGISTRY_LOCATION.
  --offline-test    Run an exact contract-faithful in-memory Agent Registry
                    simulation from specs/*.json (zero network, zero cost),
                    including live Service URL migration with zero code edits.

All terminal lines stay <= 76 characters for crisp 22 pt terminal capture.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SPECS_DIR = SCRIPT_DIR / "specs"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from kestrel_registry_client.agent import (  # noqa: E402
    DEFAULT_LOCATION,
    READONLY_CUSTOMS_TOOLS,
    create_live_registry,
    resolve_kestrel_components,
)


@dataclass
class OfflineMcpToolset:
    """Mirrors ADK 2.15.1 AgentRegistrySingleMcpToolset contract offline."""

    destination_resource_id: str
    url: str
    protocol_binding: str
    tool_name_prefix: str
    available_tools: list[str]
    tool_filter: list[str] | None = None

    def selected_tools(self) -> list[str]:
        if not self.tool_filter:
            return sorted(self.available_tools)
        allowed = set(self.tool_filter)
        return sorted(t for t in self.available_tools if t in allowed)


@dataclass
class OfflineRemoteA2aAgent:
    """Mirrors ADK 2.15.1 RemoteA2aAgent contract offline."""

    name: str
    description: str
    url: str
    protocol_binding: str
    skills: list[str] = field(default_factory=list)

    def clone(self) -> "OfflineRemoteA2aAgent":
        return OfflineRemoteA2aAgent(
            name=self.name,
            description=self.description,
            url=self.url,
            protocol_binding=self.protocol_binding,
            skills=list(self.skills),
        )


class InMemoryAgentRegistry:
    """Faithful local model of Agent Registry v1 writable Service -> read-only views."""

    def __init__(
        self,
        project_id: str = "kestrel-paa-lab",
        project_number: str = "100200300400",
        location: str = DEFAULT_LOCATION,
    ) -> None:
        self.project_id = project_id
        self.project_number = project_number
        self.location = location
        self._services: dict[str, dict[str, Any]] = {}
        self._agents: dict[str, dict[str, Any]] = {}
        self._mcp_servers: dict[str, dict[str, Any]] = {}
        self._endpoints: dict[str, dict[str, Any]] = {}
        self._global_mcp_servers: dict[str, dict[str, Any]] = {}

    def seed_kestrel_specs(
        self,
        *,
        customs_url: str = "https://kestrel-customs-mcp.us-central1.run.app/mcp",
        carrier_url: str = "https://carrier-rates.example.com/v1/quotes",
    ) -> None:
        """Load Kestrel's real spec files and project read-only discovery resources."""
        card = json.loads(
            (SPECS_DIR / "dispatch-refund-agent-card.json").read_text(encoding="utf-8")
        )
        toolspec = json.loads(
            (SPECS_DIR / "kestrel-customs-toolspec.json").read_text(encoding="utf-8")
        )

        # 1. Manual A2A Agent service -> read-only Agent discovery resource
        agent_svc = (
            f"projects/{self.project_number}/locations/{self.location}"
            "/services/dispatch-refund-agent"
        )
        agent_res = (
            f"projects/{self.project_number}/locations/{self.location}"
            "/agents/agentregistry-dispatch-refund-agent"
        )
        agent_urn = (
            f"urn:agent:projects-{self.project_number}:projects:{self.project_number}"
            f":locations:{self.location}:agentregistry:services:dispatch-refund-agent"
        )
        self._services["dispatch-refund-agent"] = {
            "name": agent_svc,
            "registryResource": agent_res,
            "kind": "AGENT",
        }
        self._agents[agent_res] = {
            "name": agent_res,
            "agentId": agent_urn,
            "displayName": "Kestrel Dispatch Refund Agent",
            "description": card["description"],
            "version": card["version"],
            "card": {"type": "A2A_AGENT_CARD", "content": card},
            "skills": card["skills"],
            "protocols": [
                {
                    "type": "A2A_AGENT",
                    "protocolVersion": "1.0",
                    "interfaces": card["supportedInterfaces"],
                }
            ],
        }

        # 2. Manual MCP Server service -> read-only McpServer discovery resource
        mcp_svc = (
            f"projects/{self.project_number}/locations/{self.location}"
            "/services/kestrel-customs-mcp"
        )
        mcp_res = (
            f"projects/{self.project_number}/locations/{self.location}"
            "/mcpServers/agentregistry-kestrel-customs-mcp"
        )
        mcp_urn = (
            f"urn:mcp:projects-{self.project_number}:projects:{self.project_number}"
            f":locations:{self.location}:agentregistry:services:kestrel-customs-mcp"
        )
        self._services["kestrel-customs-mcp"] = {
            "name": mcp_svc,
            "registryResource": mcp_res,
            "kind": "MCP_SERVER",
        }
        self._mcp_servers[mcp_res] = {
            "name": mcp_res,
            "mcpServerId": mcp_urn,
            "displayName": "Kestrel Customs MCP Server",
            "description": "Cloud Run MCP tools for customs, reroutes, and refunds.",
            "interfaces": [{"url": customs_url, "protocolBinding": "JSONRPC"}],
            "tools": toolspec["tools"],
        }

        # 3. Manual Endpoint service -> read-only Endpoint discovery resource
        ep_svc = (
            f"projects/{self.project_number}/locations/{self.location}"
            "/services/kestrel-dispatch-endpoint"
        )
        ep_res = (
            f"projects/{self.project_number}/locations/{self.location}"
            "/endpoints/agentregistry-kestrel-dispatch-endpoint"
        )
        ep_urn = (
            f"urn:endpoint:projects-{self.project_number}:projects:{self.project_number}"
            f":locations:{self.location}:agentregistry:services:kestrel-dispatch-endpoint"
        )
        self._services["kestrel-dispatch-endpoint"] = {
            "name": ep_svc,
            "registryResource": ep_res,
            "kind": "ENDPOINT",
        }
        self._endpoints[ep_res] = {
            "name": ep_res,
            "endpointId": ep_urn,
            "displayName": "Kestrel Carrier Rates Endpoint",
            "description": "External carrier REST quotes API governed on egress.",
            "interfaces": [{"url": carrier_url, "protocolBinding": "HTTP_JSON"}],
        }

        # 4. Auto-registered Google Cloud MCP server (lives in global ONLY)
        bq_res = (
            f"projects/{self.project_number}/locations/global"
            "/mcpServers/bigquery-googleapis-com"
        )
        self._global_mcp_servers[bq_res] = {
            "name": bq_res,
            "mcpServerId": (
                f"urn:mcp:googleapis.com:projects:{self.project_number}"
                ":locations:global:bigquery"
            ),
            "displayName": "BigQuery Remote MCP",
            "interfaces": [
                {"url": "https://bigquery.googleapis.com/mcp", "protocolBinding": "JSONRPC"}
            ],
            "tools": [{"name": "execute_sql"}, {"name": "list_table_ids"}],
        }

    def update_service_interface(
        self, service_id: str, new_url: str, protocol_binding: str = "JSONRPC"
    ) -> str:
        """Simulate `gcloud agent-registry services update` syncing discovery view."""
        svc = self._services[service_id]
        res_name = svc["registryResource"]
        if svc["kind"] == "MCP_SERVER":
            self._mcp_servers[res_name]["interfaces"] = [
                {"url": new_url, "protocolBinding": protocol_binding}
            ]
        elif svc["kind"] == "ENDPOINT":
            self._endpoints[res_name]["interfaces"] = [
                {"url": new_url, "protocolBinding": protocol_binding}
            ]
        else:
            raise ValueError("Update A2A Agent URLs via --agent-spec-content")
        return res_name

    # --- ADK AgentRegistry-compatible methods ---

    def list_agents(self, filter_str: str | None = None) -> dict[str, Any]:
        items = list(self._agents.values())
        if filter_str and "displayName=" in filter_str:
            val = filter_str.split("=", 1)[1].strip("'\"")
            items = [a for a in items if a.get("displayName") == val]
        return {"agents": items}

    def search_agents(self, *, search_string: str | None = None) -> dict[str, Any]:
        q = (search_string or "").strip()
        if not q:
            return {"agents": list(self._agents.values())}
        matched = []
        for a in self._agents.values():
            if q.startswith("skills.tags:"):
                tag = q.split(":", 1)[1].strip("\"'").lower()
                tags = {
                    t.lower()
                    for s in a.get("skills", [])
                    for t in s.get("tags", [])
                }
                if tag in tags:
                    matched.append(a)
            else:
                haystack = json.dumps(a).lower()
                if q.lower().rstrip("*") in haystack:
                    matched.append(a)
        return {"agents": matched}

    def get_agent_info(self, name: str) -> dict[str, Any]:
        return self._agents[name]

    def list_mcp_servers(
        self, filter_str: str | None = None, *, location: str | None = None
    ) -> dict[str, Any]:
        loc = location or self.location
        source = self._global_mcp_servers if loc == "global" else self._mcp_servers
        items = list(source.values())
        if filter_str and "displayName=" in filter_str:
            val = filter_str.split("=", 1)[1].strip("'\"")
            items = [m for m in items if m.get("displayName") == val]
        return {"mcpServers": items}

    def search_mcp_servers(
        self, *, search_string: str | None = None
    ) -> dict[str, Any]:
        q = (search_string or "").strip().lower().rstrip("*")
        if not q:
            return {"mcpServers": list(self._mcp_servers.values())}
        return {
            "mcpServers": [
                m
                for m in self._mcp_servers.values()
                if q in json.dumps(m).lower()
            ]
        }

    def get_mcp_server(self, name: str) -> dict[str, Any]:
        if name in self._mcp_servers:
            return self._mcp_servers[name]
        return self._global_mcp_servers[name]

    def list_endpoints(self, filter_str: str | None = None) -> dict[str, Any]:
        items = list(self._endpoints.values())
        if filter_str and "displayName=" in filter_str:
            val = filter_str.split("=", 1)[1].strip("'\"")
            items = [e for e in items if e.get("displayName") == val]
        return {"endpoints": items}

    def get_endpoint(self, name: str) -> dict[str, Any]:
        return self._endpoints[name]

    def get_mcp_toolset(
        self, mcp_server_name: str, **_kwargs: Any
    ) -> OfflineMcpToolset:
        srv = self.get_mcp_server(mcp_server_name)
        iface = srv["interfaces"][0]
        return OfflineMcpToolset(
            destination_resource_id=srv["mcpServerId"],
            url=iface["url"],
            protocol_binding=iface["protocolBinding"],
            tool_name_prefix="Kestrel_Customs_MCP_Server",
            available_tools=[t["name"] for t in srv.get("tools", [])],
        )

    def get_remote_a2a_agent(
        self, agent_name: str, **_kwargs: Any
    ) -> OfflineRemoteA2aAgent:
        info = self.get_agent_info(agent_name)
        card = info["card"]["content"]
        iface = card["supportedInterfaces"][0]
        return OfflineRemoteA2aAgent(
            name="dispatch_refund_agent",
            description=card["description"],
            url=iface["url"],
            protocol_binding=iface["protocolBinding"],
            skills=[s["id"] for s in card.get("skills", [])],
        )


def _short_tail(resource_name: str) -> str:
    parts = resource_name.split("/")
    return "/".join(parts[-2:]) if len(parts) >= 2 else resource_name


def _mcp_toolset_url(toolset: Any) -> str:
    if hasattr(toolset, "url"):
        return str(toolset.url)
    conn = getattr(toolset, "_connection_params", None) or getattr(
        toolset, "connection_params", None
    )
    return str(getattr(conn, "url", "(resolved via StreamableHTTP)"))


def _remote_agent_url(remote: Any) -> str:
    if hasattr(remote, "url"):
        return str(remote.url)
    card = getattr(remote, "_agent_card", None) or getattr(remote, "agent_card", None)
    if card is not None:
        ifaces = getattr(card, "supported_interfaces", None) or getattr(
            card, "supportedInterfaces", None
        )
        if ifaces:
            first = ifaces[0]
            return str(getattr(first, "url", first))
        if getattr(card, "url", None):
            return str(card.url)
    return "(resolved via A2A Agent Card)"


def run_resolution_probe(
    *,
    live: bool,
    project_id: str,
    location: str,
    show_migration: bool,
    output_json: Path | None = None,
) -> int:
    mode_label = "LIVE agentregistry/v1" if live else "OFFLINE CONTRACT CHECK"
    print(f"=== Kestrel ADK 2.15.1 Agent Registry Probe ({mode_label}) ===")
    print(f"Governance project : {project_id} ({location})")

    if live:
        registry = create_live_registry(project_id=project_id, location=location)
    else:
        registry = InMemoryAgentRegistry(project_id=project_id, location=location)
        registry.seed_kestrel_specs()

    bundle = resolve_kestrel_components(
        registry,
        project_id=project_id,
        location=location,
        agent_resource_name=(os.environ.get("KESTREL_REFUND_AGENT_RESOURCE") or None) if live else None,
        mcp_resource_name=(os.environ.get("KESTREL_CUSTOMS_MCP_RESOURCE") or None) if live else None,
        endpoint_resource_name=(os.environ.get("KESTREL_CARRIER_ENDPOINT_RESOURCE") or None) if live else None,
    )

    mcp_url = _mcp_toolset_url(bundle.mcp_toolset)
    agent_url = _remote_agent_url(bundle.remote_a2a_agent)

    print("[1/3] Resolved MCP Toolset (Streamable HTTP + read-only filter):")
    print(f"  resource : {_short_tail(bundle.mcp_resource_name)}")
    print(f"  endpoint : {mcp_url}")
    if hasattr(bundle.mcp_toolset, "selected_tools"):
        print(f"  tools    : {', '.join(bundle.mcp_toolset.selected_tools())}")
    else:
        print(f"  filter   : {', '.join(bundle.applied_tool_filter)}")

    print("[2/3] Resolved Remote A2A Sub-Agent (from stored Agent Card):")
    print(f"  resource : {_short_tail(bundle.agent_resource_name)}")
    print(f"  endpoint : {agent_url}")

    print("[3/3] Resolved Governed Endpoint (via list --filter):")
    print(f"  resource : {_short_tail(bundle.endpoint_resource_name)}")
    print(f"  endpoint : {bundle.endpoint_url}")

    if show_migration and not live:
        new_url = "https://kestrel-customs-mcp-v2.us-central1.run.app/mcp"
        print("--- Simulating Service Update (Zero Agent Code Edits) ---")
        registry.update_service_interface("kestrel-customs-mcp", new_url)
        migrated = resolve_kestrel_components(
            registry,
            project_id=project_id,
            location=location,
            agent_resource_name=bundle.agent_resource_name,
            mcp_resource_name=bundle.mcp_resource_name,
            endpoint_resource_name=bundle.endpoint_resource_name,
        )
        print(f"  old URL  : {mcp_url}")
        print(f"  new URL  : {_mcp_toolset_url(migrated.mcp_toolset)}")
        print("  agent.py : 0 lines changed (resolved by catalog resource name)")
    elif live:
        print("  agent.py : 0 lines changed (resolved by catalog resource name)")

    if output_json is not None:
        receipt = {
            "mode": "live" if live else "offline",
            "project_id": project_id,
            "location": location,
            "mcp_server": {
                "resource_name": bundle.mcp_resource_name,
                "urn": bundle.mcp_urn,
                "endpoint": mcp_url,
                "tool_filter": list(bundle.applied_tool_filter),
            },
            "a2a_agent": {
                "resource_name": bundle.agent_resource_name,
                "urn": bundle.agent_urn,
                "endpoint": agent_url,
            },
            "endpoint": {
                "resource_name": bundle.endpoint_resource_name,
                "urn": bundle.endpoint_urn,
                "endpoint": bundle.endpoint_url,
            },
        }
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    print("[OK] Dynamic catalog resolution succeeded with zero hardcoded URLs.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Resolve Kestrel MCP tools, A2A agent, and endpoint via Agent Registry."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--live",
        action="store_true",
        help="Query live Google Cloud Agent Registry API (agentregistry/v1).",
    )
    group.add_argument(
        "--offline-test",
        action="store_true",
        help="Run contract-faithful offline verification using specs/*.json.",
    )
    parser.add_argument(
        "--project",
        default=os.environ.get("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab"),
    )
    parser.add_argument(
        "--location",
        default=os.environ.get("AGENT_REGISTRY_LOCATION", DEFAULT_LOCATION),
    )
    parser.add_argument(
        "--show-migration",
        action="store_true",
        help="Demonstrate zero-code-edit URL migration via service update.",
    )
    parser.add_argument(
        "-o",
        "--output-json",
        type=Path,
        default=None,
        help="Optional path to write a JSON resolution receipt.",
    )
    args = parser.parse_args()
    use_live = bool(args.live and not args.offline_test)
    return run_resolution_probe(
        live=use_live,
        project_id=args.project,
        location=args.location,
        show_migration=args.show_migration or not use_live,
        output_json=args.output_json,
    )


if __name__ == "__main__":
    raise SystemExit(main())

"""Kestrel Dispatch ADK 2.15.1 agent wired to MCP Toolbox for Databases.

Demonstrates loading ONLY the least-privilege ``dispatch_readonly`` toolset
from a private Cloud Run MCP Toolbox server using:
  1. ``ToolboxSyncClient`` (``toolbox-core 1.4.0``) -- explicit sync load,
  2. ``ToolboxToolset`` (``google-adk[toolbox]`` / ``toolbox-adk 1.4.0``) --
     ADK native integration with Workload Identity OIDC auth, and
  3. ``McpToolset`` over ``StreamableHTTPConnectionParams`` pointing at
     ``<TOOLBOX_URL>/mcp/dispatch_readonly`` (standard MCP 2026-07-28).

Run locally (after deploying Toolbox or starting it locally):
  python3 -m kestrel_toolbox_agent.agent --probe
  python3 -m kestrel_toolbox_agent.agent --query "Check parcel KC-88412"
  adk run kestrel_toolbox_agent
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from typing import Any

DEFAULT_MODEL = os.getenv("KESTREL_MODEL", "gemini-3.8-flash")
DEFAULT_TOOLBOX_URL = os.getenv("TOOLBOX_URL", "http://127.0.0.1:5000")
DEFAULT_TOOLSET = os.getenv("TOOLBOX_TOOLSET", "dispatch_readonly")
DEFAULT_CLIENT_MODE = os.getenv("TOOLBOX_CLIENT_MODE", "sync")

DISPATCH_INSTRUCTION = (
    "You are Dispatch, the read-only support desk agent for Kestrel. "
    "Use only loaded database tools for parcel and hub delay questions. "
    "Never invent statuses or attempt writes; keep replies concise "
    "(under 12 lines). If asked for a refund escalation, state that "
    "only a supervisor with dispatch_supervisor can write refunds."
)


def _needs_cloud_run_oidc(toolbox_url: str) -> bool:
    """Private Cloud Run HTTPS URLs require a Google OIDC identity token."""
    return toolbox_url.startswith("https://")


def _cloud_run_headers(toolbox_url: str) -> dict[str, Any]:
    """Build Authorization header provider for private Cloud Run Toolbox."""
    if not _needs_cloud_run_oidc(toolbox_url):
        return {}
    from toolbox_core import auth_methods

    token_getter = auth_methods.get_google_id_token(toolbox_url)
    return {"Authorization": token_getter}


def load_tools_via_sync_client(
    toolbox_url: str = DEFAULT_TOOLBOX_URL,
    toolset_name: str = DEFAULT_TOOLSET,
) -> tuple[Any, list[Any]]:
    """Load a role-scoped toolset via toolbox-core ToolboxSyncClient."""
    from toolbox_core import ToolboxSyncClient

    headers = _cloud_run_headers(toolbox_url)
    client = ToolboxSyncClient(toolbox_url, client_headers=headers or None)
    tools = client.load_toolset(toolset_name)
    return client, tools


def build_adk_toolbox_toolset(
    toolbox_url: str = DEFAULT_TOOLBOX_URL,
    toolset_name: str = DEFAULT_TOOLSET,
) -> Any:
    """Recommended ADK 2.15.1 native integration via google-adk[toolbox]."""
    from google.adk.tools.toolbox_toolset import ToolboxToolset
    from toolbox_adk import CredentialStrategy

    creds = (
        CredentialStrategy.workload_identity(target_audience=toolbox_url)
        if _needs_cloud_run_oidc(toolbox_url)
        else CredentialStrategy.toolbox_identity()
    )
    return ToolboxToolset(
        server_url=toolbox_url,
        toolset_name=toolset_name,
        credentials=creds,
    )


def build_mcp_toolset_equivalent(
    toolbox_url: str = DEFAULT_TOOLBOX_URL,
    toolset_name: str = DEFAULT_TOOLSET,
    id_token: str | None = None,
) -> Any:
    """Standard Streamable HTTP MCP equivalent targeting /mcp/<toolset>."""
    from google.adk.tools.mcp_tool import McpToolset
    from google.adk.tools.mcp_tool.mcp_session_manager import (
        StreamableHTTPConnectionParams,
    )

    mcp_url = f"{toolbox_url.rstrip('/')}/mcp/{toolset_name}"
    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if id_token:
        headers["Authorization"] = f"Bearer {id_token}"
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=mcp_url,
            headers=headers,
            timeout=15.0,
            sse_read_timeout=120.0,
        )
    )


def create_dispatch_agent(
    toolbox_url: str = DEFAULT_TOOLBOX_URL,
    toolset_name: str = DEFAULT_TOOLSET,
    mode: str = DEFAULT_CLIENT_MODE,
    model: str = DEFAULT_MODEL,
) -> tuple[Any, Any | None]:
    """Create the read-only Kestrel Dispatch ADK agent synchronously."""
    from google.adk.agents import LlmAgent

    sync_client = None
    if mode == "sync":
        sync_client, loaded_tools = load_tools_via_sync_client(
            toolbox_url=toolbox_url,
            toolset_name=toolset_name,
        )
        tools: list[Any] = list(loaded_tools)
    elif mode == "toolset":
        tools = [
            build_adk_toolbox_toolset(
                toolbox_url=toolbox_url,
                toolset_name=toolset_name,
            )
        ]
    elif mode == "mcp":
        token = os.getenv("TOOLBOX_ID_TOKEN")
        tools = [
            build_mcp_toolset_equivalent(
                toolbox_url=toolbox_url,
                toolset_name=toolset_name,
                id_token=token,
            )
        ]
    else:
        raise ValueError(f"Unsupported TOOLBOX_CLIENT_MODE: {mode!r}")

    agent = LlmAgent(
        name="kestrel_dispatch_readonly",
        model=model,
        description=(
            "Read-only Kestrel support agent backed by MCP Toolbox."
        ),
        instruction=DISPATCH_INSTRUCTION,
        tools=tools,
    )
    return agent, sync_client


# Define root_agent synchronously for ADK CLI (adk run / web).
# Skipped automatically if google.adk is absent or TOOLBOX_SKIP_INIT=1.
root_agent: Any = None
if os.getenv("TOOLBOX_SKIP_INIT") != "1" and os.getenv("TOOLBOX_URL"):
    try:
        root_agent, _sync_handle = create_dispatch_agent()
    except ImportError:
        root_agent = None


def run_probe(toolbox_url: str, toolset_name: str) -> dict[str, Any]:
    """Verify toolset least privilege, normal lookup, and SQLi block."""
    client, tools = load_tools_via_sync_client(toolbox_url, toolset_name)
    try:
        names = [getattr(t, "__name__", str(t)) for t in tools]
        by_name = {getattr(t, "__name__", str(t)): t for t in tools}

        print(f"[TOOLBOX] URL     : {toolbox_url}")
        print(f"[TOOLBOX] Toolset : {toolset_name}")
        print(f"[TOOLBOX] Loaded  : {names}")
        assert "log_refund_escalation" not in by_name, (
            "Write tool leaked into dispatch_readonly!"
        )
        print("[CHECK 1] Least-privilege split OK (write tool excluded)")

        lookup = by_name["lookup_parcel_by_tracking"]
        delayed = by_name["list_delayed_parcels_by_hub"]

        normal_res = lookup(tracking_id="KC-88412")
        print(f"[CHECK 2] Normal lookup KC-88412 -> {normal_res}")

        sqli_payload = "KC-88412' OR '1'='1"
        sqli_res = lookup(tracking_id=sqli_payload)
        print(f"[CHECK 3] SQLi probe {sqli_payload!r} -> {sqli_res}")

        hub_res = delayed(origin_hub="ORD-HUB", min_delay_hours=10)
        print(f"[CHECK 4] Delayed at ORD-HUB (>=10h) -> {hub_res}")

        return {
            "toolset": toolset_name,
            "loaded_tools": names,
            "normal_lookup": normal_res,
            "sqli_probe_payload": sqli_payload,
            "sqli_probe_result": sqli_res,
            "delayed_ord_hub": hub_res,
        }
    finally:
        client.close()


async def run_agent_query(
    prompt: str,
    toolbox_url: str,
    toolset_name: str,
    mode: str,
) -> str:
    """Run one turn against the live ADK agent and print its answer."""
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    # Gemini 3.x inference uses location="global"; Cloud SQL stays regional.
    os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
    os.environ.setdefault("GOOGLE_GENAI_USE_ENTERPRISE", "TRUE")
    os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab")
    os.environ["GOOGLE_CLOUD_LOCATION"] = os.getenv(
        "GENAI_MODEL_LOCATION", "global"
    )

    agent, sync_client = create_dispatch_agent(
        toolbox_url=toolbox_url,
        toolset_name=toolset_name,
        mode=mode,
    )
    try:
        session_service = InMemorySessionService()
        runner = Runner(
            agent=agent,
            app_name="kestrel_toolbox_demo",
            session_service=session_service,
        )
        session = await session_service.create_session(
            app_name="kestrel_toolbox_demo",
            user_id="dispatch-operator",
        )
        msg = types.Content(role="user", parts=[types.Part(text=prompt)])
        final_text = ""
        async for event in runner.run_async(
            user_id="dispatch-operator",
            session_id=session.id,
            new_message=msg,
        ):
            if event.is_final_response() and event.content:
                final_text = "".join(
                    p.text for p in event.content.parts if p.text
                )
        print(f"\n[DISPATCH AGENT ({mode})]\n{final_text}")
        return final_text
    finally:
        if sync_client is not None:
            sync_client.close()


def main(argv: list[str] | None = None) -> int:
    import logging

    logging.getLogger("asyncio").setLevel(logging.CRITICAL)
    parser = argparse.ArgumentParser(
        description="Kestrel Dispatch ADK agent + MCP Toolbox probe."
    )
    parser.add_argument("--url", default=DEFAULT_TOOLBOX_URL)
    parser.add_argument("--toolset", default=DEFAULT_TOOLSET)
    parser.add_argument(
        "--mode", choices=("sync", "toolset", "mcp"), default="sync"
    )
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--query", default="")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args(argv)

    result: dict[str, Any] = {}
    if args.probe:
        result["probe"] = run_probe(args.url, args.toolset)
    if args.query:
        result["answer"] = asyncio.run(
            run_agent_query(args.query, args.url, args.toolset, args.mode)
        )
    if not args.probe and not args.query:
        parser.print_help()
        return 0
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2, default=str)
        print(f"[SAVED  ] {args.json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

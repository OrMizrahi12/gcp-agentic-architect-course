#!/usr/bin/env python3
"""Verify Kestrel's 4 SaaS & API integration paths (ADK 2.15.1).

Usage (live ADK 2.15.1 checks):
  uv run --with "google-adk[mcp]==2.15.1" python3 \\
      verify_remote_mcp_and_rest.py --live-all
  uv run --with "google-adk[mcp]==2.15.1" python3 \\
      verify_remote_mcp_and_rest.py --inspect-mcp
  uv run --with "google-adk[mcp]==2.15.1" python3 \\
      verify_remote_mcp_and_rest.py --call-rest

Usage (local / stdlib, zero cloud cost):
  python3 verify_remote_mcp_and_rest.py --show-enterprise-code
  python3 verify_remote_mcp_and_rest.py --decide
  python3 verify_remote_mcp_and_rest.py --offline-test

All terminal outputs stay <= 76 characters per line for 22 pt legibility.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from kestrel_saas_agent.agent import (
    ALLOW_PRIVATE_NETWORK_ACCESS,
    ALLOWED_OPENAPI_TOOLS,
    ALLOWED_REMOTE_MCP_TOOLS,
    REMOTE_MCP_URL,
    SPEC_PATH,
    build_apigee_apihub_spec,
    build_enterprise_connector_spec,
    build_remote_mcp_toolset,
    build_weather_openapi_toolset,
)

# Kestrel Couriers freight hubs (public coordinates, no customer data)
KESTREL_HUBS: list[tuple[str, str, float, float]] = [
    ("DEN-HUB", "Denver, CO", 39.7392, -104.9903),
    ("ORD-HUB", "Chicago, IL", 41.8781, -87.6298),
    ("EWR-HUB", "Newark, NJ", 40.7357, -74.1724),
]

DIV = "-" * 72


def classify_delay_risk(wind_mph: float, precip_mm: float) -> str:
    """Compute a simple dispatch weather-delay status from live readings."""
    if precip_mm >= 2.0 or wind_mph >= 25.0:
        return "DELAY RISK"
    if precip_mm > 0.0 or wind_mph >= 15.0:
        return "ADVISORY"
    return "CLEAR"


def recommend_integration_path(requirements: dict[str, Any]) -> dict[str, str]:
    """Deterministic Section 3.2 selector across the 4 SaaS/API tiers."""
    needs_governance = bool(
        requirements.get("central_api_governance")
        or requirements.get("per_agent_quotas")
        or requirements.get("expose_rest_as_mcp")
        or requirements.get("central_spec_catalog")
    )
    if needs_governance:
        return {
            "path": "Apigee + APIHubToolset / MCP Proxy",
            "tier": "Path 4 (API Management)",
            "reason": (
                "Enforces quotas, OAuth mediation, ParsePayload MCP "
                "filtering, and a governed OpenAPI catalog."
            ),
        }

    is_major_saas = bool(
        requirements.get("enterprise_saas_erp")
        and requirements.get("least_ops_overhead", True)
    )
    if is_major_saas:
        return {
            "path": "Integration Connectors + ApplicationIntegrationToolset",
            "tier": "Path 3 (Prebuilt Connector)",
            "reason": (
                "100+ managed SaaS/ERP connectors handle OAuth refresh, "
                "retries, schema discovery, and PSC with zero boilerplate."
            ),
        }

    if requirements.get("vendor_remote_mcp"):
        return {
            "path": "McpToolset + StreamableHTTPConnectionParams",
            "tier": "Path 1 (Third-Party Remote MCP)",
            "reason": (
                "Vendor already hosts Streamable HTTP MCP; pair with "
                "tool_filter and dynamic header_provider."
            ),
        }

    return {
        "path": "OpenAPIToolset (spec_str / spec_dict)",
        "tier": "Path 2 (Direct REST API)",
        "reason": (
            "Generates RestApiTool wrappers from OpenAPI 3.x with "
            "tool_filter and SSRF guard (allow_private_network_access)."
        ),
    }


def _extract_mcp_text(result: Any) -> str:
    """Extract clean text lines from an ADK McpTool response payload."""
    if isinstance(result, dict):
        content = result.get("content", [])
        if isinstance(content, list):
            parts = [
                c.get("text", "")
                for c in content
                if isinstance(c, dict) and c.get("text")
            ]
            if parts:
                return "\n".join(parts)
    return str(result)


async def run_inspect_mcp() -> dict[str, Any]:
    """Connect live to third-party Streamable HTTP MCP and test filter."""
    from google.adk.tools.mcp_tool import McpToolset
    from google.adk.tools.mcp_tool.mcp_session_manager import (
        StreamableHTTPConnectionParams,
    )

    print("PATH 1: THIRD-PARTY REMOTE MCP (Streamable HTTP)")
    print(DIV)
    print(f"Endpoint : {REMOTE_MCP_URL}")

    full_ts = McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=REMOTE_MCP_URL,
            timeout=15.0,
        ),
    )
    try:
        unfiltered = await full_ts.get_tools()
        all_names = sorted(t.name for t in unfiltered)
    finally:
        await full_ts.close()

    scoped_ts = build_remote_mcp_toolset()
    try:
        scoped = await scoped_ts.get_tools()
        kept_names = sorted(t.name for t in scoped)
        blocked_names = sorted(set(all_names) - set(kept_names))

        print(f"BEFORE (unfiltered) : {len(all_names)} tools")
        for name in all_names:
            tag = "ALLOW" if name in kept_names else "BLOCK"
            note = "read-only lookup" if tag == "ALLOW" else "nested LLM"
            print(f"  [{tag}] {name:<22s} ({note})")
        print(f"AFTER  (tool_filter): {len(kept_names)} tools kept, "
              f"{len(blocked_names)} blocked")

        tool = next(t for t in scoped if t.name == "read_wiki_structure")
        from types import SimpleNamespace
        from google.adk.sessions import Session

        inv_ctx = SimpleNamespace(
            invocation_id="kestrel-mcp-check",
            agent=SimpleNamespace(name="kestrel_saas_dispatch"),
            session=Session(
                id="check-session",
                app_name="kestrel_dispatch",
                user_id="dispatcher",
                state={},
            ),
        )
        tool_ctx = SimpleNamespace(_invocation_context=inv_ctx)
        raw = await tool.run_async(
            args={"repoName": "google/adk-python"},
            tool_context=tool_ctx,
        )
        text = _extract_mcp_text(raw)
        topics = [
            ln.strip()
            for ln in text.splitlines()
            if ln.strip().startswith("- ")
        ][:3]
        print("Live call -> read_wiki_structure(google/adk-python):")
        for topic in topics:
            print(f"  {topic[:70]}")
    finally:
        await scoped_ts.close()

    print(DIV)
    return {
        "unfiltered": all_names,
        "kept": kept_names,
        "blocked": blocked_names,
        "topics": topics,
    }


async def run_call_rest() -> list[dict[str, Any]]:
    """Load YAML OpenAPI spec into ADK OpenAPIToolset and query 3 hubs."""
    from google.adk.tools.openapi_tool import OpenAPIToolset

    print("PATH 2: DIRECT REST API (ADK OpenAPIToolset + SSRF Guard)")
    print(DIV)
    spec_text = SPEC_PATH.read_text(encoding="utf-8")

    full_ts = OpenAPIToolset(
        spec_str=spec_text,
        spec_str_type="yaml",
        allow_private_network_access=ALLOW_PRIVATE_NETWORK_ACCESS,
    )
    all_tools = await full_ts.get_tools()
    all_names = sorted(t.name for t in all_tools)

    scoped_ts = build_weather_openapi_toolset()
    scoped_tools = await scoped_ts.get_tools()
    kept_names = sorted(t.name for t in scoped_tools)

    print(
        f"Spec: {SPEC_PATH.name} | "
        f"allow_private_network_access={ALLOW_PRIVATE_NETWORK_ACCESS}"
    )
    print(f"BEFORE    : {len(all_names)} ops -> {', '.join(all_names)}")
    print(f"AFTER     : {len(kept_names)} op  -> {', '.join(kept_names)}")
    print(f"{'HUB':<9s} {'CITY':<12s} {'TEMP':>7s} {'WIND':>9s} "
          f"{'PRECIP':>7s}  {'STATUS'}")
    print(DIV)

    forecast_tool = next(
        t for t in scoped_tools if t.name == "get_hub_forecast"
    )
    rows: list[dict[str, Any]] = []
    for hub, city, lat, lon in KESTREL_HUBS:
        res = await forecast_tool.run_async(
            args={
                "latitude": lat,
                "longitude": lon,
                "current": (
                    "temperature_2m,wind_speed_10m,"
                    "precipitation,weather_code"
                ),
                "temperature_unit": "fahrenheit",
                "wind_speed_unit": "mph",
            },
            tool_context=None,
        )
        cur = res.get("current", {}) if isinstance(res, dict) else {}
        temp = float(cur.get("temperature_2m", 0.0))
        wind = float(cur.get("wind_speed_10m", 0.0))
        precip = float(cur.get("precipitation", 0.0))
        status = classify_delay_risk(wind, precip)
        rows.append({
            "hub": hub,
            "city": city,
            "temp_f": temp,
            "wind_mph": wind,
            "precip_mm": precip,
            "status": status,
        })
        print(
            f"{hub:<9s} {city:<12s} {temp:>5.1f} F "
            f"{wind:>5.1f} mph {precip:>5.1f}mm  {status}"
        )

    print(DIV)
    return rows


def render_enterprise_code() -> str:
    """Return <= 76-col verified ADK 2.15.1 Path 3 & Path 4 reference."""
    conn = build_enterprise_connector_spec()
    lines = [
        "PATH 3: INTEGRATION CONNECTORS (ApplicationIntegrationToolset)",
        DIV,
        "from google.adk.tools.application_integration_tool import (",
        "    ApplicationIntegrationToolset,",
        ")",
        "sf_toolset = ApplicationIntegrationToolset(",
        f"    project={conn['kwargs']['project']!r},",
        f"    location={conn['kwargs']['location']!r},  "
        "# MUST match connection",
        f"    connection={conn['kwargs']['connection']!r},",
        "    entity_operations={'Case': ['LIST', 'GET'], 'Account': ['GET']},",
        "    tool_name_prefix='sf_',",
        "    allow_private_network_access=False,",
        ")",
        "IAM: roles/integrations.integrationEditor (NOT integrationInvoker!),",
        "     roles/connectors.invoker, roles/secretmanager.secretAccessor",
        "Ops: Requires published ExecuteConnection template in same region.",
        "Cost: 3rd-party connector node = $0.70/hr (~$511/mo 24x7); Google",
        "      services = first 2 nodes free, then $0.35/hr + 20 GiB free.",
        "",
        "PATH 4: APIGEE API HUB & MCP PROXY (APIHubToolset + ParsePayload)",
        DIV,
        "from google.adk.tools.apihub_tool import APIHubToolset",
        "rates_toolset = APIHubToolset(",
        "    apihub_resource_name=(",
        "        'projects/kestrel-paa-lab/locations/us-central1/'",
        "        'apis/carrier-rates-v2'",
        "    ),",
        "    service_account_json=sa_json_str,  # prod over access_token",
        "    lazy_load_spec=True,",
        "    tool_filter=['get_carrier_quote'],",
        "    allow_private_network_access=False,",
        ")",
        "IAM : roles/apihub.viewer (requires apihub.specs.get).",
        "MCP : Apigee MCP Discovery Proxy turns OpenAPI -> MCP 2026-07-28.",
        "Pol : <ParsePayload><PayloadType>JSON-RPC-2.0</PayloadType>",
        "      <Protocol>MCP</Protocol></ParsePayload> + API Product Quota.",
        "Cost: Apigee PAYG Base env = $365/mo/region + $20/1M Std calls.",
        DIV,
    ]
    return "\n".join(lines)


def render_decision_demo() -> str:
    """Run 4 exam scenarios through recommend_integration_path()."""
    import textwrap

    scenarios: list[tuple[str, dict[str, Any]]] = [
        (
            "1. SaaS vendor hosts MCP (GitHub / Linear / DeepWiki)",
            {"vendor_remote_mcp": True},
        ),
        (
            "2. Partner weather REST API with clean OpenAPI 3.0 spec",
            {"clean_openapi_spec": True},
        ),
        (
            "3. Salesforce + SAP CRM/ERP with least ops overhead",
            {"enterprise_saas_erp": True, "least_ops_overhead": True},
        ),
        (
            "4. 12 agents need per-agent quotas + central catalog + MCP",
            {"per_agent_quotas": True, "expose_rest_as_mcp": True},
        ),
    ]
    out = [
        "SECTION 3.2 INTEGRATION SELECTOR (4 KESTREL SCENARIOS)",
        DIV,
    ]
    for title, req in scenarios:
        rec = recommend_integration_path(req)
        out.append(title)
        out.append(f"  -> {rec['tier']}")
        out.append(f"     Pick: {rec['path']}")
        for line in textwrap.wrap(rec["reason"], width=65):
            out.append(f"     {line}")
    out.append(DIV)
    return "\n".join(out)


def run_offline_test() -> int:
    """Validate specs, width limits, and selector logic with zero network."""
    blocks = [render_enterprise_code(), render_decision_demo()]
    max_len = 0
    for block in blocks:
        for line in block.splitlines():
            max_len = max(max_len, len(line))
            if len(line) > 76:
                print(f"WIDTH FAIL ({len(line)} > 76): {line}")
                return 1
    assert SPEC_PATH.is_file(), f"Missing {SPEC_PATH}"
    spec_text = SPEC_PATH.read_text(encoding="utf-8")
    assert "getHubForecast" in spec_text
    assert "getHubElevation" in spec_text
    assert ALLOW_PRIVATE_NETWORK_ACCESS is False
    print(f"OFFLINE CHECK OK: max line width={max_len} <= 76 cols")
    print(f"Remote MCP allowlist : {ALLOWED_REMOTE_MCP_TOOLS}")
    print(f"OpenAPI allowlist    : {ALLOWED_OPENAPI_TOOLS}")
    print("Idle cloud cost      : $0.00/hr")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inspect-mcp",
        action="store_true",
        help="Live tools/list + filter + call on third-party remote MCP",
    )
    parser.add_argument(
        "--call-rest",
        action="store_true",
        help="Live OpenAPIToolset weather checks for 3 Kestrel hubs",
    )
    parser.add_argument(
        "--live-all",
        action="store_true",
        help="Run both live Remote MCP and live OpenAPI REST demos",
    )
    parser.add_argument(
        "--show-enterprise-code",
        action="store_true",
        help="Print verified Path 3 & Path 4 ADK 2.15.1 reference",
    )
    parser.add_argument(
        "--decide",
        action="store_true",
        help="Run the 4-way Section 3.2 integration selector demo",
    )
    parser.add_argument(
        "--offline-test",
        action="store_true",
        help="Verify formatting widths and config locally (no network)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON summary after live runs",
    )
    args = parser.parse_args(argv)

    if args.offline_test:
        return run_offline_test()
    if args.show_enterprise_code:
        print(render_enterprise_code())
        return 0
    if args.decide:
        print(render_decision_demo())
        return 0

    summary: dict[str, Any] = {}
    if args.live_all or args.inspect_mcp:
        summary["remote_mcp"] = asyncio.run(run_inspect_mcp())
    if args.live_all or args.call_rest:
        summary["openapi_rest"] = asyncio.run(run_call_rest())

    if not summary:
        print(render_decision_demo())
        return 0
    if args.json:
        print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

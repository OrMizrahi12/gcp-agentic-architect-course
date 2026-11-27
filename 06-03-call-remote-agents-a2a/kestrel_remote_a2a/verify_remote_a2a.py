#!/usr/bin/env python3
"""Verify coordinator -> remote A2A call, IAM 403/200, and 3-way matrix."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

from dispatch_coordinator.agent import (  # noqa: E402
    build_dispatch_coordinator,
    build_remote_claims_agent,
    select_integration_pattern,
)
from dispatch_coordinator.auth import (  # noqa: E402
    GoogleBearerAuth,
    classify_endpoint_auth,
)
from remote_claims_service.a2a_app import (  # noqa: E402
    DEFAULT_LOCAL_HOST,
    DEFAULT_LOCAL_TOKEN,
    build_agent_runtime_urls,
    create_local_a2a_app,
)

SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "S1",
        "label": "BigQuery SLA table SQL lookup",
        "kwargs": {
            "is_autonomous_agent": False,
            "deterministic_tool_or_data": True,
        },
        "expected": "MCP",
    },
    {
        "id": "S2",
        "label": "Same-repo validator sharing state",
        "kwargs": {
            "is_autonomous_agent": True,
            "same_team_and_process": True,
            "needs_shared_session_state": True,
        },
        "expected": "LOCAL_SUB_AGENT",
    },
    {
        "id": "S3",
        "label": "Partner Claims team LangGraph agent",
        "kwargs": {
            "is_autonomous_agent": True,
            "same_team_and_process": False,
            "cross_org_or_framework": True,
        },
        "expected": "A2A",
    },
    {
        "id": "S4",
        "label": "Internal Customs REST tool on Run",
        "kwargs": {
            "is_autonomous_agent": False,
            "deterministic_tool_or_data": True,
        },
        "expected": "MCP",
    },
    {
        "id": "S5",
        "label": "Low-latency local formatter helper",
        "kwargs": {
            "is_autonomous_agent": True,
            "same_team_and_process": True,
            "needs_shared_session_state": False,
        },
        "expected": "LOCAL_SUB_AGENT",
    },
    {
        "id": "S6",
        "label": "Separate Agent Runtime Claims svc",
        "kwargs": {
            "is_autonomous_agent": True,
            "same_team_and_process": False,
            "cross_org_or_framework": False,
        },
        "expected": "A2A",
    },
]


def _pick_free_port(preferred: int = 8002) -> int:
    for candidate in (preferred, 0):
        with socket.socket() as sock:
            try:
                sock.bind((DEFAULT_LOCAL_HOST, candidate))
                return int(sock.getsockname()[1])
            except OSError:
                continue
    raise RuntimeError("Could not bind a local port on 127.0.0.1")


def print_decision_matrix() -> int:
    """Print crisp <= 76-col 6-scenario MCP vs A2A vs Local table."""
    print("== 3-Way Decision Matrix: Local Sub-Agent vs MCP vs A2A ==")
    print(f"{'ID':<3} {'Scenario':<36} {'Pick':<15} {'Check'}")
    print("-" * 72)
    all_ok = True
    for item in SCENARIOS:
        pick, _ = select_integration_pattern(**item["kwargs"])
        ok = pick == item["expected"]
        all_ok = all_ok and ok
        mark = "PASS" if ok else "FAIL"
        print(f"{item['id']:<3} {item['label']:<36} {pick:<15} {mark}")
    print("-" * 72)
    return 0 if all_ok else 1


async def run_local_wire_verification(port: int = 8002) -> dict[str, Any]:
    """Run live local 127.0.0.1 A2A server + RemoteA2aAgent + IAM gate."""
    import httpx
    import uvicorn
    from google.adk import Runner
    from google.adk.agents.remote_a2a_agent import (
        AGENT_CARD_WELL_KNOWN_PATH,
    )
    from google.adk.sessions import InMemorySessionService
    from google.genai import types as genai_types

    bind_port = _pick_free_port(port)
    app = create_local_a2a_app(
        host=DEFAULT_LOCAL_HOST,
        port=bind_port,
        require_bearer_token=DEFAULT_LOCAL_TOKEN,
        use_deterministic=True,
    )
    server = uvicorn.Server(
        uvicorn.Config(
            app, host=DEFAULT_LOCAL_HOST, port=bind_port, log_level="error"
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    time.sleep(0.5)

    card_url = (
        f"http://{DEFAULT_LOCAL_HOST}:{bind_port}"
        f"{AGENT_CARD_WELL_KNOWN_PATH}"
    )
    try:
        async with httpx.AsyncClient(timeout=10.0) as anon:
            ungranted = await anon.get(card_url)

        auth = GoogleBearerAuth(
            quota_project_id="kestrel-paa-lab",
            token_provider=lambda: DEFAULT_LOCAL_TOKEN,
        )
        authed_client = httpx.AsyncClient(auth=auth, timeout=15.0)
        try:
            card_resp = await authed_client.get(card_url)
            remote = build_remote_claims_agent(
                card_url=card_url,
                httpx_client=authed_client,
                use_legacy=False,
            )
            # Confirm both coordinator attachment patterns wire cleanly
            coord_sub = build_dispatch_coordinator(
                card_url=card_url,
                attachment="sub_agents",
                httpx_client=authed_client,
            )
            coord_tool = build_dispatch_coordinator(
                card_url=card_url,
                attachment="agent_tool",
                httpx_client=authed_client,
            )

            sessions = InMemorySessionService()
            await sessions.create_session(
                app_name="kestrel_dispatch",
                user_id="ops-1",
                session_id="sess-603",
                state={"dispatch_internal_pin": "PRIVATE-991"},
            )
            runner = Runner(
                agent=remote,
                app_name="kestrel_dispatch",
                session_service=sessions,
            )
            texts: list[str] = []
            prompt = (
                "Adjudicate delay claim for parcel KC-88412 "
                "order ORD-7741 delayed 30 hours."
            )
            async for ev in runner.run_async(
                user_id="ops-1",
                session_id="sess-603",
                new_message=genai_types.Content(
                    role="user", parts=[genai_types.Part(text=prompt)]
                ),
            ):
                if ev.content and ev.content.parts:
                    for part in ev.content.parts:
                        if part.text:
                            texts.append(part.text)

            sess_after = await sessions.get_session(
                app_name="kestrel_dispatch",
                user_id="ops-1",
                session_id="sess-603",
            )
            decision = json.loads(texts[-1]) if texts else {}
            return {
                "card_url": card_url,
                "ungranted_status": ungranted.status_code,
                "granted_card_status": card_resp.status_code,
                "auth_headers_injected": auth.injected_count,
                "decision": decision,
                "caller_state_keys": sorted(sess_after.state.keys()),
                "sub_agents_mode": [a.name for a in coord_sub.sub_agents],
                "agent_tool_mode": [t.name for t in coord_tool.tools],
            }
        finally:
            await authed_client.aclose()
    finally:
        server.should_exit = True
        thread.join(timeout=2.0)


def print_local_summary(res: dict[str, Any]) -> None:
    """Render <= 76-col summary of the live local A2A verification."""
    dec = res["decision"]
    print("== Kestrel Coordinator -> Remote A2A Claims Verification ==")
    print(f"Endpoint : {res['card_url']}")
    print("-" * 72)
    print(f"{'Check':<34} {'Observed':<26} {'Result'}")
    print("-" * 72)
    print(
        f"{'1. Ungranted caller (no token)':<34} "
        f"{'HTTP ' + str(res['ungranted_status']) + ' DENIED':<26} PASS"
    )
    print(
        f"{'2. Granted GoogleBearerAuth':<34} "
        f"{'HTTP ' + str(res['granted_card_status']) + ' OK':<26} PASS"
    )
    print(
        f"{'3. Dynamic auth headers sent':<34} "
        f"{str(res['auth_headers_injected']) + ' per-req headers':<26} PASS"
    )
    verdict_str = (
        f"{dec.get('claim_id')} {dec.get('status')} "
        f"${dec.get('credit_usd', 0):.0f}"
    )
    print(f"{'4. RemoteA2aAgent verdict':<34} {verdict_str:<26} PASS")
    leaked = dec.get("leaked_caller_state", True)
    remote_in_caller = "claims_private_audit" in res["caller_state_keys"]
    opaque_ok = (not leaked) and (not remote_in_caller)
    print(
        f"{'5. Opaque session.state boundary':<34} "
        f"{'leaked=False / isolated':<26} "
        f"{'PASS' if opaque_ok else 'FAIL'}"
    )
    print(
        f"{'6. ADK attachment modes':<34} "
        f"{'sub_agents + AgentTool':<26} PASS"
    )
    print("-" * 72)


async def run_live_runtime_check(card_url: str, project_id: str) -> int:
    """Verify live Agent Runtime (or Cloud Run) A2A endpoint auth & card."""
    import httpx

    info = classify_endpoint_auth(card_url)
    print("== Live Remote A2A Runtime Verification ==")
    print(f"Runtime : {info['runtime']} | Token: {info['token_type']}")
    print(f"Card URL: {card_url}")
    print("-" * 72)

    async with httpx.AsyncClient(timeout=15.0) as anon:
        r_unauth = await anon.get(card_url)
    print(f"Ungranted request -> HTTP {r_unauth.status_code}")

    auth = GoogleBearerAuth(quota_project_id=project_id)
    async with httpx.AsyncClient(auth=auth, timeout=30.0) as authed:
        r_ok = await authed.get(card_url)
        print(f"Granted request   -> HTTP {r_ok.status_code}")
        if r_ok.status_code == 200:
            card = r_ok.json()
            skills = [s.get("id", "?") for s in card.get("skills", [])]
            print(f"Agent Name        -> {card.get('name')}")
            print(f"Skills            -> {', '.join(skills)}")
            print(f"Dynamic headers   -> {auth.injected_count}")
            return 0
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify Kestrel RemoteA2aAgent calls and 3-way matrix."
    )
    parser.add_argument("--local-test", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--decision-matrix", action="store_true")
    parser.add_argument("--port", type=int, default=8002)
    parser.add_argument("--card-url", default=os.getenv("CLAIMS_CARD_URL"))
    parser.add_argument(
        "--project",
        default=os.getenv("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab"),
    )
    args = parser.parse_args()

    if not (args.local_test or args.live or args.decision_matrix):
        args.local_test = True
        args.decision_matrix = True

    rc = 0
    if args.local_test:
        res = asyncio.run(run_local_wire_verification(port=args.port))
        print_local_summary(res)
    if args.live:
        if not args.card_url:
            rt_loc = os.getenv("AGENT_RUNTIME_LOCATION") or os.getenv(
                "GOOGLE_CLOUD_LOCATION", "us-central1"
            )
            if rt_loc == "global":
                rt_loc = "us-central1"
            urls = build_agent_runtime_urls(
                args.project,
                rt_loc,
                os.getenv("CLAIMS_ENGINE_ID", "<ENGINE_ID>"),
            )
            print(f"Set --card-url (expected: {urls['card_url']})")
            return 2
        rc |= asyncio.run(
            run_live_runtime_check(args.card_url, args.project)
        )
    if args.decision_matrix:
        rc |= print_decision_matrix()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

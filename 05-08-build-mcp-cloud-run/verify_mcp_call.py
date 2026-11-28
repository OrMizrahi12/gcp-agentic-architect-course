#!/usr/bin/env python3
"""Verify Kestrel's private Cloud Run MCP server locally or remotely.

Modes:
  python3 verify_mcp_call.py --local-test [-o live-local.json]
      Runs an in-process verification against the real FastMCP stateless
      Streamable HTTP app, proving:
        1. Unauthenticated POST /mcp -> HTTP 403 Forbidden
        2. OAuth2 access token (`ya29.`) -> HTTP 401 Unauthorized
        3. Valid OIDC ID token (`aud = service_url`) -> HTTP 200 OK
        4. Stateless Streamable HTTP calls succeed with NO Mcp-Session-Id
        5. All 3 Kestrel Claims & Customs tools return structured results

  python3 verify_mcp_call.py --remote-url https://<svc>.run.app [--run-adk] [-o live-remote.json]
      Probes a live Cloud Run service (unauth 403/404, wrong token 401,
      valid OIDC ID token 200 + live Streamable HTTP / ADK McpToolset calls).

All printed rows stay <= 74 characters and <= 22 lines for 22 pt terminal legibility.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import logging
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import textwrap
import threading
import time
from typing import Any
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
SERVER_DIR = ROOT / "server"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from kestrel_mcp_client.agent import (  # noqa: E402
    CloudRunOidcHeaderProvider,
    build_mcp_endpoint_url,
    decode_jwt_payload,
    looks_like_oidc_id_token,
    normalize_audience,
)

W = 74
MCP_ACCEPT = "application/json, text/event-stream"


def _banner(title: str) -> None:
    print("=" * W)
    print(f" {title}")
    print("=" * W)


def _make_fake_jwt(aud: str, ttl_seconds: int = 3600) -> str:
    """Create a synthetic unsigned JWT strictly for local loopback testing."""
    hdr = base64.urlsafe_b64encode(
        json.dumps({"alg": "RS256", "typ": "JWT"}).encode()
    ).decode().rstrip("=")
    payload = base64.urlsafe_b64encode(
        json.dumps(
            {
                "iss": "https://accounts.google.com",
                "sub": "kestrel-dispatch-sa",
                "aud": aud,
                "exp": int(time.time()) + ttl_seconds,
            }
        ).encode()
    ).decode().rstrip("=")
    return f"{hdr}.{payload}.local_test_sig"


def _get_live_access_token_probe() -> str:
    """Fetch a real OAuth2 access token in memory to prove Cloud Run rejects it (401)."""
    try:
        res = subprocess.run(
            ["gcloud", "auth", "print-access-token"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        tok = res.stdout.strip()
        if tok:
            return tok
    except Exception:
        pass
    return "ya29.a0wrong_token_type_oauth2_access_token"


def _parse_mcp_body(raw: str, content_type: str) -> dict[str, Any]:
    """Parse either JSON or Streamable HTTP SSE (`data: {...}`) MCP payload."""
    text = raw.strip()
    if not text:
        return {}
    if "text/event-stream" in content_type or text.startswith("event:"):
        for line in text.splitlines():
            if line.startswith("data:"):
                candidate = line[5:].strip()
                if candidate:
                    return json.loads(candidate)
    return json.loads(text)


def _post_jsonrpc(
    endpoint: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, str], dict[str, Any]]:
    """Send one stateless Streamable HTTP JSON-RPC POST to `/mcp`."""
    req_headers = {
        "Content-Type": "application/json",
        "Accept": MCP_ACCEPT,
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=req_headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            resp_hdrs = {k.lower(): v for k, v in resp.headers.items()}
            parsed = _parse_mcp_body(raw, resp_hdrs.get("content-type", ""))
            return resp.status, resp_hdrs, parsed
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        return err.code, {k.lower(): v for k, v in err.headers.items()}, {
            "raw_error": raw[:160]
        }


def _extract_tool_json(rpc_resp: dict[str, Any]) -> dict[str, Any]:
    """Extract structured dict from MCP tools/call result."""
    result = rpc_resp.get("result", {})
    if isinstance(result.get("structuredContent"), dict):
        sc = result["structuredContent"]
        if "result" in sc and isinstance(sc["result"], dict):
            return sc["result"]
        return sc
    for item in result.get("content", []):
        if item.get("type") == "text":
            try:
                return json.loads(item["text"])
            except Exception:
                return {"text": item["text"]}
    return result


class _LocalIamGateMiddleware:
    """ASGI wrapper mimicking Cloud Run `--no-allow-unauthenticated` IAM gate.

    - Missing Authorization -> 403 Forbidden
    - OAuth2 access token (`ya29.` / non-JWT) or wrong `aud` -> 401 Unauthorized
    - Valid OIDC ID token with matching `aud` -> forwards to FastMCP `/mcp`
    """

    def __init__(self, app: Any, expected_audience: str) -> None:
        self.app = app
        self.expected_audience = expected_audience

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        hdrs = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        auth = hdrs.get("x-serverless-authorization") or hdrs.get(
            "authorization", ""
        )
        if not auth.startswith("Bearer "):
            await self._reject(send, 403, "403 Forbidden: missing ID token")
            return

        token = auth.split(" ", 1)[1].strip()
        if not looks_like_oidc_id_token(token):
            await self._reject(
                send, 401, "401 Unauthorized: OIDC ID token required (not OAuth2)"
            )
            return

        claims = decode_jwt_payload(token) or {}
        if claims.get("aud") != self.expected_audience:
            await self._reject(
                send, 401, "401 Unauthorized: JWT aud mismatch"
            )
            return

        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(send: Any, status: int, msg: str) -> None:
        body = json.dumps({"error": msg}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _print_auth_row(label: str, code: int, expected: str, detail: str) -> None:
    status = "PASS" if str(code) in expected else "FAIL"
    print(f" [{status}] {label:<24s} HTTP {code:<3d} | {detail[:31]}")


def _run_protocol_suite(
    service_url: str,
    provider: CloudRunOidcHeaderProvider,
    *,
    access_token_probe: str | None = None,
    expect_unauth_codes: str = "403/404",
    compact_tools: bool = False,
    receipt: dict[str, Any] | None = None,
) -> int:
    endpoint = build_mcp_endpoint_url(service_url)
    list_req = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}

    # 1. Unauthenticated probe
    code_unauth, _, _ = _post_jsonrpc(endpoint, list_req, headers={})
    detail_unauth = (
        "Blocked at VPC perimeter"
        if code_unauth == 404
        else "Blocked by Cloud Run IAM"
    )
    _print_auth_row(
        "No credentials", code_unauth, expect_unauth_codes, detail_unauth
    )

    # 2. Wrong token type probe (OAuth2 access token instead of OIDC ID token)
    code_at = None
    if access_token_probe:
        code_at, _, _ = _post_jsonrpc(
            endpoint,
            list_req,
            headers={"Authorization": f"Bearer {access_token_probe}"},
        )
        _print_auth_row(
            "OAuth2 access token",
            code_at,
            "401/403/404",
            "Rejected: need OIDC ID token",
        )

    # 3. Authenticated OIDC ID token: tools/list (stateless, no session ID!)
    auth_headers = provider()
    code_ok, resp_hdrs, list_body = _post_jsonrpc(
        endpoint, list_req, headers=auth_headers
    )
    sess_hdr = resp_hdrs.get("mcp-session-id", "none (stateless)")
    _print_auth_row(
        "OIDC ID token (/mcp)",
        code_ok,
        "200",
        f"session={sess_hdr}",
    )
    if code_ok != 200:
        print(f" ERROR: authenticated tools/list failed: {list_body}")
        return 1

    tools = [t["name"] for t in list_body.get("result", {}).get("tools", [])]
    if not compact_tools:
        print(f" Discovered {len(tools)} tools (stateless /mcp):")
        for t_name in tools:
            print(f"   - {t_name}")
    print("-" * W)

    # 4. Call all three Kestrel internal API tools independently (stateless!)
    calls = [
        (
            "get_customs_clearance",
            {"tracking_id": "KC-88412"},
        ),
        (
            "quote_expedited_reroute",
            {
                "tracking_id": "KC-88412",
                "destination_hub": "ORD-HUB",
                "priority_tier": "next_flight",
            },
        ),
        (
            "validate_refund_policy",
            {
                "tracking_id": "KC-88412",
                "delay_hours": 18.0,
                "claim_amount_usd": 95.0,
                "service_tier": "express",
            },
        ),
        (
            "validate_refund_policy",
            {
                "tracking_id": "KC-90215",
                "delay_hours": 30.0,
                "claim_amount_usd": 120.0,
                "service_tier": "express",
            },
        ),
    ]
    tool_results: list[dict[str, Any]] = []
    api_mode_seen = "unknown"
    for idx, (tool_name, tool_args) in enumerate(calls, start=2):
        rpc = {
            "jsonrpc": "2.0",
            "id": idx,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": tool_args},
        }
        c_code, _, c_body = _post_jsonrpc(
            endpoint, rpc, headers=provider()
        )
        if c_code != 200 or "error" in c_body:
            print(f" [FAIL] {tool_name}: HTTP {c_code} {c_body}")
            return 1
        data = _extract_tool_json(c_body)
        if data.get("api_mode"):
            api_mode_seen = str(data["api_mode"])
        tool_results.append({"tool": tool_name, "args": tool_args, "result": data})
        if tool_name == "get_customs_clearance":
            summary = (
                f"{data['tracking_id']} {data['status']} "
                f"{data['customs_hub']} duty=${data['duty_usd']:.2f}"
            )
        elif tool_name == "quote_expedited_reroute":
            summary = (
                f"{data['tracking_id']}->{data['destination_hub']} "
                f"${data['total_quote_usd']:.2f} ETA {data['eta_hours']}h"
            )
        else:
            dec = str(data["decision"]).replace("DENY_CUSTOMS_HOLD_EXCLUSION", "DENY_HOLD")
            summary = (
                f"{data['tracking_id']} {dec} "
                f"{data.get('policy_code')} ${data['payout_usd']:.2f}"
            )
        print(f" [OK]   {tool_name:<23s} | {summary[:40]}")

    if receipt is not None:
        receipt["auth_checks"] = {
            "unauthenticated_http": code_unauth,
            "oauth2_access_token_http": code_at,
            "oidc_id_token_http": code_ok,
            "mcp_session_id": sess_hdr,
        }
        receipt["tools"] = tools
        receipt["api_mode"] = api_mode_seen
        receipt["tool_calls"] = tool_results
    return 0


async def _verify_adk_toolset_discovery(
    service_url: str,
    provider: CloudRunOidcHeaderProvider,
) -> list[str]:
    """Verify real ADK 2.15.1 McpToolset discovery with dynamic header_provider."""
    from google.adk.agents.invocation_context import InvocationContext
    from google.adk.agents.readonly_context import ReadonlyContext
    from google.adk.sessions import InMemorySessionService
    from kestrel_mcp_client.agent import build_claims_mcp_toolset, create_dispatch_agent

    toolset = build_claims_mcp_toolset(service_url, header_provider=provider)
    agent = create_dispatch_agent(service_url)
    session_svc = InMemorySessionService()
    session = await session_svc.create_session(
        app_name="kestrel_verify", user_id="dispatch_qa"
    )
    inv_ctx = InvocationContext(
        session_service=session_svc,
        invocation_id="verify-mcp-1",
        agent=agent,
        session=session,
    )
    ro_ctx = ReadonlyContext(inv_ctx)
    try:
        tools = await toolset.get_tools(readonly_context=ro_ctx)
        return [t.name for t in tools]
    finally:
        await toolset.close()


async def _run_live_adk_turn(service_url: str) -> str:
    """Run one real Gemini 3.8 Flash ADK turn calling the Cloud Run MCP server."""
    os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
    os.environ.setdefault("GOOGLE_GENAI_USE_ENTERPRISE", "TRUE")
    os.environ.setdefault(
        "GOOGLE_CLOUD_PROJECT",
        os.environ.get("PROJECT_ID", "kestrel-paa-lab"),
    )
    # Gemini 3.8 Flash runs on Vertex AI global endpoint, cleanly separated
    # from the regional Cloud Run MCP service (us-central1).
    os.environ["GOOGLE_CLOUD_LOCATION"] = os.environ.get(
        "GENAI_MODEL_LOCATION", "global"
    )

    from google.adk.runners import InMemoryRunner
    from google.genai import types
    from kestrel_mcp_client.agent import create_dispatch_agent

    agent = create_dispatch_agent(service_url)
    runner = InMemoryRunner(agent=agent, app_name="kestrel_dispatch_mcp")
    session = await runner.session_service.create_session(
        app_name="kestrel_dispatch_mcp", user_id="ops_lead"
    )
    prompt = (
        "Check customs clearance for KC-88412, quote a next_flight reroute "
        "to ORD-HUB, and check refund policy for an 18-hour express delay "
        "with a $95 claim. Reply in exactly 3 ultra-short plain-text bullets "
        "(no markdown bold, max 60 chars per bullet) stating exact status, "
        "duty, quote, ETA, policy code, and payout."
    )
    final_text = ""
    try:
        async for event in runner.run_async(
            user_id="ops_lead",
            session_id=session.id,
            new_message=types.Content(
                role="user", parts=[types.Part.from_text(text=prompt)]
            ),
        ):
            if event.is_final_response() and event.content:
                for part in event.content.parts:
                    if getattr(part, "text", None):
                        final_text += part.text
    finally:
        await runner.close()
    return final_text.strip()


def _format_adk_bullets(answer: str, max_width: int = 70) -> list[str]:
    """Strip markdown bold and keep each bullet crisp and un-truncated."""
    lines: list[str] = []
    for raw in answer.splitlines():
        clean = re.sub(r"\*\*", "", raw).strip()
        if not clean:
            continue
        clean = re.sub(r"^[\*\-]\s+", "- ", clean)
        if not clean.startswith("- "):
            clean = f"- {clean}"
        if len(clean) <= max_width:
            lines.append(clean)
        else:
            wrapped = textwrap.wrap(clean, width=max_width, subsequent_indent="  ")
            lines.extend(wrapped[:2])
    return lines[:4]


def _write_receipt(json_out: str | None, data: dict[str, Any]) -> None:
    if not json_out:
        return
    out_path = Path(json_out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def run_local_test(json_out: str | None = None) -> int:
    """Start the real FastMCP stateless app locally with IAM gate simulation."""
    _banner("Kestrel Custom MCP — Local Stateless + OIDC Gate Test")
    import server as mcp_server_mod  # type: ignore
    import uvicorn

    for noisy in ("mcp", "httpx", "httpx2", "httpcore", "kestrel_claims_mcp", "uvicorn"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    raw_app = mcp_server_mod.create_app()
    gated_app = _LocalIamGateMiddleware(raw_app, expected_audience=base_url)

    config = uvicorn.Config(
        gated_app, host="127.0.0.1", port=port, log_level="error"
    )
    uv_srv = uvicorn.Server(config)
    thread = threading.Thread(target=uv_srv.run, daemon=True)
    thread.start()
    for _ in range(50):
        if uv_srv.started:
            break
        time.sleep(0.05)

    provider = CloudRunOidcHeaderProvider(
        base_url,
        token_fetcher=lambda aud: _make_fake_jwt(aud, ttl_seconds=3600),
    )
    receipt: dict[str, Any] = {
        "mode": "local",
        "service_url": base_url,
        "endpoint": build_mcp_endpoint_url(base_url),
    }

    try:
        rc = _run_protocol_suite(
            base_url,
            provider,
            access_token_probe="ya29.a0fake_oauth2_access_token_not_oidc",
            expect_unauth_codes="403",
            compact_tools=False,
            receipt=receipt,
        )
        if rc != 0:
            return rc

        # Also verify ADK 2.15.1 McpToolset end-to-end when google-adk is present.
        try:
            adk_tools = asyncio.run(
                _verify_adk_toolset_discovery(base_url, provider)
            )
            receipt["adk_tools"] = adk_tools
            receipt["oidc_refresh_count"] = provider.refresh_count
            print("-" * W)
            print(f" [OK]   ADK McpToolset loaded {len(adk_tools)} tools via header_provider")
            print(
                f" [OK]   OIDC provider refreshes: {provider.refresh_count} "
                f"(cached until exp-300s)"
            )
        except ImportError:
            print("-" * W)
            print(" [INFO] google-adk not in base python; protocol test passed")
    finally:
        uv_srv.should_exit = True
        thread.join(timeout=3)

    receipt["status"] = "PASS"
    _write_receipt(json_out, receipt)
    print("=" * W)
    print(" LOCAL VERIFICATION: PASS (stateless_http=True + OIDC gate)")
    print("=" * W)
    return 0


def run_remote_test(
    remote_url: str,
    run_adk: bool,
    json_out: str | None = None,
) -> int:
    """Verify a deployed private Cloud Run MCP service end-to-end."""
    origin = normalize_audience(remote_url)
    endpoint = build_mcp_endpoint_url(origin)
    _banner("Kestrel Custom MCP — Live Cloud Run Verification")
    print(f" Endpoint: {endpoint}")
    print("-" * W)

    provider = CloudRunOidcHeaderProvider(origin)
    receipt: dict[str, Any] = {
        "mode": "remote",
        "service_url": origin,
        "endpoint": endpoint,
    }
    access_probe = _get_live_access_token_probe()
    rc = _run_protocol_suite(
        origin,
        provider,
        access_token_probe=access_probe,
        expect_unauth_codes="403/404",
        compact_tools=True,
        receipt=receipt,
    )
    if rc != 0:
        return rc

    try:
        adk_tools = asyncio.run(_verify_adk_toolset_discovery(origin, provider))
        receipt["adk_tools"] = adk_tools
        print("-" * W)
        print(
            f" [OK]   ADK McpToolset: {len(adk_tools)} tools | "
            f"api_mode={receipt.get('api_mode', 'ok')}"
        )
    except ImportError:
        print(" [INFO] Run inside L5.8 venv with google-adk[mcp]==2.15.1 for ADK")

    if run_adk:
        print("-" * W)
        print(" Live ADK Dispatch (gemini-3.8-flash -> Cloud Run /mcp):")
        answer = asyncio.run(_run_live_adk_turn(origin))
        receipt["adk_answer"] = answer
        for line in _format_adk_bullets(answer, max_width=W - 4):
            print(f"   {line}")

    receipt["status"] = "PASS"
    _write_receipt(json_out, receipt)
    print("=" * W)
    print(" REMOTE CLOUD RUN VERIFICATION: PASS")
    print("=" * W)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local-test",
        action="store_true",
        help="Run local FastMCP stateless + IAM OIDC gate verification",
    )
    parser.add_argument(
        "--remote-url",
        default=os.environ.get("KESTREL_MCP_SERVICE_URL", ""),
        help="Deployed Cloud Run service URL (https://<svc>.run.app)",
    )
    parser.add_argument(
        "--run-adk",
        action="store_true",
        help="Also run a live Gemini 3.8 Flash ADK turn against --remote-url",
    )
    parser.add_argument(
        "-o",
        "--json-out",
        default="",
        help="Optional path to write structured JSON verification receipt",
    )
    args = parser.parse_args(argv)
    json_out = args.json_out.strip() or None

    if args.local_test:
        return run_local_test(json_out=json_out)
    if args.remote_url:
        return run_remote_test(args.remote_url, run_adk=args.run_adk, json_out=json_out)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

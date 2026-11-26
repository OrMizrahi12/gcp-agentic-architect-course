#!/usr/bin/env python3
"""Kestrel Couriers MCP wire-level Host + Client tracer (zero-dependency stdlib).

Spawns REAL local MCP servers (stdio subprocess + 127.0.0.1 Streamable HTTP
server) and prints numbered, single-screen (<=76 chars/line) wire traces:
  --transport stdio      Full JSON-RPC 2.0 lifecycle + stderr isolation
  --transport http       Streamable HTTP (2026-07-28 stateless core + SSE)
  --transport auth-flow  401 -> RFC 9728 -> wrong-aud 403 -> valid-aud 200
  --transport all        Run all three live local traces ($0.00 cloud cost)
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from kestrel_http_server import (
    REQUIRED_SCOPE,
    pkce_s256_challenge,
    start_background_server,
)

HERE = Path(__file__).resolve().parent
STDIO_SERVER = HERE / "kestrel_stdio_server.py"
RULE = "=" * 76
DASH = "-" * 76


def _clip(line: str, limit: int = 76) -> str:
    """Guarantee terminal legibility at 22 pt (strictly <= 76 characters)."""
    return line if len(line) <= limit else line[: limit - 3] + "..."


def _http_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
) -> tuple[int, dict[str, str], str]:
    """Perform an HTTP request to 127.0.0.1 without raising on 4xx."""
    data = (
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
        if payload is not None
        else None
    )
    req_headers = dict(headers or {})
    if data is not None and "Content-Type" not in req_headers:
        req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, hdrs, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        hdrs = {k.lower(): v for k, v in exc.headers.items()}
        body_text = exc.read().decode("utf-8")
        exc.close()
        return exc.code, hdrs, body_text


def trace_stdio() -> list[str]:
    """Spawn real kestrel_stdio_server.py and trace JSON-RPC frames live."""
    env = dict(os.environ)
    env["KESTREL_LOCAL_ENV"] = "dev-workstation"
    proc = subprocess.Popen(
        [sys.executable, str(STDIO_SERVER)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert proc.stdin and proc.stdout and proc.stderr

    def rpc(msg: dict[str, Any], expect_reply: bool = True) -> dict[str, Any] | None:
        proc.stdin.write(json.dumps(msg, separators=(",", ":")) + "\n")
        proc.stdin.flush()
        if not expect_reply:
            return None
        raw_reply = proc.stdout.readline()
        return json.loads(raw_reply)

    try:
        init_res = rpc(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "kestrel-host-client", "version": "1.0"},
                },
            }
        )
        rpc(
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            expect_reply=False,
        )
        list_res = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        call_res = rpc(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "lookup_parcel",
                    "arguments": {"tracking_id": "KC-88412"},
                },
            }
        )
        disc_res = rpc(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "server/discover",
                "params": {
                    "_meta": {
                        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                        "io.modelcontextprotocol/clientCapabilities": {},
                    }
                },
            }
        )
        proc.stdin.close()
        stderr_lines = [l for l in proc.stderr.read().splitlines() if l.strip()]
        proc.stdout.close()
        proc.stderr.close()
        proc.wait(timeout=5)
    finally:
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream and not stream.closed:
                stream.close()
        if proc.poll() is None:
            proc.kill()

    assert init_res and list_res and call_res and disc_res
    caps = list(init_res["result"]["capabilities"].keys())
    tool_def = list_res["result"]["tools"][0]
    tool_name = tool_def["name"]
    req_fields = tool_def["inputSchema"]["required"]
    call_body = call_res["result"]
    sc = call_body["structuredContent"]
    supported = disc_res["result"]["supportedVersions"]

    lines = [
        RULE,
        "KESTREL MCP WIRE TRACE: stdio (Local Subprocess, stdin/stdout + stderr)",
        RULE,
        "Host: Kestrel Dispatch (ADK/IDE) -> Client #1 (1:1) -> stdio Server",
        "Auth: Local OS env (KESTREL_LOCAL_ENV=dev-workstation), no HTTP OAuth",
        DASH,
        '[1] Client -> Server (stdin)  id=1 method="initialize" (2025-11-25)',
        f"    Server -> Client (stdout) capabilities={caps}",
        '[2] Client -> Server (stdin)  method="notifications/initialized" (none)',
        '[3] Client -> Server (stdin)  id=2 method="tools/list"',
        f'    Server -> Client (stdout) tool="{tool_name}" req={req_fields}',
        '[4] Client -> Server (stdin)  id=3 method="tools/call"',
        '    params={"name":"lookup_parcel","arguments":{"tracking_id":"KC-88412"}}',
        f"[5] Server -> Client -> Host  id=3 result: isError={str(call_body['isError']).lower()}",
        f"    content : Parcel {sc['tracking_id']}: {sc['status']} ({sc['hub']})",
        f"    struct  : status={sc['status']} eta={sc['eta_utc']}",
        DASH,
        f"[stderr] {len(stderr_lines)} diag lines isolated on stderr (0 noise on stdout)",
        f"[2026-07-28] server/discover -> versions={supported}",
        "Rule: Never log debug text to stdout; stdout carries JSON-RPC only.",
    ]
    return [_clip(line) for line in lines]


def trace_http() -> list[str]:
    """Spawn real Streamable HTTP server on 127.0.0.1 and trace 2026-07-28 RPC."""
    srv, _thread = start_background_server(require_auth=False)
    try:
        mcp_url = srv.canonical_resource
        common_hdrs = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2026-07-28",
        }
        meta = {
            "io.modelcontextprotocol/protocolVersion": "2026-07-28",
            "io.modelcontextprotocol/clientCapabilities": {},
        }
        s1, h1, b1 = _http_request(
            mcp_url,
            method="POST",
            headers=common_hdrs,
            payload={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "server/discover",
                "params": {"_meta": meta},
            },
        )
        s2, h2, b2 = _http_request(
            mcp_url,
            method="POST",
            headers=common_hdrs,
            payload={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list",
                "params": {"_meta": meta},
            },
        )
        s3, h3, b3 = _http_request(
            mcp_url,
            method="POST",
            headers=common_hdrs,
            payload={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "lookup_parcel",
                    "arguments": {"tracking_id": "KC-88412"},
                    "_meta": meta,
                },
            },
        )
        s4, h4, b4 = _http_request(
            mcp_url,
            method="POST",
            headers={**common_hdrs, "X-Kestrel-Response-Mode": "sse"},
            payload={
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "lookup_parcel",
                    "arguments": {"tracking_id": "KC-88412"},
                    "_meta": meta,
                },
            },
        )
        disc = json.loads(b1)["result"]
        tools = [t["name"] for t in json.loads(b2)["result"]["tools"]]
        call_j = json.loads(b3)["result"]
        sc = call_j["structuredContent"]
        sess_hdr = h3.get("mcp-session-id", "<NONE>")
        sse_first = b4.splitlines()[0] if b4 else ""
        accel = h4.get("x-accel-buffering", "")
    finally:
        srv.shutdown()
        srv.server_close()

    lines = [
        RULE,
        "KESTREL MCP WIRE TRACE: Streamable HTTP (2026-07-28 Stateless Core)",
        RULE,
        f"Endpoint: POST {mcp_url} (single endpoint)",
        "Headers : MCP-Protocol-Version: 2026-07-28 | Accept: json, event-stream",
        f"Session : MCP-Session-Id={sess_hdr} (stateless_http=True -> Cloud Run)",
        DASH,
        '[1] POST /mcp  id=1 method="server/discover" (no initialize handshake)',
        f"    HTTP {s1} {h1.get('content-type')}  versions={disc['supportedVersions']}",
        '[2] POST /mcp  id=2 method="tools/list" (Host -> Client #2 -> Server)',
        f"    HTTP {s2} {h2.get('content-type')}  tools={tools}",
        '[3] POST /mcp  id=3 method="tools/call" lookup_parcel("KC-88412")',
        f"    HTTP {s3} isError={str(call_j['isError']).lower()} status={sc['status']} mode={sc['transport_mode']}",
        '[4] POST /mcp  id=4 method="tools/call" (optional SSE response mode)',
        f"    HTTP {s4} {h4.get('content-type')} X-Accel-Buffering: {accel} | {sse_first}",
        DASH,
        "Transport comparison (Exam 3.3):",
        "  stdio           | Local subprocess | OS env auth  | Single-user dev",
        "  Streamable HTTP | POST /mcp (2026) | OAuth 2.1/IAM| Stateless Cloud",
        "  HTTP+SSE (old)  | /sse + /messages | DEPRECATED   | Breaks scale-out",
    ]
    return [_clip(line) for line in lines]


def trace_auth_flow() -> list[str]:
    """Run real 401 -> RFC 9728 -> wrong-aud 403 -> valid-aud 200 handshake."""
    srv, _thread = start_background_server(require_auth=True)
    try:
        mcp_url = srv.canonical_resource
        base_hdrs = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2026-07-28",
        }
        rpc_call = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "lookup_parcel",
                "arguments": {"tracking_id": "KC-88412"},
                "_meta": {
                    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                    "io.modelcontextprotocol/clientCapabilities": {},
                },
            },
        }

        # Step 1: Unauthenticated POST /mcp -> 401 + WWW-Authenticate RFC 9728
        s1, h1, _b1 = _http_request(
            mcp_url, method="POST", headers=base_hdrs, payload=rpc_call
        )
        www_auth = h1.get("www-authenticate", "")
        meta_url = srv.metadata_url

        # Step 2: GET /.well-known/oauth-protected-resource (RFC 9728)
        s2, _h2, b2 = _http_request(meta_url, method="GET")
        prm = json.loads(b2)
        as_url = prm["authorization_servers"][0]
        resource_uri = prm["resource"]

        # Step 3: Token minted for ANOTHER server -> wrong audience -> 403
        wrong_aud = "https://billing-mcp.kestrel.internal"
        wrong_tok = srv.issue_demo_token(audience=wrong_aud, scope=REQUIRED_SCOPE)
        s3, _h3, b3 = _http_request(
            mcp_url,
            method="POST",
            headers={**base_hdrs, "Authorization": f"Bearer {wrong_tok}"},
            payload=rpc_call,
        )
        err3 = json.loads(b3)["error"]

        # Step 4: PKCE S256 + RFC 8707 resource-bound token -> 200 OK
        verifier = secrets.token_urlsafe(32)
        challenge = pkce_s256_challenge(verifier)
        _st, _ht, bt = _http_request(
            f"{as_url}/token",
            method="POST",
            payload={
                "code_verifier": verifier,
                "code_challenge": challenge,
                "resource": resource_uri,
                "scope": REQUIRED_SCOPE,
            },
        )
        good_tok = json.loads(bt)["access_token"]
        s4, _h4, b4 = _http_request(
            mcp_url,
            method="POST",
            headers={**base_hdrs, "Authorization": f"Bearer {good_tok}"},
            payload=rpc_call,
        )
        res4 = json.loads(b4)["result"]
        sc4 = res4["structuredContent"]
    finally:
        srv.shutdown()
        srv.server_close()

    short_www = www_auth.split(",", 1)[0].replace(f"{srv.origin}/.well-known/", ".../")
    lines = [
        RULE,
        "KESTREL MCP WIRE TRACE: OAuth 2.1 + RFC 9728 + RFC 8707 Auth Handshake",
        RULE,
        f"Resource Server : {mcp_url} (validates tokens)",
        f"Auth Server (AS): {as_url} (PKCE S256 + RFC 8707)",
        DASH,
        "[1] Unauthenticated POST /mcp (no Bearer token)",
        f"    -> HTTP {s1} Unauthorized",
        f"    -> WWW-Auth: {short_www}",
        "[2] GET /.well-known/oauth-protected-resource (RFC 9728 discovery)",
        f"    -> HTTP {s2} resource=.../mcp  scopes={prm['scopes_supported']}",
        f'[3] Wrong-audience JWT (aud="{wrong_aud}")',
        f'    -> HTTP {s3} Forbidden (error="{err3}")',
        "    -> Cross-server token replay blocked (RFC 8707 aud check)",
        "[4] PKCE S256 + RFC 8707 token (aud=.../mcp, scope=parcels:read)",
        f"    -> HTTP {s4} OK  KC-88412={sc4['status']}  isError={str(res4['isError']).lower()}",
        f"    -> Downstream: {sc4['downstream_auth']} (passthrough={str(sc4['downstream_token_passthrough']).lower()})",
        DASH,
        "Rule: Validate aud/iss/exp; NEVER pass inbound tokens to downstream APIs.",
        "GCP : Managed MCP uses IAM roles/mcp.toolUser + OIDC/ADC for S2S.",
    ]
    return [_clip(line) for line in lines]


def run_trace(transport: str) -> list[str]:
    """Run selected trace mode and return output lines."""
    if transport == "stdio":
        return trace_stdio()
    if transport == "http":
        return trace_http()
    if transport == "auth-flow":
        return trace_auth_flow()
    if transport == "all":
        out: list[str] = []
        out.extend(trace_stdio())
        out.append("")
        out.extend(trace_http())
        out.append("")
        out.extend(trace_auth_flow())
        out.append("")
        out.append(RULE)
        out.append("ALL 3 LOCAL WIRE TRACES PASSED ($0.00 cloud cost, 127.0.0.1 stdlib)")
        out.append(RULE)
        return [_clip(line) for line in out]
    raise ValueError(f"Unsupported transport: {transport}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--transport",
        choices=["stdio", "http", "auth-flow", "all"],
        default="all",
        help="Select which MCP wire trace to run live locally",
    )
    args = parser.parse_args(argv)
    for line in run_trace(args.transport):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

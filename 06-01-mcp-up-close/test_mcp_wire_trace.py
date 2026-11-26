#!/usr/bin/env python3
"""Unit tests for Lesson 6.1 local Kestrel MCP wire tracer & servers (stdlib).

Verifies:
  1. Real stdio subprocess JSON-RPC 2.0 lifecycle + stderr isolation + stdout trap
  2. Real 127.0.0.1 Streamable HTTP stateless RPC (JSON + SSE + 400/403 guards)
  3. Real 127.0.0.1 OAuth 2.1 + RFC 9728 + RFC 8707 auth (401 -> 403 -> 200)
  4. CLI wire tracer (--transport stdio|http|auth-flow|all) <=76 char width
  5. Exam card line width (<=76), cleanup.sh syntax, zero forbidden domain/leaks
"""

from __future__ import annotations

import json
import py_compile
import secrets
import subprocess
import sys
import unittest
from pathlib import Path

from kestrel_http_server import (
    REQUIRED_SCOPE,
    pkce_s256_challenge,
    start_background_server,
)
from trace_mcp_wire import STDIO_SERVER, _http_request, run_trace

LAB_DIR = Path(__file__).resolve().parent


class TestStdioMcpServer(unittest.TestCase):
    """Real subprocess stdio transport tests."""

    def test_full_jsonrpc_lifecycle_and_stderr_isolation(self) -> None:
        proc = subprocess.Popen(
            [sys.executable, str(STDIO_SERVER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert proc.stdin and proc.stdout and proc.stderr
        try:
            requests = [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25", "capabilities": {}},
                },
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "lookup_parcel",
                        "arguments": {"tracking_id": "KC-88412"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "lookup_parcel",
                        "arguments": {"tracking_id": "BAD-ID"},
                    },
                },
                {"jsonrpc": "2.0", "id": 5, "method": "server/discover"},
            ]
            for req in requests:
                proc.stdin.write(json.dumps(req) + "\n")
            proc.stdin.flush()
            proc.stdin.close()

            stdout_lines = [l for l in proc.stdout.read().splitlines() if l.strip()]
            stderr_lines = [l for l in proc.stderr.read().splitlines() if l.strip()]
            proc.stdout.close()
            proc.stderr.close()
            rc = proc.wait(timeout=5)
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream and not stream.closed:
                    stream.close()
            if proc.poll() is None:
                proc.kill()

        self.assertEqual(rc, 0)
        # 5 requests + 1 notification -> exactly 5 valid JSON-RPC stdout frames
        self.assertEqual(len(stdout_lines), 5)
        frames = [json.loads(line) for line in stdout_lines]
        self.assertEqual([f["id"] for f in frames], [1, 2, 3, 4, 5])

        # Verify capabilities, tool schema, valid parcel, invalid parcel, discover
        self.assertIn("tools", frames[0]["result"]["capabilities"])
        self.assertIn("resources", frames[0]["result"]["capabilities"])
        self.assertIn("prompts", frames[0]["result"]["capabilities"])
        self.assertEqual(frames[1]["result"]["tools"][0]["name"], "lookup_parcel")
        self.assertFalse(frames[2]["result"]["isError"])
        self.assertEqual(
            frames[2]["result"]["structuredContent"]["status"], "IN_TRANSIT"
        )
        self.assertTrue(frames[3]["result"]["isError"])
        self.assertIn("2026-07-28", frames[4]["result"]["supportedVersions"])
        # Diagnostics stayed strictly on stderr
        self.assertGreaterEqual(len(stderr_lines), 4)

    def test_corrupt_stdout_trap_breaks_json_parser(self) -> None:
        proc = subprocess.Popen(
            [sys.executable, str(STDIO_SERVER), "--corrupt-stdout-demo"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert proc.stdin and proc.stdout and proc.stderr
        try:
            proc.stdin.close()
            first_line = proc.stdout.readline()
            proc.stdout.close()
            proc.stderr.close()
            proc.wait(timeout=5)
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream and not stream.closed:
                    stream.close()
        with self.assertRaises(json.JSONDecodeError):
            json.loads(first_line)


class TestStreamableHttpAndAuth(unittest.TestCase):
    """Real 127.0.0.1 Streamable HTTP + OAuth 2.1/RFC 9728/RFC 8707 tests."""

    def test_stateless_streamable_http_and_guards(self) -> None:
        srv, _t = start_background_server(require_auth=False)
        try:
            url = srv.canonical_resource
            hdrs = {
                "Accept": "application/json, text/event-stream",
                "MCP-Protocol-Version": "2026-07-28",
            }
            # 1. Stateless tools/call -> 200 JSON, NO MCP-Session-Id header
            s, h, b = _http_request(
                url,
                method="POST",
                headers=hdrs,
                payload={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "lookup_parcel",
                        "arguments": {"tracking_id": "KC-88412"},
                    },
                },
            )
            self.assertEqual(s, 200)
            self.assertNotIn("mcp-session-id", h)
            data = json.loads(b)
            self.assertFalse(data["result"]["isError"])
            self.assertEqual(
                data["result"]["structuredContent"]["transport_mode"],
                "stateless_http",
            )

            # 2. Optional SSE streaming response on single POST /mcp endpoint
            s_sse, h_sse, b_sse = _http_request(
                url,
                method="POST",
                headers={**hdrs, "X-Kestrel-Response-Mode": "sse"},
                payload={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            )
            self.assertEqual(s_sse, 200)
            self.assertEqual(h_sse.get("content-type"), "text/event-stream")
            self.assertEqual(h_sse.get("x-accel-buffering"), "no")
            self.assertIn("event: message", b_sse)

            # 3. Legacy GET /mcp rejected (405) under 2026-07-28 stateless core
            s_get, _, _ = _http_request(url, method="GET")
            self.assertEqual(s_get, 405)

            # 4. Unsupported protocol version -> 400 + -32022
            s_ver, _, b_ver = _http_request(
                url,
                method="POST",
                headers={**hdrs, "MCP-Protocol-Version": "1999-01-01"},
                payload={"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            )
            self.assertEqual(s_ver, 400)
            self.assertEqual(json.loads(b_ver)["error"]["code"], -32022)

            # 5. Cross-origin Origin header -> 403 DNS rebinding guard
            s_org, _, _ = _http_request(
                url,
                method="POST",
                headers={**hdrs, "Origin": "https://evil.example"},
                payload={"jsonrpc": "2.0", "id": 4, "method": "tools/list"},
            )
            self.assertEqual(s_org, 403)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_oauth21_rfc9728_rfc8707_handshake(self) -> None:
        srv, _t = start_background_server(require_auth=True)
        try:
            url = srv.canonical_resource
            hdrs = {
                "Accept": "application/json, text/event-stream",
                "MCP-Protocol-Version": "2026-07-28",
            }
            call_body = {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "lookup_parcel",
                    "arguments": {"tracking_id": "KC-88412"},
                },
            }

            # 1. Missing token -> 401 + WWW-Authenticate resource_metadata
            s1, h1, _ = _http_request(
                url, method="POST", headers=hdrs, payload=call_body
            )
            self.assertEqual(s1, 401)
            self.assertIn("resource_metadata=", h1.get("www-authenticate", ""))

            # 2. RFC 9728 Protected Resource Metadata discovery
            s2, _, b2 = _http_request(srv.metadata_url, method="GET")
            self.assertEqual(s2, 200)
            prm = json.loads(b2)
            self.assertEqual(prm["resource"], url)
            self.assertEqual(prm["authorization_servers"], [srv.auth_issuer])

            # 3. Wrong audience -> 403 invalid_audience
            wrong_tok = srv.issue_demo_token(
                audience="https://billing-mcp.kestrel.internal",
                scope=REQUIRED_SCOPE,
            )
            s3, _, b3 = _http_request(
                url,
                method="POST",
                headers={**hdrs, "Authorization": f"Bearer {wrong_tok}"},
                payload=call_body,
            )
            self.assertEqual(s3, 403)
            self.assertEqual(json.loads(b3)["error"], "invalid_audience")

            # 4. Insufficient scope -> 403 insufficient_scope
            low_scope_tok = srv.issue_demo_token(
                audience=url, scope="profile:read"
            )
            s4, h4, b4 = _http_request(
                url,
                method="POST",
                headers={**hdrs, "Authorization": f"Bearer {low_scope_tok}"},
                payload=call_body,
            )
            self.assertEqual(s4, 403)
            self.assertEqual(json.loads(b4)["error"], "insufficient_scope")
            self.assertIn("insufficient_scope", h4.get("www-authenticate", ""))

            # 5. Valid PKCE S256 + RFC 8707 audience-bound token -> 200 OK
            verifier = secrets.token_urlsafe(24)
            s_tok, _, b_tok = _http_request(
                f"{srv.auth_issuer}/token",
                method="POST",
                payload={
                    "code_verifier": verifier,
                    "code_challenge": pkce_s256_challenge(verifier),
                    "resource": url,
                    "scope": REQUIRED_SCOPE,
                },
            )
            self.assertEqual(s_tok, 200)
            good_tok = json.loads(b_tok)["access_token"]

            s5, _, b5 = _http_request(
                url,
                method="POST",
                headers={**hdrs, "Authorization": f"Bearer {good_tok}"},
                payload=call_body,
            )
            self.assertEqual(s5, 200)
            sc = json.loads(b5)["result"]["structuredContent"]
            self.assertEqual(sc["validated_aud"], url)
            self.assertFalse(sc["downstream_token_passthrough"])
            self.assertEqual(sc["downstream_auth"], "server_scoped_credential")
        finally:
            srv.shutdown()
            srv.server_close()


class TestCliLayoutAndAssets(unittest.TestCase):
    """Terminal width (<=76 chars), syntax, card width, and hygiene checks."""

    def test_wire_tracer_modes_width_and_height(self) -> None:
        for mode in ("stdio", "http", "auth-flow"):
            lines = run_trace(mode)
            max_len = max(len(l) for l in lines)
            self.assertLessEqual(
                max_len, 76, f"{mode} exceeded 76 chars (max={max_len})"
            )
            self.assertLessEqual(
                len(lines), 24, f"{mode} exceeded 24 lines (got {len(lines)})"
            )
        all_lines = run_trace("all")
        self.assertLessEqual(max(len(l) for l in all_lines), 76)
        self.assertIn("ALL 3 LOCAL WIRE TRACES PASSED", "\n".join(all_lines))

    def test_python_compile_card_width_cleanup_and_hygiene(self) -> None:
        for py_file in LAB_DIR.glob("*.py"):
            py_compile.compile(str(py_file), doraise=True)

        card = LAB_DIR / "mcp-architecture-transports-auth-card.md"
        card_lines = card.read_text(encoding="utf-8").splitlines()
        max_card = max(len(l) for l in card_lines)
        self.assertLessEqual(max_card, 76, f"Card line > 76 chars: {max_card}")

        cleanup = LAB_DIR / "cleanup.sh"
        res = subprocess.run(
            ["bash", "-n", str(cleanup)], capture_output=True, text=True
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        # Zero forbidden domain across all files in lab dir
        forbidden = "kestrel" + "couriers" + ".com"
        for f in LAB_DIR.iterdir():
            if f.is_file():
                text = f.read_text(encoding="utf-8")
                self.assertNotIn(forbidden, text.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)

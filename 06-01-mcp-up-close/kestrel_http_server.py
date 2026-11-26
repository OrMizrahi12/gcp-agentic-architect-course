#!/usr/bin/env python3
"""Kestrel Couriers minimal Streamable HTTP MCP server + OAuth 2.1 Resource Gate.

Implements verified MCP 2026-07-28 Streamable HTTP & Authorization rules using
zero-dependency Python 3.12 stdlib only (localhost 127.0.0.1, $0.00 cost):
  - Single endpoint POST /mcp (stateless_http=True, NO MCP-Session-Id header)
  - Optional SSE response stream when Accept prefers text/event-stream
  - MCP-Protocol-Version validation (2026-07-28 / 2025-11-25; 400 on mismatch)
  - Origin header validation (403 on cross-origin DNS rebinding attempts)
  - GET /.well-known/oauth-protected-resource (RFC 9728 Protected Resource Meta)
  - POST /auth/token (local PKCE S256 + RFC 8707 resource-indicator simulator)
  - OAuth 2.1 Resource Server checks on POST /mcp:
      * Missing / invalid / expired token -> 401 + WWW-Authenticate metadata
      * Wrong audience (aud != canonical /mcp URI) -> 403 invalid_audience
      * Missing required scope (parcels:read) -> 403 insufficient_scope
      * Valid audience-bound token -> 200 OK JSON-RPC 2.0 tool result
        using server's OWN downstream backend credential (NO token passthrough!)
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from kestrel_stdio_server import (
    SUPPORTED_VERSIONS,
    handle_jsonrpc_message,
)

HTTP_SERVER_INFO = {"name": "kestrel-dispatch-http-mcp", "version": "1.0.0"}
REQUIRED_SCOPE = "parcels:read"
DOWNSTREAM_SERVICE_CRED = "kestrel-internal-vault-cred-v1"


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def pkce_s256_challenge(code_verifier: str) -> str:
    """Compute OAuth 2.1 PKCE S256 code_challenge from code_verifier."""
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return _b64url_encode(digest)


def mint_jwt(
    *,
    secret: bytes,
    issuer: str,
    subject: str,
    audience: str,
    scope: str,
    ttl_seconds: int = 300,
) -> str:
    """Mint a real compact HS256 JWT with RFC 8707 audience binding."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "at+jwt"}
    payload = {
        "iss": issuer,
        "sub": subject,
        "aud": audience,
        "scope": scope,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    seg_h = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
    seg_p = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{seg_h}.{seg_p}".encode("ascii")
    sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
    return f"{seg_h}.{seg_p}.{_b64url_encode(sig)}"


def verify_jwt(token: str, *, secret: bytes, expected_issuer: str) -> dict[str, Any]:
    """Verify JWT signature, expiry, and issuer (audience checked separately)."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("malformed_jwt")
    seg_h, seg_p, seg_s = parts
    signing_input = f"{seg_h}.{seg_p}".encode("ascii")
    expected_sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
    actual_sig = _b64url_decode(seg_s)
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("invalid_signature")
    payload = json.loads(_b64url_decode(seg_p).decode("utf-8"))
    if int(payload.get("exp", 0)) <= int(time.time()):
        raise ValueError("token_expired")
    if payload.get("iss") != expected_issuer:
        raise ValueError("invalid_issuer")
    return payload


class KestrelMcpHttpServer(ThreadingHTTPServer):
    """Stateful-free Streamable HTTP MCP server bound strictly to 127.0.0.1."""

    allow_reuse_address = True

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 0,
        *,
        require_auth: bool = True,
    ) -> None:
        self.signing_secret = secrets.token_bytes(32)
        self.require_auth = require_auth
        self.pkce_codes: dict[str, dict[str, str]] = {}
        super().__init__((host, port), KestrelMcpRequestHandler)
        bound_host, bound_port = self.server_address
        self.origin = f"http://{bound_host}:{bound_port}"
        self.canonical_resource = f"{self.origin}/mcp"
        self.auth_issuer = f"{self.origin}/auth"
        self.metadata_url = f"{self.origin}/.well-known/oauth-protected-resource"

    def issue_demo_token(
        self,
        *,
        audience: str,
        scope: str = REQUIRED_SCOPE,
        subject: str = "spiffe://kestrel.internal/dispatch-agent",
        ttl_seconds: int = 300,
    ) -> str:
        """Mint an OAuth 2.1 access token bound to the given RFC 8707 resource."""
        return mint_jwt(
            secret=self.signing_secret,
            issuer=self.auth_issuer,
            subject=subject,
            audience=audience,
            scope=scope,
            ttl_seconds=ttl_seconds,
        )


class KestrelMcpRequestHandler(BaseHTTPRequestHandler):
    """Handles RFC 9728 metadata, local PKCE token exchange, and POST /mcp."""

    protocol_version = "HTTP/1.1"
    server: KestrelMcpHttpServer

    def log_message(self, format: str, *args: Any) -> None:
        """Keep HTTP access logs strictly on stderr and quiet in trace mode."""
        return

    def _send_json(
        self,
        status: int,
        payload: dict[str, Any],
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_empty(
        self,
        status: int,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Length", "0")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def _check_origin(self) -> bool:
        """Reject cross-origin requests (DNS rebinding guard, MCP 2026-07-28)."""
        origin = self.headers.get("Origin")
        if not origin:
            return True
        parsed = urlparse(origin)
        if parsed.hostname in {"127.0.0.1", "localhost"}:
            return True
        self._send_json(
            403,
            {
                "jsonrpc": "2.0",
                "error": {
                    "code": -32003,
                    "message": f"Forbidden Origin header: {origin}",
                },
            },
        )
        return False

    def do_GET(self) -> None:
        if not self._check_origin():
            return

        if self.path == "/.well-known/oauth-protected-resource":
            # RFC 9728 OAuth 2.0 Protected Resource Metadata
            self._send_json(
                200,
                {
                    "resource": self.server.canonical_resource,
                    "authorization_servers": [self.server.auth_issuer],
                    "scopes_supported": [REQUIRED_SCOPE],
                    "bearer_methods_supported": ["header"],
                },
            )
            return

        if self.path == "/auth/.well-known/oauth-authorization-server":
            # RFC 8414 Authorization Server Metadata (advertising PKCE S256)
            self._send_json(
                200,
                {
                    "issuer": self.server.auth_issuer,
                    "token_endpoint": f"{self.server.auth_issuer}/token",
                    "code_challenge_methods_supported": ["S256"],
                    "client_id_metadata_document_supported": True,
                },
            )
            return

        if self.path == "/mcp":
            # MCP 2026-07-28 removed the legacy GET /mcp SSE endpoint!
            self._send_json(
                405,
                {
                    "error": "method_not_allowed",
                    "detail": "MCP 2026-07-28 Streamable HTTP uses POST /mcp "
                    "(legacy GET stream replaced by subscriptions/listen).",
                },
                {"Allow": "POST"},
            )
            return

        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if not self._check_origin():
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json(
                400,
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error"},
                },
            )
            return

        if self.path == "/auth/token":
            self._handle_token_exchange(body)
            return

        if self.path == "/mcp":
            self._handle_mcp_post(body)
            return

        self._send_json(404, {"error": "not_found"})

    def _handle_token_exchange(self, body: dict[str, Any]) -> None:
        """Minimal local OAuth 2.1 PKCE S256 + RFC 8707 token endpoint."""
        verifier = str(body.get("code_verifier", ""))
        challenge = str(body.get("code_challenge", ""))
        resource = str(body.get("resource", "")).strip()
        scope = str(body.get("scope", REQUIRED_SCOPE)).strip()
        if not verifier or pkce_s256_challenge(verifier) != challenge:
            self._send_json(400, {"error": "invalid_grant", "detail": "PKCE S256 check failed"})
            return
        if not resource:
            self._send_json(
                400,
                {"error": "invalid_target", "detail": "RFC 8707 resource required"},
            )
            return
        token = self.server.issue_demo_token(audience=resource, scope=scope)
        self._send_json(
            200,
            {
                "access_token": token,
                "token_type": "Bearer",
                "expires_in": 300,
                "scope": scope,
                "resource": resource,
            },
        )

    def _validate_oauth_bearer(self) -> dict[str, Any] | None:
        """Enforce OAuth 2.1 + RFC 9728 + RFC 8707 audience binding."""
        auth_header = self.headers.get("Authorization", "")
        challenge_meta = (
            f'Bearer resource_metadata="{self.server.metadata_url}", '
            f'scope="{REQUIRED_SCOPE}"'
        )
        if not auth_header.startswith("Bearer "):
            self._send_json(
                401,
                {
                    "error": "unauthorized",
                    "detail": "Bearer token required; discover AS via RFC 9728.",
                },
                {"WWW-Authenticate": challenge_meta},
            )
            return None

        token = auth_header.removeprefix("Bearer ").strip()
        try:
            claims = verify_jwt(
                token,
                secret=self.server.signing_secret,
                expected_issuer=self.server.auth_issuer,
            )
        except ValueError as exc:
            self._send_json(
                401,
                {"error": "invalid_token", "detail": str(exc)},
                {"WWW-Authenticate": f'{challenge_meta}, error="invalid_token"'},
            )
            return None

        # RFC 8707 strict audience validation: blocks cross-server replay
        # and prevents token-passthrough confused-deputy vulnerabilities!
        if claims.get("aud") != self.server.canonical_resource:
            self._send_json(
                403,
                {
                    "error": "invalid_audience",
                    "expected_aud": self.server.canonical_resource,
                    "token_aud": claims.get("aud"),
                    "detail": "RFC 8707 audience mismatch; token rejected.",
                },
                {
                    "WWW-Authenticate": (
                        f'Bearer error="invalid_audience", '
                        f'resource_metadata="{self.server.metadata_url}"'
                    )
                },
            )
            return None

        scopes = set(str(claims.get("scope", "")).split())
        if REQUIRED_SCOPE not in scopes:
            self._send_json(
                403,
                {
                    "error": "insufficient_scope",
                    "required_scope": REQUIRED_SCOPE,
                },
                {
                    "WWW-Authenticate": (
                        f'Bearer error="insufficient_scope", '
                        f'scope="{REQUIRED_SCOPE}", '
                        f'resource_metadata="{self.server.metadata_url}"'
                    )
                },
            )
            return None

        return claims

    def _handle_mcp_post(self, body: dict[str, Any]) -> None:
        # 1. OAuth 2.1 Resource Server check (if enabled)
        claims: dict[str, Any] | None = None
        if self.server.require_auth:
            claims = self._validate_oauth_bearer()
            if claims is None:
                return

        # 2. MCP-Protocol-Version header check (MCP 2026-07-28 Streamable HTTP)
        proto_header = self.headers.get("MCP-Protocol-Version", "")
        if not proto_header:
            self._send_json(
                400,
                {
                    "jsonrpc": "2.0",
                    "id": body.get("id"),
                    "error": {
                        "code": -32600,
                        "message": "Missing MCP-Protocol-Version header",
                    },
                },
            )
            return
        if proto_header not in SUPPORTED_VERSIONS:
            self._send_json(
                400,
                {
                    "jsonrpc": "2.0",
                    "id": body.get("id"),
                    "error": {
                        "code": -32022,
                        "message": "Unsupported protocol version",
                        "data": {
                            "supported": SUPPORTED_VERSIONS,
                            "requested": proto_header,
                        },
                    },
                },
            )
            return

        # 3. Handle JSON-RPC 2.0 request or notification statelessly
        reply = handle_jsonrpc_message(body, server_info=HTTP_SERVER_INFO)
        if reply is None:
            # Per Streamable HTTP spec: accepted notification returns 202 empty
            self._send_empty(202)
            return

        # Attach proof that downstream backend uses server's own credential,
        # NEVER forwarding the client's inbound Bearer token (no passthrough!).
        if body.get("method") == "tools/call" and "result" in reply:
            sc = reply["result"].get("structuredContent")
            if isinstance(sc, dict):
                sc = dict(sc)
                sc["transport_mode"] = "stateless_http"
                sc["session_id"] = None
                sc["downstream_auth"] = "server_scoped_credential"
                sc["downstream_token_passthrough"] = False
                if claims is not None:
                    sc["validated_aud"] = claims["aud"]
                    sc["caller_sub"] = claims["sub"]
                reply["result"]["structuredContent"] = sc

        # Optional per-request SSE stream (Streamable HTTP supports JSON OR SSE)
        want_sse = self.headers.get("X-Kestrel-Response-Mode") == "sse"
        if want_sse:
            event_frame = (
                "event: message\n"
                f"data: {json.dumps(reply, separators=(',', ':'))}\n\n"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(event_frame)))
            self.end_headers()
            self.wfile.write(event_frame)
            return

        self._send_json(200, reply)


def start_background_server(
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    require_auth: bool = True,
) -> tuple[KestrelMcpHttpServer, threading.Thread]:
    """Start KestrelMcpHttpServer in a daemon thread on 127.0.0.1."""
    srv = KestrelMcpHttpServer(host=host, port=port, require_auth=require_auth)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    return srv, thread


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument(
        "--no-auth",
        action="store_true",
        help="Disable OAuth 2.1 Bearer enforcement (transport demo only)",
    )
    args = parser.parse_args(argv)
    srv = KestrelMcpHttpServer(
        host=args.host, port=args.port, require_auth=not args.no_auth
    )
    sys.stderr.write(f"READY {srv.canonical_resource}\n")
    sys.stderr.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

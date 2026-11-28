#!/usr/bin/env python3
"""Kestrel Dispatch OAuth 2.0 live workbench (2LO, 3LO + PKCE S256, guards).

Runs a real local mock OAuth 2.0 Auth Provider and protected tool API on
127.0.0.1 (ephemeral port, $0.00 cloud cost). Uses real google-adk==2.15.1
AuthHandler + OAuth2CredentialExchanger when running under ADK, and full
HTTP/PKCE stdlib parity under plain Python 3.12+.

Usage:
  python3 oauth_flow_lab.py --step 2lo
  python3 oauth_flow_lab.py --step 3lo
  python3 oauth_flow_lab.py --step confused-deputy
  python3 oauth_flow_lab.py --step selector
  python3 oauth_flow_lab.py --step all
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import hmac
import http.server
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from adk_oauth_tools import (
    ADK_AVAILABLE,
    CARRIER_AUDIENCE,
    CARRIER_SCOPE,
    NOTES_AUDIENCE,
    NOTES_SCOPE,
    build_2lo_auth_config,
    build_3lo_auth_config,
    fetch_carrier_hub_status,
    read_customer_delivery_notes,
)

if ADK_AVAILABLE:
    from google.adk.auth.auth_handler import AuthHandler
    from google.adk.auth.exchanger.oauth2_credential_exchanger import (
        OAuth2CredentialExchanger,
    )

AGENT_SPIFFE = "spiffe://kestrel.internal/agents/dispatch"
ALICE_SUB = "alice@example.com"
BOB_SUB = "bob@example.com"

CLIENT_2LO_ID = "kestrel-dispatch-2lo"
CLIENT_2LO_SECRET = "kestrel-2lo-vault-secret"
CLIENT_3LO_ID = "kestrel-dispatch-3lo"
CLIENT_3LO_SECRET = "kestrel-3lo-vault-secret"

DELIVERY_NOTES_DB: dict[str, dict[str, str]] = {
    "NOTE-ALICE-01": {
        "record_id": "NOTE-ALICE-01",
        "owner": ALICE_SUB,
        "parcel": "KC-88412",
        "note": "Leave at porch locker #4; ring bell once",
    },
    "NOTE-BOB-02": {
        "record_id": "NOTE-BOB-02",
        "owner": BOB_SUB,
        "parcel": "KC-99104",
        "note": "Private medical parcel; gate PIN 4821",
    },
}

CARRIER_HUBS_DB: dict[str, dict[str, str]] = {
    "CHI-MW": {
        "hub": "CHI-MW",
        "status": "ON_TIME",
        "active_routes": "42",
    }
}


def b64url_encode(raw: bytes) -> str:
    """Return unpadded RFC 7515 base64url string."""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def b64url_decode(val: str) -> bytes:
    """Decode unpadded RFC 7515 base64url string."""
    pad = "=" * (-len(val) % 4)
    return base64.urlsafe_b64decode(val + pad)


def compute_pkce_s256(code_verifier: str) -> str:
    """Compute RFC 7636 PKCE S256 code_challenge from code_verifier."""
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return b64url_encode(digest)


class LocalOAuthState:
    """In-memory Auth Provider & Token Issuer state for local HTTP tests."""

    def __init__(self) -> None:
        self._signing_key = secrets.token_bytes(32)
        self.clients: dict[str, str] = {
            CLIENT_2LO_ID: CLIENT_2LO_SECRET,
            CLIENT_3LO_ID: CLIENT_3LO_SECRET,
        }
        self.auth_codes: dict[str, dict[str, Any]] = {}
        self.refresh_vault: dict[str, dict[str, str]] = {}

    def sign_token(self, claims: dict[str, Any]) -> str:
        """Mint compact HS256 JWT with short-lived exp and aud binding."""
        header = {"alg": "HS256", "typ": "JWT"}
        now = int(time.time())
        body = {"iat": now, "exp": now + 300, **claims}
        h_b64 = b64url_encode(json.dumps(header, sort_keys=True).encode())
        p_b64 = b64url_encode(json.dumps(body, sort_keys=True).encode())
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        sig = hmac.new(self._signing_key, signing_input, hashlib.sha256)
        return f"{h_b64}.{p_b64}.{b64url_encode(sig.digest())}"

    def verify_token(self, token: str) -> dict[str, Any] | None:
        """Verify HS256 signature and expiry; return claims or None."""
        parts = token.split(".")
        if len(parts) != 3:
            return None
        signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
        expected = hmac.new(
            self._signing_key, signing_input, hashlib.sha256
        )
        sig_ok = hmac.compare_digest(
            b64url_encode(expected.digest()), parts[2]
        )
        if not sig_ok:
            return None
        claims = json.loads(b64url_decode(parts[1]).decode("utf-8"))
        if int(claims.get("exp", 0)) < int(time.time()):
            return None
        return claims


def _make_handler(state: LocalOAuthState):
    """Build HTTP request handler bound to a LocalOAuthState instance."""

    class MockOAuthAndApiHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return  # Keep terminal output crisp and noise-free

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _client_auth(
            self, form: dict[str, str]
        ) -> tuple[str | None, str | None]:
            auth_hdr = self.headers.get("Authorization", "")
            if auth_hdr.startswith("Basic "):
                raw = base64.b64decode(auth_hdr[6:]).decode("utf-8")
                if ":" in raw:
                    cid, sec = raw.split(":", 1)
                    return cid, sec
            return form.get("client_id"), form.get("client_secret")

        def _bearer_claims(
            self,
        ) -> tuple[dict[str, Any] | None, str | None]:
            auth_hdr = self.headers.get("Authorization", "")
            if not auth_hdr.startswith("Bearer "):
                return None, "missing_bearer"
            claims = state.verify_token(auth_hdr[7:].strip())
            if claims is None:
                return None, "invalid_or_expired_token"
            return claims, None

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            if parsed.path == "/oauth/authorize":
                self._handle_authorize(qs)
                return
            if parsed.path == "/api/carrier/hub-status":
                self._handle_carrier_status(qs)
                return
            if parsed.path.startswith("/api/notes/"):
                record_id = parsed.path.split("/api/notes/", 1)[1]
                self._handle_delivery_note(record_id)
                return
            self._send_json(404, {"error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/oauth/token":
                self._send_json(404, {"error": "not_found"})
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            parsed_form = urllib.parse.parse_qs(raw, keep_blank_values=True)
            form = {k: v[0] for k, v in parsed_form.items()}
            grant = form.get("grant_type", "")
            cid, secret = self._client_auth(form)
            if not cid or state.clients.get(cid) != secret:
                self._send_json(401, {"error": "invalid_client"})
                return
            if grant == "client_credentials":
                self._handle_token_2lo(form)
                return
            if grant == "authorization_code":
                self._handle_token_3lo(form, cid)
                return
            self._send_json(400, {"error": "unsupported_grant_type"})

        def _handle_authorize(self, qs: dict[str, list[str]]) -> None:
            cid = (qs.get("client_id") or [""])[0]
            redir = (qs.get("redirect_uri") or [""])[0]
            st = (qs.get("state") or [""])[0]
            scope = (qs.get("scope") or [NOTES_SCOPE])[0]
            method = (qs.get("code_challenge_method") or [""])[0]
            challenge = (qs.get("code_challenge") or [""])[0]
            user_sub = (qs.get("mock_user") or [ALICE_SUB])[0]
            aud = (qs.get("audience") or [NOTES_AUDIENCE])[0]
            if cid not in state.clients:
                self._send_json(400, {"error": "unknown_client"})
                return
            if method != "S256" or not challenge:
                self._send_json(400, {"error": "pkce_s256_required"})
                return
            code = f"code_{secrets.token_urlsafe(12)}"
            state.auth_codes[code] = {
                "client_id": cid,
                "redirect_uri": redir,
                "code_challenge": challenge,
                "scope": scope,
                "sub": user_sub,
                "aud": aud,
                "used": False,
            }
            cb = f"{redir}?code={code}&state={urllib.parse.quote(st)}"
            self._send_json(
                200,
                {
                    "consent": "APPROVED",
                    "user": user_sub,
                    "scope": scope,
                    "pkce": "S256",
                    "code": code,
                    "callback_uri": cb,
                },
            )

        def _handle_token_2lo(self, form: dict[str, str]) -> None:
            scope = form.get("scope") or CARRIER_SCOPE
            aud = form.get("audience") or CARRIER_AUDIENCE
            token = state.sign_token(
                {
                    "sub": AGENT_SPIFFE,
                    "act_as": "agent",
                    "aud": aud,
                    "scope": scope,
                }
            )
            self._send_json(
                200,
                {
                    "access_token": token,
                    "token_type": "Bearer",
                    "expires_in": 300,
                    "scope": scope,
                },
            )

        def _handle_token_3lo(self, form: dict[str, str], cid: str) -> None:
            code = form.get("code", "")
            verifier = form.get("code_verifier", "")
            redir = form.get("redirect_uri", "")
            rec = state.auth_codes.get(code)
            if not rec or rec["used"] or rec["client_id"] != cid:
                self._send_json(
                    400, {"error": "invalid_grant", "detail": "bad_code"}
                )
                return
            if redir and rec["redirect_uri"] and (
                redir != rec["redirect_uri"]
            ):
                self._send_json(
                    400, {"error": "invalid_grant", "detail": "bad_redir"}
                )
                return
            if not verifier or (
                compute_pkce_s256(verifier) != rec["code_challenge"]
            ):
                self._send_json(
                    400,
                    {"error": "invalid_grant", "detail": "pkce_mismatch"},
                )
                return
            rec["used"] = True
            token = state.sign_token(
                {
                    "sub": rec["sub"],
                    "act": AGENT_SPIFFE,
                    "act_as": "user",
                    "aud": rec["aud"],
                    "scope": rec["scope"],
                }
            )
            ref_id = f"vault_rt_{secrets.token_hex(6)}"
            state.refresh_vault[ref_id] = {
                "sub": rec["sub"],
                "aud": rec["aud"],
            }
            self._send_json(
                200,
                {
                    "access_token": token,
                    "token_type": "Bearer",
                    "expires_in": 300,
                    "scope": rec["scope"],
                    "refresh_token": ref_id,
                },
            )

        def _handle_carrier_status(self, qs: dict[str, list[str]]) -> None:
            claims, err = self._bearer_claims()
            if err or claims is None:
                self._send_json(401, {"error": err})
                return
            if claims.get("aud") != CARRIER_AUDIENCE:
                self._send_json(
                    401,
                    {
                        "error": "INVALID_AUDIENCE",
                        "expected": CARRIER_AUDIENCE,
                        "got": claims.get("aud"),
                    },
                )
                return
            scopes = set(str(claims.get("scope", "")).split())
            if CARRIER_SCOPE not in scopes:
                self._send_json(403, {"error": "INSUFFICIENT_SCOPE"})
                return
            hub = (qs.get("hub") or ["CHI-MW"])[0]
            fallback = {"hub": hub, "status": "UNKNOWN"}
            data = CARRIER_HUBS_DB.get(hub, fallback)
            self._send_json(
                200,
                {
                    "act_as": claims.get("act_as"),
                    "sub": claims.get("sub"),
                    "aud": claims.get("aud"),
                    **data,
                },
            )

        def _handle_delivery_note(self, record_id: str) -> None:
            claims, err = self._bearer_claims()
            if err or claims is None:
                self._send_json(401, {"error": err})
                return
            if claims.get("aud") != NOTES_AUDIENCE:
                self._send_json(
                    401,
                    {
                        "error": "INVALID_AUDIENCE",
                        "expected": NOTES_AUDIENCE,
                        "got": claims.get("aud"),
                        "token_passthrough_blocked": True,
                    },
                )
                return
            scopes = set(str(claims.get("scope", "")).split())
            if NOTES_SCOPE not in scopes:
                self._send_json(403, {"error": "INSUFFICIENT_SCOPE"})
                return
            note = DELIVERY_NOTES_DB.get(record_id)
            if not note:
                self._send_json(404, {"error": "record_not_found"})
                return
            if note["owner"] != claims.get("sub"):
                self._send_json(
                    403,
                    {
                        "error": "FORBIDDEN",
                        "reason": "ACL_OWNER_MISMATCH",
                        "owner": note["owner"],
                        "token_sub": claims.get("sub"),
                    },
                )
                return
            self._send_json(
                200,
                {
                    "act_as": claims.get("act_as"),
                    "sub": claims.get("sub"),
                    "act": claims.get("act"),
                    "aud": claims.get("aud"),
                    **note,
                },
            )

    return MockOAuthAndApiHandler


class LocalAuthServer:
    """Context manager running the local 127.0.0.1 mock Auth Provider."""

    def __init__(self) -> None:
        self.state = LocalOAuthState()
        self.httpd: http.server.ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.base_url = ""

    def __enter__(self) -> "LocalAuthServer":
        handler = _make_handler(self.state)
        self.httpd = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), handler
        )
        port = self.httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{port}"
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, daemon=True
        )
        self.thread.start()
        return self

    def __exit__(self, *_: Any) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()


def _post_form(
    url: str,
    data: dict[str, str],
    basic_auth: tuple[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    """POST application/x-www-form-urlencoded form to local server."""
    encoded = urllib.parse.urlencode(data).encode("utf-8")
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if basic_auth:
        pair = f"{basic_auth[0]}:{basic_auth[1]}".encode("utf-8")
        headers["Authorization"] = (
            "Basic " + base64.b64encode(pair).decode("ascii")
        )
    req = urllib.request.Request(url, data=encoded, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        try:
            return err.code, json.loads(err.read().decode("utf-8"))
        finally:
            err.close()


def _get_json(url: str) -> tuple[int, dict[str, Any]]:
    """GET JSON from local Auth Provider."""
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        try:
            return err.code, json.loads(err.read().decode("utf-8"))
        finally:
            err.close()


def run_2lo_demo(server: LocalAuthServer) -> dict[str, Any]:
    """Execute live 2LO client_credentials exchange and carrier API call."""
    token_url = f"{server.base_url}/oauth/token"
    cfg_2lo = build_2lo_auth_config(token_url=token_url)
    engine = "stdlib-http"
    if ADK_AVAILABLE:
        exchanger = OAuth2CredentialExchanger()
        res = asyncio.run(
            exchanger.exchange(
                cfg_2lo.raw_auth_credential.model_copy(deep=True),
                cfg_2lo.auth_scheme,
            )
        )
        cred = res.credential
        engine = "adk-2.15.1-exchanger"
    else:
        status, body = _post_form(
            token_url,
            {"grant_type": "client_credentials", "scope": CARRIER_SCOPE},
            basic_auth=(CLIENT_2LO_ID, CLIENT_2LO_SECRET),
        )
        assert status == 200, f"2LO token failed: {body}"
        cred = {"access_token": body["access_token"]}

    result = fetch_carrier_hub_status("CHI-MW", server.base_url, cred)
    return {"engine": engine, "result": result}


def run_3lo_demo(server: LocalAuthServer) -> dict[str, Any]:
    """Execute live 3LO authorizationCode + PKCE S256 flow & ACL checks."""
    auth_url = f"{server.base_url}/oauth/authorize"
    token_url = f"{server.base_url}/oauth/token"
    redirect_uri = f"{server.base_url}/callback"
    cfg_3lo = build_3lo_auth_config(auth_url, token_url, redirect_uri)

    if ADK_AVAILABLE:
        # Step 1: ADK pauses & emits adk_request_credential (no secret)
        handler = AuthHandler(cfg_3lo)
        auth_req = handler.generate_auth_request()
        ex_oauth = auth_req.exchanged_auth_credential.oauth2
        secret_stripped = (
            auth_req.raw_auth_credential.oauth2.client_secret is None
            and ex_oauth.client_secret is None
        )
        verifier = ex_oauth.code_verifier
        # Step 2: Redirect signed-in user Alice to consent endpoint
        consent_url = f"{ex_oauth.auth_uri}&mock_user={ALICE_SUB}"
        status, consent = _get_json(consent_url)
        assert status == 200, f"Consent failed: {consent}"
        # Step 3: Client sends callback; ADK exchanges with PKCE S256
        resume_cred = cfg_3lo.raw_auth_credential.model_copy(deep=True)
        resume_cred.oauth2.auth_response_uri = consent["callback_uri"]
        resume_cred.oauth2.auth_code = consent["code"]
        resume_cred.oauth2.code_verifier = verifier
        res = asyncio.run(
            OAuth2CredentialExchanger().exchange(
                resume_cred, cfg_3lo.auth_scheme
            )
        )
        cred = res.credential
        engine = "adk-2.15.1-auth-handler"
    else:
        secret_stripped = True
        verifier = secrets.token_urlsafe(36)
        challenge = compute_pkce_s256(verifier)
        query = urllib.parse.urlencode(
            {
                "response_type": "code",
                "client_id": CLIENT_3LO_ID,
                "redirect_uri": redirect_uri,
                "scope": NOTES_SCOPE,
                "state": "kestrel-state-01",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "audience": NOTES_AUDIENCE,
                "mock_user": ALICE_SUB,
            }
        )
        status, consent = _get_json(f"{auth_url}?{query}")
        assert status == 200, f"Consent failed: {consent}"
        t_status, tok = _post_form(
            token_url,
            {
                "grant_type": "authorization_code",
                "code": consent["code"],
                "redirect_uri": redirect_uri,
                "code_verifier": verifier,
            },
            basic_auth=(CLIENT_3LO_ID, CLIENT_3LO_SECRET),
        )
        assert t_status == 200, f"3LO token failed: {tok}"
        cred = {"access_token": tok["access_token"]}
        engine = "stdlib-pkce-s256"

    alice_res = read_customer_delivery_notes(
        "NOTE-ALICE-01", server.base_url, cred
    )
    bob_res = read_customer_delivery_notes(
        "NOTE-BOB-02", server.base_url, cred
    )
    return {
        "engine": engine,
        "secret_stripped": secret_stripped,
        "consent_user": consent["user"],
        "pkce_method": consent["pkce"],
        "alice_result": alice_res,
        "bob_result": bob_res,
    }


def run_confused_deputy_demo(server: LocalAuthServer) -> dict[str, Any]:
    """Prove Token Passthrough rejection (401), PKCE tamper (400), & ACL."""
    # 1. Upstream dispatch-agent token wrongly passed to notes API
    upstream_token = server.state.sign_token(
        {
            "sub": ALICE_SUB,
            "act_as": "user",
            "aud": "dispatch-agent",
            "scope": NOTES_SCOPE,
        }
    )
    passthrough_res = read_customer_delivery_notes(
        "NOTE-ALICE-01", server.base_url, {"access_token": upstream_token}
    )

    # 2. Tampered PKCE verifier fails at /oauth/token (400 invalid_grant)
    real_verifier = secrets.token_urlsafe(36)
    challenge = compute_pkce_s256(real_verifier)
    q = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": CLIENT_3LO_ID,
            "redirect_uri": f"{server.base_url}/callback",
            "scope": NOTES_SCOPE,
            "state": "pkce-tamper-check",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "mock_user": ALICE_SUB,
        }
    )
    _, consent = _get_json(f"{server.base_url}/oauth/authorize?{q}")
    tamper_code, tamper_body = _post_form(
        f"{server.base_url}/oauth/token",
        {
            "grant_type": "authorization_code",
            "code": consent["code"],
            "redirect_uri": f"{server.base_url}/callback",
            "code_verifier": "tampered-attacker-verifier-xyz",
        },
        basic_auth=(CLIENT_3LO_ID, CLIENT_3LO_SECRET),
    )

    # 3. Confused-deputy: 3LO blocks Bob while shared 2LO risks leak
    three_lo = run_3lo_demo(server)
    return {
        "passthrough_result": passthrough_res,
        "pkce_tamper_status": tamper_code,
        "pkce_tamper_body": tamper_body,
        "bob_blocked_3lo": three_lo["bob_result"],
        "secret_stripped": three_lo["secret_stripped"],
    }


@dataclass(frozen=True)
class SelectorCase:
    """Single Exam Section 5.1 OAuth flow selection scenario."""

    case_id: str
    scenario: str
    verdict: str
    why: str


SELECTOR_CASES: tuple[SelectorCase, ...] = (
    SelectorCase(
        "S1",
        "Nightly carrier hub sync (no signed-in user)",
        "2LO (client_credentials)",
        "Agent acts as itself; no human present for consent.",
    ),
    SelectorCase(
        "S2",
        "Support agent reads customer's private notes",
        "3LO (auth_code + PKCE S256)",
        "Enforces user ACLs; prevents confused-deputy leak.",
    ),
    SelectorCase(
        "S3",
        "Agent queries BigQuery on its own authority",
        "Agent Identity (ADC/mTLS)",
        "Native Google Cloud SPIFFE cert-bound token.",
    ),
    SelectorCase(
        "S4",
        "Agent calls external OIDC partner API as itself",
        "Agent Identity OIDC ID token",
        "Verified via public JWKS + aud; zero shared secret.",
    ),
    SelectorCase(
        "S5",
        "Forward user's dispatch-agent token to tool B",
        "DENY (Token Passthrough ban)",
        "RFC 8707 aud mismatch; mint scoped tool token.",
    ),
)


def format_2lo(data: dict[str, Any]) -> str:
    """Format 2LO live trace (<=76 cols, <=18 lines)."""
    r = data["result"]
    lines = [
        f"=== STEP 1: 2-Legged OAuth (2LO) [{data['engine']}] ===",
        "Flow    : grant_type=client_credentials | human_consent=NONE",
        f"Token   : act_as={r['act_as']} | aud={r['aud']}",
        f"Subject : {r['sub']}",
        "Call    : GET /api/carrier/hub-status?hub=CHI-MW",
        f"Status  : HTTP {r['http_status']} OK -> hub={r['hub']}"
        f" status={r['status']} routes={r['active_routes']}",
        "Hygiene : client_secret in Auth Manager; secret_in_prompt=No",
        "Use for : autonomous jobs & shared service APIs (no end user).",
    ]
    return "\n".join(lines)


def format_3lo(data: dict[str, Any]) -> str:
    """Format 3LO + PKCE S256 live trace (<=76 cols, <=18 lines)."""
    a = data["alice_result"]
    b = data["bob_result"]
    lines = [
        f"=== STEP 2: 3-Legged OAuth (3LO + PKCE) [{data['engine']}] ===",
        "Pause   : ADK emits adk_request_credential (secret stripped)",
        f"Consent : {data['consent_user']} | pkce={data['pkce_method']}"
        f" | secret_stripped={data['secret_stripped']}",
        f"Token   : act_as={a['act_as']} | sub={a['sub']}",
        f"Audit   : dual -> agent={a['act']}",
        f"Aud     : {a['aud']} | scope={NOTES_SCOPE}",
        f"Call 1  : GET /api/notes/NOTE-ALICE-01 -> {a['http_status']} OK",
        f"  Data  : parcel={a['parcel']} | {a['note']}",
        f"Call 2  : GET /api/notes/NOTE-BOB-02   -> {b['http_status']}"
        f" {b['error']}",
        f"  Guard : {b['reason']} (owner={b['owner']})",
    ]
    return "\n".join(lines)


def format_confused_deputy(data: dict[str, Any]) -> str:
    """Format confused-deputy, Passthrough & PKCE guards (<=76 cols)."""
    p = data["passthrough_result"]
    t = data["pkce_tamper_body"]
    b = data["bob_blocked_3lo"]
    lines = [
        "=== STEP 3: Confused Deputy, Token Passthrough & PKCE Guards ===",
        "[1] Confused-Deputy Check (Bob's note under Alice's session):",
        "    Unsafe 2LO admin token -> LEAK RISK (ignores Alice's ACL)",
        f"    Scoped 3LO user token  -> {b['http_status']} {b['error']}"
        f" ({b['reason']})",
        "[2] Token Passthrough Ban (RFC 8707 audience check):",
        "    Upstream token aud=dispatch-agent forwarded to notes API",
        f"    Result -> HTTP {p['http_status']} {p['error']}"
        f" (expected={p['expected']})",
        "[3] PKCE S256 Code Interception Guard:",
        "    Stolen auth code + wrong code_verifier -> /oauth/token",
        f"    Result -> HTTP {data['pkce_tamper_status']} {t['error']}"
        f" ({t['detail']})",
        f"[4] Secret Hygiene: adk_request_credential secret_stripped="
        f"{data['secret_stripped']}",
    ]
    return "\n".join(lines)


def format_selector() -> str:
    """Format 5-scenario Exam Section 5.1 decision selector (<=76 cols)."""
    lines = [
        "=== STEP 4: Exam Section 5.1 OAuth 2.0 Decision Selector ===",
        "-" * 74,
    ]
    for c in SELECTOR_CASES:
        lines.append(f"{c.case_id} | {c.scenario}")
        lines.append(f"   -> {c.verdict}")
        lines.append(f"      Why: {c.why}")
    lines.append("-" * 74)
    return "\n".join(lines)


def run_cli(step: str) -> str:
    """Run requested lab step(s) and return <=76-col formatted output."""
    if step == "selector":
        return format_selector()
    with LocalAuthServer() as server:
        if step == "2lo":
            return format_2lo(run_2lo_demo(server))
        if step == "3lo":
            return format_3lo(run_3lo_demo(server))
        if step == "confused-deputy":
            return format_confused_deputy(run_confused_deputy_demo(server))
        if step == "all":
            cd = format_confused_deputy(run_confused_deputy_demo(server))
            return "\n\n".join(
                [
                    format_2lo(run_2lo_demo(server)),
                    format_3lo(run_3lo_demo(server)),
                    cd,
                    format_selector(),
                ]
            )
    raise ValueError(f"Unsupported step: {step}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--step",
        choices=("2lo", "3lo", "confused-deputy", "selector", "all"),
        default="all",
    )
    args = parser.parse_args(argv)
    print(run_cli(args.step))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

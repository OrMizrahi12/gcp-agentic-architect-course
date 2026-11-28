"""ADK 2.15.1 agent calling a private Cloud Run MCP server with OIDC ID tokens.

Key production rules demonstrated here (Exam Section 3.2):
1. Define the ADK agent and McpToolset synchronously at module import time.
2. Point StreamableHTTPConnectionParams at `<SERVICE_URL>/mcp`.
3. Supply fresh Google OIDC ID tokens (`aud = <SERVICE_URL>` origin, NOT an
   OAuth2 access token and NEVER a hardcoded static bearer token) per call
   via `header_provider`.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import time
from typing import Any, Callable
from urllib.parse import urlparse

DEFAULT_MODEL = os.environ.get("KESTREL_ADK_MODEL", "gemini-3.8-flash")
DEFAULT_MCP_SERVICE_URL = os.environ.get(
    "KESTREL_MCP_SERVICE_URL",
    "http://127.0.0.1:8080",
)

CLAIMS_ALLOWED_TOOLS: list[str] = [
    "get_customs_clearance",
    "quote_expedited_reroute",
    "validate_refund_policy",
]


def normalize_audience(url: str) -> str:
    """Return the exact Cloud Run service origin for the OIDC `aud` claim.

    Cloud Run validates `aud` against `https://<service>.run.app` (no `/mcp`
    path suffix and no trailing slash).
    """
    parsed = urlparse(url.strip())
    if not parsed.scheme or not parsed.netloc:
        raise ValueError(f"Expected absolute URL, got {url!r}")
    return f"{parsed.scheme}://{parsed.netloc}"


def build_mcp_endpoint_url(service_url: str) -> str:
    """Ensure the Streamable HTTP endpoint ends with `/mcp`."""
    cleaned = service_url.strip().rstrip("/")
    return cleaned if cleaned.endswith("/mcp") else f"{cleaned}/mcp"


def decode_jwt_payload(token: str) -> dict[str, Any] | None:
    """Decode an OIDC JWT payload without external dependencies."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        raw = base64.urlsafe_b64decode(payload_b64.encode("ascii"))
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def looks_like_oidc_id_token(token: str) -> bool:
    """Return True if token is a 3-segment JWT (not an opaque `ya29.` token)."""
    if not token or token.startswith("ya29."):
        return False
    payload = decode_jwt_payload(token)
    return isinstance(payload, dict) and ("exp" in payload or "aud" in payload)


def _fetch_id_token_google_auth(
    audience: str,
    *,
    unbind_agent_id: bool = True,
) -> str:
    """Fetch a short-lived Google OIDC ID token via google-auth ADC/metadata."""
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    auth_req = Request()
    try:
        if unbind_agent_id:
            return id_token.fetch_id_token(
                auth_req,
                audience,
                bind_id_token=False,
            )
    except TypeError:
        # Older google-auth (<2.62.0) does not accept bind_id_token.
        pass
    return id_token.fetch_id_token(auth_req, audience)


def _fetch_id_token_gcloud(
    audience: str,
    *,
    impersonate_sa: str | None = None,
) -> str:
    """Local-developer fallback using gcloud when ADC is a user account."""
    cmd = ["gcloud", "auth", "print-identity-token"]
    if impersonate_sa:
        cmd.extend(
            [
                f"--impersonate-service-account={impersonate_sa}",
                f"--audiences={audience}",
            ]
        )
    result = subprocess.run(
        cmd,
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    token = result.stdout.strip()
    if not token:
        raise RuntimeError("gcloud auth print-identity-token returned empty")
    return token


class CloudRunOidcHeaderProvider:
    """Dynamic ADK `header_provider` injecting fresh Cloud Run OIDC ID tokens.

    Caches the current token until `refresh_margin_seconds` before JWT `exp`,
    so long-running agents never fail with HTTP 401 after the ~1-hour expiry.
    Supports `X-Serverless-Authorization` when `Authorization` carries an
    end-user or downstream application credential.
    """

    def __init__(
        self,
        service_url: str,
        *,
        header_name: str = "Authorization",
        impersonate_sa: str | None = None,
        refresh_margin_seconds: int = 300,
        token_fetcher: Callable[[str], str] | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.audience = normalize_audience(service_url)
        self.header_name = header_name
        self.impersonate_sa = impersonate_sa or os.environ.get(
            "KESTREL_CALLER_SA", ""
        ).strip() or None
        self.refresh_margin_seconds = refresh_margin_seconds
        self._token_fetcher = token_fetcher or self._default_fetch
        self._clock = clock
        self._cached_token: str | None = None
        self._cached_exp: float = 0.0
        self.refresh_count: int = 0

    def _default_fetch(self, audience: str) -> str:
        # Local loopback testing does not require a Google Cloud token.
        if audience.startswith(("http://127.0.0.1", "http://localhost")):
            return os.environ.get("KESTREL_LOCAL_TEST_TOKEN", "local-dev-jwt")
        try:
            return _fetch_id_token_google_auth(audience)
        except Exception:
            return _fetch_id_token_gcloud(
                audience,
                impersonate_sa=self.impersonate_sa,
            )

    def get_token(self) -> str:
        now = self._clock()
        if (
            self._cached_token
            and now < (self._cached_exp - self.refresh_margin_seconds)
        ):
            return self._cached_token

        token = self._token_fetcher(self.audience)
        self.refresh_count += 1
        payload = decode_jwt_payload(token)
        if payload and isinstance(payload.get("exp"), (int, float)):
            self._cached_exp = float(payload["exp"])
        else:
            self._cached_exp = now + 3600.0
        self._cached_token = token
        return token

    def __call__(self, _readonly_context: Any = None) -> dict[str, str]:
        token = self.get_token()
        return {
            self.header_name: f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
        }


def build_claims_mcp_toolset(
    service_url: str | None = None,
    *,
    header_provider: CloudRunOidcHeaderProvider | None = None,
    tool_filter: list[str] | None = None,
):
    """Build an ADK 2.15.1 McpToolset targeting Cloud Run Streamable HTTP."""
    from google.adk.tools.mcp_tool import (
        McpToolset,
        StreamableHTTPConnectionParams,
    )

    base_url = service_url or DEFAULT_MCP_SERVICE_URL
    endpoint_url = build_mcp_endpoint_url(base_url)
    provider = header_provider or CloudRunOidcHeaderProvider(base_url)

    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=endpoint_url,
            timeout=15.0,
            sse_read_timeout=60.0,
        ),
        header_provider=provider,
        tool_filter=tool_filter or list(CLAIMS_ALLOWED_TOOLS),
    )


def create_dispatch_agent(service_url: str | None = None):
    """Synchronously build Kestrel Dispatch with the private Cloud Run MCP."""
    from google.adk.agents import LlmAgent

    return LlmAgent(
        name="kestrel_dispatch_claims",
        model=DEFAULT_MODEL,
        description=(
            "Kestrel Couriers Dispatch specialist for customs clearance, "
            "expedited reroutes, and refund policy checks."
        ),
        instruction=(
            "You are Dispatch for Kestrel Couriers. Always call the private "
            "Claims & Customs MCP tools before quoting fees or approving "
            "refunds. Never invent duty amounts, policy codes, or payouts. "
            "If validate_refund_policy returns ESCALATE_SUPERVISOR or a DENY "
            "code, state the exact policy_code and reason."
        ),
        tools=[build_claims_mcp_toolset(service_url)],
    )


# Synchronous module-level root_agent required for ADK deployment runtimes.
try:
    root_agent = create_dispatch_agent()
except ImportError:
    # Allows stdlib unit tests to inspect OIDC helpers when google-adk is absent.
    root_agent = None

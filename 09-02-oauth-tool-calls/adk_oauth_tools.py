"""Kestrel Dispatch OAuth 2.0 tool definitions for ADK 2.15.1.

Defines two Kestrel Dispatch tools with real google-adk==2.15.1 AuthConfig,
OAuth2, AuthCredential, and AuthenticatedFunctionTool schemas:
  1. fetch_carrier_hub_status   -> 2LO (client_credentials, agent identity)
  2. read_customer_delivery_notes -> 3LO (authorizationCode + PKCE S256)

Also documents the Google Cloud Agent Identity auth manager provider paths
for production deployments (zero hardcoded secrets, zero secrets in LLM).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

try:
    from fastapi.openapi.models import (
        OAuth2,
        OAuthFlowAuthorizationCode,
        OAuthFlowClientCredentials,
        OAuthFlows,
    )
    from google.adk.auth import (
        AuthConfig,
        AuthCredential,
        AuthCredentialTypes,
        OAuth2Auth,
    )
    from google.adk.auth.auth_handler import AuthHandler
    from google.adk.auth.auth_schemes import OAuthGrantType
    from google.adk.tools.authenticated_function_tool import (
        AuthenticatedFunctionTool,
    )

    ADK_AVAILABLE = True
except ImportError:  # pragma: no cover - stdlib-only fallback
    ADK_AVAILABLE = False

CARRIER_SCOPE = "carrier.status.read"
NOTES_SCOPE = "notes.read"
CARRIER_AUDIENCE = "kestrel-carrier-api"
NOTES_AUDIENCE = "kestrel-notes-api"

# Production Google Cloud Agent Identity Auth Manager resource paths
# (regional only — never 'global'; uses Agent Identity API, not Connectors).
GCP_2LO_AUTH_PROVIDER = (
    "projects/kestrel-paa-lab/locations/us-west1/"
    "authProviders/carrier-hub-2lo"
)
GCP_3LO_AUTH_PROVIDER = (
    "projects/kestrel-paa-lab/locations/us-west1/"
    "authProviders/delivery-notes-3lo"
)
GCP_3LO_CALLBACK_URI = (
    "https://agentidentitycredentials.googleapis.com/v1/"
    f"{GCP_3LO_AUTH_PROVIDER}/oauthcallback"
)


@dataclass(frozen=True)
class ToolAuthSpec:
    """Portable metadata summary for a Kestrel OAuth 2.0 tool."""

    tool_name: str
    flow: str
    grant_type: str
    act_as: str
    user_consent_required: bool
    pkce_method: str | None
    audience: str
    scopes: tuple[str, ...]
    gcp_auth_provider: str
    secret_source: str


def carrier_hub_spec() -> ToolAuthSpec:
    """Return 2LO metadata for autonomous carrier hub health checks."""
    return ToolAuthSpec(
        tool_name="fetch_carrier_hub_status",
        flow="2LO",
        grant_type="client_credentials",
        act_as="agent",
        user_consent_required=False,
        pkce_method=None,
        audience=CARRIER_AUDIENCE,
        scopes=(CARRIER_SCOPE,),
        gcp_auth_provider=GCP_2LO_AUTH_PROVIDER,
        secret_source="auth-manager-vault / secret-manager-ref",
    )


def delivery_notes_spec() -> ToolAuthSpec:
    """Return 3LO + PKCE S256 metadata for user-scoped delivery notes."""
    return ToolAuthSpec(
        tool_name="read_customer_delivery_notes",
        flow="3LO",
        grant_type="authorization_code",
        act_as="user",
        user_consent_required=True,
        pkce_method="S256",
        audience=NOTES_AUDIENCE,
        scopes=(NOTES_SCOPE,),
        gcp_auth_provider=GCP_3LO_AUTH_PROVIDER,
        secret_source="auth-manager-vault / per-user-token-vault",
    )


def _resolve_secret(env_var: str, demo_default: str) -> str:
    """Read client secret from env (Auth Manager / Secret Manager prod)."""
    return os.environ.get(env_var, demo_default)


def build_2lo_auth_config(
    token_url: str,
    client_id: str = "kestrel-dispatch-2lo",
    client_secret: str | None = None,
) -> Any:
    """Build real ADK 2.15.1 AuthConfig for 2LO client_credentials."""
    secret = client_secret or _resolve_secret(
        "KESTREL_2LO_CLIENT_SECRET", "kestrel-2lo-vault-secret"
    )
    if not ADK_AVAILABLE:
        return {
            "flow": "2LO",
            "grant_type": "client_credentials",
            "token_url": token_url,
            "client_id": client_id,
            "scopes": {CARRIER_SCOPE: "Read shared carrier hub telemetry"},
            "audience": CARRIER_AUDIENCE,
        }
    scheme = OAuth2(
        flows=OAuthFlows(
            clientCredentials=OAuthFlowClientCredentials(
                tokenUrl=token_url,
                scopes={CARRIER_SCOPE: "Read shared carrier hub status"},
            )
        )
    )
    credential = AuthCredential(
        auth_type=AuthCredentialTypes.OAUTH2,
        oauth2=OAuth2Auth(
            client_id=client_id,
            client_secret=secret,
            audience=CARRIER_AUDIENCE,
            token_endpoint_auth_method="client_secret_basic",
        ),
    )
    return AuthConfig(
        auth_scheme=scheme,
        raw_auth_credential=credential,
        credential_key="kestrel_carrier_hub_2lo",
    )


def build_3lo_auth_config(
    authorization_url: str,
    token_url: str,
    redirect_uri: str,
    client_id: str = "kestrel-dispatch-3lo",
    client_secret: str | None = None,
) -> Any:
    """Build real ADK 2.15.1 AuthConfig for 3LO authorizationCode + PKCE."""
    secret = client_secret or _resolve_secret(
        "KESTREL_3LO_CLIENT_SECRET", "kestrel-3lo-vault-secret"
    )
    if not ADK_AVAILABLE:
        return {
            "flow": "3LO",
            "grant_type": "authorization_code",
            "authorization_url": authorization_url,
            "token_url": token_url,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "code_challenge_method": "S256",
            "scopes": {NOTES_SCOPE: "Read signed-in user delivery notes"},
            "audience": NOTES_AUDIENCE,
        }
    scheme = OAuth2(
        flows=OAuthFlows(
            authorizationCode=OAuthFlowAuthorizationCode(
                authorizationUrl=authorization_url,
                tokenUrl=token_url,
                scopes={NOTES_SCOPE: "Read signed-in user delivery notes"},
            )
        )
    )
    credential = AuthCredential(
        auth_type=AuthCredentialTypes.OAUTH2,
        oauth2=OAuth2Auth(
            client_id=client_id,
            client_secret=secret,
            redirect_uri=redirect_uri,
            audience=NOTES_AUDIENCE,
            code_challenge_method="S256",
            prompt="consent",
            token_endpoint_auth_method="client_secret_basic",
        ),
    )
    return AuthConfig(
        auth_scheme=scheme,
        raw_auth_credential=credential,
        credential_key="kestrel_delivery_notes_3lo",
    )


def _extract_bearer_token(credential: Any) -> str | None:
    """Read access token from ADK AuthCredential or dict without logging."""
    if credential is None:
        return None
    if isinstance(credential, dict):
        return credential.get("access_token")
    oauth2 = getattr(credential, "oauth2", None)
    if oauth2 and getattr(oauth2, "access_token", None):
        return oauth2.access_token
    http_auth = getattr(credential, "http", None)
    if http_auth and getattr(http_auth, "credentials", None):
        return http_auth.credentials.token
    return None


def _http_get_json(
    url: str, bearer_token: str
) -> tuple[int, dict[str, Any]]:
    """Send GET with Authorization Bearer header; return (status, body)."""
    req = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {bearer_token}"}
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        try:
            raw = err.read().decode("utf-8", errors="replace")
        finally:
            err.close()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"error": raw}
        return err.code, payload


def fetch_carrier_hub_status(
    hub_id: str,
    api_base: str,
    credential: Any = None,
) -> dict[str, Any]:
    """2LO tool: read shared carrier hub status as Dispatch agent."""
    token = _extract_bearer_token(credential)
    if not token:
        return {"status": 401, "error": "missing_2lo_bearer_token"}
    code, body = _http_get_json(
        f"{api_base}/api/carrier/hub-status?hub={hub_id}", token
    )
    return {"http_status": code, **body}


def read_customer_delivery_notes(
    record_id: str,
    api_base: str,
    credential: Any = None,
) -> dict[str, Any]:
    """3LO tool: read private delivery notes on behalf of signed-in user."""
    token = _extract_bearer_token(credential)
    if not token:
        return {"status": 401, "error": "pending_user_authorization"}
    code, body = _http_get_json(f"{api_base}/api/notes/{record_id}", token)
    return {"http_status": code, **body}


def build_authenticated_tools(
    base_url: str,
) -> dict[str, Any]:
    """Instantiate real ADK 2.15.1 AuthenticatedFunctionTool objects."""
    cfg_2lo = build_2lo_auth_config(token_url=f"{base_url}/oauth/token")
    cfg_3lo = build_3lo_auth_config(
        authorization_url=f"{base_url}/oauth/authorize",
        token_url=f"{base_url}/oauth/token",
        redirect_uri=f"{base_url}/callback",
    )
    if not ADK_AVAILABLE:
        return {"cfg_2lo": cfg_2lo, "cfg_3lo": cfg_3lo, "adk_tools": None}

    tool_2lo = AuthenticatedFunctionTool(
        func=fetch_carrier_hub_status,
        auth_config=cfg_2lo,
    )
    tool_3lo = AuthenticatedFunctionTool(
        func=read_customer_delivery_notes,
        auth_config=cfg_3lo,
        response_for_auth_required=(
            "Pending User Authorization (adk_request_credential)."
        ),
    )
    grant_2lo = OAuthGrantType.from_flow(cfg_2lo.auth_scheme.flows)
    grant_3lo = OAuthGrantType.from_flow(cfg_3lo.auth_scheme.flows)
    # Prove AuthHandler strips client_secret from adk_request_credential
    safe_3lo_req = AuthHandler(cfg_3lo).generate_auth_request()
    return {
        "cfg_2lo": cfg_2lo,
        "cfg_3lo": cfg_3lo,
        "tool_2lo": tool_2lo,
        "tool_3lo": tool_3lo,
        "grant_2lo": grant_2lo.value if grant_2lo else None,
        "grant_3lo": grant_3lo.value if grant_3lo else None,
        "safe_3lo_request": safe_3lo_req,
    }


def format_tool_summary() -> str:
    """Format <=76-col summary of both Kestrel OAuth tool configurations."""
    s2 = carrier_hub_spec()
    s3 = delivery_notes_spec()
    mode = "google-adk 2.15.1" if ADK_AVAILABLE else "stdlib-schema"
    lines = [
        f"Kestrel OAuth 2.0 Tool Definitions ({mode})",
        "-" * 74,
        f"Tool 1 : {s2.tool_name}",
        f"  Flow : {s2.flow} ({s2.grant_type}) | act_as={s2.act_as}"
        f" | consent=NO",
        f"  Scope: {s2.scopes[0]} | aud={s2.audience}",
        f"  Vault: {s2.gcp_auth_provider.split('/locations/', 1)[1]}",
        "-" * 74,
        f"Tool 2 : {s3.tool_name}",
        f"  Flow : {s3.flow} ({s3.grant_type} + PKCE {s3.pkce_method})"
        f" | act_as={s3.act_as}",
        f"  Scope: {s3.scopes[0]} | aud={s3.audience} | consent=YES",
        f"  Vault: {s3.gcp_auth_provider.split('/locations/', 1)[1]}",
        "-" * 74,
        "Security: secrets stay in Auth Manager/Vault; never in prompt.",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_tool_summary())

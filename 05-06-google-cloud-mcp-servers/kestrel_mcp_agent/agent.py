"""Lesson 5.6: Kestrel Dispatch agent connected to Google Cloud managed MCP servers.

Key architecture choices verified against google-adk 2.15.1 (2026-11-26):
1. Synchronous McpToolset definition at module import time (required for production
   deployments to Agent Runtime, Cloud Run, and GKE).
2. Dynamic per-request OAuth 2.0 bearer token + x-goog-user-project quota header via
   `header_provider`, never a static bearer token inside StreamableHTTPConnectionParams.
3. Defense in depth: `tool_filter` exposes only the 5 verified read-only BigQuery MCP
   tools (including `execute_sql_readonly`), stripping write/destructive tools
   (`execute_sql`, `cancel_job`), paired with least-privilege IAM (`roles/mcp.toolUser`
   + `roles/bigquery.jobUser` + `roles/bigquery.dataViewer`).
"""

from __future__ import annotations

import os
from typing import Any, Callable

BIGQUERY_MCP_URL = "https://bigquery.googleapis.com/mcp"
CLOUDSQL_READONLY_MCP_URL = "https://sqladmin.googleapis.com/mcp/readonly"
GCP_CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"

# Verified live against https://bigquery.googleapis.com/mcp on 2026-11-26.
# Full catalog has 9 tools; this allowlist keeps only the 5 read-only discovery + query tools
# and excludes `execute_sql` (read-write DDL/DML) and `cancel_job` (destructive).
READONLY_BQ_TOOLS: list[str] = [
    "list_dataset_ids",
    "get_dataset_info",
    "list_table_ids",
    "get_table_info",
    "execute_sql_readonly",
]

DEFAULT_PROJECT_ID = os.environ.get("PROJECT_ID") or os.environ.get(
    "GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab"
)
DEFAULT_MODEL = os.environ.get("KESTREL_MODEL", "gemini-3.8-flash")


class DynamicGcpTokenProvider:
    """Fetches and refreshes Google Cloud OAuth 2.0 bearer tokens on demand.

    Why a callable provider instead of static headers:
    Google Cloud OAuth 2.0 access tokens expire after ~1 hour. Putting a token in
    `StreamableHTTPConnectionParams(headers=...)` freezes it at startup and causes
    HTTP 401 failures an hour later. Passing a `header_provider` to `McpToolset`
    refreshes expired tokens automatically on every turn.
    """

    def __init__(
        self,
        project_id: str | None = None,
        scopes: tuple[str, ...] = (GCP_CLOUD_PLATFORM_SCOPE,),
        credentials_factory: Callable[[], tuple[Any, str | None]] | None = None,
        request_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.project_id = project_id or DEFAULT_PROJECT_ID
        self.scopes = scopes
        self._credentials_factory = credentials_factory
        self._request_factory = request_factory
        self._credentials: Any = None

    def get_headers(self, readonly_context: Any = None) -> dict[str, str]:
        """Return fresh Authorization and x-goog-user-project headers."""
        del readonly_context  # Present to match ADK McpToolset header_provider signature.
        if self._credentials is None:
            if self._credentials_factory is not None:
                creds, detected = self._credentials_factory()
            else:
                import google.auth

                creds, detected = google.auth.default(scopes=list(self.scopes))
            self._credentials = creds
            if not self.project_id and detected:
                self.project_id = detected

        token = getattr(self._credentials, "token", None)
        valid = bool(getattr(self._credentials, "valid", False))
        expired = bool(getattr(self._credentials, "expired", False))
        if not token or not valid or expired:
            req_factory = self._request_factory
            if req_factory is None:
                from google.auth.transport.requests import Request as GoogleAuthRequest

                req_factory = GoogleAuthRequest
            self._credentials.refresh(req_factory())

        return {
            "Authorization": f"Bearer {self._credentials.token}",
            "x-goog-user-project": self.project_id,
        }

    def __call__(self, readonly_context: Any = None) -> dict[str, str]:
        return self.get_headers(readonly_context)


_default_token_provider = DynamicGcpTokenProvider(project_id=DEFAULT_PROJECT_ID)


def build_gcp_mcp_headers(readonly_context: Any = None) -> dict[str, str]:
    """ADK `header_provider` callback for Google Cloud managed MCP endpoints."""
    return _default_token_provider(readonly_context)


def build_bigquery_toolset(
    project_id: str | None = None,
    tool_filter: list[str] | None = None,
    header_provider: Callable[[Any], dict[str, str]] | None = None,
) -> Any:
    """Create a synchronous ADK McpToolset scoped to read-only BigQuery MCP tools."""
    from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

    provider = header_provider or DynamicGcpTokenProvider(
        project_id=project_id or DEFAULT_PROJECT_ID
    )
    selected_filter = READONLY_BQ_TOOLS if tool_filter is None else list(tool_filter)
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=BIGQUERY_MCP_URL,
            timeout=15.0,
            sse_read_timeout=120.0,
        ),
        header_provider=provider,
        tool_filter=selected_filter,
    )


def build_cloudsql_readonly_toolset(
    project_id: str | None = None,
    header_provider: Callable[[Any], dict[str, str]] | None = None,
) -> Any:
    """Create an ADK McpToolset pointed at Cloud SQL's server-side read-only toolset URL.

    Server-side toolset URLs (like `https://sqladmin.googleapis.com/mcp/readonly`)
    trim the tool catalog on Google's side (15 tools -> 6 read-only tools) before
    the response even reaches the agent.
    """
    from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

    provider = header_provider or DynamicGcpTokenProvider(
        project_id=project_id or DEFAULT_PROJECT_ID
    )
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=CLOUDSQL_READONLY_MCP_URL,
            timeout=15.0,
            sse_read_timeout=120.0,
        ),
        header_provider=provider,
    )


def _create_root_agent() -> Any:
    """Instantiate the Kestrel Dispatch agent synchronously when ADK MCP extra is installed."""
    try:
        from google.adk.agents import LlmAgent
        from google.adk.tools.mcp_tool import McpToolset  # noqa: F401
    except ImportError:
        return None

    # Gemini 3.x inference uses location="global" cleanly separated from BigQuery dataset location.
    os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
    os.environ.setdefault("GOOGLE_GENAI_USE_ENTERPRISE", "TRUE")
    os.environ.setdefault("GOOGLE_CLOUD_PROJECT", DEFAULT_PROJECT_ID)
    os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")

    return LlmAgent(
        model=DEFAULT_MODEL,
        name="kestrel_dispatch_mcp",
        description="Kestrel Couriers Dispatch analytics assistant over managed BigQuery MCP.",
        instruction=(
            "You are Dispatch, the Kestrel Couriers operations assistant. "
            f"Use the BigQuery MCP tools to inspect dataset `kestrel_ops` in project "
            f"`{DEFAULT_PROJECT_ID}`. Always check schema before querying, use "
            "`execute_sql_readonly`, and report parcel IDs, hubs, and delay hours concisely."
        ),
        tools=[build_bigquery_toolset(project_id=DEFAULT_PROJECT_ID)],
    )


root_agent = _create_root_agent()

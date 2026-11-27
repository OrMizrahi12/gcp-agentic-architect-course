"""Dynamic per-request Google auth handlers for RemoteA2aAgent."""

from __future__ import annotations

from typing import Any, Callable
from urllib.parse import urlparse

CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"


def classify_endpoint_auth(target_url: str) -> dict[str, str]:
    """Return required token type and IAM role for an A2A target URL."""
    parsed = urlparse(target_url)
    host = (parsed.hostname or "").lower()
    if host == "googleapis.com" or host.endswith(".googleapis.com"):
        return {
            "runtime": "Agent Runtime",
            "token_type": "OAuth 2.0 access token",
            "iam_role": (
                "Custom aiplatform.reasoningEngines.query + .get "
                "(or roles/aiplatform.user on target engine)"
            ),
            "extra_header": "X-Goog-User-Project",
        }
    if host.endswith(".run.app") or host.endswith(".a.run.app"):
        return {
            "runtime": "Cloud Run",
            "token_type": "Google OIDC ID token (aud = service URL)",
            "iam_role": "roles/run.invoker",
            "extra_header": "(none)",
        }
    return {
        "runtime": "Local / Custom",
        "token_type": "Bearer token (parity test)",
        "iam_role": "Local ASGI IAM gate",
        "extra_header": "X-Goog-User-Project (optional)",
    }


try:
    import httpx as _httpx

    _HttpxAuthBase = _httpx.Auth
except ImportError:  # Stdlib-only unit test fallback when httpx is absent

    class _HttpxAuthBase:  # type: ignore[no-redef]
        pass


class GoogleBearerAuth(_HttpxAuthBase):
    """Dynamic httpx.Auth refreshing Google OAuth 2.0 bearer tokens.

    Refreshes credentials whenever expired (never stores a static token)
    and sets Authorization + X-Goog-User-Project on every request.
    """

    def __init__(
        self,
        quota_project_id: str | None = None,
        credentials: Any = None,
        request_factory: Callable[[], Any] | None = None,
        token_provider: Callable[[], str] | None = None,
    ) -> None:
        self.quota_project_id = quota_project_id
        self._creds = credentials
        self._request_factory = request_factory
        self._token_provider = token_provider
        self.refresh_count = 0
        self.injected_count = 0

    def _get_fresh_token(self) -> str:
        if self._token_provider is not None:
            return self._token_provider()
        if self._creds is None:
            import google.auth

            self._creds, _ = google.auth.default(
                scopes=[CLOUD_PLATFORM_SCOPE]
            )
        if not getattr(self._creds, "valid", False) or not getattr(
            self._creds, "token", None
        ):
            req_factory = self._request_factory
            if req_factory is None:
                from google.auth.transport.requests import Request

                req_factory = Request
            self._creds.refresh(req_factory())
            self.refresh_count += 1
        return str(self._creds.token)

    def auth_flow(self, request: Any):
        token = self._get_fresh_token()
        request.headers["Authorization"] = f"Bearer {token}"
        if self.quota_project_id:
            request.headers["X-Goog-User-Project"] = self.quota_project_id
        self.injected_count += 1
        yield request


class CloudRunOidcAuth(_HttpxAuthBase):
    """Dynamic httpx.Auth fetching Google OIDC ID tokens for Cloud Run.

    Sets Authorization: Bearer <id_token> whose aud matches service_url.
    """

    def __init__(
        self,
        service_url: str,
        id_token_fetcher: Callable[[Any, str], str] | None = None,
        request_factory: Callable[[], Any] | None = None,
    ) -> None:
        parsed = urlparse(service_url)
        self.audience = f"{parsed.scheme}://{parsed.netloc}"
        self._fetcher = id_token_fetcher
        self._request_factory = request_factory
        self.injected_count = 0

    def _fetch_id_token(self) -> str:
        req_factory = self._request_factory
        if req_factory is None:
            from google.auth.transport.requests import Request

            req_factory = Request
        fetcher = self._fetcher
        if fetcher is None:
            from google.oauth2 import id_token

            fetcher = id_token.fetch_id_token
        return str(fetcher(req_factory(), self.audience))

    def auth_flow(self, request: Any):
        jwt_token = self._fetch_id_token()
        request.headers["Authorization"] = f"Bearer {jwt_token}"
        self.injected_count += 1
        yield request


def build_authenticated_httpx_client(
    target_url: str,
    quota_project_id: str | None = None,
    timeout: float = 60.0,
    token_provider: Callable[[], str] | None = None,
    credentials: Any = None,
):
    """Build an httpx.AsyncClient with dynamic auth matched to the host."""
    import httpx

    info = classify_endpoint_auth(target_url)
    if info["runtime"] == "Cloud Run" and token_provider is None:
        auth: httpx.Auth = CloudRunOidcAuth(service_url=target_url)
    else:
        auth = GoogleBearerAuth(
            quota_project_id=quota_project_id,
            credentials=credentials,
            token_provider=token_provider,
        )
    return httpx.AsyncClient(auth=auth, timeout=httpx.Timeout(timeout))

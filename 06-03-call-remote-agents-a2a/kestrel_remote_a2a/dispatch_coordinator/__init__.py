"""Kestrel Dispatch coordinator calling remote A2A agents in ADK 2.15.1."""

from .agent import (
    DEFAULT_MODEL,
    build_dispatch_coordinator,
    build_registry_resolved_claims_agent,
    build_remote_claims_agent,
    select_integration_pattern,
)
from .auth import (
    CLOUD_PLATFORM_SCOPE,
    CloudRunOidcAuth,
    GoogleBearerAuth,
    build_authenticated_httpx_client,
    classify_endpoint_auth,
)

__all__ = [
    "CLOUD_PLATFORM_SCOPE",
    "CloudRunOidcAuth",
    "DEFAULT_MODEL",
    "GoogleBearerAuth",
    "build_authenticated_httpx_client",
    "build_dispatch_coordinator",
    "build_registry_resolved_claims_agent",
    "build_remote_claims_agent",
    "classify_endpoint_auth",
    "select_integration_pattern",
]

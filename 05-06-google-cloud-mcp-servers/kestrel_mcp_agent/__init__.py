"""Kestrel Couriers Dispatch agent package for Lesson 5.6 (Google Cloud MCP servers)."""

from .agent import (
    BIGQUERY_MCP_URL,
    CLOUDSQL_READONLY_MCP_URL,
    READONLY_BQ_TOOLS,
    build_bigquery_toolset,
    build_cloudsql_readonly_toolset,
    build_gcp_mcp_headers,
    root_agent,
)

__all__ = [
    "BIGQUERY_MCP_URL",
    "CLOUDSQL_READONLY_MCP_URL",
    "READONLY_BQ_TOOLS",
    "build_bigquery_toolset",
    "build_cloudsql_readonly_toolset",
    "build_gcp_mcp_headers",
    "root_agent",
]

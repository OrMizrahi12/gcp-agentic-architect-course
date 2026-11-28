"""Production FastAPI entrypoint for Kestrel Dispatch on GKE Autopilot.

Exposes ADK 2.15.1 production ApiServer routes (/health, /list-apps,
/apps/{app}/users/{user}/sessions/{id}, /run_sse) with web=False by default.
"""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from google.adk.cli.fast_api import get_fast_api_app

AGENT_DIR = str(Path(__file__).resolve().parent)
# Production pods inject SESSION_SERVICE_URI from a Secret (e.g. Cloud SQL
# postgresql+asyncpg://... or agentengine://...). Local single-pod smoke
# runs fall back to writable /tmp so readOnlyRootFilesystem stays intact.
SESSION_SERVICE_URI = os.environ.get(
    "SESSION_SERVICE_URI",
    "sqlite+aiosqlite:////tmp/kestrel_sessions.db",
)
SERVE_WEB_INTERFACE = (
    os.environ.get("SERVE_WEB_INTERFACE", "false").strip().lower() == "true"
)
TRACE_TO_CLOUD = (
    os.environ.get("TRACE_TO_CLOUD", "false").strip().lower() == "true"
)

app: FastAPI = get_fast_api_app(
    agents_dir=AGENT_DIR,
    session_service_uri=SESSION_SERVICE_URI,
    web=SERVE_WEB_INTERFACE,
    trace_to_cloud=TRACE_TO_CLOUD,
    bind_host="0.0.0.0",
)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)

"""FastAPI entrypoint for deploying Kestrel Dispatch to Cloud Run.

Wraps ADK's get_fast_api_app() with explicit session URI validation so
production containers never silently fall back to InMemorySessionService.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

PERSISTENT_SCHEMES = (
    "postgresql+asyncpg://",
    "mysql+aiomysql://",
    "sqlite+aiosqlite://",
    "agentengine://",
)


def validate_session_service_uri(
    uri: str | None,
    *,
    require_persistent: bool = True,
) -> str:
    """Validate SESSION_SERVICE_URI before starting the Cloud Run app."""
    cleaned = (uri or "").strip()
    if not cleaned:
        if require_persistent:
            raise ValueError(
                "SESSION_SERVICE_URI is unset; refusing silent fallback "
                "to InMemorySessionService on stateless Cloud Run."
            )
        return "memory://"
    if cleaned.startswith("memory://") and require_persistent:
        raise ValueError(
            "memory:// loses conversation state on Cloud Run scale-to-zero "
            "or container restart; use DatabaseSessionService or "
            "agentengine://<id>."
        )
    if cleaned.startswith("sqlite://") and not cleaned.startswith(
        "sqlite+aiosqlite://"
    ):
        raise ValueError(
            "ADK DatabaseSessionService requires an async driver: "
            "use sqlite+aiosqlite:/// instead of sqlite:///."
        )
    if cleaned.startswith("postgresql://") and "+asyncpg" not in cleaned:
        raise ValueError(
            "ADK DatabaseSessionService requires an async Postgres driver: "
            "use postgresql+asyncpg://."
        )
    if require_persistent and not cleaned.startswith(PERSISTENT_SCHEMES):
        raise ValueError(
            f"Unsupported persistent SESSION_SERVICE_URI scheme: {cleaned}"
        )
    return cleaned


def create_app() -> Any:
    """Build the FastAPI app backed by ADK get_fast_api_app()."""
    from google.adk.cli.fast_api import get_fast_api_app

    agents_dir = str(Path(__file__).resolve().parent)
    require_persistent = os.environ.get(
        "REQUIRE_PERSISTENT_SESSIONS", "1"
    ).strip() not in ("0", "false", "False")
    session_uri = validate_session_service_uri(
        os.environ.get("SESSION_SERVICE_URI"),
        require_persistent=require_persistent,
    )
    serve_web = os.environ.get("ADK_SERVE_WEB", "0").strip() in (
        "1",
        "true",
        "True",
    )
    allowed = [
        x.strip()
        for x in os.environ.get("ALLOW_ORIGINS", "").split(",")
        if x.strip()
    ]
    app = get_fast_api_app(
        agents_dir=agents_dir,
        session_service_uri=session_uri,
        allow_origins=allowed or None,
        web=serve_web,
        trace_to_cloud=os.environ.get("TRACE_TO_CLOUD", "0") == "1",
    )

    @app.get("/status")
    async def status() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "kestrel-dispatch",
            "session_backend": session_uri.split("://", 1)[0],
            "revision": os.environ.get("K_REVISION", "local"),
        }

    return app


if __name__ == "__main__":
    import uvicorn

    app = create_app()
    port = int(os.environ.get("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)

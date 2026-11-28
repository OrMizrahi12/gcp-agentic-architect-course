"""Kestrel Dispatch Policy Reader — ADK 2.15.1 Agent Identity lab.

Uses Application Default Credentials (google.cloud.storage.Client()).
When deployed to Agent Runtime with identity_type=AGENT_IDENTITY, ADC
automatically authenticates with the agent's SPIFFE X.509 identity.
"""

from __future__ import annotations

import os
from typing import Any

from google.adk.agents import Agent

DEFAULT_MODEL = os.environ.get("KESTREL_MODEL", "gemini-3.8-flash")
# Gemini 3.x inference uses location="global" even when runtime is regional.
os.environ["GOOGLE_CLOUD_LOCATION"] = os.environ.get(
    "KESTREL_MODEL_LOCATION", "global"
)
_STORAGE_CLIENT_FACTORY: Any = None


def _get_storage_client() -> Any:
    """Return a GCS client backed by Agent Identity ADC at runtime."""
    if _STORAGE_CLIENT_FACTORY is not None:
        return _STORAGE_CLIENT_FACTORY()
    from google.cloud import storage

    return storage.Client()


def read_policy_object(bucket_name: str, object_name: str) -> dict:
    """Read a UTF-8 text object from Cloud Storage using agent ADC.

    Args:
        bucket_name: Target GCS bucket name (without gs:// prefix).
        object_name: Object path inside the bucket.

    Returns:
        Dict with status 'ok' and excerpt, or 'denied' on 403 error.
    """
    clean_bucket = bucket_name.removeprefix("gs://").strip("/")
    clean_object = object_name.lstrip("/")
    try:
        client = _get_storage_client()
        blob = client.bucket(clean_bucket).blob(clean_object)
        text = blob.download_as_text(encoding="utf-8")
        return {
            "status": "ok",
            "http_code": 200,
            "bucket": clean_bucket,
            "object": clean_object,
            "bytes": len(text.encode("utf-8")),
            "excerpt": text.strip()[:160],
        }
    except Exception as exc:
        code = getattr(exc, "code", None)
        msg = str(exc)
        is_forbidden = (
            code == 403
            or "403" in msg
            or "PermissionDenied" in msg
            or "does not have storage.objects.get" in msg
        )
        if is_forbidden:
            return {
                "status": "denied",
                "http_code": 403,
                "bucket": clean_bucket,
                "object": clean_object,
                "error": f"403 PermissionDenied: {msg}",
            }
        return {
            "status": "error",
            "http_code": code or 500,
            "bucket": clean_bucket,
            "object": clean_object,
            "error": msg,
        }


root_agent = Agent(
    model=DEFAULT_MODEL,
    name="kestrel_policy_reader",
    description=(
        "Kestrel Dispatch helper that reads approved policy documents "
        "from Cloud Storage using its own Agent Identity."
    ),
    instruction=(
        "You are Kestrel Couriers' Dispatch policy reader. When asked "
        "to inspect a document, call read_policy_object(bucket_name, "
        "object_name) and report the exact status ('ok' or 'denied'), "
        "HTTP code, and either the policy excerpt or the 403 reason."
    ),
    tools=[read_policy_object],
)

#!/usr/bin/env python3
"""OpenTelemetry GenAI & structured logging setup for ADK 2.15.1.

Demonstrates:
  1. Safe default Agent Runtime telemetry env vars (NO_CONTENT vs
     EVENT_ONLY opt-in and optional GCS multimodal offload hook).
  2. ADK 2.15.1 TelemetryConfig / ContentCapturingMode + GCP exporter
     hooks (google.adk.telemetry.google_cloud & setup).
  3. Structured JSON logging injecting logging.googleapis.com/trace,
     logging.googleapis.com/spanId, and trace_sampled for Cloud Logging
     correlation (instead of unstructured print()).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from typing import Any

VALID_CAPTURE_MODES = (
    "NO_CONTENT",
    "EVENT_ONLY",
    "SPAN_ONLY",
    "SPAN_AND_EVENT",
)
SEMCONV_OPT_IN = "gen_ai_latest_experimental"
TRACE_FIELD = "logging.googleapis.com/trace"
SPAN_FIELD = "logging.googleapis.com/spanId"
SAMPLED_FIELD = "logging.googleapis.com/trace_sampled"


def build_runtime_telemetry_env(
    capture_mode: str = "NO_CONTENT",
    upload_gcs_uri: str | None = None,
) -> dict[str, str]:
    """Return verified Agent Runtime + ADK 2.15.1 telemetry env vars."""
    mode = capture_mode.upper().strip()
    if mode not in VALID_CAPTURE_MODES:
        raise ValueError(
            f"Unsupported capture_mode {capture_mode!r}; "
            f"expected one of {VALID_CAPTURE_MODES}"
        )
    env: dict[str, str] = {
        "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
        "OTEL_SEMCONV_STABILITY_OPT_IN": SEMCONV_OPT_IN,
        "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT": mode,
        "ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS": (
            "true" if mode in ("SPAN_ONLY", "SPAN_AND_EVENT") else "false"
        ),
    }
    if upload_gcs_uri:
        if not upload_gcs_uri.startswith("gs://"):
            raise ValueError("upload_gcs_uri must start with 'gs://'")
        env["OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK"] = "upload"
        env["OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT"] = "jsonl"
        env["OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH"] = upload_gcs_uri
    return env


def evaluate_privacy_preflight(env_vars: dict[str, str]) -> dict[str, Any]:
    """Audit telemetry env vars for prompt/PII exposure and governance."""
    enabled = (
        env_vars.get("GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY", "")
        .lower()
        == "true"
    )
    mode = (
        env_vars.get(
            "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT",
            "NO_CONTENT",
        )
        .upper()
        .strip()
        or "NO_CONTENT"
    )
    if mode in ("TRUE", "1"):
        mode = "EVENT_ONLY"
    if mode not in VALID_CAPTURE_MODES:
        raise ValueError(f"Invalid content capture mode: {mode!r}")

    hook = env_vars.get("OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK", "")
    gcs_path = env_vars.get(
        "OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH", ""
    )
    legacy_spans = (
        env_vars.get("ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS", "false")
        .lower()
        in ("true", "1")
    )
    captures_prompts = (
        mode != "NO_CONTENT" or hook == "upload" or legacy_spans
    )
    captures_user_id = mode in ("EVENT_ONLY", "SPAN_AND_EVENT")
    requires_governance = captures_prompts or captures_user_id

    if not enabled:
        posture = "DISABLED"
    elif mode == "NO_CONTENT" and not hook and not legacy_spans:
        posture = "SAFE_METADATA_ONLY"
    elif mode == "NO_CONTENT" and hook == "upload" and gcs_path:
        posture = "GCS_OFFLOAD_GOVERNED"
    elif mode == "EVENT_ONLY":
        posture = "PROMPTS_IN_LOGS_GOVERNED"
    else:
        posture = "PROMPTS_IN_SPANS_HIGH_RISK"

    controls: list[str] = []
    if requires_governance:
        controls.extend([
            "Sensitive Data Protection (PII redaction)",
            "Model Armor prompt/response screening",
            "End-user consent & log/bucket retention policy",
        ])
    else:
        controls.append("Metadata, timing, and token counts only")

    return {
        "telemetry_enabled": enabled,
        "capture_mode": mode,
        "gcs_offload": bool(hook == "upload" and gcs_path),
        "gcs_base_path": gcs_path,
        "captures_prompts_and_responses": captures_prompts,
        "captures_user_id": captures_user_id,
        "requires_pii_governance": requires_governance,
        "posture": posture,
        "controls": controls,
    }


def build_adk_telemetry_config(
    capture_mode: str = "NO_CONTENT",
) -> dict[str, Any]:
    """Instantiate ADK 2.15.1 TelemetryConfig if present, else fallback."""
    mode = capture_mode.upper().strip()
    if mode not in VALID_CAPTURE_MODES:
        raise ValueError(f"Unsupported capture_mode: {capture_mode!r}")

    try:
        import google.adk
        from google.adk.telemetry import (
            ContentCapturingMode,
            TelemetryConfig,
            google_cloud,
            setup,
        )

        enum_mode = ContentCapturingMode(mode)
        cfg = TelemetryConfig(
            genai_semconv_stability_opt_in="experimental",
            capture_message_content=enum_mode,
        )
        return {
            "adk_installed": True,
            "adk_version": google.adk.__version__,
            "resolved_mode": cfg.resolved_content_capturing_mode.value,
            "experimental_semconv": (
                cfg.should_use_experimental_genai_semconv
            ),
            "logs_contain_content": cfg.should_add_content_to_logs,
            "spans_contain_content": (
                cfg.should_add_content_to_experimental_spans
            ),
            "exporter_fn": f"{google_cloud.__name__}.get_gcp_exporters",
            "provider_fn": f"{setup.__name__}.maybe_set_otel_providers",
        }
    except ImportError:
        log_modes = ("EVENT_ONLY", "SPAN_AND_EVENT")
        span_modes = ("SPAN_ONLY", "SPAN_AND_EVENT")
        return {
            "adk_installed": False,
            "adk_version": "stdlib-fallback",
            "resolved_mode": mode,
            "experimental_semconv": True,
            "logs_contain_content": mode in log_modes,
            "spans_contain_content": mode in span_modes,
            "exporter_fn": (
                "google.adk.telemetry.google_cloud.get_gcp_exporters"
            ),
            "provider_fn": (
                "google.adk.telemetry.setup.maybe_set_otel_providers"
            ),
        }


def format_structured_log(
    project_id: str,
    trace_id: str,
    span_id: str,
    severity: str,
    message: str,
    *,
    sampled: bool = True,
    extra_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a Cloud Logging structured JSON entry tied to a trace span."""
    record: dict[str, Any] = {
        "severity": severity.upper(),
        "message": message,
        TRACE_FIELD: f"projects/{project_id}/traces/{trace_id}",
        SPAN_FIELD: span_id,
        SAMPLED_FIELD: sampled,
    }
    if extra_fields:
        record.update(extra_fields)
    return record


class StructuredTraceFormatter(logging.Formatter):
    """JSON logging formatter that injects Cloud Trace correlation keys."""

    def __init__(self, project_id: str) -> None:
        super().__init__()
        self.project_id = project_id

    def format(self, record: logging.LogRecord) -> str:
        trace_id = getattr(record, "trace_id", "")
        span_id = getattr(record, "span_id", "")
        sampled = bool(getattr(record, "trace_sampled", True))
        extra = getattr(record, "extra_fields", None)
        payload = format_structured_log(
            project_id=self.project_id,
            trace_id=trace_id,
            span_id=span_id,
            severity=record.levelname,
            message=record.getMessage(),
            sampled=sampled,
            extra_fields=extra if isinstance(extra, dict) else None,
        )
        return json.dumps(payload, separators=(",", ":"))


def configure_structured_logger(
    project_id: str,
    name: str = "kestrel.dispatch",
) -> logging.Logger:
    """Return a logger writing single-line Cloud Logging JSON to stdout."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredTraceFormatter(project_id))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect ADK 2.15.1 telemetry setup & structured logs."
    )
    parser.add_argument(
        "--mode",
        default="NO_CONTENT",
        choices=VALID_CAPTURE_MODES,
        help="OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT mode",
    )
    parser.add_argument(
        "--gcs-uri",
        default=None,
        help="Optional gs:// bucket/path for multimodal completion offload",
    )
    args = parser.parse_args(argv)

    env = build_runtime_telemetry_env(args.mode, args.gcs_uri)
    preflight = evaluate_privacy_preflight(env)
    adk_info = build_adk_telemetry_config(args.mode)
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab")
    sample_log = format_structured_log(
        project_id=project,
        trace_id="4bf92f3577b34da6a3ce929d0e0e4736",
        span_id="c300000000000002",
        severity="WARNING",
        message="Carrier API 503 on attempt 1; retry succeeded",
        extra_fields={"tool": "check_carrier_api", "retry_ms": 2120},
    )

    print("KESTREL DISPATCH — TELEMETRY SETUP (ADK 2.15.1)")
    print("=" * 72)
    print(f"Capture mode : {preflight['capture_mode']}")
    print(f"Posture      : {preflight['posture']}")
    print(f"ADK runtime  : {adk_info['adk_version']}")
    print("-" * 72)
    for k, v in env.items():
        print(f"  {k}={v}")
    print("-" * 72)
    print("Structured JSON log keys (correlates with Cloud Trace):")
    for k, v in sample_log.items():
        line = f"  {k}: {v}"
        if len(line) <= 74:
            print(line)
        else:
            print(f"  {k}:")
            print(f"    {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

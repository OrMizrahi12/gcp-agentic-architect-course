# Lesson 8.6 — See inside the agent: logs, traces and metrics

This folder contains the complete **Kestrel Couriers Dispatch** OpenTelemetry observability lab (`google-adk==2.15.1`), span waterfall and latency attribution inspector, structured Cloud Logging correlation formatter, privacy preflight & least-privilege IAM verifier, `$0.00/hr` cleanup script, 7-test automated verification suite, and Exam Section `4.2` study card for **Lesson 8.6: See inside the agent: logs, traces and metrics** in the *Google Cloud Certified Professional Agentic Architect* course.

All Agent Runtime observability settings (`GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY`, `OTEL_SEMCONV_STABILITY_OPT_IN`, `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT`, GCS multimodal upload hook), ADK `2.15.1` telemetry hooks (`adk deploy agent_engine --otel_to_cloud`, `TelemetryConfig`, `ContentCapturingMode`, `BigQueryAgentAnalyticsPlugin`), Cloud Logging structured trace keys (`logging.googleapis.com/trace`, `spanId`, `trace_sampled`), Cloud Monitoring built-in `aiplatform.googleapis.com/ReasoningEngine` metrics, Cloud Audit Logs (`protoPayload`), and Emit vs Read IAM roles were verified against official Google Cloud and ADK documentation on **November 26, 2026**.

## Files in this kit

- [`sample_kestrel_trace.json`](sample_kestrel_trace.json) — Realistic ADK `2.15.1` OpenTelemetry GenAI trace (`4,200 ms` turn across `invocation` -> `invoke_agent kestrel_dispatch` -> `call_llm` / `generate_content` -> `execute_tool lookup_parcel` -> `execute_tool check_carrier_api` -> `call_llm`, totaling `2,060` input and `260` output tokens, `960` cache-read tokens) plus the correlated structured JSON `503` retry warning log.
- [`telemetry_setup.py`](telemetry_setup.py) — Builds Agent Runtime & ADK `2.15.1` telemetry environment variables (`NO_CONTENT` safe default vs `EVENT_ONLY` opt-in vs GCS JSONL offload hook), instantiates live `google.adk.telemetry.TelemetryConfig` / `ContentCapturingMode` when `google-adk==2.15.1` is installed (with clean stdlib fallback), provides `StructuredTraceFormatter` injecting `logging.googleapis.com/trace`, `spanId`, and `trace_sampled`, and evaluates privacy preflight posture.
- [`trace_waterfall_inspector.py`](trace_waterfall_inspector.py) — Zero-dependency CLI (`--step waterfall | breakdown | logs | metrics | privacy | all`) printing the ASCII span waterfall, quantified model vs tool vs orchestration latency attribution (`2,800 ms` / `66.7%` tool vs `1,100 ms` / `26.2%` model vs `300 ms` / `7.1%` overhead -> `TOOL-BOUND`), exact Cloud Logging Logs Explorer and REST endpoint filters, built-in & OTel metrics + BigQuery patterns, and privacy preflight + Emit vs Read IAM table.
- [`observability-field-card.md`](observability-field-card.md) — Concise Exam Section `4.2` study sheet mapping all four signals (Traces, Structured Logs, Metrics, Cloud Audit Logs), telemetry env vars, privacy modes, BigQuery patterns, least-privilege IAM roles, and four named Section `4.2` exam traps.
- [`test_observability_lab.py`](test_observability_lab.py) — 7 unit tests verifying exact waterfall timing and token math, `TOOL-BOUND` vs `MODEL-BOUND` classification, Cloud Logging filter and structured JSON correlation, `NO_CONTENT` vs `EVENT_ONLY` vs GCS offload preflight, ADK `2.15.1` telemetry config hooks, CLI/field-card formatting, and cleanup hygiene.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default, `--apply` to delete) removing any optional lab log-based metric, Log Router sink, and local temporary outputs back to `$0.00/hr` idle spend.

## Quick start (local, `$0.00/hr`)

```bash
# 1. Inspect safe NO_CONTENT telemetry setup & structured JSON trace-log record
python3 telemetry_setup.py --mode NO_CONTENT

# 2. Walk every step of the Kestrel Dispatch observability workflow
python3 trace_waterfall_inspector.py --step waterfall
python3 trace_waterfall_inspector.py --step breakdown
python3 trace_waterfall_inspector.py --step logs
python3 trace_waterfall_inspector.py --step metrics
python3 trace_waterfall_inspector.py --step privacy

# 3. Run all 7 unit tests (works with stdlib unittest or uv + ADK 2.15.1)
python3 -m unittest test_observability_lab.py -v
uv run --with "google-adk==2.15.1" --with pytest pytest -v test_observability_lab.py

# 4. Preview cleanup (confirms $0.00/hr idle)
./cleanup.sh --dry-run
```

## Optional live cleanup (`$0.00/hr`)

If you create the optional log-based metric (`kestrel_tool_calling_count`) or BigQuery Log Router sink (`kestrel-agent-audit-sink`) in your own lab project (`GOOGLE_CLOUD_PROJECT`), run:

```bash
GOOGLE_CLOUD_PROJECT="your-lab-project" ./cleanup.sh --apply
```

## Official documentation (verified 2026-11-26)

- **Gemini Enterprise Agent Platform — Set up tracing:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/tracing
- **Gemini Enterprise Agent Platform — Set up logging:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/logging
- **Gemini Enterprise Agent Platform — Set up monitoring:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/monitoring
- **ADK — Google Cloud Trace observability:** https://adk.dev/integrations/cloud-trace/
- **ADK — BigQuery Agent Analytics plugin:** https://adk.dev/integrations/bigquery-agent-analytics/
- **Google Cloud Observability — Collect and view multimodal prompts and responses:** https://docs.cloud.google.com/stackdriver/docs/instrumentation/collect-view-multimodal-prompts-responses
- **Cloud Logging — Structured logging (`logging.googleapis.com/trace` & `spanId`):** https://docs.cloud.google.com/logging/docs/structured-logging
- **Cloud Logging — Logs-based metrics:** https://docs.cloud.google.com/logging/docs/logs-based-metrics
- **Cloud Logging — Route logs to supported destinations (BigQuery):** https://docs.cloud.google.com/logging/docs/export/configure_export_v2
- **Cloud Audit Logs overview (`protoPayload`, Data Access & MCP):** https://docs.cloud.google.com/logging/docs/audit
- **Cloud Trace IAM (`roles/cloudtrace.agent`, `roles/telemetry.tracesWriter`, `roles/cloudtrace.user`):** https://docs.cloud.google.com/trace/docs/iam
- **Cloud Logging Access Control (`roles/logging.logWriter`, `roles/logging.viewer`, `roles/logging.privateLogViewer`):** https://docs.cloud.google.com/logging/docs/access-control
- **Cloud Monitoring Access Control (`roles/monitoring.metricWriter`, `roles/monitoring.viewer`):** https://docs.cloud.google.com/monitoring/access-control

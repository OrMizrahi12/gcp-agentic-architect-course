# Exam Section 4.2 Field Card: Agent Observability (L8.6)
========================================================================

## 1. Four Signals at a Glance
Signal          | Primary Question Answered            | GCP Service
----------------+--------------------------------------+----------------
Traces          | Where did this turn spend time?      | Cloud Trace
Structured Logs | What happened inside span X?         | Cloud Logging
Metrics         | Is latency/error rate trending up?   | Cloud Monitoring
Cloud Audit Log | Who modified or accessed resource Y? | Cloud Audit Logs

* Cloud Audit Logs use immutable protoPayload (Admin Activity, System
  Event always on; Policy Denied default on; Data Access opt-in except
  BigQuery — includes MCP servers: SERVICE.googleapis.com/mcp).

## 2. Telemetry Env Vars & Privacy Modes (ADK 2.15.1 / Agent Runtime)
- GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY="true"
    Enables traces, logs & ADK >=2.6.0 OTel metrics (NO prompt text!).
- OTEL_SEMCONV_STABILITY_OPT_IN="gen_ai_latest_experimental"
    Emits OTel GenAI semconv spans (generate_content, execute_tool).
- OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT:
    NO_CONTENT (safe default) -> timing, span tree, token counts only.
    EVENT_ONLY (opt-in)       -> logs prompts, responses & user.id
                                 (requires SDP + Model Armor + consent).
- GCS multimodal offload hook (keeps spans lean with NO_CONTENT):
    OTEL_INSTRUMENTATION_GENAI_COMPLETION_HOOK="upload"
    OTEL_INSTRUMENTATION_GENAI_UPLOAD_FORMAT="jsonl"
    OTEL_INSTRUMENTATION_GENAI_UPLOAD_BASE_PATH="gs://BUCKET/PATH"
- CLI flag: adk deploy agent_engine --otel_to_cloud (sets
  ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false; replaces --trace_to_cloud).

## 3. Span Hierarchy, Correlation & Long-Term BigQuery Auditing
- ADK 2.15.1 spans: invocation -> invoke_agent -> call_llm /
  generate_content -> execute_tool (tokens: gen_ai.usage.input_tokens).
- Structured JSON keys: logging.googleapis.com/trace,
  logging.googleapis.com/spanId, logging.googleapis.com/trace_sampled.
- Agent Runtime resource: aiplatform.googleapis.com/ReasoningEngine
  (labels: resource_container, location, reasoning_engine_id).
- Long-term SQL: (1) Log Router Sink -> write-enabled BigQuery dataset
  (never a read-only linked dataset), or (2) BigQueryAgentAnalyticsPlugin
  via Storage Write API (inherits ambient trace_id; zero dup spans).

## 4. Least-Privilege IAM Roles (Emit vs Read)
Direction | Traces                   | Logs                    | Metrics
----------+--------------------------+-------------------------+--------
Emit (SA) | roles/cloudtrace.agent   | roles/logging.logWriter | metric-
          | (telemetry.tracesWriter) |                         | Writer
Read      | roles/cloudtrace.user    | roles/logging.viewer*   | viewer
* Data Access audit logs require roles/logging.privateLogViewer!

## 5. Four Named Exam Section 4.2 Traps
1. Blaming the LLM before reading the span waterfall (call_llm vs
   execute_tool — a 4.2s turn can hide 2.8s in one external tool!).
2. Assuming ENABLE_TELEMETRY="true" logs prompt text (default is
   NO_CONTENT; opt in with EVENT_ONLY + PII/SDP governance).
3. Using plain print() for debugging (lands as textPayload on
   reasoning_engine_stdout with zero trace_id / spanId correlation).
4. Missing roles/cloudtrace.agent (or roles/telemetry.tracesWriter) on
   a custom runtime SA — traces silently fail to appear in Cloud Trace!

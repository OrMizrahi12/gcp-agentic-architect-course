#!/usr/bin/env python3
"""Kestrel Dispatch OpenTelemetry trace waterfall & observability inspector.

Stdlib-only CLI (<= 76 cols/line) parsing an OTel GenAI trace JSON from a
multi-step ADK 2.15.1 turn to:
  1. waterfall : render ASCII parent-child span timeline + token counts
  2. breakdown : compute Model vs Tool vs Orchestration latency attribution
  3. logs      : correlate trace_id & span_id to Cloud Logging queries
  4. metrics   : map built-in, ADK OTel, log-based & BigQuery analytics
  5. privacy   : preflight NO_CONTENT vs EVENT_ONLY vs GCS offload + IAM
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from telemetry_setup import (
    build_runtime_telemetry_env,
    evaluate_privacy_preflight,
)

DEFAULT_TRACE = Path(__file__).resolve().parent / "sample_kestrel_trace.json"
MAX_WIDTH = 76


def load_trace(path: Path = DEFAULT_TRACE) -> dict[str, Any]:
    """Load and lightly validate an OTel GenAI trace JSON fixture."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not data.get("spans"):
        raise ValueError("Trace JSON must contain at least one span")
    return data


def compute_latency_breakdown(trace: dict[str, Any]) -> dict[str, Any]:
    """Compute exact Model vs Tool vs Orchestration timing & bottleneck."""
    spans: list[dict[str, Any]] = trace["spans"]
    root = next(
        (s for s in spans if s.get("parent_span_id") is None),
        spans[0],
    )
    total_ms = int(root["end_ms"]) - int(root["start_ms"])
    if total_ms <= 0:
        raise ValueError("Root span duration must be positive")

    model_spans = [s for s in spans if s.get("category") == "model"]
    tool_spans = [s for s in spans if s.get("category") == "tool"]

    model_ms = sum(int(s["end_ms"]) - int(s["start_ms"]) for s in model_spans)
    tool_ms = sum(int(s["end_ms"]) - int(s["start_ms"]) for s in tool_spans)
    overhead_ms = total_ms - model_ms - tool_ms

    in_tokens = sum(
        int(s.get("attributes", {}).get("gen_ai.usage.input_tokens", 0))
        for s in model_spans
    )
    out_tokens = sum(
        int(s.get("attributes", {}).get("gen_ai.usage.output_tokens", 0))
        for s in model_spans
    )
    cache_read_tokens = sum(
        int(
            s.get("attributes", {}).get(
                "gen_ai.usage.cache_read.input_tokens", 0
            )
        )
        for s in model_spans
    )

    leaf_spans = model_spans + tool_spans
    slowest = max(
        leaf_spans,
        key=lambda s: int(s["end_ms"]) - int(s["start_ms"]),
    )
    slowest_ms = int(slowest["end_ms"]) - int(slowest["start_ms"])

    if tool_ms >= model_ms and tool_ms >= overhead_ms:
        bottleneck = "TOOL-BOUND"
    elif model_ms >= tool_ms and model_ms >= overhead_ms:
        bottleneck = "MODEL-BOUND"
    else:
        bottleneck = "ORCHESTRATION-BOUND"

    return {
        "total_ms": total_ms,
        "model_ms": model_ms,
        "tool_ms": tool_ms,
        "overhead_ms": overhead_ms,
        "model_pct": round(100.0 * model_ms / total_ms, 1),
        "tool_pct": round(100.0 * tool_ms / total_ms, 1),
        "overhead_pct": round(100.0 * overhead_ms / total_ms, 1),
        "input_tokens": in_tokens,
        "output_tokens": out_tokens,
        "total_tokens": in_tokens + out_tokens,
        "cache_read_tokens": cache_read_tokens,
        "bottleneck": bottleneck,
        "slowest_span_id": slowest["span_id"],
        "slowest_span_name": slowest["name"],
        "slowest_span_ms": slowest_ms,
        "slowest_span_pct": round(100.0 * slowest_ms / total_ms, 1),
        "model_calls": len(model_spans),
        "tool_calls": len(tool_spans),
    }


def _span_depths(spans: list[dict[str, Any]]) -> dict[str, int]:
    parents = {s["span_id"]: s.get("parent_span_id") for s in spans}
    depths: dict[str, int] = {}
    for sid in parents:
        d = 0
        cur = parents[sid]
        while cur is not None and d < 8:
            d += 1
            cur = parents.get(cur)
        depths[sid] = d
    return depths


def render_waterfall(trace: dict[str, Any]) -> str:
    """Render an ASCII span waterfall strictly <= 76 columns wide."""
    spans = trace["spans"]
    stats = compute_latency_breakdown(trace)
    total_ms = stats["total_ms"]
    depths = _span_depths(spans)
    bar_w = 28

    lines = [
        "STEP 1: CLOUD TRACE WATERFALL (ADK 2.15.1 / OTEL GENAI)",
        "=" * 74,
        f"Trace: {trace['trace_id']}  Total: {total_ms / 1000:.2f} s",
        f"Agent: kestrel_dispatch  Session: {trace['session_id']}",
        "-" * 74,
        f"{'SPAN':<28} {'TIMELINE (0.0s .. 4.2s)':<28} {'MS':>5} {'TOK':>9}",
        "-" * 74,
    ]

    for sp in spans:
        dur = int(sp["end_ms"]) - int(sp["start_ms"])
        depth = depths[sp["span_id"]]
        prefix = "  " * depth
        raw_name = sp["name"].replace("execute_tool ", "tool:")
        raw_name = raw_name.replace("invoke_agent ", "agent:")
        label = (prefix + raw_name)[:28]

        start_col = int(round((int(sp["start_ms"]) / total_ms) * bar_w))
        end_col = int(round((int(sp["end_ms"]) / total_ms) * bar_w))
        if end_col <= start_col:
            end_col = min(bar_w, start_col + 1)
        ch = "#" if sp["category"] == "tool" else (
            "=" if sp["category"] == "model" else "-"
        )
        bar = (
            "." * start_col
            + ch * (end_col - start_col)
            + "." * (bar_w - end_col)
        )
        attrs = sp.get("attributes", {})
        if sp["category"] == "model":
            tok = (
                f"{attrs.get('gen_ai.usage.input_tokens', 0)}/"
                f"{attrs.get('gen_ai.usage.output_tokens', 0)}"
            )
        else:
            tok = "-"
        lines.append(f"{label:<28} {bar:<28} {dur:>5} {tok:>9}")

    lines.extend([
        "-" * 74,
        "Legend: [=] model (call_llm)  [#] tool (execute_tool)  [-] wrapper",
        (
            f"Tokens: in={stats['input_tokens']} out={stats['output_tokens']} "
            f"total={stats['total_tokens']} "
            f"(cache_read={stats['cache_read_tokens']})"
        ),
    ])
    return "\n".join(lines)


def render_breakdown(trace: dict[str, Any]) -> str:
    """Render latency attribution separating model vs tool vs overhead."""
    stats = compute_latency_breakdown(trace)

    def _bar(pct: float) -> str:
        filled = int(round(pct / 5.0))
        return "[" + ("#" * filled) + ("." * (20 - filled)) + "]"

    lines = [
        "STEP 2: LATENCY ATTRIBUTION (MODEL VS TOOL VS OVERHEAD)",
        "=" * 74,
        f"Turn total : {stats['total_ms']} ms ({stats['total_ms']/1000:.2f} s)",
        "-" * 74,
        (
            f"Tool time  : {stats['tool_ms']:>4} ms ({stats['tool_pct']:>4.1f}%) "
            f"{_bar(stats['tool_pct'])}  ({stats['tool_calls']} tools)"
        ),
        (
            f"Model time : {stats['model_ms']:>4} ms ({stats['model_pct']:>4.1f}%) "
            f"{_bar(stats['model_pct'])}  ({stats['model_calls']} calls)"
        ),
        (
            f"Overhead   : {stats['overhead_ms']:>4} ms ({stats['overhead_pct']:>4.1f}%) "
            f"{_bar(stats['overhead_pct'])}  (orchestration)"
        ),
        "-" * 74,
        f"Verdict    : {stats['bottleneck']}",
        (
            f"Slowest    : {stats['slowest_span_name']} "
            f"({stats['slowest_span_ms']} ms / {stats['slowest_span_pct']}%)"
        ),
        "Takeaway   : Swapping Gemini trims <=1.10s; fix check_carrier_api!",
    ]
    return "\n".join(lines)


def build_cloud_logging_filter(
    trace: dict[str, Any],
    span_id: str | None = None,
) -> str:
    """Build exact Cloud Logging Logs Explorer filter for trace/span."""
    project = trace["project_id"]
    trace_path = f"projects/{project}/traces/{trace['trace_id']}"
    parts = [
        f'resource.type="{trace["resource_type"]}"',
        f'resource.labels.reasoning_engine_id="{trace["reasoning_engine_id"]}"',
        f'trace="{trace_path}"',
    ]
    if span_id:
        parts.append(f'spanId="{span_id}"')
    return " AND ".join(parts)


def render_logs(trace: dict[str, Any]) -> str:
    """Render Cloud Trace -> Cloud Logging correlation & query filters."""
    stats = compute_latency_breakdown(trace)
    slow_span = stats["slowest_span_id"]
    proj = trace["project_id"]
    tid = trace["trace_id"]
    log_entry = trace["correlated_logs"][0]

    lines = [
        "STEP 3: TRACE-TO-LOG CORRELATION (CLOUD LOGGING)",
        "=" * 74,
        "1) Structured JSON log emitted inside execute_tool check_carrier_api:",
        f'   "severity": "{log_entry["severity"]}",',
        f'   "logging.googleapis.com/trace":',
        f'     "projects/{proj}/traces/{tid}",',
        f'   "logging.googleapis.com/spanId": "{slow_span}",',
        f'   "logging.googleapis.com/trace_sampled": true,',
        f'   "tool": "{log_entry["tool"]}", "upstream_status": 503',
        "-" * 74,
        "2) Logs Explorer filter (all logs for this slow span):",
        f'resource.type="{trace["resource_type"]}"',
        f'AND resource.labels.reasoning_engine_id="{trace["reasoning_engine_id"]}"',
        f'AND trace="projects/{proj}/traces/{tid}"',
        f'AND spanId="{slow_span}"',
        "-" * 74,
        "3) Runtime REST operation filters:",
        "   POST /api/reasoning_engine        (sync/async query)",
        "   POST /api/stream_reasoning_engine (streaming query)",
        "   POST /api/bidi_reasoning_engine   (bidi streaming)",
        "4) Why print() fails: lands as textPayload in reasoning_engine_stdout",
        "   with NO trace or spanId link in Cloud Trace Waterfall!",
    ]
    return "\n".join(lines)


def render_metrics(trace: dict[str, Any]) -> str:
    """Render Cloud Monitoring, Log-based Metrics & BigQuery analytics map."""
    lines = [
        "STEP 4: METRICS, LOG-BASED METRICS & BIGQUERY ANALYTICS",
        "=" * 74,
        f"Monitored Resource: {trace['resource_type']}",
        "Labels: resource_container, location, reasoning_engine_id",
        "-" * 74,
        "1) Built-in Agent Runtime metrics (always on, zero config):",
        "   - aiplatform.googleapis.com/reasoning_engine/request_count",
        "   - aiplatform.googleapis.com/reasoning_engine/request_latencies",
        "   - aiplatform.googleapis.com/reasoning_engine/cpu/allocation_time",
        "   - aiplatform.googleapis.com/reasoning_engine/memory/allocation_time",
        "2) ADK >= 2.6.0 OTel GenAI metrics (via ENABLE_TELEMETRY=true):",
        "   - gen_ai.client.inference.usage.{input_tokens,output_tokens}",
        "   - gen_ai.invoke_agent.duration  |  gen_ai.execute_tool.duration",
        "3) Log-based metric (custom counter/distribution in Cloud Monitoring):",
        "   - logging.googleapis.com/user/tool_calling_count",
        "   - Caveat: quiet intervals create zero-data gaps in alert policies",
        "4) Long-term auditing & token cost SQL in BigQuery (2 patterns):",
        "   A) Log Router Sink -> write-enabled BQ dataset (NOT linked dataset)",
        "   B) ADK BigQueryAgentAnalyticsPlugin -> BQ Storage Write API",
        "      (inherits ambient OTel trace_id; zero duplicate Trace spans)",
    ]
    return "\n".join(lines)


def render_privacy(trace: dict[str, Any]) -> str:
    """Render telemetry privacy preflight & least-privilege IAM roles."""
    safe_pf = evaluate_privacy_preflight(
        build_runtime_telemetry_env("NO_CONTENT")
    )
    event_pf = evaluate_privacy_preflight(
        build_runtime_telemetry_env("EVENT_ONLY")
    )
    gcs_pf = evaluate_privacy_preflight(
        build_runtime_telemetry_env(
            "NO_CONTENT",
            upload_gcs_uri="gs://kestrel-paa-lab-otel/dispatch",
        )
    )

    lines = [
        "STEP 5: CONTENT CAPTURE PRIVACY PREFLIGHT & LEAST-PRIVILEGE IAM",
        "=" * 74,
        "Mode / Hook        Prompts?  user.id?  Posture",
        "-" * 74,
        (
            f"{'NO_CONTENT (def)':<18} {str(safe_pf['captures_prompts_and_responses']):<9} "
            f"{str(safe_pf['captures_user_id']):<9} {safe_pf['posture']}"
        ),
        (
            f"{'EVENT_ONLY':<18} {str(event_pf['captures_prompts_and_responses']):<9} "
            f"{str(event_pf['captures_user_id']):<9} {event_pf['posture']}"
        ),
        (
            f"{'NO_CONTENT + GCS':<18} {str(gcs_pf['captures_prompts_and_responses']):<9} "
            f"{str(gcs_pf['captures_user_id']):<9} {gcs_pf['posture']}"
        ),
        "-" * 74,
        "IAM Emit (Runtime SA / Agent)   | IAM Read (Engineers / SREs)",
        "  roles/cloudtrace.agent        |   roles/cloudtrace.user",
        "  roles/logging.logWriter       |   roles/logging.viewer",
        "  roles/monitoring.metricWriter |   roles/monitoring.viewer",
        "  (OTLP: roles/telemetry.writer)|   Data Access: privateLogViewer",
        "-" * 74,
        "Note: EVENT_ONLY logs prompts, responses & user.id (ADK 2.1+).",
        "Pair with Sensitive Data Protection & Model Armor before enabling!",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect Kestrel Dispatch OTel traces, logs & metrics."
    )
    parser.add_argument(
        "--step",
        default="all",
        choices=("waterfall", "breakdown", "logs", "metrics", "privacy", "all"),
        help="Inspection step to render",
    )
    parser.add_argument(
        "--trace",
        type=Path,
        default=DEFAULT_TRACE,
        help="Path to OTel GenAI trace JSON",
    )
    args = parser.parse_args(argv)
    trace = load_trace(args.trace)

    dispatch = {
        "waterfall": render_waterfall,
        "breakdown": render_breakdown,
        "logs": render_logs,
        "metrics": render_metrics,
        "privacy": render_privacy,
    }
    order = (
        ("waterfall", "breakdown", "logs", "metrics", "privacy")
        if args.step == "all"
        else (args.step,)
    )
    output = "\n\n".join(dispatch[name](trace) for name in order)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

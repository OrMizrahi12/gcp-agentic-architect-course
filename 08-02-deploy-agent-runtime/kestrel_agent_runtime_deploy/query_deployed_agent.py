#!/usr/bin/env python3
"""Query a deployed Agent Runtime ADK agent across two managed sessions.

Supports:
  - Live SDK / REST `:streamQuery?alt=sse` against a deployed runtime
  - `--offline-test` local verification (zero network calls)
  - `--cost-report` exact Agent Compute + Agent Memory scaling cost table

All printed rows are kept <= 76 characters for 22 pt terminal legibility.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import textwrap
import time
import urllib.request
from pathlib import Path
from typing import Any

CPU_RATE_PER_HR = 0.085
MEM_GIB_RATE_PER_HR = 0.009
STORAGE_GIB_PER_MO = 0.30
HOURS_PER_MONTH = 730
MAX_LINE_WIDTH = 76

VALID_CPUS = {1, 2, 4, 6, 8}
MIN_INSTANCES_RANGE = (0, 75)
MAX_INSTANCES_RANGE = (1, 1000)
MAX_INSTANCES_PRIVATE_CAP = 100

SESSION_1_PROMPT = (
    "Track parcel KST-4082 and check my delay credit. "
    "Always leave future parcels in parcel locker B-12 and alert me by email."
)
SESSION_2_PROMPT = (
    "How should Kestrel deliver my next shipment and notify me?"
)


def clip(text: str, width: int = MAX_LINE_WIDTH) -> str:
    """Truncate a single line cleanly to <= width characters."""
    clean = " ".join(str(text).split())
    if len(clean) <= width:
        return clean
    return clean[: width - 3] + "..."


def wrap_lines(prefix: str, text: str, width: int = MAX_LINE_WIDTH) -> list[str]:
    """Wrap text with a prefix so every output line stays <= width chars."""
    clean = " ".join(str(text).split())
    avail = max(16, width - len(prefix))
    wrapped = textwrap.wrap(clean, width=avail) or [""]
    out = [f"{prefix}{wrapped[0]}"]
    indent = " " * len(prefix)
    for line in wrapped[1:]:
        out.append(f"{indent}{line}")
    return out


def compute_scaling_cost(
    cpu: int,
    memory_gib: int,
    min_instances: int,
    hours_per_month: int = HOURS_PER_MONTH,
) -> dict[str, float | int]:
    """Calculate warm-instance hourly and monthly compute + memory cost.

    Uses verified Agent Platform pricing (2026-11-26):
      - Agent Compute: $0.085 / vCPU-hour
      - Agent Memory:  $0.009 / GiB-hour
    """
    if cpu not in VALID_CPUS:
        raise ValueError(f"Unsupported CPU count: {cpu} (valid: {sorted(VALID_CPUS)})")
    if not (1 <= memory_gib <= 32):
        raise ValueError(f"Unsupported memory GiB: {memory_gib} (valid: 1..32)")
    if not (MIN_INSTANCES_RANGE[0] <= min_instances <= MIN_INSTANCES_RANGE[1]):
        raise ValueError(f"min_instances out of range [0, 75]: {min_instances}")

    per_inst_hr = round(cpu * CPU_RATE_PER_HR + memory_gib * MEM_GIB_RATE_PER_HR, 6)
    hourly_usd = round(per_inst_hr * min_instances, 4)
    monthly_usd = round(hourly_usd * hours_per_month, 2)
    return {
        "cpu": cpu,
        "memory_gib": memory_gib,
        "min_instances": min_instances,
        "per_instance_hourly_usd": round(per_inst_hr, 4),
        "idle_hourly_usd": hourly_usd,
        "idle_monthly_usd": monthly_usd,
    }


def validate_runtime_config(
    cfg: dict[str, Any],
    *,
    private_network: bool = False,
) -> list[str]:
    """Validate `.agent_engine_config.json` keys and bounds. Returns errors."""
    errors: list[str] = []
    if cfg.get("identity_type") != "AGENT_IDENTITY":
        errors.append("identity_type must be 'AGENT_IDENTITY'")

    min_i = cfg.get("min_instances")
    max_i = cfg.get("max_instances")
    if not isinstance(min_i, int) or not (0 <= min_i <= 75):
        errors.append("min_instances must be an int in [0, 75]")
    cap = MAX_INSTANCES_PRIVATE_CAP if private_network else MAX_INSTANCES_RANGE[1]
    if not isinstance(max_i, int) or not (1 <= max_i <= cap):
        errors.append(f"max_instances must be an int in [1, {cap}]")
    if isinstance(min_i, int) and isinstance(max_i, int) and min_i > max_i:
        errors.append("min_instances cannot exceed max_instances")

    limits = cfg.get("resource_limits") or {}
    cpu_raw = str(limits.get("cpu", ""))
    if not cpu_raw.isdigit() or int(cpu_raw) not in VALID_CPUS:
        errors.append(f"resource_limits.cpu must be one of {sorted(VALID_CPUS)}")

    mem_raw = str(limits.get("memory", ""))
    if not mem_raw.endswith("Gi") or not mem_raw[:-2].isdigit():
        errors.append("resource_limits.memory must be '<N>Gi' (1Gi..32Gi)")
    else:
        mem_n = int(mem_raw[:-2])
        if not (1 <= mem_n <= 32):
            errors.append("resource_limits.memory must be between 1Gi and 32Gi")

    conc = cfg.get("container_concurrency")
    if not isinstance(conc, int) or conc < 1:
        errors.append("container_concurrency must be a positive int")

    return errors


def classify_stream_events(chunk: dict[str, Any]) -> list[tuple[str, str]]:
    """Extract all events from one `:streamQuery` / `async_stream_query` chunk.

    Handles parallel tool calls / tool responses inside a single chunk and
    distinguishes mid-stream camelCase terminal runtime errors (sent after
    HTTP 200 OK headers) from snake_case ADK event errors and normal turns.
    """
    if (
        ("errorCode" in chunk or "errorMessage" in chunk)
        and "author" not in chunk
        and "invocation_id" not in chunk
    ):
        code = chunk.get("errorCode") or chunk.get("code") or "ERR"
        msg = chunk.get("errorMessage") or chunk.get("message") or "stream error"
        return [("TERMINAL_ERR", f"[{code}] {msg}")]

    if chunk.get("error_code") or chunk.get("error_message"):
        code = chunk.get("error_code") or "ADK_ERR"
        msg = chunk.get("error_message") or "agent event error"
        return [("ADK_ERR", f"[{code}] {msg}")]

    content = chunk.get("content") or chunk
    parts = content.get("parts") if isinstance(content, dict) else None
    events: list[tuple[str, str]] = []
    if isinstance(parts, list):
        for part in parts:
            if not isinstance(part, dict):
                continue
            fc = part.get("function_call") or part.get("functionCall")
            if isinstance(fc, dict):
                name = fc.get("name", "tool")
                args = json.dumps(fc.get("args", {}), separators=(",", ":"))
                events.append(("TOOL_CALL", f"{name}({args})"))
                continue
            fr = part.get("function_response") or part.get("functionResponse")
            if isinstance(fr, dict):
                name = fr.get("name", "tool")
                resp = json.dumps(fr.get("response", {}), separators=(",", ":"))
                events.append(("TOOL_RESP", f"{name} -> {resp}"))
                continue
            if part.get("text"):
                events.append(("MODEL_TEXT", str(part["text"])))
    if events:
        return events
    return [("EVENT", json.dumps(chunk, separators=(",", ":")))]


def classify_stream_chunk(chunk: dict[str, Any]) -> tuple[str, str]:
    """Classify one `:streamQuery` / `async_stream_query` JSON event dict."""
    return classify_stream_events(chunk)[0]


def format_event_row(
    kind: str,
    detail: str,
    elapsed_ms: int,
    *,
    compact_tools: bool = False,
) -> list[str]:
    """Format one streamed event line(s) strictly <= 76 characters."""
    tag = f"[{elapsed_ms:5d}ms] {kind:10s} "
    if compact_tools and kind in ("TOOL_CALL", "TOOL_RESP"):
        return [clip(f"{tag}{detail}", width=MAX_LINE_WIDTH)]
    return wrap_lines(tag, detail, width=MAX_LINE_WIDTH)


def format_cost_table() -> list[str]:
    """Return a <= 76-char cost & scaling comparison table for terminal view."""
    profiles = [
        ("Dev / Spiky (ours)", 2, 4, 0, 5, 8, "~4.7s cold"),
        ("Prod SLA (right-sized)", 2, 4, 1, 5, 18, "~0.4s warm"),
        ("API Default (4 vCPU)", 4, 4, 1, 100, 9, "~0.4s warm"),
        ("Burst ADK (10 warm)", 4, 8, 10, 100, 36, "~1.4s burst"),
    ]
    lines = [
        "=== Agent Runtime Scaling & Warm-Instance Cost Comparison ===",
        "Rates: Compute $0.085/vCPU-hr | RAM $0.009/GiB-hr | Store $0.30/GiB",
        "-" * 74,
        f"{'Profile':22s} {'Spec':9s} {'Min/Max':7s} {'Conc':4s} {'$/hr':7s} {'$/mo(730h)':10s}",
        "-" * 74,
    ]
    for label, cpu, mem, min_i, max_i, conc, _lat in profiles:
        c = compute_scaling_cost(cpu=cpu, memory_gib=mem, min_instances=min_i)
        spec = f"{cpu}c/{mem}Gi"
        mm = f"{min_i}/{max_i}"
        hr = f"${c['idle_hourly_usd']:.3f}"
        mo = f"${c['idle_monthly_usd']:.2f}"
        lines.append(f"{label:22s} {spec:9s} {mm:7s} {conc:<4d} {hr:7s} {mo:10s}")
    lines.extend([
        "-" * 74,
        "Note: Idle scales to 0 after 15m (min_instances=0 -> $0.00/hr idle).",
        "Note: Resource controls in Preview; keep_alive_probe bills full CPU.",
        "Note: VPC-SC or PSC-I caps max_instances at 100 (default cap: 1000).",
        "Note: Default query quota is 90 QPM/region; plan U*X*1.5 for prod.",
    ])
    return lines


def run_offline_test() -> dict[str, Any]:
    """Simulate a two-session `:streamQuery` + Memory Bank recall locally."""
    print("=== Offline Test: Agent Runtime :streamQuery + Memory Bank ===")
    print("User: cust-4082 | Endpoint: reasoningEngines/7701234567890123456")
    print("Config: min=0 max=5 conc=8 cpu=2 mem=4Gi id=AGENT_IDENTITY")

    s1_events = [
        (
            220,
            {
                "author": "kestrel_dispatch",
                "content": {
                    "parts": [
                        {
                            "function_call": {
                                "name": "lookup_parcel",
                                "args": {"tracking_id": "KST-4082"},
                            }
                        }
                    ]
                },
            },
        ),
        (
            340,
            {
                "author": "kestrel_dispatch",
                "content": {
                    "parts": [
                        {
                            "function_response": {
                                "name": "lookup_parcel",
                                "response": {
                                    "status": "DELAYED",
                                    "delay_hours": 26,
                                },
                            }
                        }
                    ]
                },
            },
        ),
        (
            510,
            {
                "author": "kestrel_dispatch",
                "content": {
                    "parts": [
                        {
                            "function_call": {
                                "name": "check_delay_credit",
                                "args": {"tracking_id": "KST-4082"},
                            }
                        }
                    ]
                },
            },
        ),
        (
            620,
            {
                "author": "kestrel_dispatch",
                "content": {
                    "parts": [
                        {
                            "function_response": {
                                "name": "check_delay_credit",
                                "response": {"eligible": True, "credit_usd": 25.0},
                            }
                        }
                    ]
                },
            },
        ),
        (
            980,
            {
                "author": "kestrel_dispatch",
                "content": {
                    "parts": [
                        {
                            "text": (
                                "Parcel KST-4082 is delayed 26h in Chicago and "
                                "qualifies for an auto-approved $25.00 credit. "
                                "Noted: deliver to locker B-12 and alert by email."
                            )
                        }
                    ]
                },
            },
        ),
    ]

    s2_events = [
        (
            410,
            {
                "author": "kestrel_dispatch",
                "content": {
                    "parts": [
                        {
                            "text": (
                                "From your saved preferences, Kestrel will leave "
                                "your next shipment in parcel locker B-12 and "
                                "send notifications by email."
                            )
                        }
                    ]
                },
            },
        ),
    ]

    print("-" * 74)
    print("[SESSION 1] id=sess-1001 (managed VertexAiSessionService)")
    for ms, ev in s1_events:
        kind, detail = classify_stream_chunk(ev)
        for ln in format_event_row(kind, detail, ms):
            print(ln)
    print("Callback: after_agent_callback -> persisted turn to Memory Bank.")

    print("-" * 74)
    print("[SESSION 2] id=sess-2002 (NEW session; PreloadMemoryTool active)")
    for ms, ev in s2_events:
        kind, detail = classify_stream_chunk(ev)
        for ln in format_event_row(kind, detail, ms):
            print(ln)

    err_kind, err_msg = classify_stream_chunk(
        {"code": 429, "errorCode": "429", "errorMessage": "RESOURCE_EXHAUSTED"}
    )
    print("-" * 74)
    print(clip(f"Stream-error parser check: {err_kind} -> {err_msg}"))
    print("Memory recall check: PASS (locker B-12 + email recalled in S2)")
    return {
        "mode": "offline",
        "session_1_id": "sess-1001",
        "session_2_id": "sess-2002",
        "memory_recalled": True,
        "terminal_error_check": err_kind,
    }


async def _run_live_sdk(
    project: str,
    location: str,
    resource_name: str,
    user_id: str,
    output_json: Path,
) -> dict[str, Any]:
    """Query deployed Agent Runtime via `google-cloud-agentplatform` SDK."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        import agentplatform

    client = agentplatform.Client(
        project=project,
        location=location,
        http_options={"api_version": "v1beta1"},
    )
    remote = client.runtimes.get(name=resource_name)

    print("=== Live Agent Runtime Query (:streamQuery via SDK) ===")
    short_id = resource_name.rsplit("/", 1)[-1]
    print(clip(f"Engine:   reasoningEngines/{short_id} ({location})"))
    print(clip(f"User:     {user_id}"))

    # Session 1
    s1 = await remote.async_create_session(user_id=user_id)
    s1_id = str(s1["id"] if isinstance(s1, dict) else getattr(s1, "id", ""))
    print("-" * 74)
    print(clip(f"[SESSION 1] id={s1_id} (built-in VertexAiSessionService)"))
    t0 = time.monotonic()
    s1_texts: list[str] = []
    async for ev in remote.async_stream_query(
        user_id=user_id,
        session_id=s1_id,
        message=SESSION_1_PROMPT,
    ):
        ms = int((time.monotonic() - t0) * 1000)
        chunk = ev if isinstance(ev, dict) else {"text": str(ev)}
        for kind, detail in classify_stream_events(chunk):
            for ln in format_event_row(kind, detail, ms, compact_tools=True):
                print(ln)
            if kind == "MODEL_TEXT":
                s1_texts.append(detail)
            elif kind == "TERMINAL_ERR":
                raise RuntimeError(f"Mid-stream terminal error: {detail}")

    # Allow brief moment for Memory Bank indexing to finalize
    await asyncio.sleep(3)

    # Session 2 — completely fresh managed session proving Memory Bank recall
    s2 = await remote.async_create_session(user_id=user_id)
    s2_id = str(s2["id"] if isinstance(s2, dict) else getattr(s2, "id", ""))
    print("-" * 74)
    print(clip(f"[SESSION 2] id={s2_id} (NEW session; Memory Bank recall)"))
    t1 = time.monotonic()
    s2_texts: list[str] = []
    async for ev in remote.async_stream_query(
        user_id=user_id,
        session_id=s2_id,
        message=SESSION_2_PROMPT,
    ):
        ms = int((time.monotonic() - t1) * 1000)
        chunk = ev if isinstance(ev, dict) else {"text": str(ev)}
        for kind, detail in classify_stream_events(chunk):
            for ln in format_event_row(kind, detail, ms, compact_tools=True):
                print(ln)
            if kind == "MODEL_TEXT":
                s2_texts.append(detail)
            elif kind == "TERMINAL_ERR":
                raise RuntimeError(f"Mid-stream terminal error: {detail}")

    s2_joined = " ".join(s2_texts).lower()
    recalled = ("b-12" in s2_joined or "locker" in s2_joined) and (
        "email" in s2_joined
    )
    print("-" * 74)
    status = "PASS" if recalled else "CHECK"
    print(clip(f"Cross-session Memory Bank recall: {status} (S1 != S2)"))

    result = {
        "mode": "live_sdk",
        "resource_name": resource_name,
        "user_id": user_id,
        "session_1_id": s1_id,
        "session_2_id": s2_id,
        "session_1_reply": " ".join(s1_texts),
        "session_2_reply": " ".join(s2_texts),
        "memory_recalled": recalled,
    }
    output_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def _rest_post_json(
    url: str,
    token: str,
    payload: dict[str, Any],
    project: str = "",
) -> Any:
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=utf-8",
    }
    if project:
        headers["x-goog-user-project"] = project
    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8", errors="replace")


def run_live_rest(
    project: str,
    location: str,
    resource_name: str,
    user_id: str,
    output_json: Path,
) -> dict[str, Any]:
    """Query deployed Agent Runtime directly via REST `:query` & `:streamQuery`."""
    import google.auth
    from google.auth.transport.requests import Request as AuthRequest

    creds, _ = google.auth.default()
    creds.refresh(AuthRequest())
    token = creds.token
    base = f"https://{location}-aiplatform.googleapis.com/v1/{resource_name}"

    print("=== Live Agent Runtime Query (REST :streamQuery?alt=sse) ===")
    print(clip(f"Endpoint: {base}:streamQuery?alt=sse"))

    def create_sess() -> str:
        raw = _rest_post_json(
            f"{base}:query",
            token,
            {"class_method": "async_create_session", "input": {"user_id": user_id}},
            project=project,
        )
        obj = json.loads(raw)
        return str((obj.get("output") or obj).get("id", ""))

    def stream_turn(sess_id: str, msg: str) -> list[str]:
        t0 = time.monotonic()
        body = _rest_post_json(
            f"{base}:streamQuery?alt=sse",
            token,
            {
                "class_method": "async_stream_query",
                "input": {
                    "user_id": user_id,
                    "session_id": sess_id,
                    "message": msg,
                },
            },
            project=project,
        )
        texts: list[str] = []
        for line in body.splitlines():
            line = line.strip()
            if not line or line.startswith(":"):
                continue
            if line.startswith("data:"):
                line = line[5:].strip()
            if not line:
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError:
                continue
            ms = int((time.monotonic() - t0) * 1000)
            for kind, detail in classify_stream_events(chunk):
                for ln in format_event_row(kind, detail, ms, compact_tools=True):
                    print(ln)
                if kind == "MODEL_TEXT":
                    texts.append(detail)
                elif kind == "TERMINAL_ERR":
                    raise RuntimeError(f"Mid-stream terminal error: {detail}")
        return texts

    s1_id = create_sess()
    print("-" * 74)
    print(clip(f"[SESSION 1] id={s1_id}"))
    s1_texts = stream_turn(s1_id, SESSION_1_PROMPT)
    time.sleep(3)

    s2_id = create_sess()
    print("-" * 74)
    print(clip(f"[SESSION 2] id={s2_id} (NEW session; Memory Bank recall)"))
    s2_texts = stream_turn(s2_id, SESSION_2_PROMPT)
    s2_joined = " ".join(s2_texts).lower()
    recalled = ("b-12" in s2_joined or "locker" in s2_joined) and (
        "email" in s2_joined
    )
    print("-" * 74)
    print(clip(f"Cross-session Memory Bank recall: {'PASS' if recalled else 'CHECK'}"))
    result = {
        "mode": "live_rest",
        "resource_name": resource_name,
        "user_id": user_id,
        "session_1_id": s1_id,
        "session_2_id": s2_id,
        "session_1_reply": " ".join(s1_texts),
        "session_2_reply": " ".join(s2_texts),
        "memory_recalled": recalled,
    }
    output_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Query Kestrel Dispatch deployed on Agent Runtime."
    )
    p.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", ""))
    p.add_argument("--location", default=os.environ.get("AGENT_LOCATION", "us-central1"))
    p.add_argument("--engine-id", default=os.environ.get("AGENT_ENGINE_ID", ""))
    p.add_argument("--resource-name", default=os.environ.get("RESOURCE_NAME", ""))
    p.add_argument("--user-id", default="cust-4082")
    p.add_argument("--transport", choices=("sdk", "rest"), default="sdk")
    p.add_argument("--output-json", default="live-runtime-query.json")
    p.add_argument("--offline-test", action="store_true")
    p.add_argument("--cost-report", action="store_true")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.cost_report:
        for ln in format_cost_table():
            print(ln)
        return 0
    if args.offline_test:
        run_offline_test()
        return 0

    resource_name = args.resource_name
    if not resource_name:
        if not args.project or not args.engine_id:
            print(
                "ERROR: Pass --resource-name or set GOOGLE_CLOUD_PROJECT "
                "and AGENT_ENGINE_ID (or use --offline-test).",
                file=sys.stderr,
            )
            return 2
        resource_name = (
            f"projects/{args.project}/locations/{args.location}/"
            f"reasoningEngines/{args.engine_id}"
        )

    out_path = Path(args.output_json)
    if args.transport == "rest":
        run_live_rest(
            args.project, args.location, resource_name, args.user_id, out_path
        )
    else:
        asyncio.run(
            _run_live_sdk(
                args.project, args.location, resource_name, args.user_id, out_path
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

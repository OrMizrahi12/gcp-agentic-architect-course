#!/usr/bin/env python3
"""Inspect Kestrel Dispatch's filtered tool catalog and live trace.

Usage:
  python3 inspect_tools_trace.py --inspect-catalog
  python3 inspect_tools_trace.py --live --json-out live-tools-trace.json
  python3 inspect_tools_trace.py --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import textwrap
import time
import urllib.request
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
APP_NAME = "kestrel_dispatch_l45"
USER_ID = "dispatcher_1"
SESSION_ID = "tools_turn_001"
MAX_COL = 76
DEFAULT_API_URL = "http://127.0.0.1:8091/health"
DEFAULT_PROMPT = (
    "Parcel KC-77204 is delayed at hub EWR-02. Check parcel status and hub "
    "delay, save my alert preference as sms, ask the policy auditor what "
    "credit applies, and check the refund approval cap."
)


def load_dotenv(env_path: Path) -> None:
    """Load KEY=VALUE pairs from .env without printing secret values."""
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        clean_val = val.strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), clean_val)


def _wrap(prefix: str, text: str, width: int = MAX_COL) -> list[str]:
    clean = " ".join(text.split())
    return textwrap.wrap(
        clean,
        width=width,
        initial_indent=prefix,
        subsequent_indent="    ",
        break_long_words=True,
        break_on_hyphens=False,
    )


def format_event_lines(
    index: int,
    author: str,
    is_final: bool,
    kind: str,
    detail: str,
) -> list[str]:
    """Format one ADK Event as crisp <= 76-char terminal rows."""
    header = f"[EVENT {index:02d}] author={author} | final={is_final}"
    return [header[:MAX_COL], *_wrap(f"  -> {kind}: ", detail)]


def _extract_schema_params(decl: Any) -> tuple[list[str], list[str]]:
    """Extract (all_props, required_props) from a FunctionDeclaration."""
    jschema = getattr(decl, "parameters_json_schema", None)
    if isinstance(jschema, dict):
        props = list((jschema.get("properties") or {}).keys())
        req = list(jschema.get("required") or [])
        return props, req
    params = getattr(decl, "parameters", None)
    if params is not None:
        props = list((getattr(params, "properties", None) or {}).keys())
        req = list(getattr(params, "required", None) or [])
        return props, req
    return [], []


async def inspect_catalog() -> dict[str, Any]:
    """Inspect real ADK tool schemas, tool_filter, and ToolContext."""
    from google.adk.tools.function_tool import FunctionTool
    from kestrel_dispatch.agent import (
        SAFE_OPENAPI_TOOLS,
        check_refund_cap,
        policy_auditor,
        policy_auditor_tool,
        record_customer_preference,
        tracking_api_toolset,
    )

    raw_tools = getattr(tracking_api_toolset, "_tools", [])
    all_parsed = [t.name for t in raw_tools]
    exposed = [t.name for t in await tracking_api_toolset.get_tools()]
    excluded = [n for n in all_parsed if n not in exposed]

    fn_schemas: dict[str, dict[str, Any]] = {}
    for fn in (record_customer_preference, check_refund_cap):
        ft = FunctionTool(func=fn)
        decl = ft._get_declaration()
        props, req = _extract_schema_params(decl)
        fn_schemas[fn.__name__] = {
            "llm_args": props,
            "required": req,
            "tool_context_hidden": "tool_context" not in props,
        }

    at_decl = policy_auditor_tool._get_declaration()
    at_props, at_req = _extract_schema_params(at_decl)
    report = {
        "openapi_parsed": all_parsed,
        "openapi_filter": SAFE_OPENAPI_TOOLS,
        "openapi_exposed": exposed,
        "openapi_excluded": excluded,
        "function_tools": fn_schemas,
        "agent_tool": {
            "name": policy_auditor_tool.name,
            "model": policy_auditor.model,
            "skip_summarization": policy_auditor_tool.skip_summarization,
            "llm_args": at_props,
            "required": at_req,
        },
    }

    print("=== Kestrel Dispatch ADK Tool Catalog (Live Schema Check) ===")
    print(f"OpenAPI spec routes : {all_parsed}")
    print(f"OpenAPI exposed     : {exposed}")
    print(f"OpenAPI FILTERED OUT: {excluded}")
    print("-" * 62)
    for name, meta in fn_schemas.items():
        print(f"FunctionTool {name}:")
        print(f"  LLM args={meta['llm_args']} | req={meta['required']}")
        print(f"  tool_context hidden: {meta['tool_context_hidden']}")
    print("-" * 62)
    at = report["agent_tool"]
    print(f"AgentTool {at['name']} (model={at['model']}):")
    print(f"  args={at['llm_args']} | skip_sum={at['skip_summarization']}")
    return report


def check_local_api(url: str = DEFAULT_API_URL) -> bool:
    """Confirm local Kestrel Tracking API is reachable before live trace."""
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False


def _shorten(text: str, limit: int) -> str:
    clean = " ".join(text.replace("**", "").split())
    if len(clean) <= limit:
        return clean
    return clean[: max(0, limit - 3)].rstrip() + "..."


def _summarize_response(name: str, resp: Any, brief: bool = False) -> str:
    if not isinstance(resp, dict):
        return f"{name}={_shorten(str(resp), 55)}"
    if "result" in resp:
        return f"{name} -> {_shorten(str(resp['result']), 98)}"
    keep = (
        "tracking_id",
        "service_tier",
        "delay_hours",
        "base_shipping_usd",
        "hub_code",
        "weather_alert",
        "notify_channel",
        "decision",
        "credit_usd",
        "cap_usd",
        "status",
    )
    if brief:
        vals = [str(resp[k]) for k in keep if k in resp][:2]
        return f"{name}({','.join(vals)})"
    items = [f"{k}={resp[k]}" for k in keep if k in resp]
    if not items:
        return f"{name} -> {_shorten(json.dumps(resp, sort_keys=True), 55)}"
    return f"{name}({', '.join(items[:4])})"


def _classify_event(event: Any) -> tuple[str, str, str]:
    get_calls = getattr(event, "get_function_calls", None)
    calls = get_calls() if callable(get_calls) else []
    if calls:
        full_parts = [
            f"{c.name}({json.dumps(c.args, sort_keys=True)})"
            for c in calls
        ]
        short_parts = []
        brief = len(calls) > 1
        for c in calls:
            args = c.args or {}
            if brief:
                kv = ",".join(
                    _shorten(str(v), 14) for _, v in sorted(args.items())
                )
            else:
                kv = ", ".join(
                    f"{k}={_shorten(str(v), 42)}"
                    for k, v in sorted(args.items())
                )
            short_parts.append(f"{c.name}({kv})")
        return (
            "function_call",
            "; ".join(full_parts),
            _shorten("; ".join(short_parts), 108),
        )

    get_resps = getattr(event, "get_function_responses", None)
    resps = get_resps() if callable(get_resps) else []
    if resps:
        full_parts = [
            f"{r.name} -> {json.dumps(r.response, sort_keys=True)}"
            for r in resps
        ]
        brief = len(resps) > 1
        short_parts = [
            _summarize_response(r.name, r.response, brief=brief)
            for r in resps
        ]
        return (
            "function_response",
            "; ".join(full_parts),
            _shorten("; ".join(short_parts), 114),
        )

    chunks: list[str] = []
    content = getattr(event, "content", None)
    if content and getattr(content, "parts", None):
        for part in content.parts:
            if getattr(part, "text", None):
                chunks.append(part.text)
    if chunks:
        full = " ".join(chunks)
        label = "final_response" if event.is_final_response() else "text"
        return label, full, _shorten(full, 165)
    return "control", "state/action event", "state/action event"


async def run_live(prompt: str) -> dict[str, Any]:
    """Run one live multi-tool turn through ADK Runner."""
    if not check_local_api():
        raise RuntimeError(
            "Local mock_tracking_api.py is not running on 127.0.0.1:8091. "
            "Start it first: python3 mock_tracking_api.py &"
        )

    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types
    from kestrel_dispatch.agent import root_agent

    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
    )
    runner = Runner(
        agent=root_agent,
        app_name=APP_NAME,
        session_service=session_service,
    )

    msg = types.Content(role="user", parts=[types.Part(text=prompt)])
    t0 = time.monotonic()
    records: list[dict[str, Any]] = []
    final_text = ""

    print("=== Kestrel Dispatch Live Multi-Tool Trace (Lesson 4.5) ===")

    idx = 0
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=SESSION_ID,
        new_message=msg,
    ):
        idx += 1
        kind, detail, compact = _classify_event(event)
        author = str(getattr(event, "author", "unknown"))
        is_final = bool(event.is_final_response())
        if kind == "final_response":
            final_text = detail
        records.append(
            {
                "index": idx,
                "author": author,
                "is_final": is_final,
                "kind": kind,
                "detail": detail,
            }
        )
        rows = format_event_lines(idx, author, is_final, kind, compact)
        cap = 4 if is_final else 3
        if len(rows) > cap:
            rows = [*rows[: cap - 1], rows[cap - 1][: MAX_COL - 3] + "..."]
        for line in rows:
            print(line)

    elapsed = round(time.monotonic() - t0, 2)
    sess = await session_service.get_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
    )
    state = dict(getattr(sess, "state", {}) or {})
    print("-" * 62)
    print(f"Summary: {idx} events | elapsed={elapsed:.2f}s")
    for line in _wrap("Session state: ", json.dumps(state, sort_keys=True)):
        print(line)
    return {
        "prompt": prompt,
        "elapsed_s": elapsed,
        "event_count": idx,
        "events": records,
        "final_text": final_text,
        "session_state": state,
    }


def main() -> int:
    load_dotenv(LAB_DIR / ".env")
    load_dotenv(LAB_DIR / "kestrel_dispatch" / ".env")

    parser = argparse.ArgumentParser(
        description="Inspect Kestrel Dispatch tool schemas and live trace."
    )
    parser.add_argument("--inspect-catalog", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()

    if args.dry_run:
        lines = format_event_lines(
            1,
            "kestrel_dispatch",
            False,
            "function_call",
            'get_parcel_status({"tracking_id": "KC-77204"})',
        )
        for line in lines:
            print(line)
        print("[DRY-RUN OK] Formatter verified (<= 76 cols).")
        return 0

    if args.inspect_catalog:
        report = asyncio.run(inspect_catalog())
        if args.json_out:
            args.json_out.write_text(
                json.dumps(report, indent=2), encoding="utf-8"
            )
        return 0

    if args.live:
        result = asyncio.run(run_live(args.prompt))
        if args.json_out:
            args.json_out.write_text(
                json.dumps(result, indent=2), encoding="utf-8"
            )
            print(f"Saved trace JSON: {args.json_out.name}")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Run Kestrel Dispatch programmatically via Runner and print every Event.

Usage:
  python3 inspect_events.py
  python3 inspect_events.py --prompt "Check parcel KC-77204 delay credit."
  python3 inspect_events.py --json-out live-events.json
  python3 inspect_events.py --dry-run   # local unit-test verification only
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import textwrap
import time
from pathlib import Path
from typing import Any

DEFAULT_PROMPT = (
    "Check parcel KC-88412 and tell me if it qualifies for a delay credit."
)
APP_NAME = "kestrel_dispatch_app"
USER_ID = "dispatcher_1"
SESSION_ID = "turn_001"
MAX_COL = 76


def load_dotenv(env_path: Path) -> None:
    """Load KEY=VALUE pairs from .env without printing secret values."""
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        os.environ.setdefault(key, val)


def _wrap(prefix: str, text: str, width: int = MAX_COL) -> list[str]:
    """Wrap one labeled event field cleanly inside terminal width."""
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
    event_id: str,
    is_final: bool,
    kind: str,
    detail: str, width: int = MAX_COL,
) -> list[str]:
    """Format one ADK Event as crisp terminal rows."""
    short_id = event_id[:12] if event_id else "-"
    header = (
        f"[EVENT {index}] author={author} | id={short_id} "
        f"| final={is_final}"
    )
    body = _wrap(f"  -> {kind}: ", detail, width=width)
    return [header[:width], *body]


def _classify_event(event: Any) -> tuple[str, str]:
    """Extract readable kind + payload summary from a live ADK Event."""
    get_calls = getattr(event, "get_function_calls", None)
    calls = get_calls() if callable(get_calls) else []
    if calls:
        parts = [
            f"{c.name}({json.dumps(c.args, sort_keys=True)})"
            for c in calls
        ]
        return "function_call", "; ".join(parts)

    get_resps = getattr(event, "get_function_responses", None)
    resps = get_resps() if callable(get_resps) else []
    if resps:
        parts = [
            f"{r.name} -> {json.dumps(r.response, sort_keys=True)}"
            for r in resps
        ]
        return "function_response", "; ".join(parts)

    text_chunks: list[str] = []
    content = getattr(event, "content", None)
    if content and getattr(content, "parts", None):
        for part in event.content.parts:
            if getattr(part, "text", None):
                text_chunks.append(part.text)
    if text_chunks:
        label = "final_response" if event.is_final_response() else "text"
        return label, " ".join(text_chunks)

    return "control", "no content parts"


async def run_live(prompt: str) -> dict[str, Any]:
    """Run one real turn through ADK Runner + InMemorySessionService."""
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
    message = types.Content(role="user", parts=[types.Part(text=prompt)])

    print("=" * MAX_COL)
    print(f"ADK Runner Event Stream | agent={root_agent.name}")
    for line in _wrap("Prompt: ", prompt):
        print(line)
    print("-" * MAX_COL)

    t0 = time.monotonic()
    records: list[dict[str, Any]] = []
    invocation_id = ""

    async for idx, event in _aiter_enumerate(
        runner.run_async(
            user_id=USER_ID,
            session_id=SESSION_ID,
            new_message=message,
        )
    ):
        kind, detail = _classify_event(event)
        author = getattr(event, "author", "unknown")
        event_id = getattr(event, "id", "") or ""
        invocation_id = getattr(event, "invocation_id", "") or invocation_id
        is_final = bool(event.is_final_response())
        for line in format_event_lines(
            idx, author, event_id, is_final, kind, detail, width=100
        ):
            print(line)
        records.append(
            {
                "index": idx,
                "author": author,
                "id": event_id,
                "invocation_id": invocation_id,
                "kind": kind,
                "is_final": is_final,
                "detail": detail,
            }
        )

    elapsed = round(time.monotonic() - t0, 2)
    session = await session_service.get_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=SESSION_ID
    )
    stored_count = len(session.events) if session else 0

    print("-" * MAX_COL)
    print(
        f"Summary: {len(records)} yielded | {stored_count} in session "
        f"| elapsed={elapsed:.2f}s"
    )
    print("=" * MAX_COL)
    return {
        "mode": "live",
        "agent": root_agent.name,
        "prompt": prompt,
        "invocation_id": invocation_id,
        "yielded_events": len(records),
        "session_events": stored_count,
        "elapsed_s": elapsed,
        "events": records,
    }


async def _aiter_enumerate(aiter: Any, start: int = 1):
    idx = start
    async for item in aiter:
        yield idx, item
        idx += 1


def run_dry(prompt: str) -> dict[str, Any]:
    """Local-only trace preview for unit tests (never used on camera)."""
    sample = [
        (
            "kestrel_dispatch",
            "evt-dry-0001",
            False,
            "function_call",
            'lookup_parcel({"tracking_id": "KC-88412"})',
        ),
        (
            "kestrel_dispatch",
            "evt-dry-0002",
            False,
            "function_response",
            'lookup_parcel -> {"delay_hours": 9, "hub": "Hub 4 - Chicago", '
            '"status": "ok", "status_code": "DELAYED_HUB"}',
        ),
        (
            "kestrel_dispatch",
            "evt-dry-0003",
            False,
            "function_call",
            'check_delay_credit({"delay_hours": 9, '
            '"tracking_id": "KC-88412"})',
        ),
        (
            "kestrel_dispatch",
            "evt-dry-0004",
            False,
            "function_response",
            'check_delay_credit -> {"credit_usd": 45.0, "eligible": true, '
            '"requires_human_approval": false, "status": "ok"}',
        ),
        (
            "kestrel_dispatch",
            "evt-dry-0005",
            True,
            "final_response",
            "Parcel KC-88412 is delayed 9h at Hub 4 - Chicago "
            "(Cold-Chain). It qualifies for a $45.00 credit "
            "(no supervisor approval needed).",
        ),
    ]
    print("=" * MAX_COL)
    print("ADK Runner Event Stream [DRY-RUN] | agent=kestrel_dispatch")
    for line in _wrap("Prompt: ", prompt):
        print(line)
    print("-" * MAX_COL)
    records = []
    for idx, (author, eid, is_final, kind, detail) in enumerate(sample, 1):
        lines = format_event_lines(idx, author, eid, is_final, kind, detail)
        for line in lines:
            print(line)
        records.append(
            {
                "index": idx,
                "author": author,
                "id": eid,
                "kind": kind,
                "is_final": is_final,
                "detail": detail,
            }
        )
    print("-" * MAX_COL)
    print("Summary: 5 yielded | 6 in session | elapsed=0.00s")
    print("=" * MAX_COL)
    return {
        "mode": "dry-run",
        "agent": "kestrel_dispatch",
        "prompt": prompt,
        "yielded_events": 5,
        "session_events": 6,
        "elapsed_s": 0.0,
        "events": records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    base = Path(__file__).resolve().parent
    load_dotenv(base / "kestrel_dispatch" / ".env")
    load_dotenv(base / ".env")

    result = (
        run_dry(args.prompt)
        if args.dry_run
        else asyncio.run(run_live(args.prompt))
    )
    if args.json_out:
        args.json_out.write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

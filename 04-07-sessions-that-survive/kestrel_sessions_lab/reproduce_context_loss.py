#!/usr/bin/env python3
"""Reproduce multi-instance ADK context loss and fix it with persistent
session services (InMemory vs Database/SQLite vs Managed VertexAI).

Simulates a 2-replica Cloud Run deployment for Kestrel Couriers Dispatch:
  - Replica A handles Turn 1 (track KC-88412 + save SMS notify preference).
  - Replica B handles Turn 2 (recall parcel ID and notify channel).

Run live with google-adk 2.15.1:
  python3 reproduce_context_loss.py --backend memory
  python3 reproduce_context_loss.py --backend sqlite
  python3 reproduce_context_loss.py --backend managed

Offline unit-test verification ONLY (never pass --dry-run on camera):
  python3 reproduce_context_loss.py --backend sqlite --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

APP_NAME = "kestrel_dispatch"
USER_ID = "cust-maya-407"
TURN_1_PROMPT = (
    "Track parcel KC-88412 and remember I prefer SMS notifications."
)
TURN_2_PROMPT = (
    "What parcel were we tracking and how should you notify me?"
)

PARCELS: dict[str, dict[str, Any]] = {
    "KC-88412": {
        "tracking_id": "KC-88412",
        "hub": "Hub 4 (Chicago)",
        "tier": "Cold-Chain Express",
        "status": "Delayed 9 hours",
    },
    "KC-77204": {
        "tracking_id": "KC-77204",
        "hub": "Hub 2 (Newark)",
        "tier": "Cold-Chain Priority",
        "status": "Delayed 14 hours",
    },
}

DISPATCH_INSTRUCTION = (
    "You are Kestrel Couriers Dispatch. "
    "1. When asked to track a parcel or save a notification preference, "
    "always call lookup_parcel_and_save_pref. "
    "2. When asked to recall the parcel or preference, answer concisely "
    "using session history and state in under two sentences."
)


def _clip(text: str, width: int = 76) -> str:
    """Wrap or clip output cleanly for 22 pt terminal legibility."""
    one_line = " ".join(str(text).split())
    if len(one_line) <= width:
        return one_line
    return one_line[: width - 3] + "..."


def _print_banner(title: str) -> None:
    rule = "=" * 72
    print(rule)
    print(_clip(title, 72))
    print(rule)


def _sqlite_table_counts(db_path: Path) -> dict[str, int]:
    """Read row counts for ADK's four relational session tables."""
    counts: dict[str, int] = {}
    if not db_path.is_file():
        return counts
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        for table in ("sessions", "events", "user_states", "app_states"):
            try:
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                counts[table] = int(cur.fetchone()[0])
            except sqlite3.OperationalError:
                counts[table] = -1
    finally:
        conn.close()
    return counts


def _build_session_service(
    backend: str,
    *,
    sqlite_path: Path,
    sqlite_driver: str,
    project: str,
    location: str,
    engine_id: str,
) -> tuple[Any, str]:
    """Instantiate one independent BaseSessionService per replica."""
    if backend == "memory":
        from google.adk.sessions import InMemorySessionService

        return InMemorySessionService(), "InMemorySessionService"

    if backend == "sqlite":
        if sqlite_driver == "database":
            try:
                from google.adk.sessions import DatabaseSessionService

                db_url = f"sqlite+aiosqlite:///{sqlite_path.resolve()}"
                svc = DatabaseSessionService(db_url=db_url)
                return svc, "DatabaseSessionService(sqlite+aiosqlite)"
            except ImportError:
                pass
        from google.adk.sessions.sqlite_session_service import (
            SqliteSessionService,
        )

        return (
            SqliteSessionService(db_path=str(sqlite_path.resolve())),
            "SqliteSessionService(aiosqlite)",
        )

    if backend == "managed":
        if not engine_id:
            raise ValueError(
                "AGENT_ENGINE_ID is required for --backend managed. "
                "Run ./provision_managed_session_engine.sh first."
            )
        from google.adk.sessions import VertexAiSessionService

        svc = VertexAiSessionService(
            project=project,
            location=location,
            agent_engine_id=engine_id,
        )
        label = f"VertexAiSessionService(engine={engine_id})"
        return svc, label

    raise ValueError(f"Unsupported backend: {backend}")


async def _close_service(svc: Any) -> None:
    """Close SQLAlchemy or SQLite async resources cleanly if present."""
    close_fn = getattr(svc, "close", None)
    if callable(close_fn):
        res = close_fn()
        if asyncio.iscoroutine(res):
            await res
        return
    engine = getattr(svc, "db_engine", None)
    if engine is not None and hasattr(engine, "dispose"):
        await engine.dispose()


def _build_dispatch_agent(model_name: str) -> Any:
    """Build Kestrel Dispatch with a state-writing ToolContext tool."""
    from google.adk.agents.llm_agent import Agent
    from google.adk.tools.tool_context import ToolContext

    def lookup_parcel_and_save_pref(
        tracking_id: str,
        notify_channel: str = "SMS",
        tool_context: ToolContext | None = None,
    ) -> dict[str, Any]:
        """Look up a Kestrel parcel and persist state via ToolContext.

        Args:
            tracking_id: Kestrel parcel ID such as KC-88412.
            notify_channel: Preferred customer alert channel (SMS or email).
        """
        code = tracking_id.strip().upper()
        parcel = PARCELS.get(code)
        if not parcel:
            return {
                "status": "error",
                "error_message": f"Unknown parcel {code}. Use KC-#####.",
            }
        channel = notify_channel.strip().upper() or "SMS"
        if tool_context is not None:
            tool_context.state["active_tracking_id"] = code
            tool_context.state["user:notify_channel"] = channel
            tool_context.state["app:support_tier"] = "kestrel-dispatch-v2"
            tool_context.state["temp:lookup_latency_ms"] = 14
        return {
            "status": "ok",
            "parcel": parcel,
            "saved_notify_channel": channel,
        }

    return Agent(
        name=APP_NAME,
        model=model_name,
        description="Kestrel Couriers Dispatch support agent.",
        instruction=DISPATCH_INSTRUCTION,
        tools=[lookup_parcel_and_save_pref],
    )


async def _run_turn(
    runner: Any, *, user_id: str, session_id: str, prompt: str
) -> tuple[str, int]:
    """Run one ADK Runner turn and return (final_text, event_count)."""
    from google.genai import types

    content = types.Content(role="user", parts=[types.Part(text=prompt)])
    final_text = ""
    yielded = 0
    async for event in runner.run_async(
        user_id=user_id, session_id=session_id, new_message=content
    ):
        yielded += 1
        if event.is_final_response() and event.content:
            parts = [p.text for p in (event.content.parts or []) if p.text]
            final_text = " ".join(parts).strip()
    return final_text, yielded


async def run_live(args: argparse.Namespace) -> dict[str, Any]:
    """Run real 2-replica simulation against live ADK session services."""
    from google.adk import Runner
    from google.adk.errors.session_not_found_error import (
        SessionNotFoundError,
    )

    sqlite_path = Path(args.sqlite_path)
    if args.backend == "sqlite" and sqlite_path.exists() and args.reset_db:
        sqlite_path.unlink()

    agent = _build_dispatch_agent(args.model)
    svc_a, label_a = _build_session_service(
        args.backend,
        sqlite_path=sqlite_path,
        sqlite_driver=args.sqlite_driver,
        project=args.project,
        location=args.location,
        engine_id=args.engine_id,
    )
    svc_b, _ = _build_session_service(
        args.backend,
        sqlite_path=sqlite_path,
        sqlite_driver=args.sqlite_driver,
        project=args.project,
        location=args.location,
        engine_id=args.engine_id,
    )

    _print_banner(f"KESTREL 2-REPLICA SESSION LAB | BACKEND: {args.backend}")
    print(_clip(f"Service  : {label_a}"))
    print(_clip(f"User ID  : {USER_ID} | Model: {args.model}"))

    report: dict[str, Any] = {
        "backend": args.backend,
        "service": label_a,
        "model": args.model,
        "turn1_ok": False,
        "turn2_ok": False,
        "replica_b_error": None,
        "temp_persisted": None,
        "recovered_state": {},
        "sqlite_tables": {},
    }

    try:
        create_kwargs: dict[str, Any] = {
            "app_name": APP_NAME,
            "user_id": USER_ID,
        }
        if args.backend == "managed" and args.ttl:
            create_kwargs["ttl"] = args.ttl
        session_a = await svc_a.create_session(**create_kwargs)
        sid = session_a.id
        report["session_id"] = sid
        print(_clip(f"[REPLICA A] Created session_id={sid}"))

        runner_a = Runner(
            agent=agent, app_name=APP_NAME, session_service=svc_a
        )
        t0 = time.monotonic()
        reply_1, ev_1 = await _run_turn(
            runner_a, user_id=USER_ID, session_id=sid, prompt=TURN_1_PROMPT
        )
        t1_s = round(time.monotonic() - t0, 2)
        report["turn1_ok"] = True
        report["turn1_latency_s"] = t1_s
        report["turn1_events"] = ev_1
        report["turn1_reply"] = reply_1
        print(_clip(f"[REPLICA A] Turn 1 ({t1_s}s, {ev_1} ev): {reply_1}"))

        if args.backend == "sqlite":
            tables = _sqlite_table_counts(sqlite_path)
            report["sqlite_tables"] = tables
            summary = " ".join(f"{k}={v}" for k, v in tables.items())
            print(_clip(f"[SQLITE DB] {summary}"))

        print("-" * 72)
        print(_clip("[LB ROUTE ] Turn 2 routed to fresh Replica B..."))

        reloaded = await svc_b.get_session(
            app_name=APP_NAME, user_id=USER_ID, session_id=sid
        )
        if reloaded is None:
            print(_clip("[REPLICA B] get_session() -> None (not in RAM)"))
        else:
            st = dict(reloaded.state or {})
            has_temp = any(k.startswith("temp:") for k in st)
            report["temp_persisted"] = has_temp
            report["recovered_state"] = st
            report["reloaded_events"] = len(reloaded.events)
            print(
                _clip(
                    f"[REPLICA B] Reloaded {len(reloaded.events)} events | "
                    f"tracking={st.get('active_tracking_id')} | "
                    f"user:notify={st.get('user:notify_channel')}"
                )
            )
            print(
                _clip(
                    f"[STATE CHK] app:tier={st.get('app:support_tier')} | "
                    f"temp:persisted={has_temp}"
                )
            )
            try:
                user_st = await svc_b.get_user_state(
                    app_name=APP_NAME, user_id=USER_ID
                )
                report["get_user_state"] = user_st
                print(_clip(f"[USER ST  ] get_user_state() -> {user_st}"))
            except NotImplementedError:
                report["get_user_state"] = "NotImplementedError"
                print(
                    _clip(
                        "[USER ST  ] get_user_state() -> NotImplementedError "
                        "(expected on VertexAiSessionService)"
                    )
                )

        runner_b = Runner(
            agent=agent,
            app_name=APP_NAME,
            session_service=svc_b,
            auto_create_session=False,
        )
        t0 = time.monotonic()
        try:
            reply_2, ev_2 = await _run_turn(
                runner_b,
                user_id=USER_ID,
                session_id=sid,
                prompt=TURN_2_PROMPT,
            )
            t2_s = round(time.monotonic() - t0, 2)
            report["turn2_ok"] = True
            report["turn2_latency_s"] = t2_s
            report["turn2_events"] = ev_2
            report["turn2_reply"] = reply_2
            print(_clip(f"[REPLICA B] Turn 2 ({t2_s}s, {ev_2} ev): {reply_2}"))
            print(_clip("[RESULT   ] PASS - Context survived Replica A -> B"))
        except SessionNotFoundError as exc:
            report["replica_b_error"] = type(exc).__name__
            print(_clip(f"[REPLICA B] ERROR: {type(exc).__name__}: {exc}"))
            print(
                _clip("[RESULT   ] CONTEXT LOST - Replica B lacks Replica A RAM")
            )
    finally:
        await _close_service(svc_a)
        await _close_service(svc_b)

    return report


def run_dry(args: argparse.Namespace) -> dict[str, Any]:
    """Deterministic offline check for unit tests (NEVER used on camera)."""
    sqlite_path = Path(args.sqlite_path)
    _print_banner(
        f"KESTREL 2-REPLICA SESSION LAB (DRY-RUN) | BACKEND: {args.backend}"
    )

    state_turn1 = {
        "active_tracking_id": "KC-88412",
        "user:notify_channel": "SMS",
        "app:support_tier": "kestrel-dispatch-v2",
        "temp:lookup_latency_ms": 14,
    }
    persisted_state = {
        k: v for k, v in state_turn1.items() if not k.startswith("temp:")
    }
    sid = f"dry-{args.backend}-001"
    report: dict[str, Any] = {
        "dry_run": True,
        "backend": args.backend,
        "session_id": sid,
        "turn1_ok": True,
        "turn2_ok": False,
        "replica_b_error": None,
        "temp_persisted": False,
        "recovered_state": {},
        "sqlite_tables": {},
    }

    print(_clip(f"[REPLICA A] Created session_id={sid}"))
    print(
        _clip(
            "[REPLICA A] Turn 1: Parcel KC-88412 is delayed 9h at Hub 4; "
            "SMS preference saved."
        )
    )

    if args.backend == "memory":
        print("-" * 72)
        print(_clip("[LB ROUTE ] Turn 2 routed to fresh Replica B..."))
        print(_clip("[REPLICA B] get_session() -> None (not in RAM)"))
        report["replica_b_error"] = "SessionNotFoundError"
        print(
            _clip(
                f"[REPLICA B] ERROR: SessionNotFoundError: Session {sid} missing"
            )
        )
        print(_clip("[RESULT   ] CONTEXT LOST - Replica B lacks Replica A RAM"))
        return report

    if args.backend == "sqlite":
        if sqlite_path.exists() and args.reset_db:
            sqlite_path.unlink()
        now = time.time()
        conn = sqlite3.connect(str(sqlite_path))
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS app_states (
                    app_name TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    update_time REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS user_states (
                    app_name TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    update_time REAL NOT NULL,
                    PRIMARY KEY (app_name, user_id)
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    app_name TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    create_time REAL NOT NULL,
                    update_time REAL NOT NULL,
                    PRIMARY KEY (app_name, user_id, id)
                );
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT NOT NULL,
                    app_name TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    invocation_id TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    event_data TEXT NOT NULL,
                    PRIMARY KEY (app_name, user_id, session_id, id)
                );
                """
            )
            conn.execute(
                "INSERT OR REPLACE INTO app_states VALUES (?, ?, ?)",
                (APP_NAME, json.dumps({"support_tier": "kestrel-dispatch-v2"}), now),
            )
            conn.execute(
                "INSERT OR REPLACE INTO user_states VALUES (?, ?, ?, ?)",
                (APP_NAME, USER_ID, json.dumps({"notify_channel": "SMS"}), now),
            )
            conn.execute(
                "INSERT OR REPLACE INTO sessions VALUES (?, ?, ?, ?, ?, ?)",
                (
                    APP_NAME,
                    USER_ID,
                    sid,
                    json.dumps({"active_tracking_id": "KC-88412"}),
                    now,
                    now,
                ),
            )
            for idx, role in enumerate(("user", "tool_call", "tool_res", "model"), 1):
                conn.execute(
                    "INSERT OR REPLACE INTO events VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (f"ev-{idx}", APP_NAME, USER_ID, sid, "inv-1", now + idx, role),
                )
            conn.commit()
        finally:
            conn.close()

        tables = _sqlite_table_counts(sqlite_path)
        report["sqlite_tables"] = tables
        summary = " ".join(f"{k}={v}" for k, v in tables.items())
        print(_clip(f"[SQLITE DB] {summary}"))

        # Replica B opens a fresh SQLite connection to verify persistence
        conn_b = sqlite3.connect(str(sqlite_path))
        try:
            sess_st = json.loads(
                conn_b.execute(
                    "SELECT state FROM sessions WHERE id=?", (sid,)
                ).fetchone()[0]
            )
            user_st = json.loads(
                conn_b.execute(
                    "SELECT state FROM user_states WHERE user_id=?", (USER_ID,)
                ).fetchone()[0]
            )
            app_st = json.loads(
                conn_b.execute(
                    "SELECT state FROM app_states WHERE app_name=?", (APP_NAME,)
                ).fetchone()[0]
            )
        finally:
            conn_b.close()

        merged = dict(sess_st)
        for k, v in user_st.items():
            merged[f"user:{k}"] = v
        for k, v in app_st.items():
            merged[f"app:{k}"] = v
        persisted_state = merged
        report["get_user_state"] = user_st
    else:
        report["get_user_state"] = "NotImplementedError"

    has_temp = any(k.startswith("temp:") for k in persisted_state)
    report["temp_persisted"] = has_temp
    report["recovered_state"] = persisted_state
    report["turn2_ok"] = True
    print("-" * 72)
    print(_clip("[LB ROUTE ] Turn 2 routed to fresh Replica B..."))
    print(
        _clip(
            f"[REPLICA B] Reloaded state | "
            f"tracking={persisted_state.get('active_tracking_id')} | "
            f"user:notify={persisted_state.get('user:notify_channel')}"
        )
    )
    print(
        _clip(
            f"[STATE CHK] app:tier={persisted_state.get('app:support_tier')} | "
            f"temp:persisted={has_temp}"
        )
    )
    print(
        _clip(
            "[REPLICA B] Turn 2: We were tracking parcel KC-88412 and I "
            "will notify you by SMS."
        )
    )
    print(_clip("[RESULT   ] PASS - Context survived Replica A -> B"))
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--backend",
        choices=("memory", "sqlite", "managed"),
        default="memory",
        help="Session service backend to test across Replica A -> Replica B.",
    )
    parser.add_argument(
        "--sqlite-path",
        default="kestrel_sessions.db",
        help="SQLite file path for --backend sqlite.",
    )
    parser.add_argument(
        "--sqlite-driver",
        choices=("database", "native"),
        default="database",
        help="Use DatabaseSessionService(sqlite+aiosqlite) or SqliteSessionService.",
    )
    parser.add_argument(
        "--reset-db",
        action="store_true",
        help="Delete existing SQLite file before running Turn 1.",
    )
    parser.add_argument(
        "--project",
        default=os.environ.get("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab"),
        help="Google Cloud project ID for --backend managed.",
    )
    parser.add_argument(
        "--location",
        default=(
            os.environ.get("SESSION_LOCATION")
            or os.environ.get("AGENT_ENGINE_LOCATION")
            or "us-central1"
        ),
        help="Agent Platform Sessions location (default: us-central1).",
    )
    parser.add_argument(
        "--engine-id",
        default=(
            os.environ.get("AGENT_ENGINE_ID")
            or os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_ID", "")
        ),
        help="Agent Runtime (ReasoningEngine) numeric ID for --backend managed.",
    )
    parser.add_argument(
        "--model",
        default="gemini-3.8-flash",
        help="Gemini model for Kestrel Dispatch (default: gemini-3.8-flash).",
    )
    parser.add_argument(
        "--ttl",
        default="86400s",
        help="TTL for managed sessions (default: 86400s = 24 hours).",
    )
    parser.add_argument(
        "--json-out",
        default="",
        help="Optional path to save structured JSON run summary.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Offline deterministic simulation for unit tests only.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.dry_run:
        report = run_dry(args)
    else:
        report = asyncio.run(run_live(args))

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(_clip(f"[SAVED    ] {out_path}"))

    if args.backend == "memory":
        return 0 if report.get("replica_b_error") == "SessionNotFoundError" else 1
    return 0 if report.get("turn2_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

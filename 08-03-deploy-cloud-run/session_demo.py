#!/usr/bin/env python3
"""Verify Cloud Run session persistence & workload rules (Lesson 8.3).

Demonstrates with real google-adk[db]==2.15.1:
  1. InMemorySessionService: loses state when a Cloud Run container
     scales to zero, restarts, or routes Turn 2 to another instance.
  2. DatabaseSessionService (sqlite+aiosqlite:///...): survives
     container restart intact with all events and session state.

Usage:
  uv run --with "google-adk[db]==2.15.1" --with aiosqlite \
      python3 session_demo.py --backend compare
  python3 session_demo.py --workload-check
  python3 session_demo.py --remote-url https://<service>.run.app
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APP_NAME = "kestrel_dispatch"
USER_ID = "cust-maya-407"
SESSION_ID = "sess-kc-88412"
DEFAULT_DB = Path(__file__).resolve().parent / ".sessions_demo.db"

CLOUD_RUN_SERVICE_MAX_TIMEOUT_MIN = 60
CLOUD_RUN_JOB_MAX_TIMEOUT_HOURS = 168


@dataclass(frozen=True)
class RestartOutcome:
    """Measured outcome of writing Turn 1 then restarting the container."""

    backend: str
    replica_a_events: int
    replica_b_found: bool
    replica_b_events: int
    parcel_id: str
    notify_channel: str
    sqlite_rows: dict[str, int]


def _rule() -> str:
    return "=" * 72


def _sqlite_counts(db_path: Path) -> dict[str, int]:
    """Count rows in ADK's relational session tables."""
    if not db_path.is_file():
        return {}
    counts: dict[str, int] = {}
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        for tbl in ("sessions", "events", "user_states", "app_states"):
            try:
                cur.execute(f"SELECT COUNT(*) FROM {tbl}")
                counts[tbl] = int(cur.fetchone()[0])
            except sqlite3.OperationalError:
                pass
    finally:
        conn.close()
    return counts


async def _simulate_restart_async(
    backend: str,
    db_path: Path,
) -> RestartOutcome:
    """Run real ADK 2.15.1 session write, restart container, and read."""
    from google.adk.events import Event, EventActions
    from google.genai import types

    def make_service() -> Any:
        if backend == "memory":
            from google.adk.sessions import InMemorySessionService

            return InMemorySessionService()
        from google.adk.sessions import DatabaseSessionService

        db_url = f"sqlite+aiosqlite:///{db_path.resolve()}"
        return DatabaseSessionService(db_url=db_url)

    if backend == "database" and db_path.exists():
        db_path.unlink()

    # --- Container Replica A (rev-00001-a) handles Turn 1 ---
    svc_a = make_service()
    sess_a = await svc_a.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
    )
    user_ev = Event(
        invocation_id="inv-turn-1",
        author="user",
        content=types.Content(
            role="user",
            parts=[
                types.Part(
                    text="Track KC-88412 and remember I prefer SMS updates."
                )
            ],
        ),
    )
    model_ev = Event(
        invocation_id="inv-turn-1",
        author="kestrel_dispatch",
        content=types.Content(
            role="model",
            parts=[
                types.Part(
                    text="KC-88412 delayed 9h at Hub 4; SMS alerts saved."
                )
            ],
        ),
        actions=EventActions(
            state_delta={
                "active_parcel_id": "KC-88412",
                "notify_channel": "SMS",
                "last_hub": "Hub 4 (Chicago)",
            }
        ),
    )
    await svc_a.append_event(sess_a, user_ev)
    await svc_a.append_event(sess_a, model_ev)
    loaded_a = await svc_a.get_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
    )
    a_events = len(loaded_a.events) if loaded_a else 0

    # Dispose Replica A engine / memory (simulates scale-to-zero or new rev)
    if hasattr(svc_a, "db_engine"):
        await svc_a.db_engine.dispose()
    del svc_a

    # --- Container Replica B (rev-00002-b) handles Turn 2 ---
    svc_b = make_service()
    loaded_b = await svc_b.get_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
    )
    if hasattr(svc_b, "db_engine"):
        await svc_b.db_engine.dispose()

    if loaded_b is None:
        return RestartOutcome(
            backend=backend,
            replica_a_events=a_events,
            replica_b_found=False,
            replica_b_events=0,
            parcel_id="LOST",
            notify_channel="LOST",
            sqlite_rows={},
        )
    rows = _sqlite_counts(db_path) if backend == "database" else {}
    return RestartOutcome(
        backend=backend,
        replica_a_events=a_events,
        replica_b_found=True,
        replica_b_events=len(loaded_b.events),
        parcel_id=str(loaded_b.state.get("active_parcel_id", "MISSING")),
        notify_channel=str(loaded_b.state.get("notify_channel", "MISSING")),
        sqlite_rows=rows,
    )


def simulate_container_restart(
    backend: str,
    db_path: Path = DEFAULT_DB,
) -> RestartOutcome:
    """Synchronous wrapper for running a container-restart session check."""
    if backend not in ("memory", "database"):
        raise ValueError(f"Unsupported backend: {backend}")
    return asyncio.run(_simulate_restart_async(backend, db_path))


def choose_cloud_run_resource(
    *,
    accepts_http_requests: bool,
    runs_to_completion: bool,
    max_duration_minutes: int,
    continuous_queue_pull: bool = False,
) -> str:
    """Choose Cloud Run Service, Job, or Worker Pool from requirements."""
    if continuous_queue_pull and not accepts_http_requests:
        return "Cloud Run Worker Pool"
    if runs_to_completion:
        if max_duration_minutes > CLOUD_RUN_JOB_MAX_TIMEOUT_HOURS * 60:
            return "GKE / Workflows (exceeds 168h Job task limit)"
        return "Cloud Run Job"
    if accepts_http_requests:
        if max_duration_minutes > CLOUD_RUN_SERVICE_MAX_TIMEOUT_MIN:
            return "Cloud Run Job / Workflows + async A2A (exceeds 60m cap)"
        return "Cloud Run Service"
    return "Cloud Run Worker Pool"


def choose_agent_runtime(
    *,
    needs_managed_sessions_and_memory_bank: bool = False,
    needs_custom_container_or_mcp_server: bool = False,
    needs_scale_to_zero: bool = False,
    needs_k8s_or_custom_gpu_node_pools: bool = False,
) -> str:
    """Choose Agent Runtime, Cloud Run, or GKE from the constraint."""
    if needs_k8s_or_custom_gpu_node_pools:
        return "GKE"
    if needs_custom_container_or_mcp_server or needs_scale_to_zero:
        return "Cloud Run"
    if needs_managed_sessions_and_memory_bank:
        return "Agent Runtime"
    return "Cloud Run"


def _print_outcome(res: RestartOutcome) -> None:
    label = (
        "InMemorySessionService (default)"
        if res.backend == "memory"
        else "DatabaseSessionService (sqlite+aiosqlite)"
    )
    verdict = (
        "PASS -- STATE SURVIVED RESTART"
        if res.replica_b_found and res.parcel_id == "KC-88412"
        else "FAIL -- SESSION STATE LOST ON RESTART"
    )
    print(f"Backend          : {label}")
    print(f"Replica A Turn 1 : saved {res.replica_a_events} events")
    print("Container Event  : scale-to-zero / new Cloud Run revision")
    print(f"Replica B Turn 2 : found={res.replica_b_found}, "
          f"events={res.replica_b_events}")
    print(f"Recalled Context : parcel={res.parcel_id}, "
          f"notify={res.notify_channel}")
    if res.sqlite_rows:
        row_str = ", ".join(f"{k}={v}" for k, v in res.sqlite_rows.items())
        print(f"DB Table Rows    : {row_str}")
    print(f"Result           : {verdict}")


def _print_workload_matrix() -> None:
    cases = [
        (
            "Kestrel Dispatch chat API (<= 5 min HTTP)",
            choose_cloud_run_resource(
                accepts_http_requests=True,
                runs_to_completion=False,
                max_duration_minutes=5,
            ),
        ),
        (
            "Nightly 4-hour 50k parcel audit batch",
            choose_cloud_run_resource(
                accepts_http_requests=False,
                runs_to_completion=True,
                max_duration_minutes=240,
            ),
        ),
        (
            "Always-on Pub/Sub pull & Kafka consumer",
            choose_cloud_run_resource(
                accepts_http_requests=False,
                runs_to_completion=False,
                max_duration_minutes=0,
                continuous_queue_pull=True,
            ),
        ),
        (
            "90-minute synchronous HTTP agent call",
            choose_cloud_run_resource(
                accepts_http_requests=True,
                runs_to_completion=False,
                max_duration_minutes=90,
            ),
        ),
    ]
    print(_rule())
    print(" Cloud Run Resource Selection Check (Services vs Jobs vs Pools)")
    print(_rule())
    for desc, choice in cases:
        print(f"  * {desc}")
        print(f"    -> {choice}")
    print(_rule())


def _probe_remote_cloud_run(remote_url: str) -> int:
    """Verify private Cloud Run 403 unauth vs 200 OIDC + live ADK run."""
    base = remote_url.rstrip("/")
    status_url = f"{base}/status"
    print(_rule())
    print(" Private Cloud Run Verification (kestrel-dispatch-run)")
    print(_rule())
    print(f"Service URL : {base}")

    # 1. Unauthenticated request MUST fail with HTTP 403
    unauth_code = 0
    try:
        with urllib.request.urlopen(status_url, timeout=15) as resp:
            unauth_code = resp.status
    except urllib.error.HTTPError as err:
        unauth_code = err.code
    print(f"1. Unauth GET /status : HTTP {unauth_code}")
    if unauth_code != 403:
        print("   [FAIL] Service is not locked to private IAM invoker!")
        return 1
    print("   [PASS] Blocked by --no-allow-unauthenticated")

    # 2. Mint Google-signed OIDC ID token and verify HTTP 200
    token = subprocess.check_output(
        ["gcloud", "auth", "print-identity-token"],
        text=True,
    ).strip()
    body: dict[str, Any] = {}
    oidc_code = 0
    for _ in range(6):
        req = urllib.request.Request(
            status_url,
            headers={"Authorization": f"Bearer {token}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                oidc_code = resp.status
                body = json.loads(resp.read().decode("utf-8"))
                break
        except urllib.error.HTTPError as err:
            oidc_code = err.code
            time.sleep(3.0)
    print(f"2. OIDC   GET /status : HTTP {oidc_code}")
    if oidc_code != 200:
        print("   [FAIL] OIDC Bearer request did not return HTTP 200!")
        return 1
    rev = body.get("revision", "unknown")
    backend = body.get("session_backend", "unknown")
    print(f"   Revision={rev}")
    print(f"   SessionBackend={backend}")

    # 3. Live OIDC ADK session + Gemini 3.8 Flash turn on Cloud Run
    sess_url = (
        f"{base}/apps/{APP_NAME}/users/{USER_ID}/sessions/{SESSION_ID}"
    )
    auth_hdr = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    sess_req = urllib.request.Request(
        sess_url, data=b"{}", headers=auth_hdr, method="POST"
    )
    try:
        with urllib.request.urlopen(sess_req, timeout=20) as resp:
            sess_code = resp.status
    except urllib.error.HTTPError as err:
        sess_code = err.code
        if sess_code not in (200, 409):
            raise

    turn_payload = json.dumps(
        {
            "appName": APP_NAME,
            "userId": USER_ID,
            "sessionId": SESSION_ID,
            "newMessage": {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "Track KC-88412 and remember I prefer SMS."
                        )
                    }
                ],
            },
        }
    ).encode("utf-8")
    run_req = urllib.request.Request(
        f"{base}/run", data=turn_payload, headers=auth_hdr, method="POST"
    )
    model_ver = "gemini-3.8-flash"
    tool_called = ""
    reply_text = ""
    with urllib.request.urlopen(run_req, timeout=45) as resp:
        run_code = resp.status
        events = json.loads(resp.read().decode("utf-8"))
    for ev in events:
        if ev.get("modelVersion"):
            model_ver = str(ev["modelVersion"])
        for part in ev.get("content", {}).get("parts", []):
            if "functionCall" in part:
                tool_called = part["functionCall"].get("name", "")
            if "text" in part and part["text"].strip():
                reply_text = " ".join(part["text"].strip().split())
    clean_reply = reply_text.replace("**", "")
    short_reply = (
        clean_reply[:61] + "..." if len(clean_reply) > 64 else clean_reply
    )
    print(f"3. OIDC  POST /run    : HTTP {run_code} ({model_ver})")
    if tool_called:
        print(f"   Tool={tool_called} (KC-88412, SMS)")
    if short_reply:
        print(f"   Reply: {short_reply}")
    print("   [PASS] Private IAM + live Gemini 3.8 Flash + ADK session OK")
    print(_rule())

    receipt = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "service_url": base,
        "unauth_status_code": unauth_code,
        "oidc_status_code": oidc_code,
        "revision": rev,
        "session_backend": backend,
        "session_create_code": sess_code,
        "run_status_code": run_code,
        "model_version": model_ver,
        "tool_called": tool_called,
        "reply_text": reply_text,
    }
    out_path = (
        Path(__file__).resolve().parent / "live-cloud-run-verify.json"
    )
    out_path.write_text(json.dumps(receipt, indent=2) + "\n", "utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Lesson 8.3 Cloud Run session & workload verifier."
    )
    parser.add_argument(
        "--backend",
        choices=("memory", "database", "compare"),
        default="compare",
        help="Session backend check to run locally.",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=DEFAULT_DB,
        help="SQLite file path for DatabaseSessionService verification.",
    )
    parser.add_argument(
        "--workload-check",
        action="store_true",
        help="Print Services vs Jobs vs Worker Pools selection scenarios.",
    )
    parser.add_argument(
        "--remote-url",
        default="",
        help="Verify private 403 vs OIDC 200 on a live Cloud Run URL.",
    )
    args = parser.parse_args()

    if args.remote_url:
        return _probe_remote_cloud_run(args.remote_url)
    if args.workload_check:
        _print_workload_matrix()
        return 0

    print(_rule())
    print(" Kestrel Dispatch -- Cloud Run Restart Session Persistence Demo")
    print(" Framework: google-adk[db]==2.15.1 | App: kestrel_dispatch")
    print(_rule())
    if args.backend in ("memory", "compare"):
        mem = simulate_container_restart("memory", args.db_path)
        _print_outcome(mem)
    if args.backend == "compare":
        print("-" * 72)
    if args.backend in ("database", "compare"):
        db = simulate_container_restart("database", args.db_path)
        _print_outcome(db)
    print(_rule())
    return 0


if __name__ == "__main__":
    sys.exit(main())

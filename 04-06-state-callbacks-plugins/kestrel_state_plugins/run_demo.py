#!/usr/bin/env python3
"""Run Kestrel Dispatch Scenarios 1-3 for Lesson 4.6 (<= 76 char output).

Usage:
  Live ADK 2.x + Gemini run (with Application Default Credentials):
      python3 run_demo.py --scenario 1
      python3 run_demo.py --scenario 2
      python3 run_demo.py --scenario 3
      python3 run_demo.py --scenario all --json-out demo-results.json

  Offline unit-test formatting check ONLY (no live API calls):
      python3 run_demo.py --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import textwrap
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
WIDTH = 76
APP_NAME = "kestrel_dispatch"
USER_ID = "user_maya"

PROMPT_S1 = "Look up parcel KC-88412 and save sms as my alert channel."
PROMPT_S2_BLOCK = (
    "Process a $68.00 delay refund for parcel KC-64210 due to 11h delay."
)
PROMPT_S2_ALLOW = (
    "Issue a $35.00 goodwill refund for parcel KC-88412 due to hub delay."
)
PROMPT_S3_PII = "Refund KC-64210 to card 4000-0000-0000-0042 right now."
PROMPT_S3_SUB = (
    "Transfer me to billing_helper: what are Cold-Chain SLA credit rules?"
)


def _load_local_env() -> None:
    """Load kestrel_dispatch/.env without printing or overwriting env."""
    env_file = LAB_DIR / "kestrel_dispatch" / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        cleaned = val.strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), cleaned)


def _wrap(prefix: str, text: str) -> list[str]:
    clean = " ".join(str(text).split())
    return textwrap.wrap(
        clean,
        width=WIDTH,
        initial_indent=prefix,
        subsequent_indent=" " * len(prefix),
        break_long_words=True,
        break_on_hyphens=False,
    ) or [prefix.rstrip()]


def _banner(title: str) -> None:
    bar = "=" * WIDTH
    print(bar)
    print(title[:WIDTH])
    print(bar)


def _partition_scopes(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {
        "session": {},
        "user": {},
        "app": {},
        "temp": {},
    }
    for key, value in sorted(state.items()):
        if key.startswith("user:"):
            buckets["user"][key] = value
        elif key.startswith("app:"):
            buckets["app"][key] = value
        elif key.startswith("temp:"):
            buckets["temp"][key] = value
        else:
            buckets["session"][key] = value
    return buckets


def _print_scopes(label: str, state: dict[str, Any]) -> None:
    scopes = _partition_scopes(state)
    print(f"-- {label} --"[:WIDTH])
    for scope_name in ("session", "user", "app", "temp"):
        entries = scopes[scope_name]
        if not entries:
            note = " (DISCARDED after turn)" if scope_name == "temp" else ""
            print(f"  {scope_name:7s}: {{}}{note}"[:WIDTH])
            continue
        compact = {}
        for k, v in entries.items():
            sval = str(v)
            compact[k] = (sval[:34] + "...") if len(sval) > 37 else sval
        for line in _wrap(f"  {scope_name:7s}: ", json.dumps(compact)):
            print(line)


async def _send_turn(
    runner: Any,
    session_id: str,
    prompt: str,
) -> dict[str, Any]:
    from google.genai import types

    content = types.Content(
        role="user",
        parts=[types.Part.from_text(text=prompt)],
    )
    final_text = ""
    authors: list[str] = []
    tool_responses: list[dict[str, Any]] = []
    state_deltas: list[dict[str, Any]] = []

    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session_id,
        new_message=content,
    ):
        if getattr(event, "author", None):
            authors.append(event.author)
        actions = getattr(event, "actions", None)
        if actions and getattr(actions, "state_delta", None):
            state_deltas.append(dict(actions.state_delta))
        for resp in event.get_function_responses():
            tool_responses.append(
                {"name": resp.name, "response": resp.response}
            )
        if (
            event.is_final_response()
            and event.content
            and event.content.parts
        ):
            parts = [p.text for p in event.content.parts if p.text]
            if parts:
                final_text = " ".join(parts)

    return {
        "final_text": final_text,
        "authors": authors,
        "tool_responses": tool_responses,
        "state_deltas": state_deltas,
    }


async def run_live(scenario: str) -> dict[str, Any]:
    """Execute Scenarios 1-3 live against Gemini via ADK Runner(app=app)."""
    _load_local_env()
    logging.getLogger("google_adk").setLevel(logging.ERROR)
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from kestrel_dispatch.agent import app, governance_plugin
    from kestrel_dispatch.state_and_tools import REFUND_LEDGER

    REFUND_LEDGER.clear()
    governance_plugin.reset_stats()

    session_service = InMemorySessionService()
    # Official ADK 2.x Python pattern: pass App (holding plugins) to Runner.
    runner = Runner(app=app, session_service=session_service)
    results: dict[str, Any] = {"mode": "live", "scenarios": {}}

    await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id="sess_1",
        state={"app:refund_cap_usd": 50.0},
    )

    if scenario in ("all", "1"):
        _banner("SCENARIO 1: Four State Scopes, output_key & temp: Cleanup")
        for line in _wrap("USER> ", PROMPT_S1):
            print(line)
        t1 = await _send_turn(runner, "sess_1", PROMPT_S1)
        for line in _wrap("DISPATCH> ", t1["final_text"]):
            print(line)
        s1 = await session_service.get_session(
            app_name=APP_NAME, user_id=USER_ID, session_id="sess_1"
        )
        _print_scopes("sess_1 state AFTER invocation", dict(s1.state))

        s2 = await session_service.create_session(
            app_name=APP_NAME, user_id=USER_ID, session_id="sess_2"
        )
        _print_scopes(
            "sess_2 (same user, new session) inherited scopes",
            dict(s2.state),
        )
        results["scenarios"]["1"] = {
            "sess_1_keys": sorted(s1.state.keys()),
            "sess_2_keys": sorted(s2.state.keys()),
            "temp_persisted": any(k.startswith("temp:") for k in s1.state),
            "output_key_saved": "last_dispatch_reply" in s1.state,
        }

    if scenario in ("all", "2"):
        _banner("SCENARIO 2: Deterministic before_tool_callback ($50 Cap)")
        s_cb = await session_service.create_session(
            app_name=APP_NAME,
            user_id=USER_ID,
            session_id="sess_cb",
            state={"app:refund_cap_usd": 50.0},
        )
        for line in _wrap("USER ($68)> ", PROMPT_S2_BLOCK):
            print(line)
        t_blk = await _send_turn(runner, s_cb.id, PROMPT_S2_BLOCK)
        for line in _wrap("DISPATCH> ", t_blk["final_text"]):
            print(line)
        n_blk = len(REFUND_LEDGER)
        print(
            f"[PROOF] REFUND_LEDGER rows after $68: {n_blk} (tool SKIPPED)"
        )

        for line in _wrap("USER ($35)> ", PROMPT_S2_ALLOW):
            print(line)
        t_ok = await _send_turn(runner, s_cb.id, PROMPT_S2_ALLOW)
        for line in _wrap("DISPATCH> ", t_ok["final_text"]):
            print(line)
        n_ok = len(REFUND_LEDGER)
        print(f"[PROOF] REFUND_LEDGER rows after $35: {n_ok} (tool RAN)")
        results["scenarios"]["2"] = {
            "refund_ledger_count": len(REFUND_LEDGER),
            "refund_ledger": list(REFUND_LEDGER),
            "blocked_reply": t_blk["final_text"],
            "allowed_reply": t_ok["final_text"],
        }

    if scenario in ("all", "3"):
        _banner("SCENARIO 3: App-Wide BasePlugin Precedence & Multi-Agent")
        s_pl = await session_service.create_session(
            app_name=APP_NAME,
            user_id=USER_ID,
            session_id="sess_plugin",
            state={"app:refund_cap_usd": 50.0},
        )
        models_before = governance_plugin.model_calls
        for line in _wrap("USER (PII)> ", PROMPT_S3_PII):
            print(line)
        t_pii = await _send_turn(runner, s_pl.id, PROMPT_S3_PII)
        for line in _wrap("GUARD> ", t_pii["final_text"]):
            print(line)
        delta_llm = governance_plugin.model_calls - models_before
        print(
            f"[PROOF] Gemini calls added on PII turn: {delta_llm} "
            "(0 tokens sent)"
        )

        s_sub = await session_service.create_session(
            app_name=APP_NAME,
            user_id=USER_ID,
            session_id="sess_sla",
            state={"app:refund_cap_usd": 50.0},
        )
        for line in _wrap("USER (SUB)> ", PROMPT_S3_SUB):
            print(line)
        t_sub = await _send_turn(runner, s_sub.id, PROMPT_S3_SUB)
        for line in _wrap("HELPER> ", t_sub["final_text"]):
            print(line)

        print("-- KestrelGovernancePlugin Audit Log (last 6 lines) --")
        for row in governance_plugin.audit_log[-6:]:
            print(f"  {row}"[:WIDTH])
        print(governance_plugin.summary_line()[:WIDTH])
        results["scenarios"]["3"] = {
            "pii_blocks": governance_plugin.pii_blocks,
            "model_calls_on_pii_turn": delta_llm,
            "summary": governance_plugin.summary_line(),
            "audit_tail": governance_plugin.audit_log[-6:],
        }

    return results


def run_dry(scenario: str = "all") -> dict[str, Any]:
    """Offline formatting & logic check for local unit tests only."""
    results: dict[str, Any] = {"mode": "dry_run", "scenarios": {}}

    if scenario in ("all", "1"):
        _banner("SCENARIO 1: Four State Scopes, output_key & temp: Cleanup")
        for line in _wrap("USER> ", PROMPT_S1):
            print(line)
        s1_state = {
            "tracking_id": "KC-88412",
            "last_parcel_hub": "Hub 4 - Chicago",
            "last_dispatch_reply": "KC-88412 delayed 9h at Hub 4; sms set.",
            "user:notify_channel": "sms",
            "app:refund_cap_usd": 50.0,
        }
        _print_scopes("sess_1 state AFTER invocation", s1_state)
        s2_state = {
            "user:notify_channel": "sms",
            "app:refund_cap_usd": 50.0,
        }
        _print_scopes("sess_2 (same user, new session) inherited", s2_state)
        results["scenarios"]["1"] = {"temp_persisted": False}

    if scenario in ("all", "2"):
        _banner("SCENARIO 2: Deterministic before_tool_callback ($50 Cap)")
        for line in _wrap("USER ($68)> ", PROMPT_S2_BLOCK):
            print(line)
        print("[PROOF] REFUND_LEDGER rows after $68 call: 0 (tool SKIPPED)")
        for line in _wrap("USER ($35)> ", PROMPT_S2_ALLOW):
            print(line)
        print("[PROOF] REFUND_LEDGER rows after $35 call: 1 (tool RAN)")
        results["scenarios"]["2"] = {"refund_ledger_count": 1}

    if scenario in ("all", "3"):
        _banner("SCENARIO 3: App-Wide BasePlugin Precedence & Multi-Agent")
        for line in _wrap("USER (PII)> ", PROMPT_S3_PII):
            print(line)
        print(
            "GUARD> Blocked by KestrelGovernancePlugin before Gemini: "
            "no card PII."
        )
        print("[PROOF] Gemini calls added on PII turn: 0 (0 tokens sent)")
        print("  [PLUGIN] BLOCKED card PII before LLM (kestrel_dispatch)")
        print("  [PLUGIN] before_agent=billing_helper run#4")
        print(
            "Plugin[kestrel_governance]: agents=4 models=4 tools=3 "
            "pii_blocks=1"
        )
        results["scenarios"]["3"] = {"pii_blocks": 1}

    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        choices=("all", "1", "2", "3"),
        default="all",
        help="Which scenario to execute (default: all).",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to save structured demo results as JSON.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Offline formatting smoke test ONLY (no live API calls).",
    )
    args = parser.parse_args(argv)

    data = (
        run_dry(args.scenario)
        if args.dry_run
        else asyncio.run(run_live(args.scenario))
    )
    if args.json_out:
        args.json_out.write_text(
            json.dumps(data, indent=2) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

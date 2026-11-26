#!/usr/bin/env python3
"""Trace an A2A v1.0 Agent Card and Task lifecycle on Kestrel Claims.

Usage:
  python3 trace_a2a_lifecycle.py --card --url http://127.0.0.1:8001
  python3 trace_a2a_lifecycle.py --task-lifecycle --url http://127.0.0.1:8001
  python3 trace_a2a_lifecycle.py --all --url http://127.0.0.1:8001
  python3 trace_a2a_lifecycle.py --all --local-executor

All rendered lines stay <= 74 columns for clean, readable terminal output.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import textwrap
from typing import Any
import uuid

import httpx

WELL_KNOWN_CURRENT = "/.well-known/agent-card.json"
WELL_KNOWN_LEGACY = "/.well-known/agent.json"
A2A_HEADERS = {"A2A-Version": "1.0"}
MAX_COLS = 74


def _emit(line: str = "") -> None:
    """Print a line wrapped cleanly to <= 74 characters."""
    if len(line) <= MAX_COLS:
        print(line)
        return
    for wrapped in textwrap.wrap(
        line,
        width=MAX_COLS,
        subsequent_indent="    ",
        break_long_words=True,
        break_on_hyphens=False,
    ):
        print(wrapped)


def _short_id(val: str | None) -> str:
    if not val:
        return "<none>"
    return val if len(val) <= 18 else f"{val[:8]}..{val[-6:]}"


def _extract_text_parts(parts: list[dict[str, Any]]) -> list[str]:
    return [str(p["text"]) for p in parts if "text" in p and p["text"]]


def _extract_data_parts(parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for part in parts:
        if "data" in part:
            out.append(
                {
                    "filename": part.get("filename", "<unnamed>"),
                    "mediaType": part.get("mediaType", "application/json"),
                    "data": part["data"],
                }
            )
    return out


async def trace_agent_card(
    client: httpx.AsyncClient,
    *,
    compact: bool = False,
) -> dict[str, Any]:
    """Fetch /.well-known/agent-card.json and verify legacy path returns 404."""
    resp = await client.get(WELL_KNOWN_CURRENT)
    legacy_resp = await client.get(WELL_KNOWN_LEGACY)

    if resp.status_code != 200:
        raise RuntimeError(f"Agent card fetch failed: HTTP {resp.status_code}")

    card: dict[str, Any] = resp.json()
    interfaces = card.get("supportedInterfaces", [])
    primary = interfaces[0] if interfaces else {}
    caps = card.get("capabilities", {})
    schemes = card.get("securitySchemes", {})
    skills = card.get("skills", [])

    if compact:
        _emit("=== 1. AGENT CARD DISCOVERY (A2A v1.0 / RFC 8615) ===")
        _emit(
            f"GET {WELL_KNOWN_CURRENT} -> HTTP {resp.status_code} "
            f"({primary.get('protocolBinding', '?')} "
            f"v{primary.get('protocolVersion', '?')}, {len(skills)} skills)"
        )
        _emit(
            f"GET {WELL_KNOWN_LEGACY:<28} -> HTTP {legacy_resp.status_code} "
            "(deprecated)"
        )
        return {
            "status_current": resp.status_code,
            "status_legacy": legacy_resp.status_code,
            "card": card,
        }

    _emit("=" * 72)
    _emit("1. AGENT CARD DISCOVERY (A2A v1.0 / RFC 8615)")
    _emit("=" * 72)
    _emit(f"GET {WELL_KNOWN_CURRENT:<30} -> HTTP {resp.status_code}")
    _emit(f"GET {WELL_KNOWN_LEGACY:<30} -> HTTP {legacy_resp.status_code} (deprecated)")

    _emit("-" * 72)
    _emit(f"  name       : {card.get('name')} (v{card.get('version', '?')})")
    _emit(f"  interface  : {primary.get('url', card.get('url', '?'))}")
    _emit(
        "  binding    : "
        f"{primary.get('protocolBinding', '?')} "
        f"(A2A v{primary.get('protocolVersion', '?')})"
    )
    _emit(
        "  capabilities: "
        f"streaming={bool(caps.get('streaming'))}, "
        f"push={bool(caps.get('pushNotifications'))}, "
        f"extendedCard={bool(caps.get('extendedAgentCard'))}"
    )
    _emit(
        "  modes      : "
        f"in={','.join(card.get('defaultInputModes', []))} | "
        f"out={','.join(card.get('defaultOutputModes', []))}"
    )
    if schemes:
        for scheme_id, body in schemes.items():
            http_auth = body.get("httpAuthSecurityScheme", {})
            detail = (
                f"{http_auth.get('scheme', '?')} "
                f"({http_auth.get('bearerFormat', 'token')})"
                if http_auth
                else ",".join(body.keys())
            )
            _emit(f"  security   : {scheme_id} -> {detail}")
    _emit(f"  skills ({len(skills)}):")
    for sk in skills:
        tags = ", ".join(sk.get("tags", []))
        _emit(f"    - {sk.get('id')} [{tags}]")
    return {
        "status_current": resp.status_code,
        "status_legacy": legacy_resp.status_code,
        "card": card,
    }


async def _stream_message(
    client: httpx.AsyncClient,
    text: str,
    *,
    task_id: str | None = None,
    context_id: str | None = None,
    reference_task_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Send SendStreamingMessage (JSON-RPC) and collect states & artifacts."""
    msg: dict[str, Any] = {
        "messageId": f"msg-{uuid.uuid4().hex[:8]}",
        "role": "ROLE_USER",
        "parts": [{"text": text}],
    }
    if task_id:
        msg["taskId"] = task_id
    if context_id:
        msg["contextId"] = context_id
    if reference_task_ids:
        msg["referenceTaskIds"] = reference_task_ids

    payload = {
        "jsonrpc": "2.0",
        "id": f"req-{uuid.uuid4().hex[:6]}",
        "method": "SendStreamingMessage",
        "params": {"message": msg},
    }

    states: list[str] = []
    artifacts: list[dict[str, Any]] = []
    agent_texts: list[str] = []
    seen_task_id = task_id
    seen_context_id = context_id

    async with client.stream(
        "POST", "/", json=payload, headers=A2A_HEADERS
    ) as resp:
        content_type = resp.headers.get("content-type", "")
        if resp.status_code != 200:
            body = (await resp.aread()).decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {resp.status_code}: {body[:200]}")

        async for raw_line in resp.aiter_lines():
            if not raw_line.startswith("data:"):
                continue
            frame = json.loads(raw_line[5:].strip())
            if "error" in frame:
                return {"error": frame["error"], "content_type": content_type}
            result = frame.get("result", {})
            if "task" in result:
                task_obj = result["task"]
                seen_task_id = task_obj.get("id", seen_task_id)
                seen_context_id = task_obj.get("contextId", seen_context_id)
                st = task_obj.get("status", {}).get("state")
                if st and (not states or states[-1] != st):
                    states.append(st)
            elif "statusUpdate" in result:
                su = result["statusUpdate"]
                seen_task_id = su.get("taskId", seen_task_id)
                seen_context_id = su.get("contextId", seen_context_id)
                status_obj = su.get("status", {})
                st = status_obj.get("state")
                if st and (not states or states[-1] != st):
                    states.append(st)
                st_msg = status_obj.get("message") or {}
                for txt in _extract_text_parts(st_msg.get("parts", [])):
                    if txt not in agent_texts:
                        agent_texts.append(txt)
            elif "artifactUpdate" in result:
                au = result["artifactUpdate"]
                art = au.get("artifact", {})
                artifacts.append(art)

    return {
        "content_type": content_type,
        "task_id": seen_task_id,
        "context_id": seen_context_id,
        "states": states,
        "agent_texts": agent_texts,
        "artifacts": artifacts,
    }


async def trace_task_lifecycle(client: httpx.AsyncClient) -> dict[str, Any]:
    """Run Turn 1 (input-required), Turn 2 (completed + Artifact), Turn 3/4."""
    _emit("=== 2. TASK STATE MACHINE: INPUT_REQUIRED -> COMPLETED + ARTIFACT ===")

    # Turn 1: Missing order_id -> pauses in TASK_STATE_INPUT_REQUIRED
    t1_prompt = "Process delay claim for parcel KC-88412"
    _emit(f"[Turn 1] User -> {t1_prompt}")
    t1 = await _stream_message(client, t1_prompt)
    t1_task_id = t1["task_id"]
    t1_ctx_id = t1["context_id"]
    t1_flow = " -> ".join(
        s.removeprefix("TASK_STATE_") if i < len(t1["states"]) - 1 else s
        for i, s in enumerate(t1["states"])
    )
    _emit(
        f"  SSE / IDs  : {t1['content_type'].split(';')[0]} | "
        f"taskId={_short_id(t1_task_id)}"
    )
    _emit(f"  Transitions: {t1_flow}")
    if t1["agent_texts"]:
        first_sentence = t1["agent_texts"][-1].split(". ", 1)[0].rstrip(".") + "."
        _emit(f"  Agent asks : {first_sentence}")

    # Turn 2: Resume SAME taskId & contextId -> COMPLETED + JSON Artifact
    _emit("-" * 70)
    t2_prompt = "Order ID is ORD-7741, confirm thermal breach"
    _emit(f"[Turn 2] Resume SAME taskId -> ORD-7741, thermal breach")
    t2 = await _stream_message(
        client,
        t2_prompt,
        task_id=t1_task_id,
        context_id=t1_ctx_id,
    )
    same_task = t2["task_id"] == t1_task_id
    same_ctx = t2["context_id"] == t1_ctx_id
    t2_flow = " -> ".join(
        s.removeprefix("TASK_STATE_") if i < len(t2["states"]) - 1 else s
        for i, s in enumerate(t2["states"])
    )
    _emit(f"  Transitions: {t2_flow} (same_taskId={same_task})")

    # Verify via GetTask
    get_resp = await client.post(
        "/",
        json={
            "jsonrpc": "2.0",
            "id": "req-get-task",
            "method": "GetTask",
            "params": {"id": t1_task_id},
        },
        headers=A2A_HEADERS,
    )
    task_snapshot = get_resp.json().get("result", {})
    final_state = task_snapshot.get("status", {}).get("state", "?")
    _emit(f"  GetTask    : state={final_state} | same_contextId={same_ctx}")

    artifact_payload: dict[str, Any] | None = None
    for art in task_snapshot.get("artifacts", []):
        data_parts = _extract_data_parts(art.get("parts", []))
        for dp in data_parts:
            artifact_payload = dp["data"]
            _emit(
                f"  Artifact   : {dp['filename']} ({dp['mediaType']})"
            )
            _emit(
                "  Payload    : "
                + json.dumps(dp["data"], sort_keys=True)
            )

    # Turn 3: Sending to a COMPLETED terminal task must be rejected
    _emit("-" * 70)
    _emit("[Turn 3] Send message to terminal COMPLETED taskId (must fail)")
    t3_resp = await client.post(
        "/",
        json={
            "jsonrpc": "2.0",
            "id": "req-terminal-check",
            "method": "SendMessage",
            "params": {
                "message": {
                    "messageId": "msg-terminal-01",
                    "role": "ROLE_USER",
                    "taskId": t1_task_id,
                    "contextId": t1_ctx_id,
                    "parts": [{"text": "Add $25 courtesy credit to task"}],
                }
            },
        },
        headers=A2A_HEADERS,
    )
    t3_json = t3_resp.json()
    err = t3_json.get("error", {})
    err_reason = ""
    if isinstance(err.get("data"), list) and err["data"]:
        err_reason = err["data"][0].get("reason", "")
    _emit(
        f"  Rejected   : code={err.get('code')} reason={err_reason or 'ERROR'}"
    )
    err_msg = str(err.get("message", ""))
    if t1_task_id and t1_task_id in err_msg:
        err_msg = err_msg.replace(t1_task_id, _short_id(t1_task_id))
    _emit(f"  Msg  : {err_msg}")

    # Turn 4: New task under SAME contextId with referenceTaskIds
    _emit("-" * 70)
    _emit("[Turn 4] New task in SAME contextId with referenceTaskIds")
    t4_resp = await client.post(
        "/",
        json={
            "jsonrpc": "2.0",
            "id": "req-followup-ctx",
            "method": "SendMessage",
            "params": {
                "message": {
                    "messageId": "msg-followup-01",
                    "role": "ROLE_USER",
                    "contextId": t1_ctx_id,
                    "referenceTaskIds": [t1_task_id],
                    "parts": [
                        {
                            "text": (
                                "Confirm payout receipt for KC-88412 "
                                "ORD-7741 thermal breach"
                            )
                        }
                    ],
                }
            },
        },
        headers=A2A_HEADERS,
    )
    t4_task = t4_resp.json().get("result", {}).get("task", {})
    t4_task_id = t4_task.get("id")
    t4_ctx_id = t4_task.get("contextId")
    t4_state = t4_task.get("status", {}).get("state")
    t4_short_state = str(t4_state or "?").removeprefix("TASK_STATE_")
    _emit(
        f"  New task   : taskId={_short_id(t4_task_id)} "
        f"(new={t4_task_id != t1_task_id}) state={t4_short_state}"
    )
    _emit(
        f"  Context    : contextId={_short_id(t4_ctx_id)} "
        f"(same_contextId={t4_ctx_id == t1_ctx_id})"
    )

    return {
        "turn1_states": t1["states"],
        "turn2_states": t2["states"],
        "task_id": t1_task_id,
        "context_id": t1_ctx_id,
        "same_task_on_resume": same_task,
        "same_context_on_resume": same_ctx,
        "final_state": final_state,
        "artifact": artifact_payload,
        "terminal_error_code": err.get("code"),
        "terminal_error_reason": err_reason,
        "followup_task_id": t4_task_id,
        "followup_same_context": t4_ctx_id == t1_ctx_id,
    }


async def run_trace(args: argparse.Namespace) -> dict[str, Any]:
    """Run requested trace sections against live server or in-process ASGI."""
    results: dict[str, Any] = {}
    compact_card = bool(args.all and not args.card)
    if args.local_executor:
        from kestrel_claims_a2a.server import create_a2a_app

        app = create_a2a_app(mode="deterministic")
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url=args.url,
                timeout=30.0,
            ) as client:
                if args.card or args.all:
                    results["card"] = await trace_agent_card(
                        client, compact=compact_card
                    )
                if args.task_lifecycle or args.all:
                    results["lifecycle"] = await trace_task_lifecycle(client)
        return results

    async with httpx.AsyncClient(base_url=args.url, timeout=30.0) as client:
        if args.card or args.all:
            results["card"] = await trace_agent_card(
                client, compact=compact_card
            )
        if args.task_lifecycle or args.all:
            results["lifecycle"] = await trace_task_lifecycle(client)
    return results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Trace A2A v1.0 Agent Card discovery and Task lifecycle."
    )
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8001",
        help="Base URL of the local A2A server (default http://127.0.0.1:8001)",
    )
    parser.add_argument(
        "--card",
        action="store_true",
        help="Fetch /.well-known/agent-card.json and check legacy 404.",
    )
    parser.add_argument(
        "--task-lifecycle",
        action="store_true",
        help="Trace input-required -> completed, Artifact, and terminal guard.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run both --card and --task-lifecycle.",
    )
    parser.add_argument(
        "--local-executor",
        action="store_true",
        help="Run in-process over ASGI without an external uvicorn server.",
    )
    args = parser.parse_args(argv)
    if not (args.card or args.task_lifecycle or args.all):
        args.all = True
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    asyncio.run(run_trace(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())

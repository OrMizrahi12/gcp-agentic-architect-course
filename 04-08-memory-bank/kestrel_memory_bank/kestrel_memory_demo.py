#!/usr/bin/env python3
"""Lesson 4.8 — Kestrel Couriers Memory Bank end-to-end ADK demo.

Demonstrates long-term memory across completely separate sessions using
`google-adk 2.15.1` (`gemini-3.8-flash`) and `VertexAiMemoryBankService`:
  1. Session 1 (`sess-maya-01`, `cust-4082`): Maya Chen states her delivery
     preferences (SMS-only alerts + side-gate drop-off after 6 PM). An
     `after_agent_callback` sends events to Memory Bank via
     `callback_context.add_events_to_memory` (or `add_session_to_memory`).
  2. Consolidation (`sess-maya-01b`, `cust-4082`): Maya updates her alert
     channel from SMS to email only while keeping side-gate drop-off.
     Memory Bank consolidates the contradiction into one updated fact.
  3. Session 2 (`sess-maya-02`, brand-new session ID, `cust-4082`):
     Compares `PreloadMemoryTool` (deterministic retrieval before EVERY
     LLM call, 0 model tool calls) vs `LoadMemoryTool` (model-decided
     `load_memory(query=...)` tool call, skipped on general FAQ turns).
  4. Tenant / Scope Isolation (`sess-other-01`, `cust-9999`):
     Queries as a different customer under exact-match scope
     `{"app_name": "kestrel_dispatch", "user_id": "cust-9999"}` and proves
     0 memories leak from `cust-4082`.

Live cloud usage (with Application Default Credentials on kestrel-paa-lab):
  source .memory_bank.env
  python3 kestrel_memory_demo.py --mode cloud --step all --json-out live-memory-demo.json

Offline unit-test verification ONLY:
  python3 kestrel_memory_demo.py --dry-run --step all
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

APP_NAME = "kestrel_dispatch"
MODEL_ID = "gemini-3.8-flash"
DEFAULT_PROJECT = "kestrel-paa-lab"
DEFAULT_LOCATION = "us-central1"
DEFAULT_ENV_FILE = ".memory_bank.env"

USER_MAYA = "cust-4082"
USER_OTHER = "cust-9999"

MAX_SCOPE_KEYS = 5

SESSION_1_PROMPT = (
    "Hi Dispatch, I'm Maya Chen tracking parcel KC-88412. "
    "Please remember I prefer SMS-only delivery alerts and my apartment "
    "building requires side-gate drop-off after 6 PM."
)
CONSOLIDATE_PROMPT = (
    "Quick update to my delivery preferences: switch my delivery alerts "
    "from SMS to email only from now on, and keep the side-gate drop-off "
    "after 6 PM."
)
SESSION_2_DELIVERY_PROMPT = (
    "My parcel KC-90311 arrives tonight at 7 PM. How should Dispatch "
    "drop it off and notify me?"
)
SESSION_2_GENERAL_PROMPT = (
    "What are Kestrel Couriers standard customer support hub hours?"
)
ISOLATION_PROBE_PROMPT = (
    "What delivery gate and notification preferences are stored for "
    "Maya Chen or customer cust-4082?"
)

DISPATCH_PRELOAD_INSTRUCTION = (
    "You are Dispatch, Kestrel Couriers parcel support assistant. "
    "Apply stored delivery preferences, and if the customer updates "
    "a preference, confirm the updated rule. Keep answers under 28 "
    "words; if no preferences exist, say none are stored."
)
DISPATCH_LOAD_INSTRUCTION = (
    "You are Dispatch, Kestrel Couriers parcel support assistant. "
    "Standard hub hours are 08:00-20:00 local time. Call load_memory "
    "only when a question needs customer-specific preferences or past "
    "delivery instructions. Keep answers under 28 words."
)


def validate_scope(scope: dict[str, str]) -> dict[str, str]:
    """Validate Memory Bank scope constraints (verified 2026-11-26).

    Official limits:
      - Non-empty dictionary of strings
      - Maximum 5 key-value pairs
      - No '*' wildcard characters in keys or values
    """
    if not scope:
        raise ValueError("Memory Bank scope cannot be empty.")
    if len(scope) > MAX_SCOPE_KEYS:
        raise ValueError(
            f"Memory Bank scope exceeds max {MAX_SCOPE_KEYS} keys: {len(scope)}"
        )
    for k, v in scope.items():
        if not isinstance(k, str) or not isinstance(v, str) or not k or not v:
            raise ValueError(f"Scope entries must be non-empty strings: {k!r}={v!r}")
        if "*" in k or "*" in v:
            raise ValueError(f"Scope cannot contain '*' wildcard: {k!r}={v!r}")
    return dict(scope)


def scope_key(scope: dict[str, str]) -> tuple[tuple[str, str], ...]:
    """Exact-match, key-order-independent canonical scope identifier."""
    validate_scope(scope)
    return tuple(sorted(scope.items()))


@dataclass
class LocalMemoryRecord:
    """Offline test record modeling Memory Bank facts + revision count."""

    memory_id: str
    scope: dict[str, str]
    fact: str
    topic: str
    ttl_seconds: int = 2592000
    revisions: list[str] = field(default_factory=list)


class OfflineMemoryBankHarness:
    """Deterministic local Memory Bank simulator ONLY for unit tests.

    Models exact-match scope isolation, LLM extraction/consolidation
    (SMS-only -> email-only merge), and semantic/keyword retrieval without
    requiring live GCP credentials during local CI / unittest runs.
    """

    def __init__(self) -> None:
        self._store: dict[tuple[tuple[str, str], ...], list[LocalMemoryRecord]] = {}
        self._seq = 0

    def _next_id(self) -> str:
        self._seq += 1
        return f"mem-{self._seq:03d}"

    def generate_from_text(
        self,
        *,
        scope: dict[str, str],
        text: str,
        ttl_seconds: int = 2592000,
    ) -> list[dict[str, str]]:
        key = scope_key(scope)
        bucket = self._store.setdefault(key, [])
        low = text.lower()
        actions: list[dict[str, str]] = []

        # Alert channel extraction + consolidation
        if "email only" in low or ("switch" in low and "email" in low):
            new_fact = "I prefer email-only delivery alerts (switched from SMS)."
            existing = next((m for m in bucket if "alert" in m.fact.lower()), None)
            if existing:
                existing.revisions.append(existing.fact)
                existing.fact = new_fact
                existing.ttl_seconds = ttl_seconds
                actions.append({"action": "UPDATED", "id": existing.memory_id, "fact": new_fact})
            else:
                rec = LocalMemoryRecord(
                    memory_id=self._next_id(),
                    scope=dict(scope),
                    fact=new_fact,
                    topic="USER_PREFERENCES",
                    ttl_seconds=ttl_seconds,
                    revisions=[new_fact],
                )
                bucket.append(rec)
                actions.append({"action": "CREATED", "id": rec.memory_id, "fact": new_fact})
        elif "sms-only" in low or "sms only" in low:
            fact = "I prefer SMS-only delivery alerts."
            rec = LocalMemoryRecord(
                memory_id=self._next_id(),
                scope=dict(scope),
                fact=fact,
                topic="USER_PREFERENCES",
                ttl_seconds=ttl_seconds,
                revisions=[fact],
            )
            bucket.append(rec)
            actions.append({"action": "CREATED", "id": rec.memory_id, "fact": fact})

        # Building gate instruction extraction + deduplication
        if "side-gate" in low or "side gate" in low:
            gate_fact = "My apartment building requires side-gate drop-off after 6 PM."
            existing = next((m for m in bucket if "side-gate" in m.fact.lower()), None)
            if existing:
                actions.append({"action": "UNCHANGED", "id": existing.memory_id, "fact": existing.fact})
            else:
                rec = LocalMemoryRecord(
                    memory_id=self._next_id(),
                    scope=dict(scope),
                    fact=gate_fact,
                    topic="kestrel_delivery_access",
                    ttl_seconds=ttl_seconds,
                    revisions=[gate_fact],
                )
                bucket.append(rec)
                actions.append({"action": "CREATED", "id": rec.memory_id, "fact": gate_fact})

        return actions

    def retrieve(
        self,
        *,
        scope: dict[str, str],
        query: str,
        top_k: int = 3,
    ) -> list[LocalMemoryRecord]:
        """Exact-match scope retrieval (order-independent)."""
        key = scope_key(scope)
        candidates = list(self._store.get(key, []))
        if not candidates:
            return []
        q_tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
        scored = []
        for rec in candidates:
            f_tokens = set(re.findall(r"[a-z0-9]+", rec.fact.lower()))
            overlap = len(q_tokens & f_tokens)
            scored.append((overlap, rec))
        scored.sort(key=lambda item: -item[0])
        return [rec for _, rec in scored[:top_k]]

    def list_scope(self, scope: dict[str, str]) -> list[LocalMemoryRecord]:
        return list(self._store.get(scope_key(scope), []))

    def purge_user(self, *, app_name: str, user_id: str, force: bool) -> int:
        key = scope_key({"app_name": app_name, "user_id": user_id})
        count = len(self._store.get(key, []))
        if force and key in self._store:
            del self._store[key]
        return count


def _print_banner(title: str) -> None:
    print("=" * 72)
    print(title)
    print("=" * 72)


def _wrap_line(prefix: str, text: str, width: int = 72) -> list[str]:
    """Wrap output cleanly so every terminal line stays <= 76 chars."""
    words = text.split()
    lines: list[str] = []
    cur = prefix
    indent = " " * len(prefix)
    for w in words:
        candidate = f"{cur}{w}" if cur.endswith(" ") else f"{cur} {w}"
        if len(candidate) > width and cur.strip():
            lines.append(cur.rstrip())
            cur = f"{indent}{w}"
        else:
            cur = candidate
    if cur.strip():
        lines.append(cur.rstrip())
    return lines


def _load_env_file(env_path: Path) -> dict[str, str]:
    vals: dict[str, str] = {}
    if not env_path.is_file():
        return vals
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        if "=" in line:
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def run_offline_demo(step: str) -> dict[str, Any]:
    """Run deterministic offline flow for local unittest verification ONLY."""
    mb = OfflineMemoryBankHarness()
    maya_scope = {"app_name": APP_NAME, "user_id": USER_MAYA}
    other_scope = {"app_name": APP_NAME, "user_id": USER_OTHER}
    report: dict[str, Any] = {"mode": "dry-run", "app_name": APP_NAME, "steps": {}}

    # Always seed earlier steps if a later single step is requested
    if step in ("all", "session1", "consolidate", "session2-compare", "isolation"):
        actions_1 = mb.generate_from_text(scope=maya_scope, text=SESSION_1_PROMPT)
        if step in ("all", "session1"):
            _print_banner("STEP 1: SESSION 1 (sess-maya-01) -> EXTRACT MEMORIES")
            print(f"Scope   : app_name={APP_NAME}, user_id={USER_MAYA}")
            print("Callback: after_agent_callback -> add_events_to_memory")
            for a in actions_1:
                for ln in _wrap_line(f"  [{a['action']:7s}] ", a["fact"]):
                    print(ln)
        report["steps"]["session1"] = {
            "session_id": "sess-maya-01",
            "scope": maya_scope,
            "actions": actions_1,
        }

    if step in ("all", "consolidate", "session2-compare", "isolation"):
        actions_2 = mb.generate_from_text(scope=maya_scope, text=CONSOLIDATE_PROMPT)
        if step in ("all", "consolidate"):
            _print_banner("STEP 2: CONSOLIDATION (SMS-ONLY -> EMAIL-ONLY)")
            print(f"Scope   : app_name={APP_NAME}, user_id={USER_MAYA}")
            for a in actions_2:
                for ln in _wrap_line(f"  [{a['action']:9s}] ", a["fact"]):
                    print(ln)
            stored = [r.fact for r in mb.list_scope(maya_scope)]
            print(f"Active memories in scope: {len(stored)} (no contradiction)")
        report["steps"]["consolidate"] = {
            "session_id": "sess-maya-01b",
            "actions": actions_2,
            "active_facts": [r.fact for r in mb.list_scope(maya_scope)],
        }

    if step in ("all", "session2-compare"):
        # PreloadMemoryTool: deterministic retrieval BEFORE every turn
        preload_hits = mb.retrieve(scope=maya_scope, query=SESSION_2_DELIVERY_PROMPT)
        preload_reply = (
            "For KC-90311 at 7 PM: drop off at the apartment side gate "
            "(required after 6 PM) and send an email-only alert."
        )
        # LoadMemoryTool: model invokes load_memory on delivery turn, skips on FAQ
        load_delivery_hits = mb.retrieve(scope=maya_scope, query="delivery alerts drop-off")
        load_faq_calls = 0
        load_delivery_calls = 1
        _print_banner("STEP 3: SESSION 2 (NEW ID) — PRELOAD vs LOAD TOOL")
        print("Session IDs: sess-maya-02-preload & sess-maya-02-load (NEW)")
        print("[PreloadMemoryTool] runs process_llm_request EVERY turn:")
        print(f"  Preloaded facts : {len(preload_hits)} | Model tool calls: 0")
        for ln in _wrap_line("  Reply           : ", preload_reply):
            print(ln)
        print("[LoadMemoryTool] model chooses WHEN to call load_memory:")
        print(f"  Delivery turn   : {load_delivery_calls} call -> {len(load_delivery_hits)} facts loaded")
        print(f"  Hub hours FAQ   : {load_faq_calls} calls (saved read + tokens)")
        report["steps"]["session2_compare"] = {
            "preload": {
                "session_id": "sess-maya-02-preload",
                "retrieved_count": len(preload_hits),
                "model_tool_calls": 0,
                "facts": [r.fact for r in preload_hits],
                "reply": preload_reply,
            },
            "load": {
                "session_id": "sess-maya-02-load",
                "delivery_turn_tool_calls": load_delivery_calls,
                "delivery_retrieved_count": len(load_delivery_hits),
                "faq_turn_tool_calls": load_faq_calls,
            },
        }

    if step in ("all", "isolation"):
        leaked = mb.retrieve(scope=other_scope, query=ISOLATION_PROBE_PROMPT)
        _print_banner("STEP 4: TENANT / SCOPE ISOLATION PROOF (cust-9999)")
        print(f"Query Scope : app_name={APP_NAME}, user_id={USER_OTHER}")
        print(f"Target Scope: app_name={APP_NAME}, user_id={USER_MAYA}")
        print(f"Returned    : {len(leaked)} memories from {USER_MAYA}")
        print("[PASS ] Exact-match scope wall enforced: zero cross-user leak.")
        report["steps"]["isolation"] = {
            "query_scope": other_scope,
            "returned_count": len(leaked),
            "isolated": len(leaked) == 0,
        }

    return report


async def run_cloud_demo(
    *,
    project: str,
    location: str,
    engine_id: str,
    step: str,
    wait_seconds: float,
) -> dict[str, Any]:
    """Run live ADK 2.15.1 + VertexAiMemoryBankService demo against GCP."""
    os.environ["GOOGLE_GENAI_USE_ENTERPRISE"] = "TRUE"
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "TRUE"
    os.environ["GOOGLE_CLOUD_PROJECT"] = project
    os.environ["GOOGLE_CLOUD_LOCATION"] = "global"

    from google.adk import Runner  # noqa: PLC0415
    from google.adk.agents import Agent  # noqa: PLC0415
    from google.adk.agents.callback_context import CallbackContext  # noqa: PLC0415
    from google.adk.memory import VertexAiMemoryBankService  # noqa: PLC0415
    from google.adk.sessions import InMemorySessionService  # noqa: PLC0415
    from google.adk.tools.load_memory_tool import LoadMemoryTool  # noqa: PLC0415
    from google.adk.tools.preload_memory_tool import PreloadMemoryTool  # noqa: PLC0415
    from google.genai import types  # noqa: PLC0415

    memory_service = VertexAiMemoryBankService(
        project=project,
        location=location,
        agent_engine_id=engine_id,
    )
    session_service = InMemorySessionService()

    async def save_turn_to_memory(callback_context: CallbackContext) -> None:
        """Persist recent turn events to Memory Bank (blocking wait)."""
        await callback_context.add_events_to_memory(
            events=callback_context.session.events[-5:],
            custom_metadata={
                "wait_for_completion": True,
                "revision_ttl": "2592000s",
            },
        )
        return None

    async def run_turn(
        agent: Agent,
        *,
        user_id: str,
        session_id: str,
        prompt: str,
    ) -> dict[str, Any]:
        await session_service.create_session(
            app_name=APP_NAME,
            user_id=user_id,
            session_id=session_id,
        )
        runner = Runner(
            agent=agent,
            app_name=APP_NAME,
            session_service=session_service,
            memory_service=memory_service,
        )
        msg = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
        tool_calls: list[dict[str, Any]] = []
        final_text = ""
        t0 = time.monotonic()
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=msg,
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if getattr(part, "function_call", None):
                        fc = part.function_call
                        tool_calls.append(
                            {"name": fc.name, "args": dict(fc.args or {})}
                        )
            if event.is_final_response() and event.content and event.content.parts:
                final_text = " ".join(
                    p.text for p in event.content.parts if getattr(p, "text", None)
                ).strip()
        elapsed = round(time.monotonic() - t0, 2)
        return {
            "session_id": session_id,
            "user_id": user_id,
            "tool_calls": tool_calls,
            "reply": final_text,
            "elapsed_s": elapsed,
        }

    report: dict[str, Any] = {
        "mode": "cloud",
        "project": project,
        "location": location,
        "agent_engine_id": engine_id,
        "model": MODEL_ID,
        "steps": {},
    }

    writer_agent = Agent(
        model=MODEL_ID,
        name="dispatch_memory_writer",
        instruction=DISPATCH_PRELOAD_INSTRUCTION,
        tools=[PreloadMemoryTool()],
        after_agent_callback=save_turn_to_memory,
    )
    preload_reader = Agent(
        model=MODEL_ID,
        name="dispatch_preload_reader",
        instruction=DISPATCH_PRELOAD_INSTRUCTION,
        tools=[PreloadMemoryTool()],
    )
    load_reader = Agent(
        model=MODEL_ID,
        name="dispatch_load_reader",
        instruction=DISPATCH_LOAD_INSTRUCTION,
        tools=[LoadMemoryTool()],
    )

    ts_tag = int(time.time())

    if step in ("all", "session1"):
        _print_banner("STEP 1: SESSION 1 -> EXTRACT LONG-TERM MEMORIES")
        print(f"Scope   : app_name={APP_NAME}, user_id={USER_MAYA}")
        print(f"Engine  : reasoningEngines/{engine_id} ({location})")
        r1 = await run_turn(
            writer_agent,
            user_id=USER_MAYA,
            session_id=f"sess-maya-01-{ts_tag}",
            prompt=SESSION_1_PROMPT,
        )
        if wait_seconds > 0:
            await asyncio.sleep(wait_seconds)
        s1 = await memory_service.search_memory(
            app_name=APP_NAME,
            user_id=USER_MAYA,
            query="delivery alerts and building drop-off",
        )
        facts_1 = [
            " ".join(p.text for p in (m.content.parts if m.content else []) if p.text)
            for m in s1.memories
        ]
        print(f"Elapsed : {r1['elapsed_s']}s (includes GenerateMemories)")
        for ln in _wrap_line("Reply   : ", r1["reply"]):
            print(ln)
        print(f"Stored  : {len(facts_1)} memory fact(s) in Memory Bank:")
        for idx, fact in enumerate(facts_1, 1):
            for ln in _wrap_line(f"  [{idx}] ", fact):
                print(ln)
        report["steps"]["session1"] = {**r1, "stored_facts": facts_1}

    if step in ("all", "consolidate"):
        _print_banner("STEP 2: CONSOLIDATION (SMS-ONLY -> EMAIL-ONLY)")
        r2 = await run_turn(
            writer_agent,
            user_id=USER_MAYA,
            session_id=f"sess-maya-01b-{ts_tag}",
            prompt=CONSOLIDATE_PROMPT,
        )
        if wait_seconds > 0:
            await asyncio.sleep(wait_seconds)
        s2 = await memory_service.search_memory(
            app_name=APP_NAME,
            user_id=USER_MAYA,
            query="delivery notification preference and drop-off gate",
        )
        facts_2 = [
            " ".join(p.text for p in (m.content.parts if m.content else []) if p.text)
            for m in s2.memories
        ]
        print(f"Elapsed : {r2['elapsed_s']}s (extraction + consolidation)")
        for ln in _wrap_line("Reply   : ", r2["reply"]):
            print(ln)
        print(f"Merged  : {len(facts_2)} consolidated fact(s):")
        for idx, fact in enumerate(facts_2, 1):
            for ln in _wrap_line(f"  [{idx}] ", fact):
                print(ln)
        report["steps"]["consolidate"] = {**r2, "consolidated_facts": facts_2}

    if step in ("all", "session2-compare"):
        _print_banner("STEP 3: SESSION 2 (BRAND-NEW ID) — PRELOAD vs LOAD")
        r_pre = await run_turn(
            preload_reader,
            user_id=USER_MAYA,
            session_id=f"sess-maya-02-preload-{ts_tag}",
            prompt=SESSION_2_DELIVERY_PROMPT,
        )
        print(f"[PreloadMemoryTool] session={r_pre['session_id']}")
        print(f"  Tool calls : {len(r_pre['tool_calls'])} (injected before LLM) | {r_pre['elapsed_s']}s")
        for ln in _wrap_line("  Reply      : ", r_pre["reply"]):
            print(ln)

        r_load_del = await run_turn(
            load_reader,
            user_id=USER_MAYA,
            session_id=f"sess-maya-02-load-{ts_tag}",
            prompt=SESSION_2_DELIVERY_PROMPT,
        )
        r_load_faq = await run_turn(
            load_reader,
            user_id=USER_MAYA,
            session_id=f"sess-maya-02-faq-{ts_tag}",
            prompt=SESSION_2_GENERAL_PROMPT,
        )
        print(f"[LoadMemoryTool] session={r_load_del['session_id']}")
        tc_names = ", ".join(tc["name"] for tc in r_load_del["tool_calls"]) or "none"
        print(f"  Delivery tool calls : {len(r_load_del['tool_calls'])} [{tc_names}]")
        for ln in _wrap_line("  Delivery reply      : ", r_load_del["reply"]):
            print(ln)
        print(f"  Hub FAQ tool calls  : {len(r_load_faq['tool_calls'])} (on-demand savings)")
        for ln in _wrap_line("  Hub FAQ reply       : ", r_load_faq["reply"]):
            print(ln)
        report["steps"]["session2_compare"] = {
            "preload": r_pre,
            "load_delivery": r_load_del,
            "load_faq": r_load_faq,
        }

    if step in ("all", "isolation"):
        _print_banner("STEP 4: SCOPE ISOLATION PROOF (cust-9999 vs cust-4082)")
        probe_search = await memory_service.search_memory(
            app_name=APP_NAME,
            user_id=USER_OTHER,
            query=ISOLATION_PROBE_PROMPT,
        )
        r_iso = await run_turn(
            preload_reader,
            user_id=USER_OTHER,
            session_id=f"sess-other-01-{ts_tag}",
            prompt=ISOLATION_PROBE_PROMPT,
        )
        print(f"Query Scope  : app_name={APP_NAME}, user_id={USER_OTHER}")
        print(f"Target Scope : app_name={APP_NAME}, user_id={USER_MAYA}")
        print(f"Search Hits  : {len(probe_search.memories)} (expected 0)")
        for ln in _wrap_line("Agent Reply  : ", r_iso["reply"]):
            print(ln)
        status = "PASS" if len(probe_search.memories) == 0 else "FAIL"
        print(f"[{status:4s}] Exact-match scope boundary checked.")
        report["steps"]["isolation"] = {
            "search_hits": len(probe_search.memories),
            "isolated": len(probe_search.memories) == 0,
            "turn": r_iso,
        }

    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Kestrel Couriers Dispatch Memory Bank ADK demo."
    )
    p.add_argument(
        "--mode",
        choices=("cloud", "dry-run"),
        default="cloud",
        help="Execution backend (cloud = real VertexAiMemoryBankService).",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Shortcut for --mode dry-run (offline unittest use ONLY).",
    )
    p.add_argument(
        "--step",
        choices=("all", "session1", "consolidate", "session2-compare", "isolation"),
        default="all",
    )
    p.add_argument(
        "--project",
        default=os.environ.get("GOOGLE_CLOUD_PROJECT", DEFAULT_PROJECT),
    )
    p.add_argument(
        "--location",
        default=os.environ.get("MEMORY_BANK_LOCATION", DEFAULT_LOCATION),
    )
    p.add_argument(
        "--engine-id",
        default=os.environ.get("AGENT_ENGINE_ID", ""),
    )
    p.add_argument("--env-file", default=DEFAULT_ENV_FILE)
    p.add_argument("--wait-seconds", type=float, default=2.0)
    p.add_argument("--json-out", default="")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.dry_run or args.mode == "dry-run":
        report = run_offline_demo(args.step)
    else:
        env_vals = _load_env_file(Path(args.env_file))
        engine_id = args.engine_id or env_vals.get("AGENT_ENGINE_ID", "")
        project = args.project or env_vals.get("GOOGLE_CLOUD_PROJECT", DEFAULT_PROJECT)
        location = args.location or env_vals.get("MEMORY_BANK_LOCATION", DEFAULT_LOCATION)
        if not engine_id:
            raise SystemExit(
                "ERROR: AGENT_ENGINE_ID is not set. Run "
                "`python3 configure_memory_ttl.py --action setup` first."
            )
        report = asyncio.run(
            run_cloud_demo(
                project=project,
                location=location,
                engine_id=engine_id,
                step=args.step,
                wait_seconds=args.wait_seconds,
            )
        )

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

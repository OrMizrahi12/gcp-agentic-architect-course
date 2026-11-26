#!/usr/bin/env python3
"""Kestrel Dispatch ADK 2.15.1 optimization App (Lesson L8.9).

Wires four production levers in one runnable ADK 2.15.1 App:
1. Prefix-stable static_instruction (cache-friendly) vs dynamic tail.
2. EventsCompactionConfig (token_threshold safety net + sliding window
   + cheap gemini-3.5-flash-lite LlmEventSummarizer).
3. ContextCacheConfig (explicit caching for Gemini 3.x with fail-open
   10 s HTTP timeout; Gemini 4 uses automatic 95% implicit caching).
4. Tiered sub-agent routing (3.5-flash-lite -> 3.8-flash -> 4-neon)
   using thinking_level ONLY (never deprecated thinking_budget).
"""

from __future__ import annotations

import argparse
import warnings

from google.adk.agents import LlmAgent
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps.app import App, EventsCompactionConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.models import Gemini
from google.genai import types

# Static prefix FIRST: immutable policy & schema rules stay byte-identical
# across turns so implicit (90-95%) and explicit (90%) caches hit cleanly.
STATIC_DISPATCH_PREFIX = (
    "You are Kestrel Dispatch, the parcel operations coordinator for "
    "Kestrel Couriers.\n"
    "POLICY HANDBOOK (IMMUTABLE PREFIX):\n"
    "- Delay credits: $25 auto-approved when transit delay exceeds 24h.\n"
    "- Claims >$100 or customs disputes escalate to dispute_specialist.\n"
    "- Always cite exact tracking IDs and policy clauses.\n"
    "- Never place timestamps, request IDs, or session IDs in this block."
)

# Dynamic per-turn guidance goes at the TAIL after the cached prefix.
DYNAMIC_TURN_TAIL = (
    "Route simple status or triage turns to intake_router, multi-tool "
    "dispatch turns to parcel_dispatcher, and high-value carrier disputes "
    "to dispute_specialist. Keep responses concise and grounded."
)


def lookup_parcel_status(tracking_id: str) -> dict[str, str]:
    """Return mock parcel status for local offline optimization tests."""
    return {
        "tracking_id": tracking_id,
        "status": "DELAYED_26H",
        "hub": "ORD-North",
        "credit_eligible": "true",
    }


def build_kestrel_optimized_app() -> App:
    """Instantiate the real ADK 2.15.1 optimized Kestrel Dispatch App."""
    intake_router = LlmAgent(
        name="intake_router",
        model="gemini-3.5-flash-lite",
        description="Fast 80% triage & FAQ intake ($0.30/$2.50 per 1M).",
        static_instruction=STATIC_DISPATCH_PREFIX,
        instruction="Classify intent and answer routine status queries.",
        generate_content_config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.MINIMAL,
            ),
            max_output_tokens=512,
        ),
    )

    parcel_dispatcher = LlmAgent(
        name="parcel_dispatcher",
        model="gemini-3.8-flash",
        description="15% multi-tool dispatch (NO MINIMAL on 3.8 Flash).",
        static_instruction=STATIC_DISPATCH_PREFIX,
        instruction="Invoke parcel tools and apply standard delay credits.",
        tools=[lookup_parcel_status],
        generate_content_config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.LOW,
            ),
            max_output_tokens=1024,
        ),
    )

    dispute_specialist = LlmAgent(
        name="dispute_specialist",
        model="gemini-4-neon",
        description="5% complex carrier disputes (thinking_level ONLY).",
        static_instruction=STATIC_DISPATCH_PREFIX,
        instruction="Resolve multi-clause customs and SLA disputes.",
        generate_content_config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.HIGH,
            ),
            max_output_tokens=2048,
        ),
    )

    root_agent = LlmAgent(
        name="kestrel_dispatch_root",
        model="gemini-3.5-flash-lite",
        static_instruction=STATIC_DISPATCH_PREFIX,
        instruction=DYNAMIC_TURN_TAIL,
        sub_agents=[intake_router, parcel_dispatcher, dispute_specialist],
        generate_content_config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.MINIMAL,
            ),
            max_output_tokens=512,
        ),
    )

    compaction = EventsCompactionConfig(
        summarizer=LlmEventSummarizer(
            llm=Gemini(model="gemini-3.5-flash-lite"),
        ),
        token_threshold=8000,
        event_retention_size=4,
        compaction_interval=4,
        overlap_size=1,
    )

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cache_cfg = ContextCacheConfig(
            min_tokens=4096,
            ttl_seconds=1800,
            cache_intervals=10,
            create_http_options=types.HttpOptions(timeout=10000),
        )

    return App(
        name="kestrel_dispatch_optimized",
        root_agent=root_agent,
        events_compaction_config=compaction,
        context_cache_config=cache_cfg,
    )


def format_app_inspection(app: App) -> str:
    """Format a <=76-col summary of the live ADK 2.15.1 App config."""
    comp = app.events_compaction_config
    cache = app.context_cache_config
    subs = app.root_agent.sub_agents
    lines = [
        "=== ADK 2.15.1 OPTIMIZED APP INSPECTION (LIVE OBJECTS) ===",
        f"App name       : {app.name}",
        f"Root agent     : {app.root_agent.name} ({app.root_agent.model})",
        f"Static prefix  : {len(STATIC_DISPATCH_PREFIX)} chars "
        "(0 dynamic tokens)",
        "-" * 74,
        "EventsCompactionConfig (token safety net + sliding window):",
        f"  token_threshold={comp.token_threshold}  "
        f"event_retention_size={comp.event_retention_size}",
        f"  compaction_interval={comp.compaction_interval}  "
        f"overlap_size={comp.overlap_size}  "
        f"summarizer={comp.summarizer._llm.model}",
        "ContextCacheConfig (explicit 3.x; Gemini 4 = implicit 95%):",
        f"  min_tokens={cache.min_tokens}  ttl={cache.ttl_seconds}s  "
        f"intervals={cache.cache_intervals}  timeout=10000ms",
        "-" * 74,
        "Tiered Sub-Agents (thinking_level ONLY; no thinking_budget):",
    ]
    for sub in subs:
        tcfg = sub.generate_content_config.thinking_config
        lvl = tcfg.thinking_level.value if tcfg else "DEFAULT"
        lines.append(f"  - {sub.name:<20s} | {sub.model:<22s} | {lvl}")
    lines.append("=" * 58)
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect ADK 2.15.1 App")
    parser.add_argument("--inspect", action="store_true", default=True)
    parser.parse_args()
    app = build_kestrel_optimized_app()
    print(format_app_inspection(app))


if __name__ == "__main__":
    main()

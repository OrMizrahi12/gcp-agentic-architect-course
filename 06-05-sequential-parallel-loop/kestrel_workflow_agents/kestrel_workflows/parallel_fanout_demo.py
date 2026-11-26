"""Lesson 6.5 Demo 2: ParallelAgent fan-out + outer SequentialAgent join.

Architecture (safe distinct keys):
    SequentialAgent("kestrel_fanout_and_join", sub_agents=[
        ParallelAgent("kestrel_parallel_lookups", sub_agents=[
            parcel_tracker,       # output_key="parcel_data"   (~180 ms)
            hub_weather_checker,  # output_key="weather_data"  (~240 ms)
            customs_checker,      # output_key="customs_data"  (~150 ms)
        ]),
        dispatch_synthesizer,     # joins {parcel_data}, {weather_data}, {customs_data}
    ])

Also includes `build_shared_key_collision_local()` to prove why giving two or
more parallel branches the SAME `output_key` causes a last-writer-wins race
inside the shared `session.state`.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, AsyncGenerator

try:
    from google.adk.agents import BaseAgent, LlmAgent, ParallelAgent, SequentialAgent
    from google.adk.agents.invocation_context import InvocationContext
    from google.adk.events import Event, EventActions
    from google.genai import types as genai_types

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib fallback
    HAS_ADK = False


DEFAULT_FAST_MODEL = "gemini-3.5-flash-lite"
DEFAULT_MAIN_MODEL = "gemini-3.8-flash"

BRANCH_FIXTURES: dict[str, dict[str, Any]] = {
    "parcel_tracker": {
        "delay_ms": 180,
        "report": "KC-77419 scanned at Newark Hub Bay 4; 28h behind SLA.",
    },
    "hub_weather_checker": {
        "delay_ms": 240,
        "report": "Newark Hub ground stop lifted 06:15 UTC; ramp backlog 90m.",
    },
    "customs_checker": {
        "delay_ms": 150,
        "report": "Manifest KST-9910 cleared; zero duty hold on KC-77419.",
    },
}


def synthesize_lookup_reports(
    parcel_data: str, weather_data: str, customs_data: str
) -> str:
    """Join all three independent lookup keys into one Dispatch brief."""
    return (
        f"JOINED BRIEF | Tracking: {parcel_data} | "
        f"Weather: {weather_data} | Customs: {customs_data}"
    )


if HAS_ADK:

    class _LocalLookupBranch(BaseAgent):
        """Async simulated I/O branch running inside real ADK ParallelAgent."""

        output_key: str
        delay_ms: int
        report_text: str

        async def _run_async_impl(
            self, ctx: InvocationContext
        ) -> AsyncGenerator[Event, None]:
            t0 = time.perf_counter()
            await asyncio.sleep(self.delay_ms / 1000.0)
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            yield Event(
                invocation_id=ctx.invocation_id,
                author=self.name,
                branch=ctx.branch,
                custom_metadata={"elapsed_ms": elapsed_ms},
                content=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part.from_text(text=self.report_text)],
                ),
                actions=EventActions(state_delta={self.output_key: self.report_text}),
            )

    class _LocalSynthesizer(BaseAgent):
        """Runs AFTER ParallelAgent inside outer SequentialAgent to join keys."""

        output_key: str = "synthesized_brief"

        async def _run_async_impl(
            self, ctx: InvocationContext
        ) -> AsyncGenerator[Event, None]:
            t0 = time.perf_counter()
            await asyncio.sleep(0.025)
            state = ctx.session.state
            brief = synthesize_lookup_reports(
                parcel_data=str(state.get("parcel_data", "MISSING")),
                weather_data=str(state.get("weather_data", "MISSING")),
                customs_data=str(state.get("customs_data", "MISSING")),
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            yield Event(
                invocation_id=ctx.invocation_id,
                author=self.name,
                branch=ctx.branch,
                custom_metadata={"elapsed_ms": elapsed_ms},
                content=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part.from_text(text=brief)],
                ),
                actions=EventActions(state_delta={self.output_key: brief}),
            )


def build_parallel_local_workflow() -> Any:
    """Build real ADK SequentialAgent([ParallelAgent(...), synthesizer])."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required for ADK parallel runs")

    parcel_tracker = _LocalLookupBranch(
        name="parcel_tracker",
        description="Fetches live parcel scan telemetry.",
        output_key="parcel_data",
        delay_ms=BRANCH_FIXTURES["parcel_tracker"]["delay_ms"],
        report_text=BRANCH_FIXTURES["parcel_tracker"]["report"],
    )
    hub_weather_checker = _LocalLookupBranch(
        name="hub_weather_checker",
        description="Checks weather and ramp delays at destination hub.",
        output_key="weather_data",
        delay_ms=BRANCH_FIXTURES["hub_weather_checker"]["delay_ms"],
        report_text=BRANCH_FIXTURES["hub_weather_checker"]["report"],
    )
    customs_checker = _LocalLookupBranch(
        name="customs_checker",
        description="Verifies customs clearance and manifest holds.",
        output_key="customs_data",
        delay_ms=BRANCH_FIXTURES["customs_checker"]["delay_ms"],
        report_text=BRANCH_FIXTURES["customs_checker"]["report"],
    )
    fan_out = ParallelAgent(
        name="kestrel_parallel_lookups",
        description="Runs tracking, weather, and customs checks concurrently.",
        sub_agents=[parcel_tracker, hub_weather_checker, customs_checker],
    )
    synthesizer = _LocalSynthesizer(
        name="dispatch_synthesizer",
        description="Joins parcel_data, weather_data, and customs_data.",
        output_key="synthesized_brief",
    )
    return SequentialAgent(
        name="kestrel_fanout_and_join",
        description="Fan-out concurrently, then join in one synthesizer stage.",
        sub_agents=[fan_out, synthesizer],
    )


def build_shared_key_collision_local() -> Any:
    """Anti-pattern demo: 3 parallel branches collide on output_key='shared_lookup'."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required for ADK collision demo")

    branches = [
        _LocalLookupBranch(
            name=name,
            description=f"Colliding branch {name}",
            output_key="shared_lookup",
            delay_ms=cfg["delay_ms"],
            report_text=cfg["report"],
        )
        for name, cfg in BRANCH_FIXTURES.items()
    ]
    return ParallelAgent(
        name="kestrel_colliding_fanout",
        description="Demonstrates last-writer-wins race on one shared key.",
        sub_agents=branches,
    )


def build_parallel_llm_workflow(
    fast_model: str = DEFAULT_FAST_MODEL,
    main_model: str = DEFAULT_MAIN_MODEL,
) -> Any:
    """Build live Gemini ParallelAgent fan-out + outer SequentialAgent join."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required for ADK parallel runs")

    def get_parcel_scan(parcel_id: str) -> dict[str, Any]:
        """Return parcel scan telemetry for a Kestrel parcel ID."""
        return {
            "parcel_id": parcel_id,
            "hub": "Newark Hub Bay 4",
            "delay_hours": 28,
            "status": "HOLD_RAMP_BACKLOG",
        }

    def get_hub_weather(hub_name: str) -> dict[str, Any]:
        """Return weather and ramp operational status for a Kestrel hub."""
        return {
            "hub": hub_name,
            "ground_stop": "lifted 06:15 UTC",
            "backlog_minutes": 90,
        }

    def get_customs_clearance(parcel_id: str) -> dict[str, Any]:
        """Return customs clearance status for a Kestrel parcel ID."""
        return {
            "parcel_id": parcel_id,
            "manifest": "KST-9910",
            "cleared": True,
            "duty_hold": False,
        }

    parcel_tracker = LlmAgent(
        name="parcel_tracker",
        model=fast_model,
        description="Looks up parcel scan telemetry.",
        instruction=(
            "Call get_parcel_scan for the parcel ID in the request and output "
            "one concise factual sentence."
        ),
        tools=[get_parcel_scan],
        output_key="parcel_data",
    )
    hub_weather_checker = LlmAgent(
        name="hub_weather_checker",
        model=fast_model,
        description="Checks hub weather conditions.",
        instruction=(
            "Call get_hub_weather for Newark Hub and output one concise "
            "factual sentence."
        ),
        tools=[get_hub_weather],
        output_key="weather_data",
    )
    customs_checker = LlmAgent(
        name="customs_checker",
        model=fast_model,
        description="Verifies customs clearance.",
        instruction=(
            "Call get_customs_clearance for the parcel ID in the request and "
            "output one concise factual sentence."
        ),
        tools=[get_customs_clearance],
        output_key="customs_data",
    )
    fan_out = ParallelAgent(
        name="kestrel_parallel_lookups",
        description="Concurrent tracking, weather, and customs lookups.",
        sub_agents=[parcel_tracker, hub_weather_checker, customs_checker],
    )
    dispatch_synthesizer = LlmAgent(
        name="dispatch_synthesizer",
        model=main_model,
        include_contents="none",
        description="Synthesizes distinct parallel state keys into one brief.",
        instruction=(
            "Combine these three verified lookup reports into a crisp two-line "
            "Kestrel Dispatch brief. Do not invent facts.\n"
            "- Tracking: {parcel_data}\n"
            "- Weather: {weather_data}\n"
            "- Customs: {customs_data}"
        ),
        output_key="synthesized_brief",
    )
    return SequentialAgent(
        name="kestrel_fanout_and_join",
        description="Parallel lookup fan-out followed by deterministic synthesis.",
        sub_agents=[fan_out, dispatch_synthesizer],
    )

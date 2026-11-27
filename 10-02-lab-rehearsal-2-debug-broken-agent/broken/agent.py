"""Broken ADK 2.15.1 agent wiring (Bug 2: unbounded loop + bad plugins).

Inherited unfamiliar code with three stacked runtime defects:
  1) RunConfig(max_llm_calls=0) -> 0 DISABLES ADK enforcement!
  2) LoopAgent omits max_iterations -> defaults to None (infinite).
  3) Passes plugins=[] via deprecated Runner(plugins=...) with NO
     loop-breaker BasePlugin registered on App(plugins=[...]).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .tools import (
    fetch_tariff_schedule,
    lookup_customs_hold,
    poll_broker_clearance,
    release_customs_hold,
)

APP_NAME = "kestrel_customs_escalation"
MODEL_NAME = "gemini-3.8-flash"

# BUG 2A: 0 disables ADK's max_llm_calls enforcement with a warning.
MAX_LLM_CALLS = 0

# BUG 2B: None lets LoopAgent spin indefinitely if escalate is never set.
LOOP_MAX_ITERATIONS: int | None = None

# Relying on a Cloud Monitoring duration alert does NOT stop loops.
MONITORING_DURATION_ALERT_SECONDS = 60

INSTRUCTION = (
    "You are Kestrel Couriers' Customs Escalation assistant. "
    "Check customs holds and tariff rates, poll broker clearance, "
    "and escalate holds above $100 USD to the human customs desk."
)

try:
    from google.adk.agents import LlmAgent, LoopAgent, RunConfig
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib fallback
    HAS_ADK = False

    @dataclass
    class RunConfig:  # type: ignore[no-redef]
        max_llm_calls: int = 500


def build_run_config() -> RunConfig:
    """Return broken RunConfig with enforcement disabled (0)."""
    return RunConfig(max_llm_calls=MAX_LLM_CALLS)


def build_worker_agent(model: Any = MODEL_NAME) -> Any:
    """Build the core customs LlmAgent."""
    if not HAS_ADK:
        return {
            "name": "customs_worker",
            "model": model,
            "tools": [
                "lookup_customs_hold",
                "fetch_tariff_schedule",
                "poll_broker_clearance",
                "release_customs_hold",
            ],
        }
    return LlmAgent(
        name="customs_worker",
        model=model,
        instruction=INSTRUCTION,
        tools=[
            lookup_customs_hold,
            fetch_tariff_schedule,
            poll_broker_clearance,
            release_customs_hold,
        ],
    )


def build_loop_agent(model: Any = MODEL_NAME) -> Any:
    """Build broken LoopAgent with max_iterations=None (unbounded)."""
    worker = build_worker_agent(model=model)
    if not HAS_ADK:
        return {
            "name": "customs_escalation_loop",
            "max_iterations": LOOP_MAX_ITERATIONS,
            "sub_agents": [worker],
        }
    return LoopAgent(
        name="customs_escalation_loop",
        sub_agents=[worker],
        max_iterations=LOOP_MAX_ITERATIONS,
    )


def build_runner(
    session_service: Any = None,
    model: Any = MODEL_NAME,
    use_loop: bool = False,
) -> Any:
    """Build broken Runner passing deprecated plugins=[] directly."""
    root = (
        build_loop_agent(model=model)
        if use_loop
        else build_worker_agent(model=model)
    )
    if not HAS_ADK:
        return {
            "runner_style": "deprecated_runner_plugins",
            "app_name": APP_NAME,
            "plugins": [],
            "root_agent": root,
        }
    svc = session_service or InMemorySessionService()
    # BUG 2C: Deprecated Runner(plugins=...) + zero loop-breaker plugin.
    return Runner(
        app_name=APP_NAME,
        agent=root,
        session_service=svc,
        plugins=[],
    )


def get_runtime_metadata() -> dict[str, Any]:
    """Expose static wiring metadata for automated inspection."""
    return {
        "app_name": APP_NAME,
        "model": MODEL_NAME,
        "max_llm_calls": MAX_LLM_CALLS,
        "loop_max_iterations": LOOP_MAX_ITERATIONS,
        "uses_app_plugins": False,
        "uses_deprecated_runner_plugins": True,
        "has_loop_breaker_plugin": False,
        "monitoring_alert_s": MONITORING_DURATION_ALERT_SECONDS,
    }

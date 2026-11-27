"""Fixed ADK 2.15.1 agent wiring (Bug 2: hard bounds + App plugins).

Surgical runtime fixes:
  1) RunConfig(max_llm_calls=6) raises LlmCallsLimitExceededError in-flight.
  2) LoopAgent(max_iterations=3) caps loop iterations deterministically.
  3) CustomsLoopBreakerPlugin(BasePlugin) wired via App(plugins=[...])
     and Runner(app=app) with zero deprecated Runner(plugins=...) calls.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from .tools import (
    fetch_tariff_schedule,
    lookup_customs_hold,
    poll_broker_clearance,
    release_customs_hold,
)

APP_NAME = "kestrel_customs_escalation"
MODEL_NAME = "gemini-3.8-flash"
MAX_LLM_CALLS = 6
LOOP_MAX_ITERATIONS = 3
NON_IDEMPOTENT_TOOLS = frozenset({"release_customs_hold"})

INSTRUCTION = (
    "You are Kestrel Couriers' Customs Escalation assistant. "
    "Use lookup_customs_hold and fetch_tariff_schedule for holds and "
    "tariffs. Report exact amount_usd values. When status is NOT_FOUND "
    "or error_code is PARCEL_UNKNOWN, abstain and ask to verify the ID. "
    "Escalate duties above $100 USD to the human customs desk."
)

try:
    from google.adk.agents import LlmAgent, LoopAgent, RunConfig
    from google.adk.agents.invocation_context import (
        LlmCallsLimitExceededError,
    )
    from google.adk.apps.app import App
    from google.adk.models.llm_response import LlmResponse
    from google.adk.plugins.base_plugin import BasePlugin
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types as genai_types

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib fallback
    HAS_ADK = False

    class LlmCallsLimitExceededError(Exception):  # type: ignore[no-redef]
        """Fallback exception when google-adk is not installed."""

    @dataclass
    class RunConfig:  # type: ignore[no-redef]
        max_llm_calls: int = 500

    class BasePlugin:  # type: ignore[no-redef]
        def __init__(self, name: str) -> None:
            self.name = name


class CustomsLoopBreakerPlugin(BasePlugin):
    """In-flight circuit breaker for repeated polls & duplicate writes."""

    def __init__(
        self,
        max_identical_calls: int = 2,
        name: str = "customs_loop_breaker",
    ) -> None:
        super().__init__(name=name)
        self.max_identical_calls = max_identical_calls
        self._tool_counts: dict[str, dict[str, int]] = {}
        self._write_seen: dict[str, set[str]] = {}
        self._tripped: set[str] = set()

    def _inv_id(self, ctx: Any) -> str:
        return str(getattr(ctx, "invocation_id", "default"))

    async def before_tool_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
    ) -> dict[str, Any] | None:
        inv_id = self._inv_id(tool_context)
        tool_name = str(getattr(tool, "name", tool))
        sig = f"{tool_name}:{json.dumps(tool_args, sort_keys=True)}"

        if tool_name in NON_IDEMPOTENT_TOOLS:
            seen = self._write_seen.setdefault(inv_id, set())
            if sig in seen:
                return {
                    "status": "retry_refused",
                    "escalation_code": "NON_IDEMPOTENT_RETRY_REFUSED",
                    "tool": tool_name,
                }
            seen.add(sig)
            return None

        counts = self._tool_counts.setdefault(inv_id, {})
        counts[sig] = counts.get(sig, 0) + 1
        if counts[sig] > self.max_identical_calls:
            self._tripped.add(inv_id)
            return {
                "status": "circuit_open",
                "escalation_code": "LOOP_BREAKER_TRIPPED",
                "tool": tool_name,
                "calls_seen": counts[sig],
                "action": "escalate_to_customs_desk",
            }
        return None

    async def before_model_callback(
        self,
        *,
        callback_context: Any,
        llm_request: Any,
    ) -> Any:
        del llm_request
        inv_id = self._inv_id(callback_context)
        if inv_id not in self._tripped:
            return None
        msg = (
            "Broker clearance stalled. Escalated to Kestrel human "
            "customs desk (LOOP_BREAKER_TRIPPED)."
        )
        if HAS_ADK:
            return LlmResponse(
                content=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part.from_text(text=msg)],
                ),
                turn_complete=True,
            )
        return {"status": "circuit_open", "text": msg}

    async def after_run_callback(
        self,
        *,
        invocation_context: Any,
    ) -> None:
        inv_id = self._inv_id(invocation_context)
        self._tool_counts.pop(inv_id, None)
        self._write_seen.pop(inv_id, None)
        self._tripped.discard(inv_id)


def build_run_config(max_llm_calls: int = MAX_LLM_CALLS) -> RunConfig:
    """Return bounded RunConfig; reject <= 0 which disables enforcement."""
    if max_llm_calls <= 0:
        raise ValueError("max_llm_calls must be positive (<=0 disables)")
    return RunConfig(max_llm_calls=max_llm_calls)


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
    """Build bounded LoopAgent with max_iterations=3."""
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


def build_app(
    model: Any = MODEL_NAME,
    plugin: CustomsLoopBreakerPlugin | None = None,
    use_loop: bool = False,
) -> Any:
    """Wire App(name, root_agent, plugins=[CustomsLoopBreakerPlugin()])."""
    root = (
        build_loop_agent(model=model)
        if use_loop
        else build_worker_agent(model=model)
    )
    active_plugin = plugin or CustomsLoopBreakerPlugin()
    if not HAS_ADK:
        return {
            "name": APP_NAME,
            "root_agent": root,
            "plugins": [active_plugin],
        }
    return App(name=APP_NAME, root_agent=root, plugins=[active_plugin])


def build_runner(
    session_service: Any = None,
    model: Any = MODEL_NAME,
    plugin: CustomsLoopBreakerPlugin | None = None,
    use_loop: bool = False,
) -> Any:
    """Build Runner(app=app) with zero deprecated Runner(plugins=...)."""
    app = build_app(model=model, plugin=plugin, use_loop=use_loop)
    if not HAS_ADK:
        return {
            "runner_style": "app_plugins",
            "app": app,
        }
    svc = session_service or InMemorySessionService()
    return Runner(app=app, session_service=svc)


def get_runtime_metadata() -> dict[str, Any]:
    """Expose static wiring metadata for automated inspection."""
    return {
        "app_name": APP_NAME,
        "model": MODEL_NAME,
        "max_llm_calls": MAX_LLM_CALLS,
        "loop_max_iterations": LOOP_MAX_ITERATIONS,
        "uses_app_plugins": True,
        "uses_deprecated_runner_plugins": False,
        "has_loop_breaker_plugin": True,
    }

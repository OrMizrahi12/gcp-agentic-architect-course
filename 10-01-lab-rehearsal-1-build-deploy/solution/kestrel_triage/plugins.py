"""ADK 2.15.1 BasePlugin enforcing hard loop & write-retry bounds.

Registered via App(plugins=[TriageLoopGuardPlugin()]) rather than the
deprecated Runner(plugins=...) constructor argument.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any

try:
    from google.adk.models.llm_response import LlmResponse
    from google.adk.plugins.base_plugin import BasePlugin
    from google.genai import types as genai_types

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib offline fallback
    HAS_ADK = False
    LlmResponse = Any  # type: ignore[assignment,misc]
    genai_types = None  # type: ignore[assignment]

    class BasePlugin:  # type: ignore[no-redef]
        def __init__(self, name: str) -> None:
            self.name = name


NON_IDEMPOTENT_TOOLS = frozenset({"issue_delay_credit"})


@dataclass
class _RunCounters:
    llm_calls: int = 0
    tool_counts: dict[str, int] = field(default_factory=dict)
    write_counts: dict[str, int] = field(default_factory=dict)
    tripped: bool = False
    reason: str = ""


def _tool_signature(tool_name: str, tool_args: dict[str, Any]) -> str:
    encoded = json.dumps(tool_args, sort_keys=True, default=str)
    return f"{tool_name}({encoded})"


class TriageLoopGuardPlugin(BasePlugin):
    """Stop identical tool loops and duplicate writes in-flight."""

    def __init__(
        self,
        *,
        name: str = "triage_loop_guard",
        max_identical_tool_calls: int = 2,
        max_model_turns: int = 8,
    ) -> None:
        if max_identical_tool_calls < 1:
            raise ValueError("max_identical_tool_calls must be >= 1")
        if max_model_turns < 1:
            raise ValueError("max_model_turns must be >= 1")
        super().__init__(name=name)
        self.max_identical_tool_calls = max_identical_tool_calls
        self.max_model_turns = max_model_turns
        self._runs: dict[str, _RunCounters] = {}

    def _inv_id(self, ctx: Any) -> str:
        return str(getattr(ctx, "invocation_id", "default-invocation"))

    def _state(self, inv_id: str) -> _RunCounters:
        if inv_id not in self._runs:
            self._runs[inv_id] = _RunCounters()
        return self._runs[inv_id]

    def _escalation_response(self, reason: str) -> Any:
        text = f"[LOOP_GUARD_TRIPPED] Stopped run: {reason}."
        if HAS_ADK and genai_types is not None:
            return LlmResponse(
                content=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part.from_text(text=text)],
                ),
                turn_complete=True,
            )
        return {"status": "escalated", "code": "LOOP_GUARD", "text": text}

    async def before_model_callback(
        self, *, callback_context: Any, llm_request: Any
    ) -> Any:
        del llm_request
        st = self._state(self._inv_id(callback_context))
        if st.tripped:
            return self._escalation_response(st.reason)
        st.llm_calls += 1
        if st.llm_calls > self.max_model_turns:
            st.tripped = True
            st.reason = f"exceeded {self.max_model_turns} model turns"
            return self._escalation_response(st.reason)
        return None

    async def before_tool_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
    ) -> dict[str, Any] | None:
        tool_name = str(getattr(tool, "name", tool))
        st = self._state(self._inv_id(tool_context))
        sig = _tool_signature(tool_name, tool_args)

        if tool_name in NON_IDEMPOTENT_TOOLS:
            seen = st.write_counts.get(sig, 0) + 1
            st.write_counts[sig] = seen
            if seen > 1:
                st.tripped = True
                st.reason = f"duplicate write blocked on {tool_name}"
                return {
                    "status": "retry_refused",
                    "code": "DUPLICATE_WRITE_BLOCKED",
                    "tool": tool_name,
                }
            return None

        count = st.tool_counts.get(sig, 0) + 1
        st.tool_counts[sig] = count
        if count > self.max_identical_tool_calls:
            st.tripped = True
            st.reason = (
                f"{tool_name} repeated {count}x "
                f"(cap={self.max_identical_tool_calls})"
            )
            return {
                "status": "circuit_open",
                "code": "LOOP_GUARD_TRIPPED",
                "tool": tool_name,
            }
        return None

    async def after_run_callback(self, *, invocation_context: Any) -> None:
        self._runs.pop(self._inv_id(invocation_context), None)

    async def on_run_error_callback(
        self, *, invocation_context: Any, error: Exception
    ) -> None:
        del error
        self._runs.pop(self._inv_id(invocation_context), None)

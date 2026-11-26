"""ADK 2.15.1 loop circuit-breaker plugin and timeout/backoff guards.

Stops runaway reasoning loops in-flight instead of waiting for a Cloud
Monitoring request-duration alert after tokens and budget are burned.
Works with real google-adk==2.15.1 (App(plugins=[...]) + RunConfig) and
also runs under Python stdlib for fast offline checks.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import random
from typing import Any, Awaitable, Callable

try:
    from google.adk.agents import LlmAgent
    from google.adk.agents.invocation_context import (
        LlmCallsLimitExceededError,
    )
    from google.adk.agents.run_config import (
        RunConfig,
        ToolThreadPoolConfig,
    )
    from google.adk.apps.app import App
    from google.adk.models.llm_response import LlmResponse
    from google.adk.plugins.base_plugin import BasePlugin
    from google.genai import types as genai_types

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib fallback
    HAS_ADK = False
    LlmAgent = Any  # type: ignore[assignment,misc]
    App = Any  # type: ignore[assignment,misc]
    LlmResponse = Any  # type: ignore[assignment,misc]
    genai_types = None  # type: ignore[assignment]

    class LlmCallsLimitExceededError(Exception):
        """Fallback error matching ADK 2.15.1 exception name."""

    @dataclass
    class ToolThreadPoolConfig:  # type: ignore[no-redef]
        max_workers: int = 4

    @dataclass
    class RunConfig:  # type: ignore[no-redef]
        max_llm_calls: int = 500
        tool_thread_pool_config: ToolThreadPoolConfig | None = None

    class BasePlugin:  # type: ignore[no-redef]
        def __init__(self, name: str) -> None:
            self.name = name


DEFAULT_NON_IDEMPOTENT_TOOLS = frozenset({"issue_delay_credit"})


@dataclass
class _InvocationLedger:
    """Per-invocation loop and side-effect tracking state."""

    llm_calls: int = 0
    tool_signatures: dict[str, int] = field(default_factory=dict)
    side_effect_calls: dict[str, int] = field(default_factory=dict)
    tool_errors: int = 0
    breaker_tripped: bool = False
    trip_reason: str = ""


def canonical_tool_signature(
    tool_name: str, tool_args: dict[str, Any]
) -> str:
    """Build a deterministic signature for identical-call detection."""
    encoded = json.dumps(tool_args, sort_keys=True, default=str)
    return f"{tool_name}({encoded})"


def build_safe_run_config(
    max_llm_calls: int = 6,
    max_workers: int = 4,
) -> Any:
    """Build a bounded ADK 2.15.1 RunConfig rejecting unbounded values.

    ADK's default max_llm_calls is 500, and <= 0 disables enforcement.
    """
    if max_llm_calls <= 0:
        raise ValueError(
            "max_llm_calls must be positive; <= 0 disables ADK enforcement"
        )
    if max_workers < 1:
        raise ValueError("max_workers must be >= 1")
    return RunConfig(
        max_llm_calls=max_llm_calls,
        tool_thread_pool_config=ToolThreadPoolConfig(
            max_workers=max_workers
        ),
    )


def bounded_backoff_delays(
    attempts: int,
    base_s: float = 0.5,
    cap_s: float = 8.0,
    seed: int = 42,
) -> list[float]:
    """Compute truncated exponential backoff with full jitter."""
    if attempts < 1:
        return []
    rng = random.Random(seed)
    delays: list[float] = []
    for idx in range(attempts):
        ceiling = min(cap_s, base_s * (2**idx))
        delays.append(round(rng.uniform(0.0, ceiling), 4))
    return delays


async def run_tool_with_timeout(
    coro_factory: Callable[[], Awaitable[dict[str, Any]]],
    *,
    tool_name: str,
    timeout_s: float = 1.5,
    idempotent: bool = True,
    max_attempts: int = 3,
    base_delay_s: float = 0.02,
    cap_delay_s: float = 0.2,
    rng_seed: int = 42,
) -> dict[str, Any]:
    """Run a tool under asyncio.wait_for with safe idempotent backoff.

    Non-idempotent write tools (such as issue_delay_credit) are NEVER
    retried automatically after a timeout or 504/429 ambiguity.
    """
    allowed_attempts = max_attempts if idempotent else 1
    delays = bounded_backoff_delays(
        max(allowed_attempts - 1, 0),
        base_s=base_delay_s,
        cap_s=cap_delay_s,
        seed=rng_seed,
    )
    last_error = ""
    for attempt in range(1, allowed_attempts + 1):
        try:
            res = await asyncio.wait_for(
                coro_factory(), timeout=timeout_s
            )
            return {
                "status": "ok",
                "tool": tool_name,
                "attempts": attempt,
                "data": res,
            }
        except (asyncio.TimeoutError, TimeoutError) as exc:
            last_error = f"timeout after {timeout_s:.2f}s ({exc!s})"
            if not idempotent:
                return {
                    "status": "retry_refused",
                    "tool": tool_name,
                    "attempts": attempt,
                    "error_code": "NON_IDEMPOTENT_RETRY_BLOCKED",
                    "reason": (
                        f"{tool_name} timed out; auto-retry blocked to "
                        "prevent duplicate side effects"
                    ),
                }
            if attempt < allowed_attempts:
                await asyncio.sleep(delays[attempt - 1])
        except RuntimeError as exc:
            last_error = str(exc)
            if not idempotent:
                return {
                    "status": "retry_refused",
                    "tool": tool_name,
                    "attempts": attempt,
                    "error_code": "NON_IDEMPOTENT_RETRY_BLOCKED",
                    "reason": (
                        f"{tool_name} failed ({last_error}); auto-retry "
                        "blocked for write safety"
                    ),
                }
            if attempt < allowed_attempts:
                await asyncio.sleep(delays[attempt - 1])

    return {
        "status": "failed_exhausted",
        "tool": tool_name,
        "attempts": allowed_attempts,
        "error_code": "TOOL_RETRY_BUDGET_EXHAUSTED",
        "reason": last_error,
    }


def parse_stream_chunk_error(chunk: dict[str, Any]) -> dict[str, str]:
    """Classify Agent Runtime streaming errors on HTTP 200 SSE streams.

    Distinguishes terminal camelCase runtime error frames (no event
    metadata) from snake_case ADK event errors carrying id/author.
    """
    has_meta = any(k in chunk for k in ("id", "invocation_id", "author"))
    if "errorCode" in chunk and not has_meta:
        return {
            "kind": "terminal_runtime_frame",
            "code": str(chunk.get("errorCode", "")),
            "message": str(chunk.get("errorMessage", "")),
        }
    if "error_code" in chunk and has_meta:
        return {
            "kind": "adk_event_error",
            "code": str(chunk.get("error_code", "")),
            "message": str(chunk.get("error_message", "")),
        }
    return {"kind": "ok", "code": "", "message": ""}


class DispatchLoopBreakerPlugin(BasePlugin):
    """ADK 2.15.1 BasePlugin that breaks repeated-tool & write-retry loops.

    Register via App(name=..., root_agent=..., plugins=[plugin]) rather
    than the deprecated Runner(plugins=...) argument.
    """

    def __init__(
        self,
        *,
        name: str = "dispatch_loop_breaker",
        max_identical_tool_calls: int = 2,
        max_model_turns: int = 6,
        tool_timeout_s: float = 1.5,
        non_idempotent_tools: frozenset[str] = DEFAULT_NON_IDEMPOTENT_TOOLS,
    ) -> None:
        if max_identical_tool_calls < 1:
            raise ValueError("max_identical_tool_calls must be >= 1")
        if max_model_turns < 1:
            raise ValueError("max_model_turns must be >= 1")
        if tool_timeout_s <= 0:
            raise ValueError("tool_timeout_s must be > 0")
        super().__init__(name=name)
        self.max_identical_tool_calls = max_identical_tool_calls
        self.max_model_turns = max_model_turns
        self.tool_timeout_s = tool_timeout_s
        self.non_idempotent_tools = frozenset(non_idempotent_tools)
        self._ledgers: dict[str, _InvocationLedger] = {}

    def _inv_id(self, context: Any) -> str:
        return str(getattr(context, "invocation_id", "default-invocation"))

    def _ledger(self, invocation_id: str) -> _InvocationLedger:
        ledger = self._ledgers.get(invocation_id)
        if ledger is None:
            ledger = _InvocationLedger()
            self._ledgers[invocation_id] = ledger
        return ledger

    def get_snapshot(self, invocation_id: str) -> dict[str, Any]:
        """Return diagnostic counters for a tracked invocation."""
        ledger = self._ledgers.get(invocation_id)
        if ledger is None:
            return {
                "llm_calls": 0,
                "breaker_tripped": False,
                "trip_reason": "",
                "tool_errors": 0,
                "tool_signatures": {},
            }
        return {
            "llm_calls": ledger.llm_calls,
            "breaker_tripped": ledger.breaker_tripped,
            "trip_reason": ledger.trip_reason,
            "tool_errors": ledger.tool_errors,
            "tool_signatures": dict(ledger.tool_signatures),
        }

    def _build_escalation_response(self, reason: str) -> Any:
        text = (
            "[LOOP_BREAKER_TRIPPED] Stopped runaway loop: "
            f"{reason}. Escalated to Kestrel human desk."
        )
        if HAS_ADK and genai_types is not None:
            return LlmResponse(
                content=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part.from_text(text=text)],
                ),
                turn_complete=True,
            )
        return {
            "status": "escalated",
            "escalation_code": "LOOP_BREAKER_TRIPPED",
            "text": text,
        }

    async def before_model_callback(
        self, *, callback_context: Any, llm_request: Any
    ) -> Any:
        """Short-circuit the model turn if the circuit breaker is open."""
        del llm_request
        ledger = self._ledger(self._inv_id(callback_context))
        if ledger.breaker_tripped:
            return self._build_escalation_response(ledger.trip_reason)
        ledger.llm_calls += 1
        if ledger.llm_calls > self.max_model_turns:
            ledger.breaker_tripped = True
            ledger.trip_reason = (
                f"model turn budget ({self.max_model_turns}) exceeded"
            )
            return self._build_escalation_response(ledger.trip_reason)
        return None

    async def before_tool_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
    ) -> dict[str, Any] | None:
        """Block duplicate writes and repeated identical read loops."""
        tool_name = str(getattr(tool, "name", tool))
        ledger = self._ledger(self._inv_id(tool_context))
        sig = canonical_tool_signature(tool_name, tool_args)

        if tool_name in self.non_idempotent_tools:
            seen = ledger.side_effect_calls.get(sig, 0) + 1
            ledger.side_effect_calls[sig] = seen
            if seen > 1:
                ledger.breaker_tripped = True
                ledger.trip_reason = (
                    f"duplicate write blocked on {tool_name}"
                )
                return {
                    "status": "retry_refused",
                    "escalation_code": "NON_IDEMPOTENT_RETRY_REFUSED",
                    "tool": tool_name,
                    "message": (
                        f"Refused retry #{seen} of non-idempotent tool "
                        f"{tool_name}; verify ledger before retrying."
                    ),
                }
            return None

        count = ledger.tool_signatures.get(sig, 0) + 1
        ledger.tool_signatures[sig] = count
        if count > self.max_identical_tool_calls:
            ledger.breaker_tripped = True
            ledger.trip_reason = (
                f"{tool_name} repeated {count}x identical "
                f"(cap={self.max_identical_tool_calls})"
            )
            return {
                "status": "circuit_open",
                "escalation_code": "LOOP_BREAKER_TRIPPED",
                "tool": tool_name,
                "attempts": count,
                "message": (
                    f"Circuit breaker stopped {tool_name} after "
                    f"{self.max_identical_tool_calls} identical calls."
                ),
            }
        return None

    async def on_tool_error_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
        error: Exception,
    ) -> dict[str, Any] | None:
        """Return structured error payload instead of crashing the turn."""
        del tool_args
        tool_name = str(getattr(tool, "name", tool))
        ledger = self._ledger(self._inv_id(tool_context))
        ledger.tool_errors += 1
        retryable = tool_name not in self.non_idempotent_tools
        return {
            "status": "tool_error",
            "tool": tool_name,
            "error_type": type(error).__name__,
            "message": str(error),
            "retryable": retryable,
            "timeout_s": self.tool_timeout_s,
        }

    async def after_run_callback(self, *, invocation_context: Any) -> None:
        """Clear invocation state once the run finishes."""
        self._ledgers.pop(self._inv_id(invocation_context), None)

    async def on_run_error_callback(
        self, *, invocation_context: Any, error: Exception
    ) -> None:
        """Clear invocation state if the run aborts."""
        del error
        self._ledgers.pop(self._inv_id(invocation_context), None)


def build_guarded_adk_app(
    plugin: DispatchLoopBreakerPlugin | None = None,
    *,
    model: Any = "gemini-3.8-flash",
    tools: list[Any] | None = None,
) -> Any:
    """Create a real ADK 2.15.1 App(plugins=[...]) for Kestrel Dispatch.

    Always registers plugins on App(...) because Runner(plugins=...) is
    deprecated in google-adk==2.15.1.
    """
    if not HAS_ADK:
        raise RuntimeError(
            "google-adk==2.15.1 is required for build_guarded_adk_app"
        )
    active_plugin = plugin or DispatchLoopBreakerPlugin()
    agent = LlmAgent(
        name="kestrel_dispatch",
        model=model,
        instruction=(
            "You are Kestrel Dispatch. Look up parcel status with "
            "check_carrier_api and issue delay credits only once."
        ),
        tools=tools or [],
    )
    return App(
        name="kestrel_dispatch_app",
        root_agent=agent,
        plugins=[active_plugin],
    )

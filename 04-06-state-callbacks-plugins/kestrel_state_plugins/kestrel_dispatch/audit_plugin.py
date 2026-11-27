"""App-wide BasePlugin for Kestrel Couriers audit logging and PII guard."""

from __future__ import annotations

from typing import Any, Optional

from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from .callbacks import CARD_NUMBER_RE, extract_request_text


class KestrelGovernancePlugin(BasePlugin):
    """Enforce one PII guard and audit trail across every agent and tool.

    Plugin hooks run BEFORE agent-level callbacks. Returning a concrete
    LlmResponse here short-circuits both agent callbacks and Gemini.
    """

    def __init__(
        self,
        name: str = "kestrel_governance",
        block_card_pii: bool = True,
    ) -> None:
        super().__init__(name=name)
        self.block_card_pii = block_card_pii
        self.reset_stats()

    def reset_stats(self) -> None:
        """Reset in-memory counters and audit trail between demo runs."""
        self.user_messages = 0
        self.agent_runs = 0
        self.model_calls = 0
        self.tool_calls = 0
        self.pii_blocks = 0
        self.tool_errors = 0
        self.audit_log: list[str] = []

    def _record(self, line: str) -> None:
        self.audit_log.append(line[:76])

    async def on_user_message_callback(
        self,
        *,
        invocation_context: Any,
        user_message: types.Content,
    ) -> Optional[types.Content]:
        """Count incoming user messages before the invocation starts."""
        self.user_messages += 1
        sid = getattr(
            getattr(invocation_context, "session", None), "id", "unknown"
        )
        self._record(f"[PLUGIN] on_user_message session={sid}")
        return None

    async def before_agent_callback(
        self,
        *,
        agent: BaseAgent,
        callback_context: CallbackContext,
    ) -> Optional[types.Content]:
        """Audit every root agent and sub-agent invocation globally."""
        self.agent_runs += 1
        self._record(
            f"[PLUGIN] before_agent={agent.name} run#{self.agent_runs}"
        )
        return None

    async def before_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> Optional[LlmResponse]:
        """Run before agent model callback; block card PII globally."""
        trail = list(callback_context.state.get("temp:exec_order", []))
        trail.append("plugin:before_model")
        callback_context.state["temp:exec_order"] = trail

        agent_name = callback_context.agent_name
        user_text = extract_request_text(llm_request)
        if self.block_card_pii and CARD_NUMBER_RE.search(user_text):
            self.pii_blocks += 1
            callback_context.state["last_guard_block"] = "plugin_card_pii"
            self._record(
                f"[PLUGIN] BLOCKED card PII before LLM ({agent_name})"
            )
            return LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part.from_text(
                            text=(
                                "Blocked by KestrelGovernancePlugin before "
                                "Gemini: never send 16-digit card numbers. "
                                "Share only your KC-##### tracking ID."
                            )
                        )
                    ],
                )
            )

        self.model_calls += 1
        self._record(
            f"[PLUGIN] before_model={agent_name} call#{self.model_calls}"
        )
        return None

    async def before_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
    ) -> Optional[dict[str, Any]]:
        """Audit every tool call before agent-level before_tool_callback."""
        self.tool_calls += 1
        trail = list(tool_context.state.get("temp:exec_order", []))
        trail.append(f"plugin:before_tool:{tool.name}")
        tool_context.state["temp:exec_order"] = trail

        self._record(
            f"[PLUGIN] before_tool={tool.name} call#{self.tool_calls}"
        )
        return None

    async def on_tool_error_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        error: Exception,
    ) -> Optional[dict[str, Any]]:
        """Recover gracefully when any tool raises an unhandled error."""
        self.tool_errors += 1
        self._record(
            f"[PLUGIN] on_tool_error={tool.name} err={type(error).__name__}"
        )
        return {
            "status": "error",
            "tool": tool.name,
            "error_message": (
                f"Tool '{tool.name}' failed safely: {type(error).__name__}"
            ),
        }

    def summary_line(self) -> str:
        """Return a single <= 76 char governance summary line."""
        return (
            f"Plugin[{self.name}]: agents={self.agent_runs} "
            f"models={self.model_calls} tools={self.tool_calls} "
            f"pii_blocks={self.pii_blocks}"
        )

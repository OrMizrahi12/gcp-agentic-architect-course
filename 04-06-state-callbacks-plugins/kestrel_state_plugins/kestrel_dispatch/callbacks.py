"""Deterministic per-agent callbacks for Kestrel Couriers Dispatch.

Parameter names match ADK Python's keyword-call contract exactly:
  before_model_callback(callback_context, llm_request)
  before_tool_callback(tool, args, tool_context)
  after_tool_callback(tool, args, tool_context, tool_response)
"""

from __future__ import annotations

import re
from typing import Any, Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from .state_and_tools import DEFAULT_REFUND_CAP_USD

CARD_NUMBER_RE = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")


def extract_request_text(llm_request: LlmRequest) -> str:
    """Collect plain text from user parts in an LlmRequest."""
    chunks: list[str] = []
    for content in getattr(llm_request, "contents", None) or []:
        if getattr(content, "role", None) != "user":
            continue
        for part in getattr(content, "parts", None) or []:
            text = getattr(part, "text", None)
            if text:
                chunks.append(text)
    return "\n".join(chunks)


def _append_trace(state: Any, marker: str) -> None:
    """Append an execution-order marker in temp: state via reassignment."""
    trail = list(state.get("temp:exec_order", []))
    trail.append(marker)
    state["temp:exec_order"] = trail


def guard_card_before_model(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
) -> Optional[LlmResponse]:
    """Short-circuit any prompt containing a 16-digit card number.

    Return LlmResponse to skip Gemini completely; return None to proceed.
    """
    _append_trace(callback_context.state, "callback:before_model")
    user_text = extract_request_text(llm_request)
    if CARD_NUMBER_RE.search(user_text):
        callback_context.state["last_guard_block"] = "callback_card_pii"
        return LlmResponse(
            content=types.Content(
                role="model",
                parts=[
                    types.Part.from_text(
                        text=(
                            "Blocked by before_model_callback: do not send "
                            "card numbers. Share only your KC-##### ID."
                        )
                    )
                ],
            )
        )
    return None


def enforce_refund_cap_before_tool(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
) -> Optional[dict[str, Any]]:
    """Enforce Kestrel's app:refund_cap_usd ($50) deterministically.

    Return a dict to skip issue_refund and route to supervisor approval;
    return None (never {}) to let the tool execute normally.
    """
    _append_trace(tool_context.state, f"callback:before_tool:{tool.name}")
    if tool.name != "issue_refund":
        return None

    cap_usd = float(
        tool_context.state.get("app:refund_cap_usd", DEFAULT_REFUND_CAP_USD)
    )
    requested = float(args.get("amount_usd", 0.0))
    if requested > cap_usd:
        tool_context.state["last_refund_status"] = "BLOCKED_SUPERVISOR"
        tool_context.state["last_refund_usd"] = round(requested, 2)
        return {
            "status": "blocked_by_callback",
            "tracking_id": str(args.get("tracking_id", "")).upper(),
            "requested_usd": round(requested, 2),
            "app_cap_usd": cap_usd,
            "requires_human_approval": True,
            "message": (
                f"Refund ${requested:.2f} exceeds ${cap_usd:.2f} cap; "
                "routed to Dispatch supervisor for approval."
            ),
        }
    return None


def after_tool_audit_stamp(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
    tool_response: dict[str, Any],
) -> Optional[dict[str, Any]]:
    """Observe tool output in temp: state without altering tool_response."""
    _append_trace(tool_context.state, f"callback:after_tool:{tool.name}")
    tool_context.state["temp:last_tool_status"] = (
        tool_response.get("status", "unknown")
        if isinstance(tool_response, dict)
        else "non_dict"
    )
    return None

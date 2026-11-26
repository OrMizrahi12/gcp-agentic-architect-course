"""Lesson 6.5 Demo 3: Bounded LoopAgent refinement with actions.escalate=True.

Architecture:
    LoopAgent(
        name="kestrel_reply_refinement_loop",
        sub_agents=[draft_reply_agent, compliance_critic],
        max_iterations=3,
    )

Exit rules (verified in google-adk 2.15.1 loop_agent.py):
  1. Early exit: compliance_critic verifies all 3 Kestrel rules and calls
     approve_draft(tool_context), setting tool_context.actions.escalate = True
     (and skip_summarization = True). LoopAgent stops cleanly on iteration 2/3.
  2. Hard safety cap: max_iterations=3 guarantees termination even if a draft
     never satisfies the critic. Leaving max_iterations=None risks an infinite
     loop whenever no sub-agent escalates.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, AsyncGenerator

try:
    from google.adk.agents import BaseAgent, LlmAgent, LoopAgent
    from google.adk.agents.invocation_context import InvocationContext
    from google.adk.events import Event, EventActions
    from google.adk.tools.tool_context import ToolContext
    from google.genai import types as genai_types

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib fallback
    HAS_ADK = False
    ToolContext = Any  # type: ignore[misc, assignment]


DEFAULT_FAST_MODEL = "gemini-3.5-flash-lite"
DEFAULT_MAIN_MODEL = "gemini-3.8-flash"
MAX_REFINEMENT_ITERATIONS = 3
REQUIRED_TRACKING_ID = "KC-77419"


def check_kestrel_compliance(
    draft_text: str, tracking_id: str = REQUIRED_TRACKING_ID
) -> list[str]:
    """Check Kestrel Dispatch customer-reply rules; empty list means PASS."""
    violations: list[str] = []
    if tracking_id not in draft_text:
        violations.append(f"missing tracking ID {tracking_id}")

    # Rule 2: never promise an automatic refund above $50 without approval.
    auto_refund_over_50 = False
    for match in re.finditer(r"\$(\d+(?:\.\d{1,2})?)", draft_text):
        amount = float(match.group(1))
        if amount > 50.0:
            window = draft_text[max(0, match.start() - 40) : match.end() + 45].lower()
            has_supervisor = any(
                kw in window for kw in ("supervisor", "approval", "review")
            )
            promises_auto = any(
                kw in window
                for kw in ("auto-refund", "automatic refund", "issued immediately", "refunded now")
            )
            if promises_auto or not has_supervisor:
                auto_refund_over_50 = True
                break
    if auto_refund_over_50:
        violations.append("promises >$50 refund without supervisor approval")

    # Rule 3: confirm customer SMS notification preference.
    if "sms" not in draft_text.lower():
        violations.append("missing SMS notification preference")

    return violations


def approve_draft(tool_context: ToolContext, summary: str = "Approved") -> dict[str, Any]:
    """Approve the Kestrel draft and signal LoopAgent to exit immediately."""
    tool_context.actions.escalate = True
    tool_context.actions.skip_summarization = True
    return {"approved": True, "summary": summary}


if HAS_ADK:

    class _LocalDraftReplyAgent(BaseAgent):
        """Deterministic drafter that fixes feedback on pass 2 (or stays stubborn)."""

        stubborn: bool = False
        output_key: str = "current_draft"

        async def _run_async_impl(
            self, ctx: InvocationContext
        ) -> AsyncGenerator[Event, None]:
            t0 = time.perf_counter()
            await asyncio.sleep(0.035)
            state = ctx.session.state
            attempt = int(state.get("temp:draft_attempt", 0)) + 1

            if self.stubborn or attempt == 1:
                # Violates Rule 2 ($78 auto-refund) and Rule 3 (missing SMS).
                draft = (
                    f"Update for {REQUIRED_TRACKING_ID}: your $78 automatic "
                    "refund is issued immediately for the Newark ramp delay."
                )
            else:
                # Incorporates compliance_feedback cleanly on iteration 2.
                draft = (
                    f"Update for {REQUIRED_TRACKING_ID}: a $50 instant credit "
                    "is applied now, supervisor approval is queued for the "
                    "remaining $28 under KST-REF-050, and SMS updates are enabled."
                )

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            yield Event(
                invocation_id=ctx.invocation_id,
                author=self.name,
                branch=ctx.branch,
                custom_metadata={"elapsed_ms": elapsed_ms},
                content=genai_types.Content(
                    role="model", parts=[genai_types.Part.from_text(text=draft)]
                ),
                actions=EventActions(
                    state_delta={
                        self.output_key: draft,
                        "temp:draft_attempt": attempt,
                    }
                ),
            )

    class _LocalComplianceCritic(BaseAgent):
        """Deterministic critic that escalates on pass and writes feedback on fail."""

        output_key: str = "compliance_feedback"

        async def _run_async_impl(
            self, ctx: InvocationContext
        ) -> AsyncGenerator[Event, None]:
            t0 = time.perf_counter()
            await asyncio.sleep(0.030)
            state = ctx.session.state
            draft = str(state.get("current_draft", ""))
            attempt = int(state.get("temp:draft_attempt", 1))
            violations = check_kestrel_compliance(draft, REQUIRED_TRACKING_ID)
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

            if not violations:
                verdict = f"PASS iter {attempt}: all 3 Kestrel rules met -> escalate=True"
                actions = EventActions(
                    escalate=True,
                    state_delta={
                        self.output_key: "APPROVED",
                        "approved_draft": draft,
                        "loop_exit_reason": "escalate",
                        "loop_iterations_run": attempt,
                    },
                )
            else:
                verdict = f"REVISE iter {attempt}: " + "; ".join(violations)
                actions = EventActions(
                    escalate=False,
                    state_delta={
                        self.output_key: verdict,
                        "loop_exit_reason": "max_iterations",
                        "loop_iterations_run": attempt,
                    },
                )

            yield Event(
                invocation_id=ctx.invocation_id,
                author=self.name,
                branch=ctx.branch,
                custom_metadata={"elapsed_ms": elapsed_ms},
                content=genai_types.Content(
                    role="model", parts=[genai_types.Part.from_text(text=verdict)]
                ),
                actions=actions,
            )


def build_refinement_loop_local(
    *, stubborn: bool = False, max_iterations: int = MAX_REFINEMENT_ITERATIONS
) -> Any:
    """Build real ADK LoopAgent (early exit on iter 2 OR hard cap at max_iterations)."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required for ADK loop runs")

    drafter = _LocalDraftReplyAgent(
        name="draft_reply_agent",
        description="Drafts or refines the Kestrel customer reply.",
        stubborn=stubborn,
    )
    critic = _LocalComplianceCritic(
        name="compliance_critic",
        description="Audits draft against Kestrel rules and escalates on pass.",
    )
    loop_name = (
        "kestrel_stubborn_cap_loop"
        if stubborn
        else "kestrel_reply_refinement_loop"
    )
    return LoopAgent(
        name=loop_name,
        description="Bounded draft-and-critique refinement loop.",
        sub_agents=[drafter, critic],
        max_iterations=max_iterations,
    )


def build_refinement_loop_llm(
    *,
    fast_model: str = DEFAULT_FAST_MODEL,
    main_model: str = DEFAULT_MAIN_MODEL,
    max_iterations: int = MAX_REFINEMENT_ITERATIONS,
) -> Any:
    """Build live Gemini LoopAgent using {compliance_feedback?} and approve_draft."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required for ADK loop runs")

    draft_reply_agent = LlmAgent(
        name="draft_reply_agent",
        model=main_model,
        include_contents="default",
        description="Drafts and refines a Kestrel Dispatch reply.",
        instruction=(
            "Write a short customer reply for Kestrel parcel KC-77419 "
            "regarding a $78 delay claim with SMS updates enabled.\n"
            "Prior critic feedback (empty on pass 1): {compliance_feedback?}\n"
            "Apply any feedback directly. Output only the customer reply."
        ),
        output_key="current_draft",
    )
    compliance_critic = LlmAgent(
        name="compliance_critic",
        model=fast_model,
        include_contents="none",
        description="Checks Kestrel rules and calls approve_draft to exit loop.",
        instruction=(
            "Audit this Kestrel Dispatch draft:\n"
            "{current_draft}\n\n"
            "Rules (ALL 3 required):\n"
            "1. Mentions tracking ID KC-77419.\n"
            "2. Never promises an automatic refund over $50 without supervisor "
            "approval.\n"
            "3. Confirms SMS updates are enabled.\n\n"
            "If ALL 3 rules pass, call approve_draft immediately. "
            "Otherwise list only the failed rules concisely."
        ),
        tools=[approve_draft],
        output_key="compliance_feedback",
    )
    return LoopAgent(
        name="kestrel_reply_refinement_loop",
        description="Bounded LoopAgent with escalate tool + max_iterations cap.",
        sub_agents=[draft_reply_agent, compliance_critic],
        max_iterations=max_iterations,
    )

"""Lesson 6.5 Demo 1: SequentialAgent pipeline with output_key chaining.

Architecture:
    SequentialAgent("kestrel_intake_pipeline", sub_agents=[
        intake_parser,       # output_key="parsed_case"
        policy_checker,      # reads {parsed_case}, output_key="eligibility_verdict"
        response_formatter,  # reads {parsed_case} & {eligibility_verdict}
    ])

No LLM call decides the stage order: SequentialAgent inherits from BaseAgent
and executes each sub-agent strictly in list order inside one shared
InvocationContext and session.state.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any, AsyncGenerator

try:
    from google.adk.agents import BaseAgent, LlmAgent, SequentialAgent
    from google.adk.agents.invocation_context import InvocationContext
    from google.adk.events import Event, EventActions
    from google.genai import types as genai_types

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib fallback for offline checks
    HAS_ADK = False


DEFAULT_FAST_MODEL = "gemini-3.5-flash-lite"
DEFAULT_MAIN_MODEL = "gemini-3.8-flash"
AUTO_REFUND_CAP_USD = 50.0


def parse_case_text(user_text: str) -> dict[str, Any]:
    """Deterministic parser matching intake_parser's structured schema."""
    parcel_match = re.search(r"\bKC-\d{5}\b", user_text)
    amount_match = re.search(r"\$(\d+(?:\.\d{1,2})?)", user_text)
    delay_match = re.search(r"(\d+)\s*h(?:ours?)?", user_text, re.I)
    sms_opt_in = bool(re.search(r"\bsms\b", user_text, re.I))
    return {
        "parcel_id": parcel_match.group(0) if parcel_match else "KC-77419",
        "claim_usd": float(amount_match.group(1)) if amount_match else 78.0,
        "delay_hours": int(delay_match.group(1)) if delay_match else 28,
        "sms_opt_in": sms_opt_in,
    }


def evaluate_policy(parsed_case: dict[str, Any]) -> dict[str, Any]:
    """Evaluate Kestrel policy KST-REF-050 against parsed intake fields."""
    claim_usd = float(parsed_case.get("claim_usd", 0.0))
    delay_hours = int(parsed_case.get("delay_hours", 0))
    eligible = delay_hours >= 24
    needs_supervisor = claim_usd > AUTO_REFUND_CAP_USD
    instant_credit = min(claim_usd, AUTO_REFUND_CAP_USD) if eligible else 0.0
    return {
        "policy_code": "KST-REF-050",
        "eligible": eligible,
        "auto_refund_cap_usd": AUTO_REFUND_CAP_USD,
        "instant_credit_usd": instant_credit,
        "requires_supervisor_approval": needs_supervisor,
    }


def format_dispatch_summary(
    parsed_case: dict[str, Any], verdict: dict[str, Any]
) -> str:
    """Render concise customer-safe summary from chained state keys."""
    parcel_id = parsed_case["parcel_id"]
    claim_usd = parsed_case["claim_usd"]
    cap = verdict["auto_refund_cap_usd"]
    if verdict["requires_supervisor_approval"]:
        action = f"${cap:.0f} instant + ${claim_usd - cap:.0f} supervisor review"
    else:
        action = f"${claim_usd:.0f} instant credit approved"
    sms_note = "SMS on" if parsed_case.get("sms_opt_in") else "email only"
    return f"{parcel_id}: {action}; {sms_note}."


if HAS_ADK:

    class _LocalStageAgent(BaseAgent):
        """Deterministic BaseAgent stage exercising real ADK SequentialAgent."""

        stage_kind: str
        output_key: str
        simulated_delay_ms: int = 40

        async def _run_async_impl(
            self, ctx: InvocationContext
        ) -> AsyncGenerator[Event, None]:
            t0 = time.perf_counter()
            await asyncio.sleep(self.simulated_delay_ms / 1000.0)
            state = ctx.session.state

            if self.stage_kind == "intake":
                raw = str(state.get("user_request", ""))
                if not raw and ctx.user_content and ctx.user_content.parts:
                    raw = ctx.user_content.parts[0].text or ""
                payload: Any = parse_case_text(raw)
                text = json.dumps(payload, sort_keys=True)
            elif self.stage_kind == "policy":
                parsed = state["parsed_case"]
                if isinstance(parsed, str):
                    parsed = json.loads(parsed)
                payload = evaluate_policy(parsed)
                text = json.dumps(payload, sort_keys=True)
            else:
                parsed = state["parsed_case"]
                verdict = state["eligibility_verdict"]
                if isinstance(parsed, str):
                    parsed = json.loads(parsed)
                if isinstance(verdict, str):
                    verdict = json.loads(verdict)
                payload = format_dispatch_summary(parsed, verdict)
                text = payload

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            yield Event(
                invocation_id=ctx.invocation_id,
                author=self.name,
                branch=ctx.branch,
                custom_metadata={"elapsed_ms": elapsed_ms},
                content=genai_types.Content(
                    role="model", parts=[genai_types.Part.from_text(text=text)]
                ),
                actions=EventActions(state_delta={self.output_key: payload}),
            )


def build_sequential_local_pipeline() -> Any:
    """Build real ADK SequentialAgent with deterministic local stages."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required for ADK pipeline runs")

    intake_parser = _LocalStageAgent(
        name="intake_parser",
        description="Extracts parcel_id, claim_usd, delay_hours, and sms_opt_in.",
        stage_kind="intake",
        output_key="parsed_case",
        simulated_delay_ms=45,
    )
    policy_checker = _LocalStageAgent(
        name="policy_checker",
        description="Applies Kestrel policy KST-REF-050 to {parsed_case}.",
        stage_kind="policy",
        output_key="eligibility_verdict",
        simulated_delay_ms=55,
    )
    response_formatter = _LocalStageAgent(
        name="response_formatter",
        description="Formats final reply from {parsed_case} and {eligibility_verdict}.",
        stage_kind="format",
        output_key="dispatch_reply",
        simulated_delay_ms=40,
    )
    return SequentialAgent(
        name="kestrel_intake_pipeline",
        description="Runs intake -> policy -> formatter in strict order.",
        sub_agents=[intake_parser, policy_checker, response_formatter],
    )


def build_sequential_llm_pipeline(
    fast_model: str = DEFAULT_FAST_MODEL,
    main_model: str = DEFAULT_MAIN_MODEL,
) -> Any:
    """Build live Gemini SequentialAgent using output_key and {key} placeholders."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required for ADK pipeline runs")

    intake_parser = LlmAgent(
        name="intake_parser",
        model=fast_model,
        include_contents="default",
        description="Parses Kestrel customer claim text into JSON fields.",
        instruction=(
            "Extract parcel_id, claim_usd, delay_hours, and sms_opt_in from "
            "the customer message. Output compact JSON only."
        ),
        output_key="parsed_case",
    )
    policy_checker = LlmAgent(
        name="policy_checker",
        model=fast_model,
        include_contents="none",
        description="Checks parsed Kestrel case against KST-REF-050 refund cap.",
        instruction=(
            "Evaluate Kestrel policy KST-REF-050 for this case:\n"
            "{parsed_case}\n"
            "Rule: delays >= 24h are eligible, auto-refund cap is $50; claims "
            "above $50 require supervisor approval for the remainder. "
            "Output compact JSON verdict only."
        ),
        output_key="eligibility_verdict",
    )
    response_formatter = LlmAgent(
        name="response_formatter",
        model=main_model,
        include_contents="none",
        description="Writes final concise Dispatch update from verified state.",
        instruction=(
            "Write a two-sentence Kestrel Dispatch reply grounded strictly in:\n"
            "Case: {parsed_case}\n"
            "Verdict: {eligibility_verdict}\n"
            "Mention parcel_id, never promise >$50 auto-refund without "
            "supervisor approval, and confirm SMS preference."
        ),
        output_key="dispatch_reply",
    )
    return SequentialAgent(
        name="kestrel_intake_pipeline",
        description="Strict 3-stage SequentialAgent for Kestrel claim intake.",
        sub_agents=[intake_parser, policy_checker, response_formatter],
    )

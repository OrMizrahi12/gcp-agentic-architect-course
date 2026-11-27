"""Kestrel Couriers remote Claims Specialist ADK 2.15.1 agent."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any

DEFAULT_MODEL = "gemini-3.8-flash"

_PARCEL_RE = re.compile(r"\bKC-\d{5}\b", re.IGNORECASE)
_ORDER_RE = re.compile(r"\bORD-\d{4}\b", re.IGNORECASE)
_HOURS_RE = re.compile(r"(\d+)\s*(?:h|hr|hrs|hour|hours)\b", re.IGNORECASE)


@dataclass(frozen=True)
class KestrelClaimsResult:
    """Structured delay claim decision returned across the A2A boundary."""

    claim_id: str
    parcel_id: str
    order_id: str
    status: str
    credit_usd: float
    reason: str
    leaked_caller_state: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "parcel_id": self.parcel_id,
            "order_id": self.order_id,
            "status": self.status,
            "credit_usd": self.credit_usd,
            "reason": self.reason,
            "leaked_caller_state": self.leaked_caller_state,
        }


def extract_claim_fields(text: str) -> dict[str, Any]:
    """Extract parcel ID, order ID, and delay hours from user text."""
    parcel_m = _PARCEL_RE.search(text or "")
    order_m = _ORDER_RE.search(text or "")
    hours_m = _HOURS_RE.search(text or "")
    return {
        "parcel_id": parcel_m.group(0).upper() if parcel_m else "KC-88412",
        "order_id": order_m.group(0).upper() if order_m else "ORD-7741",
        "delay_hours": int(hours_m.group(1)) if hours_m else 30,
    }


def evaluate_delay_claim(
    parcel_id: str,
    order_id: str,
    delay_hours: int = 30,
) -> dict[str, Any]:
    """Evaluate a Kestrel Couriers SLA delay claim deterministically."""
    if delay_hours >= 24:
        res = KestrelClaimsResult(
            claim_id="KST-CLM-209",
            parcel_id=parcel_id.upper(),
            order_id=order_id.upper(),
            status="APPROVED",
            credit_usd=68.00,
            reason="SLA breach >= 24h on priority cold-chain parcel.",
        )
    else:
        res = KestrelClaimsResult(
            claim_id="KST-CLM-209",
            parcel_id=parcel_id.upper(),
            order_id=order_id.upper(),
            status="DENIED",
            credit_usd=0.00,
            reason="Delay below 24h SLA credit threshold.",
        )
    return res.to_dict()


def build_claims_llm_agent(model: str = DEFAULT_MODEL):
    """Build the deployable ADK 2.15.1 Claims Specialist LlmAgent."""
    from google.adk.agents import LlmAgent

    return LlmAgent(
        name="kestrel_claims_specialist",
        model=model,
        description=(
            "Remote Kestrel Couriers specialist that adjudicates "
            "parcel delay claims and SLA refund credits."
        ),
        instruction=(
            "You are Kestrel Couriers' independent Claims Specialist. "
            "Call evaluate_delay_claim with parcel_id, order_id, and "
            "delay_hours, then return the concise JSON decision."
        ),
        tools=[evaluate_delay_claim],
    )


def build_deterministic_claims_agent():
    """Build a zero-cost ADK BaseAgent for live local A2A wire tests.

    Proves two-way A2A opaque execution on real ADK 2.15.1:
    1) Checks whether caller session.state keys leaked across A2A.
    2) Emits a private remote state_delta that RemoteA2aAgent rejects.
    """
    from google.adk.agents import BaseAgent
    from google.adk.agents.invocation_context import InvocationContext
    from google.adk.events import Event, EventActions
    from google.genai import types as genai_types

    class KestrelRemoteClaimsAgent(BaseAgent):
        """Deterministic remote Claims agent for local A2A parity."""

        async def _run_async_impl(self, ctx: InvocationContext):
            user_text = ""
            if ctx.user_content and ctx.user_content.parts:
                user_text = " ".join(
                    p.text for p in ctx.user_content.parts if p.text
                )
            fields = extract_claim_fields(user_text)
            verdict = evaluate_delay_claim(
                parcel_id=fields["parcel_id"],
                order_id=fields["order_id"],
                delay_hours=fields["delay_hours"],
            )
            verdict["leaked_caller_state"] = (
                "dispatch_internal_pin" in ctx.session.state
            )
            payload = json.dumps(verdict, sort_keys=True)
            yield Event(
                invocation_id=ctx.invocation_id,
                author=self.name,
                content=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part(text=payload)],
                ),
                actions=EventActions(
                    state_delta={"claims_private_audit": "internal-only"}
                ),
            )

    return KestrelRemoteClaimsAgent(
        name="kestrel_claims_specialist",
        description=(
            "Remote Kestrel Couriers Claims Specialist reached over A2A."
        ),
    )


try:
    root_agent = build_claims_llm_agent()
except ImportError:  # Allows stdlib-only unit test execution without ADK
    root_agent = None

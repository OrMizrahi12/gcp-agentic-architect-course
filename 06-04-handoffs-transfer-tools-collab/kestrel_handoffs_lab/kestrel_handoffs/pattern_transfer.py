"""Pattern 1: Transfer handoff via sub_agents and transfer_to_agent.

Verified against google-adk==2.15.1 (2026-11-26):
  - Default LlmAgent sub-agent mode is 'chat' (AutoFlow).
  - Coordinator routes via transfer_to_agent(agent_name='claims_specialist').
  - Full conversation control shifts to claims_specialist on Turn 2
    (when disallow_transfer_to_parent=False).
  - Setting disallow_transfer_to_parent=True and disallow_transfer_to_peers=True
    switches the leaf to SingleFlow (no transfer_to_agent tool) AND causes
    Runner._find_agent_to_run to fall back to root_agent on Turn 2.
  - BaseAgent enforces single-parent tree membership; reuse requires .clone().
"""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent

from .common import (
    CLAIMS_DESCRIPTION,
    COORDINATOR_MODEL,
    DISPATCH_DESCRIPTION,
    SPECIALIST_MODEL,
    adjudicate_delay_claim,
    lookup_hub_hours,
    lookup_parcel,
)


def build_transfer_agent(
    *,
    coordinator_model: Any = COORDINATOR_MODEL,
    specialist_model: Any = SPECIALIST_MODEL,
    disallow_return: bool = False,
) -> LlmAgent:
    """Build Kestrel Dispatch -> claims_specialist using sub_agents transfer."""
    claims_specialist = LlmAgent(
        name="claims_specialist",
        model=specialist_model,
        description=CLAIMS_DESCRIPTION,
        instruction=(
            "You are Kestrel's Claims Specialist. For delay refund requests, "
            "first call adjudicate_delay_claim(parcel_id, action='quote') and "
            "ask the customer to confirm before submitting. When they confirm, "
            "call adjudicate_delay_claim(parcel_id, action='submit'). "
            "If the customer also asks about hub hours or parcel tracking "
            "that you do not handle, transfer back to dispatch."
        ),
        tools=[adjudicate_delay_claim],
        disallow_transfer_to_parent=disallow_return,
        disallow_transfer_to_peers=disallow_return,
    )

    dispatch = LlmAgent(
        name="dispatch",
        model=coordinator_model,
        description=DISPATCH_DESCRIPTION,
        instruction=(
            "You are Kestrel Dispatch, the front-desk coordinator. "
            "Answer hub hours with lookup_hub_hours and basic status with "
            "lookup_parcel. For any delay refund or claim question, immediately "
            "transfer to claims_specialist using transfer_to_agent."
        ),
        tools=[lookup_parcel, lookup_hub_hours],
        sub_agents=[claims_specialist],
    )
    return dispatch


def demonstrate_single_parent_clone() -> dict[str, Any]:
    """Prove BaseAgent single-parent enforcement and .clone() recovery."""
    shared_specialist = LlmAgent(
        name="claims_specialist",
        model=SPECIALIST_MODEL,
        description=CLAIMS_DESCRIPTION,
        instruction="Handle Kestrel delay refunds.",
        tools=[adjudicate_delay_claim],
    )
    parent_one = LlmAgent(
        name="dispatch_us",
        model=COORDINATOR_MODEL,
        description="US dispatch coordinator.",
        sub_agents=[shared_specialist],
    )

    duplicate_error = ""
    try:
        LlmAgent(
            name="dispatch_eu",
            model=COORDINATOR_MODEL,
            description="EU dispatch coordinator.",
            sub_agents=[shared_specialist],
        )
    except Exception as exc:  # pydantic.ValidationError wrapping ValueError
        duplicate_error = f"{type(exc).__name__}: already has a parent agent"

    cloned_specialist = shared_specialist.clone()
    parent_two = LlmAgent(
        name="dispatch_eu",
        model=COORDINATOR_MODEL,
        description="EU dispatch coordinator.",
        sub_agents=[cloned_specialist],
    )
    return {
        "parent_one": parent_one.name,
        "parent_two": parent_two.name,
        "duplicate_error": duplicate_error,
        "cloned_parent": cloned_specialist.parent_agent.name
        if cloned_specialist.parent_agent
        else None,
    }

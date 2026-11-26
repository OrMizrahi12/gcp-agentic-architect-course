"""Pattern 3: ADK 2.x Collaborative Sub-Agent Modes (mode='task' & 'single_turn').

Verified against google-adk==2.15.1 (2026-11-26) and adk.dev/workflows/collaboration/:
  - LlmAgent.mode accepts AgentMode: 'chat' (default), 'task', 'single_turn'.
  - Set mode ONLY on sub-agents attached via sub_agents=[...] (never on root).
  - mode='task':
      * ADK auto-injects _TaskAgentTool named 'claims_specialist' on dispatch
        and FinishTaskTool ('finish_task') on claims_specialist.
      * Runs in an isolated sub-branch of the parent session (claims_specialist@<id>).
      * Specialist may ask the user clarifying/confirmation questions across turns,
        then calls finish_task(...) to return control AUTOMATICALLY to dispatch!
      * Must be a leaf agent (no sub_agents); cannot run in parallel; disabled in
        graph-based Workflows in ADK Python 2.x.
  - mode='single_turn':
      * ADK auto-injects _SingleTurnAgentTool named 'claims_specialist' on dispatch.
      * Runs inline in parent session on an isolated per-call sub-branch.
      * No user interaction; returns automatically; CAN run in parallel.
      * Official ADK 2.15.1 recommendation for standard inline Python delegation
        instead of wrapping in AgentTool.
"""

from __future__ import annotations

from typing import Any, Literal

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

CollabMode = Literal["task", "single_turn"]


def build_collaborative_agent(
    *,
    coordinator_model: Any = COORDINATOR_MODEL,
    specialist_model: Any = SPECIALIST_MODEL,
    collab_mode: CollabMode = "task",
) -> LlmAgent:
    """Build Kestrel Dispatch with a collaborative sub-agent (task or single_turn)."""
    if collab_mode not in ("task", "single_turn"):
        raise ValueError(f"Unsupported collaborative mode: {collab_mode!r}")

    if collab_mode == "task":
        specialist_instruction = (
            "You are Kestrel's collaborative Claims Task Specialist. "
            "First call adjudicate_delay_claim(parcel_id, action='quote') and "
            "ask the customer to confirm submitting the refund. Once confirmed, "
            "call adjudicate_delay_claim(parcel_id, action='submit') and then "
            "call finish_task with the final approved claim summary so control "
            "returns automatically to dispatch."
        )
    else:
        specialist_instruction = (
            "You are Kestrel's single-turn Claims Specialist. Do not ask the "
            "user questions. Call adjudicate_delay_claim for the requested "
            "parcel and action, then return the concise factual result."
        )

    claims_specialist = LlmAgent(
        name="claims_specialist",
        model=specialist_model,
        mode=collab_mode,
        description=CLAIMS_DESCRIPTION,
        instruction=specialist_instruction,
        tools=[adjudicate_delay_claim],
    )

    dispatch = LlmAgent(
        name="dispatch",
        model=coordinator_model,
        description=DISPATCH_DESCRIPTION,
        instruction=(
            "You are Kestrel Dispatch, coordinating collaborative sub-agents. "
            "Delegate delay refund requests via the auto-injected "
            "claims_specialist tool. Answer hub hours with lookup_hub_hours "
            "and synthesize a complete answer once claims_specialist returns."
        ),
        tools=[lookup_parcel, lookup_hub_hours],
        sub_agents=[claims_specialist],
    )
    return dispatch

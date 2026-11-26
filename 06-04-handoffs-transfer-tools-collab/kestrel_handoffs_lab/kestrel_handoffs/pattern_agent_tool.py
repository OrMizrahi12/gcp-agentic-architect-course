"""Pattern 2: Agent-as-a-Tool delegation via AgentTool.

Verified against google-adk==2.15.1 (2026-11-26):
  - claims_specialist is wrapped in AgentTool(...) inside dispatch.tools
    (parent_agent remains None; NOT added to sub_agents).
  - AgentTool.run_async executes claims_specialist inside a _NestedRunner
    with a fresh ephemeral InMemorySessionService (state copied, chat history
    isolated to the tool's request argument).
  - dispatch retains 100% control on Turn 1 and Turn 2 and synthesizes the
    final reply unless skip_summarization=True (which saves 1 coordinator
    LLM call while keeping Turn 2 ownership on dispatch).
  - Also supports include_plugins=True|False and
    propagate_grounding_metadata=False|True.
"""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import AgentTool

from .common import (
    CLAIMS_DESCRIPTION,
    COORDINATOR_MODEL,
    DISPATCH_DESCRIPTION,
    SPECIALIST_MODEL,
    adjudicate_delay_claim,
    lookup_hub_hours,
    lookup_parcel,
)


def build_agent_tool_agent(
    *,
    coordinator_model: Any = COORDINATOR_MODEL,
    specialist_model: Any = SPECIALIST_MODEL,
    skip_summarization: bool = False,
) -> LlmAgent:
    """Build Kestrel Dispatch invoking claims_specialist via AgentTool."""
    claims_specialist = LlmAgent(
        name="claims_specialist",
        model=specialist_model,
        description=CLAIMS_DESCRIPTION,
        instruction=(
            "You are Kestrel's Claims Specialist tool. Based strictly on the "
            "incoming request, call adjudicate_delay_claim with action='quote' "
            "or action='submit' and return a concise one-sentence factual result."
        ),
        tools=[adjudicate_delay_claim],
    )

    claims_tool = AgentTool(
        agent=claims_specialist,
        skip_summarization=skip_summarization,
        include_plugins=True,
        propagate_grounding_metadata=False,
    )

    dispatch = LlmAgent(
        name="dispatch",
        model=coordinator_model,
        description=DISPATCH_DESCRIPTION,
        instruction=(
            "You are Kestrel Dispatch, the single voice speaking to customers. "
            "Never transfer the customer away. Use the claims_specialist tool "
            "for refund quotes and submissions (ask the customer to confirm "
            "before requesting action='submit'). Answer hub hours yourself with "
            "lookup_hub_hours and combine everything into one clear reply."
        ),
        tools=[lookup_parcel, lookup_hub_hours, claims_tool],
    )
    return dispatch

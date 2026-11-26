"""Kestrel Couriers Claims Escalation Graph built on ADK 2.15.1 Workflow.

Demonstrates all four Lesson 6.6 outcomes in one typed graph:
  1. Mixed deterministic Function nodes + an LlmAgent synthesis node.
  2. Parallel fan-out (parcel, weather, policy) joined by JoinNode.
  3. Conditional routing via Event(route=...) + edge dict + DEFAULT_ROUTE.
  4. Human-in-the-loop pause/resume via RequestInput (zero LLM calls).
"""

from __future__ import annotations

import asyncio
from typing import Any

from google.adk import Agent, Event, Workflow
from google.adk.events import RequestInput
from google.adk.workflow import DEFAULT_ROUTE, JoinNode, RetryConfig, node
from pydantic import BaseModel, Field

AUTO_APPROVE_LIMIT_USD = 50.0
DEFAULT_MODEL = "gemini-3.8-flash"

PARCEL_DB: dict[str, dict[str, Any]] = {
    "KC-88412": {
        "status": "DELAYED_48H",
        "delay_hours": 48,
        "hub": "Chicago Midwest Hub",
        "service_tier": "Express",
    },
    "KC-77204": {
        "status": "DELAYED_54H",
        "delay_hours": 54,
        "hub": "Newark East Hub",
        "service_tier": "Priority",
    },
    "KC-90318": {
        "status": "DELIVERED_ON_TIME",
        "delay_hours": 0,
        "hub": "Denver Mountain Hub",
        "service_tier": "Standard",
    },
}

WEATHER_DB: dict[str, dict[str, Any]] = {
    "Chicago Midwest Hub": {
        "severity": "CLEAR",
        "weather_exemption": False,
    },
    "Newark East Hub": {
        "severity": "LIGHT_RAIN",
        "weather_exemption": False,
    },
    "Denver Mountain Hub": {
        "severity": "CLEAR",
        "weather_exemption": False,
    },
}


class ClaimRequest(BaseModel):
    """Validated claim payload emitted by intake_node."""

    tracking_id: str
    claim_usd: float = Field(ge=0.0)
    reason: str = "Delayed delivery"


class SupervisorDecision(BaseModel):
    """Structured decision fed into synthesis (auto or HITL resume)."""

    decision: str
    approver: str
    note: str = ""


def intake_node(node_input: str) -> dict[str, Any]:
    """Parse and validate '<tracking_id> | <claim_usd> | <reason>'."""
    parts = [p.strip() for p in str(node_input).split("|")]
    if len(parts) < 2:
        raise ValueError("Expected '<tracking_id> | <claim_usd>' input.")
    req = ClaimRequest(
        tracking_id=parts[0].upper(),
        claim_usd=float(parts[1]),
        reason=parts[2] if len(parts) > 2 else "Delivery delay claim",
    )
    return req.model_dump()


def _make_fanout_nodes(branch_delay_s: float) -> tuple[Any, Any, Any]:
    """Create the three concurrent lookup nodes with RetryConfig."""
    retry = RetryConfig(max_attempts=3, initial_delay=0.1)

    @node(name="parcel_node", retry_config=retry, timeout=5.0)
    async def parcel_node(node_input: dict[str, Any]) -> dict[str, Any]:
        """Look up parcel scan status and hub delay hours."""
        await asyncio.sleep(branch_delay_s)
        tid = node_input["tracking_id"]
        rec = PARCEL_DB.get(
            tid,
            {
                "status": "NOT_FOUND",
                "delay_hours": 0,
                "hub": "Unknown Hub",
                "service_tier": "Unknown",
            },
        )
        return {"tracking_id": tid, **rec}

    @node(name="weather_node", retry_config=retry, timeout=5.0)
    async def weather_node(node_input: dict[str, Any]) -> dict[str, Any]:
        """Check whether severe weather exempts Kestrel from refund."""
        await asyncio.sleep(branch_delay_s)
        tid = node_input["tracking_id"]
        hub = PARCEL_DB.get(tid, {}).get("hub", "Unknown Hub")
        wx = WEATHER_DB.get(
            hub,
            {"severity": "UNKNOWN", "weather_exemption": False},
        )
        return {"hub": hub, **wx}

    @node(name="policy_node", timeout=5.0)
    async def policy_node(node_input: dict[str, Any]) -> dict[str, Any]:
        """Evaluate delay-credit eligibility and auto-approval cap."""
        await asyncio.sleep(branch_delay_s)
        tid = node_input["tracking_id"]
        delay_h = PARCEL_DB.get(tid, {}).get("delay_hours", 0)
        return {
            "claim_usd": float(node_input["claim_usd"]),
            "auto_approve_max_usd": AUTO_APPROVE_LIMIT_USD,
            "eligible": delay_h >= 24,
        }

    return parcel_node, weather_node, policy_node


def risk_router(node_input: dict[str, Any]) -> Event:
    """Deterministically route joined evidence without an LLM call."""
    parcel = node_input["parcel_node"]
    weather = node_input["weather_node"]
    policy = node_input["policy_node"]

    claim_usd = float(policy["claim_usd"])
    limit = float(policy["auto_approve_max_usd"])
    eligible = bool(policy["eligible"]) and not weather["weather_exemption"]

    if not eligible:
        route = "DENY_CLAIM"
    elif claim_usd <= limit:
        route = "AUTO_APPROVE"
    else:
        route = "SUPERVISOR_HITL"

    summary = {
        "tracking_id": parcel["tracking_id"],
        "status": parcel["status"],
        "hub": parcel["hub"],
        "weather": weather["severity"],
        "claim_usd": claim_usd,
        "limit_usd": limit,
        "eligible": eligible,
        "route": route,
    }
    return Event(
        route=route,
        output=summary,
        state={"claim_evidence": summary},
    )


def auto_approve_node(node_input: dict[str, Any]) -> SupervisorDecision:
    """Fast-path deterministic approval for claims <= $50."""
    return SupervisorDecision(
        decision="AUTO_APPROVED",
        approver="policy_engine",
        note=f"Claim ${node_input['claim_usd']:.2f} within $50 limit.",
    )


def deny_claim_node(node_input: dict[str, Any]) -> SupervisorDecision:
    """Deterministic denial when parcel is ineligible for credit."""
    return SupervisorDecision(
        decision="DENIED",
        approver="policy_engine",
        note=f"Status {node_input['status']} does not qualify.",
    )


def human_approval_node(node_input: dict[str, Any]):
    """Pause the graph cleanly for supervisor approval (> $50)."""
    tid = node_input["tracking_id"]
    amt = node_input["claim_usd"]
    yield RequestInput(
        interrupt_id=f"approve_{tid}",
        message=(
            f"Approve ${amt:.2f} refund for {tid} ({node_input['hub']})?"
        ),
        payload=node_input,
        response_schema=SupervisorDecision,
    )


def manual_hold_node(node_input: dict[str, Any]) -> SupervisorDecision:
    """Defensive DEFAULT_ROUTE target for unexpected route keys."""
    return SupervisorDecision(
        decision="MANUAL_HOLD",
        approver="default_route",
        note="Routed to manual queue via DEFAULT_ROUTE.",
    )


def create_synthesis_agent(model: str = DEFAULT_MODEL) -> Agent:
    """Real ADK LlmAgent node running in single_turn graph mode."""
    return Agent(
        name="synthesis_agent_node",
        model=model,
        mode="single_turn",
        input_schema=SupervisorDecision,
        description="Drafts Kestrel customer claim resolution messages.",
        instruction=(
            "You are Dispatch for Kestrel Couriers. Using the verified "
            "claim evidence in {claim_evidence} and the structured "
            "SupervisorDecision input, write a two-sentence resolution "
            "naming the tracking ID, amount, decision, and approver."
        ),
    )


def deterministic_synthesis_node(
    node_input: SupervisorDecision,
    claim_evidence: dict[str, Any],
) -> Event:
    """Offline deterministic stand-in for --local-test verification."""
    tid = claim_evidence["tracking_id"]
    amt = claim_evidence["claim_usd"]
    hub = claim_evidence["hub"]
    msg = (
        f"Kestrel Dispatch | {tid} (${amt:.2f}, {hub}): "
        f"{node_input.decision} by {node_input.approver}. "
        f"{node_input.note}"
    )
    return Event(
        message=msg,
        output={
            "tracking_id": tid,
            "claim_usd": amt,
            "decision": node_input.decision,
            "approver": node_input.approver,
            "summary": msg,
        },
    )


def build_claims_workflow(
    *,
    synthesis_node: Any | None = None,
    branch_delay_s: float = 0.08,
    model: str = DEFAULT_MODEL,
) -> Workflow:
    """Build Kestrel's Claims Escalation Graph on ADK 2.15.1 Workflow."""
    parcel_node, weather_node, policy_node = _make_fanout_nodes(
        branch_delay_s=branch_delay_s,
    )
    join_checks = JoinNode(name="join_checks")
    final_node = (
        synthesis_node
        if synthesis_node is not None
        else create_synthesis_agent(model=model)
    )

    return Workflow(
        name="kestrel_claims_graph",
        description=(
            "Kestrel Couriers claims graph: intake -> parallel fan-out -> "
            "JoinNode -> conditional route -> auto or HITL -> synthesis."
        ),
        edges=[
            (
                "START",
                intake_node,
                (parcel_node, weather_node, policy_node),
                join_checks,
                risk_router,
            ),
            (
                risk_router,
                {
                    "AUTO_APPROVE": auto_approve_node,
                    "SUPERVISOR_HITL": human_approval_node,
                    "DENY_CLAIM": deny_claim_node,
                    DEFAULT_ROUTE: manual_hold_node,
                },
            ),
            (auto_approve_node, final_node),
            (human_approval_node, final_node),
            (deny_claim_node, final_node),
            (manual_hold_node, final_node),
        ],
    )


root_agent = build_claims_workflow()

"""Kestrel Dispatch wired with state scopes, callbacks, and App plugins."""

from __future__ import annotations

from google.adk.agents.llm_agent import Agent
from google.adk.apps import App

from .audit_plugin import KestrelGovernancePlugin
from .callbacks import (
    after_tool_audit_stamp,
    enforce_refund_cap_before_tool,
    guard_card_before_model,
)
from .state_and_tools import issue_refund, lookup_and_store_state

BILLING_HELPER_INSTRUCTION = """You are Kestrel's billing policy helper.

Answer general questions about Kestrel shipping tiers and delay SLA rules:
- Cold-Chain delayed 6+ hours: 50% shipping credit.
- Standard delayed 24+ hours: 25% shipping credit.
- Credits above {app:refund_cap_usd?} USD require supervisor approval.
Keep answers under two sentences.
"""

# Notice: billing_helper has ZERO local callbacks, yet inherits
# KestrelGovernancePlugin automatically through the shared App!
billing_helper = Agent(
    name="billing_helper",
    model="gemini-3.5-flash-lite",
    description=(
        "Explains Kestrel Couriers SLA tiers and refund cap rules."
    ),
    instruction=BILLING_HELPER_INSTRUCTION,
)

DISPATCH_INSTRUCTION = """You are Dispatch, Kestrel Couriers' support agent.

Live state injected via optional {key?} templating:
- Active parcel: {tracking_id?}
- Alert channel: {user:notify_channel?}
- Auto-refund cap (USD): {app:refund_cap_usd?}

Rules:
1. Call `lookup_and_store_state` when a customer shares a KC-#####
   tracking ID and alert channel (sms, push, or phone).
2. When asked to process a delay refund, call `issue_refund` with
   tracking_id, amount_usd, and reason.
3. If `issue_refund` returns status `blocked_by_callback`, state the
   exact amount and explain supervisor approval is required.
4. Transfer general SLA policy questions to `billing_helper`.
5. Keep replies brief, accurate, and grounded in tool output.
"""

root_agent = Agent(
    name="kestrel_dispatch",
    model="gemini-3.8-flash",
    description=(
        "Kestrel Dispatch with four state scopes, deterministic refund "
        "cap callback, and App-wide governance plugin."
    ),
    instruction=DISPATCH_INSTRUCTION,
    output_key="last_dispatch_reply",
    tools=[lookup_and_store_state, issue_refund],
    sub_agents=[billing_helper],
    before_model_callback=guard_card_before_model,
    before_tool_callback=enforce_refund_cap_before_tool,
    after_tool_callback=after_tool_audit_stamp,
)

governance_plugin = KestrelGovernancePlugin()

# Python ADK 2.x official pattern: attach plugins on App, not Runner!
app = App(
    name="kestrel_dispatch",
    root_agent=root_agent,
    plugins=[governance_plugin],
)

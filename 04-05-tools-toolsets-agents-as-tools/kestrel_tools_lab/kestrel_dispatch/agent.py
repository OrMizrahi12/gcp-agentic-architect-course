"""Kestrel Dispatch upgraded with Function, OpenAPI, and Agent tools."""

from pathlib import Path

from google.adk.agents.llm_agent import Agent
from google.adk.tools import AgentTool, ToolContext
from google.adk.tools.openapi_tool import OpenAPIToolset

LAB_DIR = Path(__file__).resolve().parent.parent
OPENAPI_SPEC_PATH = LAB_DIR / "kestrel_tracking_openapi.yaml"
AUTO_APPROVE_CAP_USD = 50.0
ALLOWED_CHANNELS = ("sms", "email", "phone")
SAFE_OPENAPI_TOOLS = ["get_parcel_status", "get_hub_delay"]


def record_customer_preference(
    tracking_id: str,
    notify_channel: str,
    tool_context: ToolContext,
) -> dict:
    """Save the customer's notification channel and active parcel in state.

    Args:
        tracking_id: Kestrel parcel ID in format KC-#####.
        notify_channel: Alert channel; must be sms, email, or phone.

    Returns:
        Dict with status ("ok" or "error"), normalized tracking_id,
        notify_channel, and state_updated flag (or error_message).
    """
    norm_id = tracking_id.strip().upper()
    channel = notify_channel.strip().lower()
    if not norm_id.startswith("KC-") or len(norm_id) != 8:
        return {
            "status": "error",
            "tracking_id": norm_id,
            "error_message": (
                f"Invalid tracking_id '{norm_id}'. Use format KC-#####."
            ),
        }
    if channel not in ALLOWED_CHANNELS:
        return {
            "status": "error",
            "notify_channel": channel,
            "error_message": (
                f"Unsupported channel '{channel}'. "
                "Allowed channels: sms, email, phone."
            ),
        }

    # temp: passes the parcel ID to downstream tools in this turn only.
    tool_context.state["temp:last_tracking_id"] = norm_id
    tool_context.state["preferred_channel"] = channel
    return {
        "status": "ok",
        "tracking_id": norm_id,
        "notify_channel": channel,
        "state_updated": True,
    }


def check_refund_cap(
    credit_usd: float,
    tool_context: ToolContext,
    tracking_id: str = "",
) -> dict:
    """Check whether a calculated delay credit exceeds Dispatch's $50 cap.

    Args:
        credit_usd: Proposed credit amount in USD (must be >= 0).
        tracking_id: Optional KC-##### ID; defaults to active turn state.

    Returns:
        Dict with status ("ok" or "error"), tracking_id, credit_usd,
        cap_usd, auto_approved, and requires_human_approval.
    """
    if credit_usd < 0:
        return {
            "status": "error",
            "credit_usd": credit_usd,
            "error_message": "credit_usd must be zero or positive.",
        }

    resolved_id = (
        tracking_id.strip().upper()
        or str(tool_context.state.get("temp:last_tracking_id", "UNKNOWN"))
    )
    rounded = round(float(credit_usd), 2)
    needs_supervisor = rounded > AUTO_APPROVE_CAP_USD
    decision = (
        "SUPERVISOR_REQUIRED" if needs_supervisor else "AUTO_APPROVED"
    )
    tool_context.state["last_cap_decision"] = decision
    return {
        "status": "ok",
        "tracking_id": resolved_id,
        "credit_usd": rounded,
        "cap_usd": AUTO_APPROVE_CAP_USD,
        "auto_approved": not needs_supervisor,
        "requires_human_approval": needs_supervisor,
        "decision": decision,
    }


# Layer 2: Filtered OpenAPI toolset (excludes delete_parcel_record!)
tracking_api_toolset = OpenAPIToolset(
    spec_str=OPENAPI_SPEC_PATH.read_text(encoding="utf-8"),
    spec_str_type="yaml",
    tool_filter=SAFE_OPENAPI_TOOLS,
    allow_private_network_access=True,  # local 127.0.0.1 lab only
)

# Layer 3: Focused specialist agent wrapped as an AgentTool (model tiering!)
POLICY_AUDITOR_INSTRUCTION = """You are Kestrel's SLA policy auditor.

Evaluate delay credit eligibility strictly from these rules:
- Cold-Chain parcels delayed 6 or more hours qualify for 50% of
  base_shipping_usd.
- Standard parcels delayed 24 or more hours qualify for 25% of
  base_shipping_usd.
- Any shorter delay qualifies for $0.00 (not eligible).

Return a brief, exact verdict stating:
1. Eligible (yes or no) and which SLA rule matched.
2. Exact credit_usd rounded to two decimal places.
3. One short policy_note explaining the math.
"""

policy_auditor = Agent(
    name="policy_auditor",
    model="gemini-3.5-flash-lite",
    description=(
        "Audits Kestrel Couriers Cold-Chain and Standard delay credit "
        "eligibility and computes exact credit_usd from parcel data."
    ),
    instruction=POLICY_AUDITOR_INSTRUCTION,
)

policy_auditor_tool = AgentTool(
    agent=policy_auditor,
    skip_summarization=False,
)

DISPATCH_INSTRUCTION = """You are Dispatch, Kestrel Couriers' support agent.

Follow these steps when assisting with a delayed parcel:
1. Call `get_parcel_status` for the tracking ID and `get_hub_delay` for the
   parcel's hub_code.
2. If the customer states a notification preference, call
   `record_customer_preference` with tracking_id and notify_channel.
3. Delegate SLA credit math to the `policy_auditor` tool, passing the exact
   service_tier, delay_hours, and base_shipping_usd returned by the API.
4. Pass the auditor's credit_usd to `check_refund_cap` to verify whether
   supervisor approval is needed (credits above $50.00 require approval).
5. Synthesize one clear, concise customer reply yourself. Never invent IDs,
   hub metrics, or dollar amounts.
"""

root_agent = Agent(
    name="kestrel_dispatch",
    model="gemini-3.8-flash",
    description=(
        "Kestrel Couriers coordinator combining function tools, a filtered "
        "OpenAPI tracking toolset, and a policy auditor AgentTool."
    ),
    instruction=DISPATCH_INSTRUCTION,
    tools=[
        record_customer_preference,
        check_refund_cap,
        tracking_api_toolset,
        policy_auditor_tool,
    ],
)

"""Kestrel Couriers internal Claims & Customs MCP server for Cloud Run.

Exposes three proprietary internal API tools over stateless Streamable HTTP
(`/mcp`) using FastMCP 4.x (`stateless_http=True`), so Cloud Run can scale
horizontally across replicas without in-memory MCP session affinity failures.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Literal

from fastmcp import FastMCP
import uvicorn

logging.basicConfig(
    format="[%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("kestrel_claims_mcp")

TRACKING_RE = re.compile(r"^KC-[0-9]{5}$")
HubCode = Literal["BOS-HUB", "ORD-HUB", "DEN-HUB", "JFK-HUB"]
PriorityTier = Literal["next_flight", "same_day_ground"]
ServiceTier = Literal["express", "standard", "priority_air"]

# Synthetic Kestrel Couriers internal Claims & Customs API fixtures.
CUSTOMS_RECORDS: dict[str, dict[str, object]] = {
    "KC-88412": {
        "tracking_id": "KC-88412",
        "origin": "YUL-INTL",
        "customs_hub": "ORD-HUB",
        "status": "CLEARED",
        "duty_usd": 42.50,
        "hold_reason": None,
        "broker_code": "KST-BRK-04",
        "eligible_for_expedite": True,
        "carrier_fault_delay": True,
    },
    "KC-90215": {
        "tracking_id": "KC-90215",
        "origin": "LHR-INTL",
        "customs_hub": "JFK-HUB",
        "status": "HOLD_DOCS",
        "duty_usd": 118.00,
        "hold_reason": "Missing commercial invoice HS tariff code",
        "broker_code": "KST-BRK-11",
        "eligible_for_expedite": False,
        "carrier_fault_delay": False,
    },
    "KC-77304": {
        "tracking_id": "KC-77304",
        "origin": "FRA-INTL",
        "customs_hub": "BOS-HUB",
        "status": "CLEARED",
        "duty_usd": 19.00,
        "hold_reason": None,
        "broker_code": "KST-BRK-02",
        "eligible_for_expedite": True,
        "carrier_fault_delay": True,
    },
}

HUB_BASE_FEE_USD: dict[str, float] = {
    "BOS-HUB": 38.0,
    "ORD-HUB": 45.0,
    "DEN-HUB": 52.0,
    "JFK-HUB": 41.0,
}

DELAY_THRESHOLD_HOURS: dict[str, float] = {
    "priority_air": 6.0,
    "express": 12.0,
    "standard": 24.0,
}

AUTO_APPROVE_LIMIT_USD = 150.0


def _validate_tracking_id(tracking_id: str) -> str:
    """Reject malformed tracking IDs before calling downstream internal APIs."""
    cleaned = tracking_id.strip().upper()
    if not TRACKING_RE.match(cleaned):
        raise ValueError(
            "tracking_id must match KC-NNNNN (five digits), "
            f"got {tracking_id!r}"
        )
    return cleaned


def _internal_api_mode() -> str:
    """Report whether downstream secret token was injected via Secret Manager."""
    token = os.environ.get("KESTREL_INTERNAL_API_TOKEN", "").strip()
    return "secret-manager-bound" if token else "lab-sandbox-fixture"


def lookup_customs_clearance(tracking_id: str) -> dict[str, object]:
    """Core logic for Kestrel's internal customs clearance lookup."""
    tid = _validate_tracking_id(tracking_id)
    record = CUSTOMS_RECORDS.get(tid)
    if record is None:
        return {
            "found": False,
            "tracking_id": tid,
            "status": "NOT_FOUND",
            "api_mode": _internal_api_mode(),
        }
    return {
        "found": True,
        **record,
        "api_mode": _internal_api_mode(),
    }


def calculate_expedited_reroute(
    tracking_id: str,
    destination_hub: HubCode,
    priority_tier: PriorityTier = "next_flight",
) -> dict[str, object]:
    """Core logic for Kestrel's proprietary expedited reroute pricing engine."""
    tid = _validate_tracking_id(tracking_id)
    if destination_hub not in HUB_BASE_FEE_USD:
        raise ValueError(f"Unsupported destination_hub: {destination_hub!r}")
    if priority_tier not in ("next_flight", "same_day_ground"):
        raise ValueError(f"Unsupported priority_tier: {priority_tier!r}")

    record = CUSTOMS_RECORDS.get(tid)
    if record is None:
        return {
            "tracking_id": tid,
            "approved": False,
            "reason": "Parcel not found in Kestrel internal customs registry",
        }
    if not record["eligible_for_expedite"]:
        return {
            "tracking_id": tid,
            "approved": False,
            "destination_hub": destination_hub,
            "customs_status": record["status"],
            "reason": f"Blocked by customs hold: {record['hold_reason']}",
        }

    base_fee = HUB_BASE_FEE_USD[destination_hub]
    multiplier = 1.5 if priority_tier == "next_flight" else 1.0
    eta_hours = 4 if priority_tier == "next_flight" else 9
    raw_fee = round(base_fee * multiplier, 2)
    # Carrier-fault delays automatically waive 50% of the expedite surcharge.
    sla_discount = round(raw_fee * 0.5, 2) if record["carrier_fault_delay"] else 0.0
    final_fee = round(raw_fee - sla_discount, 2)
    return {
        "tracking_id": tid,
        "approved": True,
        "from_hub": record["customs_hub"],
        "destination_hub": destination_hub,
        "priority_tier": priority_tier,
        "eta_hours": eta_hours,
        "base_fee_usd": raw_fee,
        "sla_waiver_usd": sla_discount,
        "total_quote_usd": final_fee,
        "api_mode": _internal_api_mode(),
    }


def evaluate_refund_policy(
    tracking_id: str,
    delay_hours: float,
    claim_amount_usd: float,
    service_tier: ServiceTier = "express",
) -> dict[str, object]:
    """Core logic for Kestrel's proprietary refund eligibility and payout rules."""
    tid = _validate_tracking_id(tracking_id)
    if not (0.0 <= delay_hours <= 720.0):
        raise ValueError("delay_hours must be between 0 and 720")
    if not (0.0 < claim_amount_usd <= 5000.0):
        raise ValueError("claim_amount_usd must be between 0 and 5000")
    if service_tier not in DELAY_THRESHOLD_HOURS:
        raise ValueError(f"Unsupported service_tier: {service_tier!r}")

    record = CUSTOMS_RECORDS.get(tid)
    if record is None:
        return {
            "tracking_id": tid,
            "eligible": False,
            "decision": "DENY_UNKNOWN_PARCEL",
            "payout_usd": 0.0,
        }
    if record["status"] != "CLEARED":
        return {
            "tracking_id": tid,
            "eligible": False,
            "decision": "DENY_CUSTOMS_HOLD_EXCLUSION",
            "policy_code": "KST-REF-402",
            "payout_usd": 0.0,
            "reason": "Refunds exclude customer-documentation customs holds",
        }

    threshold = DELAY_THRESHOLD_HOURS[service_tier]
    if delay_hours < threshold:
        return {
            "tracking_id": tid,
            "eligible": False,
            "decision": "DENY_BELOW_SLA_THRESHOLD",
            "policy_code": "KST-REF-104",
            "threshold_hours": threshold,
            "payout_usd": 0.0,
        }

    payout = round(min(claim_amount_usd, 250.0), 2)
    needs_supervisor = payout > AUTO_APPROVE_LIMIT_USD
    return {
        "tracking_id": tid,
        "eligible": True,
        "decision": (
            "ESCALATE_SUPERVISOR" if needs_supervisor else "AUTO_APPROVE"
        ),
        "policy_code": "KST-REF-200" if not needs_supervisor else "KST-REF-202",
        "service_tier": service_tier,
        "threshold_hours": threshold,
        "delay_hours": delay_hours,
        "payout_usd": payout,
        "auto_approve_cap_usd": AUTO_APPROVE_LIMIT_USD,
        "api_mode": _internal_api_mode(),
    }


mcp = FastMCP(
    name="kestrel-claims-customs-mcp",
    instructions=(
        "Kestrel Couriers internal Claims & Customs MCP server. "
        "All tracking IDs must match KC-NNNNN."
    ),
    strict_input_validation=True,
)


@mcp.tool()
def get_customs_clearance(tracking_id: str) -> dict[str, object]:
    """Return customs clearance status, duty, and hold reason for a parcel."""
    logger.info("Tool call: get_customs_clearance tracking_id=%s", tracking_id)
    return lookup_customs_clearance(tracking_id)


@mcp.tool()
def quote_expedited_reroute(
    tracking_id: str,
    destination_hub: HubCode,
    priority_tier: PriorityTier = "next_flight",
) -> dict[str, object]:
    """Quote an expedited hub reroute with Kestrel SLA waiver rules."""
    logger.info(
        "Tool call: quote_expedited_reroute tracking_id=%s hub=%s tier=%s",
        tracking_id,
        destination_hub,
        priority_tier,
    )
    return calculate_expedited_reroute(
        tracking_id=tracking_id,
        destination_hub=destination_hub,
        priority_tier=priority_tier,
    )


@mcp.tool()
def validate_refund_policy(
    tracking_id: str,
    delay_hours: float,
    claim_amount_usd: float,
    service_tier: ServiceTier = "express",
) -> dict[str, object]:
    """Evaluate Kestrel refund eligibility, SLA threshold, and payout cap."""
    logger.info(
        "Tool call: validate_refund_policy tracking_id=%s delay=%s claim=%s",
        tracking_id,
        delay_hours,
        claim_amount_usd,
    )
    return evaluate_refund_policy(
        tracking_id=tracking_id,
        delay_hours=delay_hours,
        claim_amount_usd=claim_amount_usd,
        service_tier=service_tier,
    )


def create_app():
    """Build stateless Streamable HTTP ASGI app mounted at `/mcp`."""
    return mcp.http_app(
        path="/mcp",
        transport="streamable-http",
        stateless_http=True,
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    logger.info(
        "Starting Kestrel Claims MCP server on 0.0.0.0:%d/mcp (stateless_http=True)",
        port,
    )
    uvicorn.run(create_app(), host="0.0.0.0", port=port, log_level="info")

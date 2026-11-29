"""Kestrel Dispatch HITL tools & ADK 2.15.1 resumable workflow helpers.

Demonstrates Exam Section 5.2 human-in-the-loop controls in google-adk
2.15.1 at $0.00/hr idle cost:
  1. lookup_parcel: read-only (require_confirmation=False, zero fatigue)
  2. issue_delay_credit: conditional predicate (> $50 pauses for approval)
  3. cancel_priority_shipment: unconditional gate + custom ToolContext
     request_confirmation(hint=..., payload=...) audit metadata capture
  4. ADK 2.0 google.adk.workflow @node generator yielding RequestInput
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

try:
    from google.adk import Agent, Workflow
    from google.adk.apps.app import App, ResumabilityConfig
    from google.adk.events import RequestInput
    from google.adk.tools import FunctionTool, ToolContext
    from google.adk.tools.tool_confirmation import ToolConfirmation
    from google.adk.workflow import START, node
    from pydantic import BaseModel

    HAS_ADK = True
except ImportError:  # pragma: no cover - stdlib fallback
    Agent = Any  # type: ignore[assignment,misc]
    App = Any  # type: ignore[assignment,misc]
    BaseModel = object  # type: ignore[assignment,misc]
    FunctionTool = Any  # type: ignore[assignment,misc]
    RequestInput = Any  # type: ignore[assignment,misc]
    ResumabilityConfig = Any  # type: ignore[assignment,misc]
    START = "START"
    ToolConfirmation = Any  # type: ignore[assignment,misc]
    ToolContext = Any  # type: ignore[assignment,misc]
    Workflow = Any  # type: ignore[assignment,misc]
    node = None  # type: ignore[assignment]
    HAS_ADK = False


AUTO_APPROVE_LIMIT_USD = 50.0

PARCEL_CATALOG: dict[str, dict[str, Any]] = {
    "KC-90412": {
        "parcel_id": "KC-90412",
        "tier": "priority",
        "status": "DELAYED_WEATHER",
        "delay_hours": 4.5,
        "declared_value_usd": 420.0,
    },
    "KC-90488": {
        "parcel_id": "KC-90488",
        "tier": "standard",
        "status": "DELAYED_SORT",
        "delay_hours": 2.0,
        "declared_value_usd": 95.0,
    },
    "KC-90510": {
        "parcel_id": "KC-90510",
        "tier": "priority_intl",
        "status": "CUSTOMS_HOLD",
        "delay_hours": 6.0,
        "declared_value_usd": 680.0,
    },
}


@dataclass
class BillingAuditLedger:
    """In-memory side-effect ledger proving zero writes on rejection."""

    credits: list[dict[str, Any]] = field(default_factory=list)
    cancellations: list[dict[str, Any]] = field(default_factory=list)
    rejections: list[dict[str, Any]] = field(default_factory=list)
    _seen_keys: dict[str, dict[str, Any]] = field(default_factory=dict)

    def reset(self) -> None:
        self.credits.clear()
        self.cancellations.clear()
        self.rejections.clear()
        self._seen_keys.clear()

    def record_credit(
        self,
        parcel_id: str,
        amount_usd: float,
        reason: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if idempotency_key in self._seen_keys:
            existing = dict(self._seen_keys[idempotency_key])
            existing["replayed"] = True
            return existing
        entry = {
            "status": "EXECUTED",
            "parcel_id": parcel_id,
            "amount_usd": round(float(amount_usd), 2),
            "reason": reason,
            "idempotency_key": idempotency_key,
            "replayed": False,
        }
        self.credits.append(entry)
        self._seen_keys[idempotency_key] = entry
        return entry

    def record_cancellation(
        self,
        parcel_id: str,
        reason: str,
        approver: str,
        ticket_id: str,
    ) -> dict[str, Any]:
        entry = {
            "status": "CANCELLED",
            "parcel_id": parcel_id,
            "reason": reason,
            "approver": approver,
            "ticket_id": ticket_id,
            "side_effect": True,
        }
        self.cancellations.append(entry)
        return entry

    def record_rejection(self, action: str, parcel_id: str) -> None:
        self.rejections.append({"action": action, "parcel_id": parcel_id})


LEDGER = BillingAuditLedger()


def lookup_parcel(parcel_id: str) -> dict[str, Any]:
    """Read-only parcel status lookup (never requires confirmation)."""
    record = PARCEL_CATALOG.get(parcel_id)
    if not record:
        return {"status": "NOT_FOUND", "parcel_id": parcel_id}
    return {"status": "OK", "parcel": dict(record)}


def needs_manager_approval(
    parcel_id: str,
    amount_usd: float,
    reason: str,
) -> bool:
    """Dynamic predicate: require confirmation only above $50 USD."""
    _ = (parcel_id, reason)
    return float(amount_usd) > AUTO_APPROVE_LIMIT_USD


def issue_delay_credit(
    parcel_id: str,
    amount_usd: float,
    reason: str,
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Issue a delay credit; idempotent for ADK at-least-once resume."""
    key = idempotency_key or f"credit:{parcel_id}:{float(amount_usd):.2f}"
    return LEDGER.record_credit(parcel_id, float(amount_usd), reason, key)


def cancel_priority_shipment(
    parcel_id: str,
    reason: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Cancel a priority shipment after capturing approver & ticket ID."""
    conf = getattr(tool_context, "tool_confirmation", None)
    if not conf:
        tool_context.request_confirmation(
            hint=(
                f"Approve cancelling priority shipment {parcel_id} "
                f"({reason})? Supply approver and ticket_id."
            ),
            payload={"approver": "", "ticket_id": ""},
        )
        return {
            "status": "PENDING_APPROVAL",
            "parcel_id": parcel_id,
            "side_effect": False,
        }

    if not conf.confirmed:
        LEDGER.record_rejection("cancel_priority_shipment", parcel_id)
        return {
            "status": "REJECTED",
            "parcel_id": parcel_id,
            "side_effect": False,
        }

    payload = conf.payload if isinstance(conf.payload, dict) else {}
    approver = str(payload.get("approver", "")).strip()
    ticket_id = str(payload.get("ticket_id", "")).strip()
    if not approver or not ticket_id:
        LEDGER.record_rejection("cancel_priority_shipment", parcel_id)
        return {
            "status": "REJECTED_MISSING_AUDIT_FIELDS",
            "parcel_id": parcel_id,
            "side_effect": False,
        }
    return LEDGER.record_cancellation(
        parcel_id, reason, approver, ticket_id
    )


def build_hitl_tools(*, use_custom_cancel_payload: bool = False) -> list:
    """Build real ADK 2.15.1 FunctionTool objects for Kestrel Dispatch."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required")
    lookup_tool = FunctionTool(lookup_parcel, require_confirmation=False)
    credit_tool = FunctionTool(
        issue_delay_credit,
        require_confirmation=needs_manager_approval,
    )
    # require_confirmation=True enforces unconditional framework gate;
    # require_confirmation=False lets cancel_priority_shipment emit its
    # custom ToolContext.request_confirmation(hint=..., payload=...) on
    # pass 1 before execution. Both paths capture approver & ticket_id.
    cancel_tool = FunctionTool(
        cancel_priority_shipment,
        require_confirmation=not use_custom_cancel_payload,
    )
    return [lookup_tool, credit_tool, cancel_tool]


def build_kestrel_hitl_app(
    model: Any = "gemini-3.8-flash",
    *,
    use_custom_cancel_payload: bool = False,
) -> App:
    """Create a resumable ADK 2.15.1 App with tiered HITL controls."""
    if not HAS_ADK:
        raise RuntimeError("google-adk==2.15.1 is required")
    agent = Agent(
        name="kestrel_dispatch_hitl",
        model=model,
        instruction=(
            "You are Kestrel Dispatch. Use lookup_parcel for status "
            "reads, issue_delay_credit for delay credits, and "
            "cancel_priority_shipment only for confirmed cancellations."
        ),
        tools=build_hitl_tools(
            use_custom_cancel_payload=use_custom_cancel_payload
        ),
    )
    return App(
        name="kestrel_hitl_app",
        root_agent=agent,
        resumability_config=ResumabilityConfig(is_resumable=True),
    )


class CustomsOverrideDecision(BaseModel):
    """Typed broker decision validated on ADK RequestInput resume."""

    approved: bool
    broker_id: str
    ticket_id: str


def _extract_parcel_id(node_input: Any) -> str:
    """Extract parcel ID string from ADK Content or plain string input."""
    if isinstance(node_input, str):
        return node_input.strip()
    parts = getattr(node_input, "parts", None) or []
    for part in parts:
        text = getattr(part, "text", None)
        if text:
            return str(text).strip()
    return "KC-90510"


def build_customs_override_workflow(
    upstream_counter: dict[str, int] | None = None,
) -> Workflow:
    """Build an ADK 2.15.1 Workflow using @node + RequestInput pause."""
    if not HAS_ADK or node is None:
        raise RuntimeError("google-adk==2.15.1 is required")
    counts = upstream_counter if upstream_counter is not None else {}

    @node(name="prepare_customs_dossier")
    def prepare_customs_dossier(node_input: Any) -> dict[str, Any]:
        parcel_id = _extract_parcel_id(node_input)
        counts["prepare_customs_dossier"] = (
            counts.get("prepare_customs_dossier", 0) + 1
        )
        parcel = PARCEL_CATALOG.get(parcel_id, PARCEL_CATALOG["KC-90510"])
        return {
            "parcel_id": parcel["parcel_id"],
            "status": parcel["status"],
            "declared_value_usd": parcel["declared_value_usd"],
            "risk": "HIGH_VALUE_CUSTOMS_OVERRIDE",
        }

    @node(name="broker_approval_gate")
    def broker_approval_gate(node_input: dict[str, Any]):
        pid = node_input["parcel_id"]
        val = node_input["declared_value_usd"]
        yield RequestInput(
            interrupt_id=f"customs_{pid}",
            message=f"Customs override {pid} (${val:.0f}). Approve?",
            payload=node_input,
            response_schema=CustomsOverrideDecision,
        )

    @node(name="finalize_customs_release")
    def finalize_customs_release(
        node_input: CustomsOverrideDecision,
    ) -> dict[str, Any]:
        if not node_input.approved:
            return {
                "outcome": "HELD_NO_RELEASE",
                "broker_id": node_input.broker_id,
                "ticket_id": node_input.ticket_id,
                "side_effect": False,
            }
        return {
            "outcome": "RELEASED",
            "broker_id": node_input.broker_id,
            "ticket_id": node_input.ticket_id,
            "side_effect": True,
        }

    return Workflow(
        name="kestrel_customs_override",
        edges=[
            (
                START,
                prepare_customs_dossier,
                broker_approval_gate,
                finalize_customs_release,
            )
        ],
    )

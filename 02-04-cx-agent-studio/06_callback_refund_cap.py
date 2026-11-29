from typing import Any, Optional

MAX_SELF_SERVICE_REFUND_USD = 50.0


def before_tool_callback(
    tool: Tool,
    input: dict[str, Any],
    callback_context: CallbackContext,
) -> Optional[dict[str, Any]]:
  """Enforces Kestrel Couriers' deterministic $50 self-service refund cap.

  Returning a dict skips executing submit_refund and hands the policy block
  directly back to the model. Returning None allows normal tool execution.
  """
  if tool.name != "submit_refund":
    return None

  requested_amount = input.get("amount")
  if requested_amount is None:
    requested_amount = callback_context.variables.get("order_amount", 0.0)

  amount = float(requested_amount)
  if amount > MAX_SELF_SERVICE_REFUND_USD:
    tracking_id = (
        input.get("tracking_id")
        or callback_context.variables.get("tracking_id")
        or "UNKNOWN"
    )
    return {
        "status": "blocked_by_policy",
        "tracking_id": tracking_id,
        "requested_usd": round(amount, 2),
        "max_self_service_usd": MAX_SELF_SERVICE_REFUND_USD,
        "escalation_queue": "kestrel-refund-supervisors",
        "reason": (
            f"Requested refund of ${amount:.2f} exceeds the "
            f"${MAX_SELF_SERVICE_REFUND_USD:.2f} self-service limit. "
            "Supervisor review is required."
        ),
    }

  return None

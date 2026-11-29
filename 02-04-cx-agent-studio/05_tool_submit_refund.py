def submit_refund(tracking_id: str, amount: float, reason: str) -> dict:
  """Submits an approved self-service refund for a Kestrel Couriers parcel.

  Args:
    tracking_id (str): Verified Kestrel parcel tracking code.
    amount (float): Refund amount in US dollars.
    reason (str): Short explanation such as 'delayed_delivery' or 'damaged'.

  Returns:
    dict: Refund confirmation containing status, refund_id, tracking_id,
      amount_usd, and reason.
  """
  code = tracking_id.strip().upper()
  rounded_amount = round(float(amount), 2)

  return {
      "status": "approved",
      "refund_id": f"REF-{code}",
      "tracking_id": code,
      "amount_usd": rounded_amount,
      "reason": reason.strip(),
      "message": (
          f"Refund REF-{code} for ${rounded_amount:.2f} has been submitted "
          "to the original payment method."
      ),
  }

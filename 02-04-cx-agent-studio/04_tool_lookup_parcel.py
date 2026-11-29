def lookup_parcel(tracking_id: str) -> dict:
  """Looks up a Kestrel Couriers parcel by tracking ID and updates session state.

  Args:
    tracking_id (str): The Kestrel tracking code, such as 'KSL-1042'.

  Returns:
    dict: Shipment details including status, hub, order_amount_usd,
      refund_eligible, and note, or an error dict when not found.
  """
  code = tracking_id.strip().upper()

  parcels = {
      "KSL-1042": {
          "status": "delayed",
          "hub": "Denver Regional Hub",
          "order_amount_usd": 38.50,
          "refund_eligible": True,
          "note": "Weather hold: 48 hours past guaranteed delivery window.",
      },
      "KSL-2088": {
          "status": "damaged_in_transit",
          "hub": "Chicago Sorting Facility",
          "order_amount_usd": 125.00,
          "refund_eligible": True,
          "note": "Outer carton crushed during sorting; contents inspected.",
      },
      "KSL-3099": {
          "status": "delivered",
          "hub": "Austin Local Depot",
          "order_amount_usd": 22.00,
          "refund_eligible": False,
          "note": "Delivered on time and signed at front desk.",
      },
  }

  record = parcels.get(code)
  if not record:
    return {
        "status": "not_found",
        "tracking_id": code,
        "error_message": f"No Kestrel parcel found for tracking ID '{code}'.",
    }

  # Persist verified parcel metadata to CX Agent Studio session variables.
  context.state["tracking_id"] = code
  context.state["order_amount"] = record["order_amount_usd"]

  return {
      "tracking_id": code,
      **record,
  }

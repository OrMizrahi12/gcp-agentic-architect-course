"""Kestrel Couriers: Dispatch multi-agent support desk (local walkthrough)."""
import re
from dataclasses import dataclass

# 1. MODEL CONFIG: fast Flash-Lite for routing, reasoning tier for policy
MODELS = {
    "router":   {"name": "gemini-3.5-flash-lite", "thinking": "MINIMAL",
                 "ms": 110, "cost": 0.0001, "tokens": 210},
    "tracking": {"name": "gemini-3.5-flash-lite", "thinking": "MINIMAL",
                 "ms": 140, "cost": 0.0001, "tokens": 310},
    "refund":   {"name": "gemini-4-carbon",       "thinking": "HIGH",
                 "ms": 640, "cost": 0.0028, "tokens": 900},
}

# 2. INSTRUCTIONS: clear role boundaries and guardrail rules
INSTRUCTIONS = {
    "coordinator": "Route parcel lookups to tracking_agent and refunds to "
                   "refund_agent. Never invent status events or approvals.",
    "tracking":    "Call lookup_parcel before replying. Honor memory prefs.",
    "refund":      "Call check_refund_eligibility first. Never auto-approve "
                   "refunds above the $50.00 cap; queue supervisor approval.",
}

# 3. TOOLS: deterministic lookups and hard policy checks in code
AUTO_REFUND_CAP = 50.00
PARCELS = {
    "KST-9042": {"status": "delayed_in_transit", "hub": "Denver",
                 "delay_hours": 38, "eta": "tomorrow 14:00"},
}
ORDERS = {"ORD-7741": {"tracking_id": "KST-9042", "amount": 68.00}}

def lookup_parcel(tracking_id: str) -> dict:
    return PARCELS.get(tracking_id, {"status": "not_found"})

def check_refund_eligibility(order_id: str) -> dict:
    order = ORDERS[order_id]
    eligible = PARCELS[order["tracking_id"]]["delay_hours"] > 24
    auto_ok = eligible and order["amount"] <= AUTO_REFUND_CAP
    action = "AUTO_REFUND" if auto_ok else "ROUTE_TO_HUMAN_APPROVAL"
    return {"order_id": order_id, "eligible": eligible,
            "amount": order["amount"], "cap": AUTO_REFUND_CAP,
            "auto_approve": auto_ok, "action": action}

# 4. MEMORY: cross-session customer profile + per-turn session state
CUSTOMER_MEMORY = {
    "cust-4082": {"name": "Maya Chen", "pref": "SMS updates only",
                  "note": "Prior parcel late in Oct"},
}

# 5. ORCHESTRATION: coordinator delegates across specialist sub-agents
@dataclass
class AgentSpec:
    name: str
    model_tier: str
    instruction: str
    tools: list[str]

AGENTS = {
    "coordinator": AgentSpec("dispatch_coordinator", "router",
                             INSTRUCTIONS["coordinator"], []),
    "tracking":    AgentSpec("tracking_agent", "tracking",
                             INSTRUCTIONS["tracking"], ["lookup_parcel"]),
    "refund":      AgentSpec("refund_agent", "refund",
                             INSTRUCTIONS["refund"],
                             ["check_refund_eligibility"]),
}

def run_dispatch(customer_id: str, session_id: str, request: str) -> dict:
    profile = CUSTOMER_MEMORY[customer_id]
    session_state = {"session_id": session_id, "customer_id": customer_id}
    track_m = re.search(r"KST-\d+", request)
    order_m = re.search(r"ORD-\d+", request)
    plan = ([("tracking", track_m.group(0))] if track_m else []) + (
        [("refund", order_m.group(0))] if order_m else []
    )

    m_route = MODELS[AGENTS["coordinator"].model_tier]
    total_ms = m_route["ms"]
    total_tok = m_route["tokens"]
    total_cost = m_route["cost"]

    print("=== Kestrel Couriers :: Dispatch Multi-Agent Support Desk ===")
    print(
        f"Session  : {session_id} | Customer: {customer_id} "
        f"({profile['name']})"
    )
    print(f"Memory   : pref={profile['pref']!r} | note={profile['note']!r}")
    print(f"Request  : {request!r}\n")

    step_names = [s for s, _ in plan]
    coord = AGENTS["coordinator"].name
    print(f"[1/5 ORCHESTRATION] {coord} -> plan: {step_names}")
    print(
        f"     model={m_route['name']} | latency={m_route['ms']}ms "
        f"| est_cost=${m_route['cost']:.4f}\n"
    )

    parcel, policy = None, None
    for agent_key, target_id in plan:
        spec = AGENTS[agent_key]
        m = MODELS[spec.model_tier]
        total_ms += m["ms"]
        total_tok += m["tokens"]
        total_cost += m["cost"]
        if agent_key == "tracking":
            parcel = lookup_parcel(target_id)
            session_state["parcel"] = parcel
            print(
                f"[2/5 TRACKING]      {spec.name} -> "
                f"lookup_parcel({target_id!r})"
            )
            print(
                f"     result: status={parcel['status']} "
                f"| hub={parcel['hub']} | delay={parcel['delay_hours']}h"
            )
            print(
                f"     model={m['name']} | latency={m['ms']}ms "
                f"| est_cost=${m['cost']:.4f}\n"
            )
        elif agent_key == "refund":
            policy = check_refund_eligibility(target_id)
            session_state["refund_decision"] = policy["action"]
            print(
                f"[3/5 REFUND]        {spec.name} -> "
                f"check_refund_eligibility({target_id!r})"
            )
            print(
                f"     policy: eligible={policy['eligible']} | "
                f"amount=${policy['amount']:.2f} | cap=${policy['cap']:.2f}"
            )
            print(
                f"     guardrail: auto_approve={policy['auto_approve']} "
                f"-> {policy['action']}"
            )
            print(
                f"     model={m['name']} ({m['thinking']}) | "
                f"latency={m['ms']}ms | est_cost=${m['cost']:.4f}\n"
            )

    print(
        f"[4/5 MEMORY]        session.state saved | pref: {profile['pref']}\n"
    )
    print(
        f"[5/5 FINAL REPLY]   (total={total_ms}ms | tokens={total_tok:,} "
        f"| est_cost=${total_cost:.4f})"
    )
    if parcel:
        tid = track_m.group(0)
        print(
            f'     "Parcel {tid} is delayed {parcel["delay_hours"]}h '
            f'at {parcel["hub"]} (ETA {parcel["eta"]}).'
        )
    if policy:
        print(
            f'      Order {policy["order_id"]} (${policy["amount"]:.2f}) '
            "qualifies for a delay refund and is"
        )
        print(
            f'      queued for supervisor approval above our '
            f'${policy["cap"]:.0f} cap.'
        )
    print('      We will send updates by SMS as you prefer."')
    return {"session_state": session_state, "total_ms": total_ms,
            "total_tokens": total_tok, "total_cost": round(total_cost, 4)}


if __name__ == "__main__":
    run_dispatch(
        customer_id="cust-4082",
        session_id="sess-8812",
        request="Where is parcel KST-9042, and can I refund order ORD-7741?",
    )

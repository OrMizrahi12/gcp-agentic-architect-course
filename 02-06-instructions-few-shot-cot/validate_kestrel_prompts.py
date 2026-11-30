#!/usr/bin/env python3
"""Zero-dependency validator & deterministic decision simulator for Lesson 2.6 Kestrel prompt assets.

Validates:
  - 01_global_instructions.txt      (Global instructions: brand identity, anti-fabrication, no tool refs)
  - 02_structured_agent_instructions.txt (XML structure, {@AGENT: ...} refs, taskflow & fallback)
  - 03_few_shot_examples.txt        (Inline <examples>, tool_code/tool_outputs, bounded count, synthetic IDs)
  - 04_cot_planning_instructions.txt (4-step CoT ordering, {@TOOL: ...} refs, Jinja modality block, examples)
"""
from __future__ import annotations

import pathlib
import re
import sys
from dataclasses import dataclass, field


REQUIRED_XML_TAGS_ROUTER = (
    "role",
    "persona",
    "primary_goal",
    "constraints",
    "taskflow",
    "subtask",
    "step",
    "trigger",
    "action",
)

REQUIRED_XML_TAGS_COT = REQUIRED_XML_TAGS_ROUTER + ("examples",)

LIVE_SIMULATOR_IDS = {"KSL-3099", "KSL-1042", "KSL-2088", "KSL-9999"}
MAX_RECOMMENDED_FEW_SHOT = 5
SELF_SERVICE_REFUND_CAP_USD = 50.0


@dataclass
class ValidationReport:
    name: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check_balanced_xml_tags(text: str, tags: tuple[str, ...]) -> list[str]:
    """Verify every required CX Agent Studio XML tag opens and closes in matching counts."""
    errs: list[str] = []
    for tag in tags:
        opens = len(re.findall(rf"<{tag}(?:\s+[^>]*)?>", text))
        closes = len(re.findall(rf"</{tag}>", text))
        if opens == 0:
            errs.append(f"Missing required <{tag}> block")
        elif opens != closes:
            errs.append(f"Unbalanced <{tag}> tags: {opens} open vs {closes} close")
    return errs


def validate_global_instructions(text: str) -> ValidationReport:
    rep = ValidationReport("01_global_instructions.txt")
    rep.errors.extend(check_balanced_xml_tags(text, ("brand_identity", "global_rules")))
    for var in ("{tracking_id}", "{order_amount}"):
        if var not in text:
            rep.errors.append(f"Missing shared session variable {var}")
    if "{@TOOL:" in text:
        rep.errors.append("Global instructions must not reference {@TOOL: ...} directly (set tools on agent nodes)")
    if "never fabricate" not in text.lower():
        rep.errors.append("Missing anti-fabrication rule in <global_rules>")
    if "50.00" not in text:
        rep.errors.append("Missing $50.00 self-service limit rule in <global_rules>")
    if "language" not in text.lower():
        rep.errors.append("Missing customer language auto-reply guidance")
    return rep


def validate_router_instructions(text: str) -> ValidationReport:
    rep = ValidationReport("02_structured_agent_instructions.txt")
    rep.errors.extend(check_balanced_xml_tags(text, REQUIRED_XML_TAGS_ROUTER))
    for ref in ("{tracking_id}", "{order_amount}", "{@AGENT: Parcel Tracker}", "{@AGENT: Refund Specialist}"):
        if ref not in text:
            rep.errors.append(f"Missing required reference tag: {ref}")
    if "clarif" not in text.lower() or "escalat" not in text.lower():
        rep.errors.append("Router taskflow must include clarification and escalation fallbacks")
    return rep


def validate_few_shot_examples(text: str, name: str = "03_few_shot_examples.txt") -> ValidationReport:
    rep = ValidationReport(name)
    rep.errors.extend(check_balanced_xml_tags(text, ("examples",)))
    begins = re.findall(r"\bBegin example\b", text)
    ends = re.findall(r"\bEnd example\b", text)
    if not begins or len(begins) != len(ends):
        rep.errors.append(f"Mismatched Begin/End example markers ({len(begins)} vs {len(ends)})")
    if len(begins) > MAX_RECOMMENDED_FEW_SHOT:
        rep.errors.append(
            f"Too many inline few-shot examples ({len(begins)} > {MAX_RECOMMENDED_FEW_SHOT}): "
            "keep inline examples sparse to avoid context bloat and overfitting"
        )
    for marker in ("[user]", "[model]", "```tool_code", "```tool_outputs"):
        if marker not in text:
            rep.errors.append(f"Missing inline example syntax marker: {marker}")
    examples_block = re.search(r"<examples>(.*?)</examples>", text, re.S)
    if examples_block:
        ids_in_examples = set(re.findall(r"\bKSL-\d{4}\b", examples_block.group(1)))
        overlap = sorted(ids_in_examples & LIVE_SIMULATOR_IDS)
        if overlap:
            rep.errors.append(f"Inline examples should use synthetic IDs distinct from live test IDs: {overlap}")
        if not ids_in_examples:
            rep.errors.append("No synthetic KSL-XXXX tracking IDs found in <examples>")
    return rep


def validate_cot_instructions(text: str) -> ValidationReport:
    rep = ValidationReport("04_cot_planning_instructions.txt")
    rep.errors.extend(check_balanced_xml_tags(text, REQUIRED_XML_TAGS_COT))
    for ref in ("{tracking_id}", "{order_amount}", "{@TOOL: lookup_parcel}", "{@TOOL: submit_refund}"):
        if ref not in text:
            rep.errors.append(f"Missing required reference tag: {ref}")

    # Verify strict 4-step CoT ordering: tracking -> eligibility -> $50 cap -> summarize LAST
    step_names = re.findall(r'<step\s+name="([^"]+)">', text)
    if len(step_names) < 4:
        rep.errors.append(f"Expected 4 CoT planning steps in <taskflow>, found {len(step_names)}")
    else:
        lower_steps = [s.lower() for s in step_names]
        idx_track = next((i for i, s in enumerate(lower_steps) if "tracking" in s), -1)
        idx_elig = next((i for i, s in enumerate(lower_steps) if "delay" in s or "eligib" in s), -1)
        idx_cap = next((i for i, s in enumerate(lower_steps) if "50" in s or "cap" in s), -1)
        idx_sum = next((i for i, s in enumerate(lower_steps) if "summar" in s), -1)
        if min(idx_track, idx_elig, idx_cap, idx_sum) < 0:
            rep.errors.append(f"Missing required CoT step stage in {step_names}")
        elif not (idx_track < idx_elig < idx_cap < idx_sum):
            rep.errors.append(
                f"Incorrect CoT ordering (reasoning must precede final summary): {step_names}"
            )

    # Verify Jinja modality conditional block
    if "{% if _session.modality == 'TEXT' %}" not in text:
        rep.errors.append("Missing Jinja TEXT modality conditional block")
    if "{% else %}" not in text or "{% endif %}" not in text:
        rep.errors.append("Incomplete Jinja conditional block (missing {% else %} or {% endif %})")

    ex_rep = validate_few_shot_examples(text, name="04_cot_planning_instructions.txt (<examples>)")
    rep.errors.extend(ex_rep.errors)
    return rep


# Deterministic reference model of the 4-step CoT verification & formatting logic
PARCEL_DB: dict[str, dict[str, object]] = {
    "KSL-1042": {
        "tracking_id": "KSL-1042",
        "status": "delayed",
        "hub": "Denver Regional Hub",
        "order_amount_usd": 38.50,
        "refund_eligible": True,
        "note": "48 hours past guaranteed delivery window.",
    },
    "KSL-2088": {
        "tracking_id": "KSL-2088",
        "status": "damaged_in_transit",
        "hub": "Chicago Sorting Facility",
        "order_amount_usd": 125.00,
        "refund_eligible": True,
        "note": "Outer box crushed in transit.",
    },
    "KSL-3099": {
        "tracking_id": "KSL-3099",
        "status": "delivered",
        "hub": "Austin Local Depot",
        "order_amount_usd": 22.00,
        "refund_eligible": False,
        "note": "Delivered on time and signed at front desk.",
    },
}


def evaluate_parcels_cot(tracking_ids: list[str], modality: str = "TEXT") -> dict[str, object]:
    """Simulate Kestrel Refund Specialist's 4-step CoT decision flow deterministically."""
    tool_calls: list[tuple[str, str]] = []
    outcomes: list[dict[str, object]] = []

    # Step 1: Check tracking status for every requested parcel
    records: list[dict[str, object]] = []
    for tid in tracking_ids:
        tool_calls.append(("lookup_parcel", tid))
        rec = PARCEL_DB.get(tid)
        if rec is None:
            records.append({"tracking_id": tid, "status": "not_found"})
        else:
            records.append(dict(rec))

    # Steps 2 & 3: Evaluate eligibility and $50.00 self-service cap per parcel
    for rec in records:
        tid = str(rec["tracking_id"])
        if rec["status"] == "not_found":
            outcomes.append({"tracking_id": tid, "action": "not_found"})
            continue
        eligible = bool(rec["refund_eligible"])
        amount = float(rec["order_amount_usd"])
        if not eligible:
            outcomes.append({"tracking_id": tid, "action": "declined_ineligible", "amount_usd": amount})
        elif amount <= SELF_SERVICE_REFUND_CAP_USD:
            tool_calls.append(("submit_refund", tid))
            outcomes.append({
                "tracking_id": tid,
                "action": "refund_approved",
                "amount_usd": amount,
                "refund_id": f"REF-{tid}",
            })
        else:
            outcomes.append({"tracking_id": tid, "action": "escalated_supervisor", "amount_usd": amount})

    # Step 4: Format reply cleanly for active modality (TEXT vs VOICE)
    lines: list[str] = []
    for o in outcomes:
        tid = o["tracking_id"]
        act = o["action"]
        if act == "not_found":
            lines.append(
                f"- **{tid}**: No shipment record found. Please double-check the tracking code."
                if modality == "TEXT"
                else f"I could not find a shipment record for {tid}. Please double-check the tracking code."
            )
        elif act == "declined_ineligible":
            amt = f"{o['amount_usd']:.2f} USD"
            lines.append(
                f"- **{tid}** (**{amt}**): Delivered on time and not eligible for a refund."
                if modality == "TEXT"
                else f"Parcel {tid} for {amt} was delivered on time and is not eligible for a refund."
            )
        elif act == "refund_approved":
            amt = f"{o['amount_usd']:.2f} USD"
            rid = o["refund_id"]
            lines.append(
                f"- **{tid}** (**{amt}**): Approved under refund ID **{rid}**."
                if modality == "TEXT"
                else f"Parcel {tid} for {amt} was approved under refund ID {rid}."
            )
        else:
            amt = f"{o['amount_usd']:.2f} USD"
            lines.append(
                f"- **{tid}** (**{amt}**): Exceeds the **50.00 USD** limit and requires Kestrel supervisor review."
                if modality == "TEXT"
                else f"Parcel {tid} for {amt} exceeds the 50.00 USD self-service limit and requires Kestrel supervisor review."
            )

    return {
        "modality": modality,
        "tool_calls": tool_calls,
        "outcomes": outcomes,
        "reply": "\n".join(lines) if modality == "TEXT" else " ".join(lines),
    }


def validate_kit_dir(kit_dir: pathlib.Path) -> list[ValidationReport]:
    return [
        validate_global_instructions((kit_dir / "01_global_instructions.txt").read_text(encoding="utf-8")),
        validate_router_instructions((kit_dir / "02_structured_agent_instructions.txt").read_text(encoding="utf-8")),
        validate_few_shot_examples((kit_dir / "03_few_shot_examples.txt").read_text(encoding="utf-8")),
        validate_cot_instructions((kit_dir / "04_cot_planning_instructions.txt").read_text(encoding="utf-8")),
    ]


def main() -> int:
    kit_dir = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent
    reports = validate_kit_dir(kit_dir)
    failed = 0
    for rep in reports:
        status = "PASS" if rep.ok else "FAIL"
        print(f"[{status}] {rep.name}")
        for err in rep.errors:
            print(f"  ERROR: {err}")
        if not rep.ok:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

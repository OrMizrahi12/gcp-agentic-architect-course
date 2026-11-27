#!/usr/bin/env python3
"""Lesson L4.1: Compare live GA Gemini model tiers & thinking levels on Kestrel tasks.

Runs two Kestrel Couriers Dispatch tasks on the same prompts across verified GA
Gemini tiers on Google Cloud Agent Platform (formerly Vertex AI):
  1. triage : Simple parcel-status intent classification + JSON extraction
  2. policy : Tricky 3-clause cold-chain / weather / late-filing refund edge case

Usage:
  # Live Google Cloud Agent Platform benchmark (requires ADC + GOOGLE_CLOUD_PROJECT)
  export GOOGLE_GENAI_USE_ENTERPRISE=True
  export GOOGLE_CLOUD_PROJECT="kestrel-paa-lab"
  export GOOGLE_CLOUD_LOCATION="global"
  python3 compare_models.py

  # Live API validation trap demo (thinking_budget on Gemini 4 + MINIMAL on 3.8 Flash)
  python3 compare_models.py --demo-budget-error

  # Local dry-run (offline formatting & pricing check only; never used in live capture)
  python3 compare_models.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Verified Global PAYG rates per 1M tokens (USD) from cloud.google.com/model-garden/pricing
# Checked live 2026-11-26. Non-global endpoints add a +10% regional premium.
# Output rates apply to BOTH response tokens AND thinking tokens (thoughts_token_count).
MODEL_SPECS: dict[str, dict[str, Any]] = {
    "gemini-3.5-flash-lite": {
        "short": "3.5-flash-lite",
        "tier": "Fast / Lite",
        "in_usd": 0.30,
        "out_usd": 2.50,
        "cached_in_usd": 0.03,
        "std_in_usd": 0.30,
        "std_out_usd": 2.50,
        "thinking_levels": ("MINIMAL", "LOW", "MEDIUM", "HIGH"),
        "default_thinking": "MINIMAL",
        "explicit_cache": True,
        "implicit_discount": 0.90,
        "context_model": "1M in / 65K out",
    },
    "gemini-3.1-flash-lite": {
        "short": "3.1-flash-lite",
        "tier": "Ultra-Lite",
        "in_usd": 0.25,
        "out_usd": 1.50,
        "cached_in_usd": 0.025,
        "std_in_usd": 0.25,
        "std_out_usd": 1.50,
        "thinking_levels": ("MINIMAL", "LOW", "MEDIUM", "HIGH"),
        "default_thinking": "MINIMAL",
        "explicit_cache": True,
        "implicit_discount": 0.90,
        "context_model": "1M in / 65K out",
    },
    "gemini-3.8-flash": {
        "short": "3.8-flash",
        "tier": "Workhorse",
        # Intro 50% promo ($0.75/$3.75) through 2026-12-31; standard $1.50/$7.50 from 2027-01-01
        "in_usd": 0.75,
        "out_usd": 3.75,
        "cached_in_usd": 0.075,
        "std_in_usd": 1.50,
        "std_out_usd": 7.50,
        "thinking_levels": ("LOW", "MEDIUM", "HIGH"),
        "default_thinking": "MEDIUM",
        "explicit_cache": True,
        "implicit_discount": 0.90,
        "context_model": "1M in / 65K out",
    },
    "gemini-4-hydrogen": {
        "short": "4-hydrogen",
        "tier": "Gemini 4 Speed",
        "in_usd": 1.50,
        "out_usd": 7.50,
        "cached_in_usd": 0.075,
        "std_in_usd": 1.50,
        "std_out_usd": 7.50,
        "thinking_levels": ("LOW", "MEDIUM", "HIGH", "XHIGH"),
        "default_thinking": "HIGH",
        "explicit_cache": False,
        "implicit_discount": 0.95,
        "context_model": "1M unified in+out",
    },
    "gemini-4-argon": {
        "short": "4-argon",
        "tier": "Frontier",
        # 50% promo credit ($2.00/$10.00) through 2026-11-30; standard $4.00/$20.00 from 2026-12-01
        "in_usd": 2.00,
        "out_usd": 10.00,
        "cached_in_usd": 0.10,
        "std_in_usd": 4.00,
        "std_out_usd": 20.00,
        "thinking_levels": ("LOW", "MEDIUM", "HIGH"),
        "default_thinking": "MEDIUM",
        "explicit_cache": False,
        "implicit_discount": 0.95,
        "context_model": "1M unified in+out",
    },
    "gemini-4-neon": {
        "short": "4-neon",
        "tier": "Frontier Low-Lat",
        "in_usd": 3.00,
        "out_usd": 15.00,
        "cached_in_usd": 0.15,
        "std_in_usd": 3.00,
        "std_out_usd": 15.00,
        "thinking_levels": ("LOW", "MEDIUM", "HIGH", "XHIGH"),
        "default_thinking": "HIGH",
        "explicit_cache": False,
        "implicit_discount": 0.95,
        "context_model": "1M unified in+out",
    },
}

TRIAGE_PROMPT = """You are Kestrel Dispatch triage. Return ONLY valid JSON with keys:
- intent: one of "track_parcel", "refund_claim", "address_change", "other"
- tracking_id: string or null
- hub: string or null
- needs_refund_review: boolean

Customer message:
"Hi, parcel KC-88412 was supposed to arrive Tuesday in Denver and tracking still
says In Transit at Hub 4. Can you tell me where it is?"
"""

POLICY_PROMPT = """You are Kestrel Dispatch refund adjudicator. Apply ALL clauses strictly
and return ONLY valid JSON with keys:
- eligible: boolean
- refund_usd: number (exact dollar amount, rounded to 2 decimals)
- reason_code: string

Kestrel Couriers SLA & Refund Clauses:
1. Same-Day Cold-Chain SLA guarantees delivery within 6 hours. For an eligible
   carrier-fault breach filed within 24 hours of delivery, refund 100% of base
   shipping PLUS declared contents value up to a $250.00 cap.
2. Weather Exclusion: Severe weather delays waive all refunds, EXCEPT when
   carrier telemetry shows a cold-chain hold failure exceeding 60 minutes during
   the delay (which restores carrier-fault eligibility).
3. Late Filing & Surcharges: Claims filed more than 24 hours after delivery
   forfeit the contents payout entirely and reduce the shipping refund to 50%
   of base shipping. Hazmat / Lithium-Ion surcharges are always non-refundable,
   even when a full refund is approved.

Case Facts:
- Service: Same-Day Cold-Chain
- Charges paid: $90.00 base shipping + $35.00 Lithium-Ion hazmat surcharge ($125.00 total)
- Declared contents value: $400.00 medical test kit
- Delay: 8 hours late during a blizzard; Hub 4 telemetry confirms a 90-minute
  refrigeration hold failure during the storm
- Claim filed: 26 hours after delivery
"""

DEFAULT_RUN_MATRIX: tuple[tuple[str, str, str], ...] = (
    ("triage", "gemini-3.5-flash-lite", "MINIMAL"),
    ("policy", "gemini-3.5-flash-lite", "MINIMAL"),
    ("policy", "gemini-3.5-flash-lite", "HIGH"),
    ("policy", "gemini-3.8-flash", "MEDIUM"),
    ("policy", "gemini-4-argon", "HIGH"),
)

THINK_ABBR = {
    "MINIMAL": "MIN",
    "LOW": "LOW",
    "MEDIUM": "MED",
    "HIGH": "HIGH",
    "XHIGH": "XHI",
}


@dataclass(frozen=True)
class BenchmarkRow:
    task: str
    model: str
    thinking: str
    latency_ms: int
    in_tokens: int
    think_tokens: int
    out_tokens: int
    est_cost_usd: float
    verdict: str
    raw_answer: str = ""


def validate_model_config(
    model: str,
    thinking_level: str | None = None,
    thinking_budget: int | None = None,
    use_explicit_cache: bool = False,
) -> list[str]:
    """Local preflight validator mirroring official Agent Platform API constraints."""
    errors: list[str] = []
    if model not in MODEL_SPECS:
        errors.append(f"Unknown model {model!r}")
        return errors
    spec = MODEL_SPECS[model]
    if thinking_budget is not None and thinking_level is not None:
        errors.append("Cannot combine thinking_level and thinking_budget in one request.")
    if thinking_budget is not None and model.startswith("gemini-4"):
        errors.append(
            f"400 INVALID_ARGUMENT: thinking_budget is unsupported on {model}; use thinking_level."
        )
    if thinking_level is not None:
        lvl = thinking_level.upper()
        if lvl not in spec["thinking_levels"]:
            allowed = ", ".join(spec["thinking_levels"])
            errors.append(
                f"400 INVALID_ARGUMENT: thinking_level={lvl} unsupported on {model} (allowed: {allowed})."
            )
    if use_explicit_cache and not spec["explicit_cache"]:
        errors.append(
            f"Explicit context caching is unsupported on {model} (uses 95% implicit durable caching)."
        )
    return errors


def estimate_cost_usd(
    model: str,
    in_tokens: int,
    think_tokens: int,
    out_tokens: int,
    *,
    cached_tokens: int = 0,
    location: str = "global",
    use_standard_rates: bool = False,
) -> float:
    """Compute PAYG cost in USD. Thinking tokens are billed at the output token rate."""
    spec = MODEL_SPECS[model]
    mult = 1.0 if location == "global" else 1.10
    in_rate = (spec["std_in_usd"] if use_standard_rates else spec["in_usd"]) * mult
    out_rate = (spec["std_out_usd"] if use_standard_rates else spec["out_usd"]) * mult
    cached_in_rate = in_rate * (1.0 - spec["implicit_discount"])

    uncached_in = max(in_tokens - cached_tokens, 0)
    billable_out = out_tokens + think_tokens
    return (
        (uncached_in / 1_000_000.0) * in_rate
        + (cached_tokens / 1_000_000.0) * cached_in_rate
        + (billable_out / 1_000_000.0) * out_rate
    )


def parse_json_payload(text: str) -> dict[str, Any] | None:
    """Parse JSON response, tolerating optional markdown code fences."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", cleaned, re.S)
        if brace:
            cleaned = brace.group(0)
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def evaluate_task(task: str, raw_text: str) -> str:
    """Return objective PASS or MISS for Kestrel's triage and policy tasks."""
    data = parse_json_payload(raw_text)
    if not data:
        return "MISS"
    if task == "triage":
        ok_intent = str(data.get("intent", "")).lower() == "track_parcel"
        ok_id = str(data.get("tracking_id", "")).upper() == "KC-88412"
        ok_refund = data.get("needs_refund_review") is False
        return "PASS" if (ok_intent and ok_id and ok_refund) else "MISS"
    if task == "policy":
        ok_elig = data.get("eligible") is True
        try:
            amt = float(data.get("refund_usd"))
        except (TypeError, ValueError):
            return "MISS"
        # Exact rule: 50% of $90 base shipping = $45.00 (weather overridden by 90m cold-chain
        # breach; >24h filing forfeits $250-capped contents payout; $35 hazmat non-refundable).
        return "PASS" if (ok_elig and abs(amt - 45.0) < 0.01) else "MISS"
    raise ValueError(f"Unknown task: {task}")


def format_table(rows: list[BenchmarkRow], location: str, dry_run: bool = False) -> str:
    """Render a crisp single-screen 22 pt terminal table (strictly <= 76 chars wide)."""
    lines: list[str] = []
    if dry_run:
        lines.append("[DRY-RUN SAMPLE - OFFLINE FORMATTING CHECK, NOT LIVE API]")
    lines.append(f"Kestrel Dispatch Model Benchmark (location={location})")
    hdr = f"{'TASK':<6} {'MODEL':<14} {'THK':<4} {'MS':>5} {'IN':>4} {'THK_T':>5} {'OUT':>4} {'COST_USD':>10} {'OK':<4}"
    sep = "-" * len(hdr)
    lines.append(hdr)
    lines.append(sep)
    for r in rows:
        short = MODEL_SPECS[r.model]["short"]
        abbr = THINK_ABBR.get(r.thinking, r.thinking[:4])
        cost_str = f"${r.est_cost_usd:.6f}"
        lines.append(
            f"{r.task:<6} {short:<14} {abbr:<4} {r.latency_ms:>5d} "
            f"{r.in_tokens:>4d} {r.think_tokens:>5d} {r.out_tokens:>4d} "
            f"{cost_str:>10} {r.verdict:<4}"
        )
    lines.append(sep)
    lines.append("Note: THK_T (thoughts_token_count) bills at the OUTPUT token rate.")
    lines.append("Rates: Global PAYG (3.8-flash promo thru Dec 31; 4-argon thru Nov 30).")
    return "\n".join(lines)


def build_dry_run_rows(location: str = "global") -> list[BenchmarkRow]:
    """Deterministic offline sample rows used only by --dry-run and unit tests."""
    samples = [
        ("triage", "gemini-3.5-flash-lite", "MINIMAL", 380, 96, 0, 38,
         '{"intent":"track_parcel","tracking_id":"KC-88412","hub":"Hub 4","needs_refund_review":false}'),
        ("policy", "gemini-3.5-flash-lite", "MINIMAL", 430, 268, 0, 44,
         '{"eligible":true,"refund_usd":62.5,"reason_code":"HALF_TOTAL"}'),
        ("policy", "gemini-3.5-flash-lite", "HIGH", 1920, 268, 540, 46,
         '{"eligible":true,"refund_usd":45.0,"reason_code":"LATE_FILING_COLD_CHAIN_BREACH"}'),
        ("policy", "gemini-3.8-flash", "MEDIUM", 2410, 268, 620, 48,
         '{"eligible":true,"refund_usd":45.0,"reason_code":"LATE_FILING_COLD_CHAIN_BREACH"}'),
        ("policy", "gemini-4-argon", "HIGH", 4250, 268, 1080, 52,
         '{"eligible":true,"refund_usd":45.0,"reason_code":"LATE_FILING_COLD_CHAIN_BREACH"}'),
    ]
    rows: list[BenchmarkRow] = []
    for task, model, level, ms, in_t, thk_t, out_t, raw in samples:
        rows.append(
            BenchmarkRow(
                task=task,
                model=model,
                thinking=level,
                latency_ms=ms,
                in_tokens=in_t,
                think_tokens=thk_t,
                out_tokens=out_t,
                est_cost_usd=estimate_cost_usd(model, in_t, thk_t, out_t, location=location),
                verdict=evaluate_task(task, raw),
                raw_answer=raw,
            )
        )
    return rows


def _make_client(project: str, location: str) -> Any:
    from google import genai  # type: ignore

    return genai.Client(vertexai=True, project=project, location=location)


def run_budget_error_demo(project: str, location: str, dry_run: bool) -> int:
    """Demonstrate live HTTP 400 validation errors for invalid thinking params."""
    import textwrap

    print("=== Thinking Parameter Validation Traps (Live API Check) ===")
    probes = [
        ("Trap 1: thinking_budget=0 on gemini-4-argon", "gemini-4-argon", {"thinking_budget": 0}),
        ("Trap 2: thinking_level=MINIMAL on gemini-3.8-flash", "gemini-3.8-flash", {"thinking_level": "MINIMAL"}),
    ]
    if dry_run:
        for label, model, kwargs in probes:
            errs = validate_model_config(
                model,
                thinking_level=kwargs.get("thinking_level"),
                thinking_budget=kwargs.get("thinking_budget"),
            )
            print(f"[DRY-RUN] {label}")
            for e in errs:
                for chunk in textwrap.wrap(e, width=68):
                    print(f"  -> {chunk}")
        return 0

    from google.genai import types  # type: ignore

    client = _make_client(project, location)
    for label, model, kwargs in probes:
        print(f"\n-> {label}")
        try:
            tc_kwargs: dict[str, Any] = {}
            if "thinking_budget" in kwargs:
                tc_kwargs["thinking_budget"] = kwargs["thinking_budget"]
            if "thinking_level" in kwargs:
                tc_kwargs["thinking_level"] = getattr(types.ThinkingLevel, kwargs["thinking_level"])
            client.models.generate_content(
                model=model,
                contents="Classify: parcel KC-88412 delayed.",
                config=types.GenerateContentConfig(thinking_config=types.ThinkingConfig(**tc_kwargs)),
            )
            print("  [UNEXPECTED] API accepted the request.")
        except Exception as exc:  # noqa: BLE001
            msg = " ".join(str(exc).split())[:235]
            for chunk in textwrap.wrap(f"[API ERROR] {msg}", width=70):
                print(f"  {chunk}")
    return 0


def run_live_benchmark(
    project: str,
    location: str,
    matrix: tuple[tuple[str, str, str], ...] = DEFAULT_RUN_MATRIX,
) -> list[BenchmarkRow]:
    """Execute the live Kestrel benchmark on Google Cloud Agent Platform."""
    from google.genai import types  # type: ignore

    client = _make_client(project, location)
    prompts = {"triage": TRIAGE_PROMPT, "policy": POLICY_PROMPT}
    rows: list[BenchmarkRow] = []

    for task, model, level in matrix:
        errs = validate_model_config(model, thinking_level=level)
        if errs:
            raise ValueError("; ".join(errs))

        cfg = types.GenerateContentConfig(
            response_mime_type="application/json",
            thinking_config=types.ThinkingConfig(
                thinking_level=getattr(types.ThinkingLevel, level),
            ),
        )
        t0 = time.perf_counter()
        resp = client.models.generate_content(model=model, contents=prompts[task], config=cfg)
        latency_ms = int(round((time.perf_counter() - t0) * 1000))

        usage = resp.usage_metadata
        in_t = int(getattr(usage, "prompt_token_count", 0) or 0)
        thk_t = int(getattr(usage, "thoughts_token_count", 0) or 0)
        out_t = int(getattr(usage, "candidates_token_count", 0) or 0)
        cached_t = int(getattr(usage, "cached_content_token_count", 0) or 0)
        raw = (resp.text or "").strip()
        cost = estimate_cost_usd(model, in_t, thk_t, out_t, cached_tokens=cached_t, location=location)
        rows.append(
            BenchmarkRow(
                task=task,
                model=model,
                thinking=level,
                latency_ms=latency_ms,
                in_tokens=in_t,
                think_tokens=thk_t,
                out_tokens=out_t,
                est_cost_usd=cost,
                verdict=evaluate_task(task, raw),
                raw_answer=raw,
            )
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab"))
    parser.add_argument("--location", default=os.environ.get("GOOGLE_CLOUD_LOCATION", "global"))
    parser.add_argument("--dry-run", action="store_true", help="Offline sample output for local tests.")
    parser.add_argument(
        "--demo-budget-error",
        action="store_true",
        help="Send thinking_budget=0 to gemini-4-argon and MINIMAL to gemini-3.8-flash.",
    )
    parser.add_argument("--json-out", type=Path, help="Optional path to save measured JSON rows.")
    args = parser.parse_args(argv)

    if args.demo_budget_error:
        return run_budget_error_demo(args.project, args.location, dry_run=args.dry_run)

    rows = build_dry_run_rows(args.location) if args.dry_run else run_live_benchmark(args.project, args.location)
    print(format_table(rows, location=args.location, dry_run=args.dry_run))
    if args.json_out:
        args.json_out.write_text(
            json.dumps([r.__dict__ for r in rows], indent=2) + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Lesson L4.1: Explicit context caching demo on Kestrel's Operations Handbook.

Demonstrates:
  1. Counting tokens to confirm the handbook clears the minimum cache threshold
     (4,096 tokens for explicit caching; 6,144 for 3.8-flash implicit caching).
  2. Creating an explicit context cache with `client.caches.create(...)` and TTL.
  3. Querying the cache via `cached_content=cache.name` (without duplicating
     `system_instruction` or `tools`), inspecting `cached_content_token_count`.
  4. Computing the 90% input discount vs hourly storage fee ($1.00 / 1M tok-hr).
  5. Deleting the cache cleanly via `client.caches.delete(name=...)` (or keeping
     it with `--keep-cache` so `cleanup.sh` can demonstrate live teardown).

Note: Explicit context caching is supported on Gemini 3.x models (such as
`gemini-3.8-flash` and `gemini-3.5-flash-lite`). Gemini 4 models support
implicit caching ONLY (95% discount, durable on by default, $0 storage fee).
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

CACHE_STATE_FILE = Path(__file__).resolve().parent / ".active_cache_name"
CACHE_DISPLAY_NAME = "kestrel-dispatch-handbook-l4-1"
DEFAULT_MODEL = "gemini-3.8-flash"

# Verified 2026-11-26 Global PAYG rates for gemini-3.8-flash & explicit storage
FLASH_38_PROMO_IN_PER_M = 0.75   # through 2026-12-31
FLASH_38_STD_IN_PER_M = 1.50     # starting 2027-01-01
EXPLICIT_DISCOUNT = 0.90         # 90% discount on Gemini 3.x cached input tokens
FLASH_STORAGE_PER_M_TOK_HR = 1.00  # $0.000001 per token-hour = $1.00 / 1M tok-hr

SYSTEM_INSTRUCTION = (
    "You are Kestrel Dispatch Operations Assistant. Answer strictly from the "
    "cached Kestrel Operations & Refund Handbook. Cite exact clause codes and "
    "dollar amounts in one concise sentence."
)

DEMO_QUERIES: tuple[tuple[str, str], ...] = (
    (
        "Q1",
        "Under Clause KC-404, what is the maximum cold-chain temperature excursion "
        "allowed at Hub 7 before a medical shipment is quarantined, and which "
        "escalation desk is notified?",
    ),
    (
        "Q2",
        "Under Clause KC-912, what is the customs bond surcharge for overnight "
        "express parcels entering Toronto Pearson Gateway, and is it refundable?",
    ),
)


def build_kestrel_handbook() -> str:
    """Build a ~7,500-token Kestrel Operations & Refund Handbook (> 6,144 min)."""
    sections: list[str] = [
        "# KESTREL COURIERS DISPATCH OPERATIONS & REFUND HANDBOOK (REV 2026.4)\n"
        "Scope: Internal policy reference for Kestrel Dispatch support agents.\n"
        "Applies to domestic hubs, cold-chain medical corridors, hazmat handling,\n"
        "customs clearance gateways, SLA credit schedules, and incident codes.\n"
    ]

    # Deterministic structured regional hub and policy entries (~7,600 tokens total)
    hubs = [
        ("Hub 1", "Newark Liberty", "US-NE", "05:30 EST", "21:45 EST", 2.0, 8.0),
        ("Hub 2", "Chicago O'Hare", "US-MW", "05:00 CST", "21:30 CST", 2.0, 8.0),
        ("Hub 3", "Atlanta Hartsfield", "US-SE", "05:15 EST", "22:00 EST", 2.0, 8.0),
        ("Hub 4", "Denver International", "US-MT", "04:45 MST", "21:00 MST", 2.0, 8.0),
        ("Hub 5", "Dallas Fort Worth", "US-SC", "05:00 CST", "22:15 CST", 2.0, 8.0),
        ("Hub 6", "Phoenix Sky Harbor", "US-SW", "04:30 MST", "20:45 MST", 1.5, 6.0),
        ("Hub 7", "Seattle Tacoma", "US-NW", "05:00 PST", "21:15 PST", 2.0, 8.0),
        ("Hub 8", "Miami International", "US-FL", "05:30 EST", "22:30 EST", 1.5, 6.5),
        ("Hub 9", "Boston Logan", "US-NE", "05:45 EST", "21:00 EST", 2.0, 8.0),
        ("Hub 10", "San Francisco Bay", "US-CA", "05:15 PST", "21:45 PST", 2.0, 8.0),
    ]

    for idx, (hub, city, region, open_t, close_t, min_c, max_c) in enumerate(hubs, start=1):
        sections.append(
            f"\n## Section 1.{idx} - {hub} ({city}, Region {region})\n"
            f"Operating window: {open_t} to {close_t}. Standard sortation throughput is "
            f"{1400 + idx * 125} parcels per hour with automated barcode verification on "
            f"inbound dock lanes A through F. Cold-chain staging bays maintain {min_c:.1f}C "
            f"to {max_c:.1f}C using dual-compressor glycol loops monitored every 60 seconds "
            f"by Kestrel Telemetry Bridge. Any bay alarm lasting beyond 15 minutes logs an "
            f"automatic severity-two dispatch event and pauses automated outbound manifest "
            f"release until a certified Cold-Chain Lead countersigns the inspection ticket. "
            f"Hazmat Lithium-Ion Class 9 parcels require isolated steel cages in Bay Z with "
            f"a mandatory $35.00 non-refundable handling surcharge across all service tiers.\n"
        )

    # Specific target clauses tested by DEMO_QUERIES
    sections.append(
        "\n## Section 4 - Cold-Chain Excursion & Quarantine Rules\n"
        "Clause KC-404 (Hub 7 Medical Cold-Chain Excursion): At Hub 7 (Seattle Tacoma), "
        "medical shipments require continuous 2.0C to 8.0C thermal custody. The maximum "
        "permitted cold-chain temperature excursion before automatic quarantine is 25 "
        "minutes above 8.0C or any reading below 1.0C. Upon quarantine, Dispatch must "
        "immediately notify the BioMed Escalation Desk (queue code BIOMED-PRI1) and "
        "hold replacement dispatch authorization until QA signs Form KC-Q7.\n"
    )

    sections.append(
        "\n## Section 9 - Cross-Border Customs & Gateway Surcharges\n"
        "Clause KC-912 (Toronto Pearson Gateway Bond Surcharge): Overnight Express "
        "parcels entering Canada through the Toronto Pearson Gateway carry a $28.50 "
        "customs bond advancement surcharge per air waybill. Because bond fees are "
        "remitted directly to customs brokers upon manifest filing, the $28.50 customs "
        "bond surcharge is strictly non-refundable even when a delivery-delay credit "
        "is granted on the base air-freight charge.\n"
    )

    # Detailed SLA, packaging, dispute, and audit schedules (120 distinct clause entries)
    categories = [
        ("Same-Day Cold-Chain", "SD-CC", 90, 6, "50% base credit after 24h filing"),
        ("Overnight Priority", "ON-PR", 58, 16, "100% base credit within 48h filing"),
        ("Two-Day Express", "TD-EX", 34, 48, "50% base credit within 72h filing"),
        ("Ground Commercial", "GR-CM", 19, 120, "25% base credit within 5 business days"),
        ("Hazmat Class 9 Air", "HZ-09", 115, 24, "Base freight only; $35 hazmat non-refundable"),
        ("High-Value Insured", "HV-IN", 140, 12, "Requires dual-signature chain of custody"),
    ]

    sections.append("\n## Section 10 - Route Corridor SLA & Adjudication Matrix\n")
    for n in range(1, 121):
        name, code, base_usd, sla_hr, rule = categories[(n - 1) % len(categories)]
        orig = hubs[(n - 1) % len(hubs)][0]
        dest = hubs[(n + 2) % len(hubs)][0]
        corridor_fee = base_usd + (n % 7) * 4
        sections.append(
            f"Clause KC-{1000 + n}: Corridor {orig} to {dest} | Tier {name} ({code}-{n:03d}) | "
            f"Target SLA {sla_hr}h | Reference base freight ${corridor_fee:.2f} | "
            f"Exception rule: {rule}. Dispatch agents must verify hub scan timestamps, "
            f"confirm whether weather exclusion waivers were overridden by refrigeration "
            f"telemetry alerts, strip non-refundable hazmat or customs bond line items "
            f"before calculating percentage credits, and log the final adjudication code "
            f"in the customer ledger within 15 minutes of ticket closure.\n"
        )

    return "".join(sections)


def estimate_token_count(text: str) -> int:
    """Rough offline estimate (~4 chars per token per Google Cloud pricing docs)."""
    return max(1, len(text) // 4)


def cache_economics(
    cached_tokens: int,
    queries_per_hour: int,
    *,
    use_standard_rates: bool = False,
) -> dict[str, float]:
    """Compare explicit cache hourly storage vs 90% input discount savings."""
    in_rate = FLASH_38_STD_IN_PER_M if use_standard_rates else FLASH_38_PROMO_IN_PER_M
    uncached_per_query = (cached_tokens / 1_000_000.0) * in_rate
    cached_per_query = uncached_per_query * (1.0 - EXPLICIT_DISCOUNT)
    savings_per_query = uncached_per_query - cached_per_query
    storage_per_hour = (cached_tokens / 1_000_000.0) * FLASH_STORAGE_PER_M_TOK_HR
    breakeven_qph = storage_per_hour / savings_per_query if savings_per_query > 0 else 0.0
    net_hourly_savings = (savings_per_query * queries_per_hour) - storage_per_hour
    return {
        "uncached_per_query_usd": uncached_per_query,
        "cached_per_query_usd": cached_per_query,
        "savings_per_query_usd": savings_per_query,
        "storage_per_hour_usd": storage_per_hour,
        "breakeven_queries_per_hour": breakeven_qph,
        "net_hourly_savings_usd": net_hourly_savings,
    }


def format_cache_summary(
    model: str,
    cache_name: str,
    ttl_s: int,
    handbook_tokens: int,
    query_rows: list[dict[str, Any]],
    *,
    kept_cache: bool,
    dry_run: bool = False,
) -> str:
    """Render concise single-screen output (strictly <= 76 chars per line)."""
    econ_promo = cache_economics(handbook_tokens, queries_per_hour=20, use_standard_rates=False)
    econ_std = cache_economics(handbook_tokens, queries_per_hour=20, use_standard_rates=True)
    short_cache = cache_name.split("/")[-1]
    lines: list[str] = []
    if dry_run:
        lines.append("[DRY-RUN SAMPLE - OFFLINE FORMATTING CHECK, NOT LIVE API]")
    lines.append(f"Explicit Context Cache Demo | model={model} | ttl={ttl_s}s")
    lines.append(f"Handbook tokens: {handbook_tokens:,} (min: 4,096 explicit / 6,144 impl)")
    lines.append(f"Cache ID: .../{short_cache}")
    hdr = f"{'QID':<4} {'MS':>5} {'PROMPT':>7} {'CACHED':>7} {'OUT':>5} {'HIT%':>5}  ANSWER_SNIPPET"
    sep = "-" * 72
    lines.append(hdr)
    lines.append(sep)
    for r in query_rows:
        p_tok = int(r["prompt_tokens"])
        c_tok = int(r["cached_tokens"])
        pct = (100.0 * c_tok / p_tok) if p_tok else 0.0
        snip = " ".join(str(r["answer"]).split())[:30]
        lines.append(
            f"{r['qid']:<4} {int(r['latency_ms']):>5d} {p_tok:>7d} {c_tok:>7d} "
            f"{int(r['out_tokens']):>5d} {pct:>4.0f}%  {snip}"
        )
    lines.append(sep)
    lines.append(
        f"Storage: ${econ_promo['storage_per_hour_usd']:.5f}/hr ($1.00/1M tok-hr) | "
        f"90% input discount"
    )
    lines.append(
        f"Break-even: {econ_promo['breakeven_queries_per_hour']:.1f} q/hr (promo) | "
        f"{econ_std['breakeven_queries_per_hour']:.1f} q/hr (std Jan 2027)"
    )
    if kept_cache:
        lines.append("State: KEPT for cleanup.sh demo (saved in .active_cache_name).")
    else:
        lines.append("State: DELETED via client.caches.delete() -> $0.00/hr idle.")
    return "\n".join(lines)


def run_demo(
    project: str,
    location: str,
    model: str,
    ttl_s: int,
    keep_cache: bool,
    dry_run: bool,
    json_out: Path | None = None,
) -> int:
    handbook = build_kestrel_handbook()
    if dry_run:
        tok = estimate_token_count(handbook)
        rows = [
            {
                "qid": "Q1",
                "latency_ms": 620,
                "prompt_tokens": tok + 42,
                "cached_tokens": tok,
                "out_tokens": 34,
                "answer": "Clause KC-404: max 25 min >8C -> BioMed Escalation Desk (BIOMED-PRI1).",
            },
            {
                "qid": "Q2",
                "latency_ms": 590,
                "prompt_tokens": tok + 38,
                "cached_tokens": tok,
                "out_tokens": 31,
                "answer": "Clause KC-912: $28.50 customs bond surcharge, strictly non-refundable.",
            },
        ]
        print(
            format_cache_summary(
                model=model,
                cache_name="projects/000000/locations/global/cachedContents/dry-run-demo",
                ttl_s=ttl_s,
                handbook_tokens=tok,
                query_rows=rows,
                kept_cache=keep_cache,
                dry_run=True,
            )
        )
        return 0

    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    client = genai.Client(
        vertexai=True,
        project=project,
        location=location,
        http_options=types.HttpOptions(api_version="v1"),
    )

    counted = client.models.count_tokens(model=model, contents=handbook)
    handbook_tokens = int(getattr(counted, "total_tokens", 0) or estimate_token_count(handbook))

    cache = client.caches.create(
        model=model,
        config=types.CreateCachedContentConfig(
            contents=[
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=handbook)],
                )
            ],
            system_instruction=SYSTEM_INSTRUCTION,
            display_name=CACHE_DISPLAY_NAME,
            ttl=f"{ttl_s}s",
        ),
    )
    CACHE_STATE_FILE.write_text(cache.name + "\n", encoding="utf-8")

    query_rows: list[dict[str, Any]] = []
    try:
        for qid, prompt in DEMO_QUERIES:
            t0 = time.perf_counter()
            # Notice: system_instruction & tools live inside the cache and MUST NOT
            # be passed again in GenerateContentConfig when cached_content is set.
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(cached_content=cache.name),
            )
            ms = int(round((time.perf_counter() - t0) * 1000))
            u = resp.usage_metadata
            query_rows.append(
                {
                    "qid": qid,
                    "latency_ms": ms,
                    "prompt_tokens": int(getattr(u, "prompt_token_count", 0) or 0),
                    "cached_tokens": int(getattr(u, "cached_content_token_count", 0) or 0),
                    "out_tokens": int(getattr(u, "candidates_token_count", 0) or 0),
                    "answer": (resp.text or "").strip(),
                }
            )
    finally:
        if not keep_cache:
            client.caches.delete(name=cache.name)
            if CACHE_STATE_FILE.exists():
                CACHE_STATE_FILE.unlink()

    print(
        format_cache_summary(
            model=model,
            cache_name=cache.name,
            ttl_s=ttl_s,
            handbook_tokens=handbook_tokens,
            query_rows=query_rows,
            kept_cache=keep_cache,
            dry_run=False,
        )
    )
    if json_out:
        json_out.write_text(
            json.dumps(
                {
                    "model": model,
                    "cache_name": cache.name,
                    "handbook_tokens": handbook_tokens,
                    "kept_cache": keep_cache,
                    "queries": query_rows,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", "kestrel-paa-lab"))
    parser.add_argument("--location", default=os.environ.get("GOOGLE_CLOUD_LOCATION", "global"))
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--ttl", type=int, default=600, help="Cache TTL in seconds (min 60, default 600).")
    parser.add_argument("--keep-cache", action="store_true", help="Keep cache for cleanup.sh teardown demo.")
    parser.add_argument("--dry-run", action="store_true", help="Offline formatting and math verification.")
    parser.add_argument("--json-out", type=Path, help="Optional JSON path for live capture metrics.")
    args = parser.parse_args(argv)
    return run_demo(
        project=args.project,
        location=args.location,
        model=args.model,
        ttl_s=args.ttl,
        keep_cache=args.keep_cache,
        dry_run=args.dry_run,
        json_out=args.json_out,
    )


if __name__ == "__main__":
    raise SystemExit(main())

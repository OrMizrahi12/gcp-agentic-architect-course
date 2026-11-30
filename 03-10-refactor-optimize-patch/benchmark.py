#!/usr/bin/env python3
"""Deterministic before/after benchmark and cProfile hotspot verifier."""

from __future__ import annotations

import argparse
import cProfile
import hashlib
import json
import pstats
import statistics
import time
from typing import Any

from after import dispatch_service as after_svc
from before import dispatch_service as before_svc


def build_dataset(
    num_parcels: int,
    num_tiers: int,
    num_hubs: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate a deterministic Kestrel manifest workload."""
    statuses = ("label_created", "in_transit", "delivered", "exception")
    tiers = [
        {
            "account_id": f"ACCT-{i:04d}",
            "tier": "priority" if i % 5 == 0 else "standard",
            "discount_pct": 10.0 if i % 5 == 0 else 0.0,
        }
        for i in range(num_tiers)
    ]
    hubs = [
        {
            "hub_code": f"HUB-{i:04d}",
            "lane": f"LANE-{i % 12:02d}",
            "surcharge_usd": round((i % 7) * 0.75, 2),
        }
        for i in range(num_hubs)
    ]
    parcels = [
        {
            "tracking_id": f"KSL-{10000 + i}",
            "account_id": f"ACCT-{(i * 7 + num_tiers - 1) % num_tiers:04d}",
            "status": statuses[i % len(statuses)],
            "last_hub": f"HUB-{(i * 11 + num_hubs - 1) % num_hubs:04d}",
            "weight_kg": round(1.5 + (i % 30) * 0.9, 2),
        }
        for i in range(num_parcels)
    ]
    return parcels, tiers, hubs


def _digest(rows: list[dict[str, Any]]) -> str:
    raw = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:12]


def _median_ms(fn, args, runs: int) -> tuple[float, list[dict[str, Any]]]:
    samples: list[float] = []
    out: list[dict[str, Any]] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        out = fn(*args)
        samples.append((time.perf_counter() - t0) * 1000.0)
    return statistics.median(samples), out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parcels", type=int, default=5000)
    parser.add_argument("--tiers", type=int, default=9000)
    parser.add_argument("--hubs", type=int, default=3000)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--profile-before", action="store_true")
    args = parser.parse_args()

    data = build_dataset(args.parcels, args.tiers, args.hubs)

    if args.profile_before:
        prof = cProfile.Profile()
        prof.enable()
        before_svc.process_manifest_batch(*data)
        prof.disable()
        print("cProfile top hotspots (before/dispatch_service.py):")
        stats = pstats.Stats(prof).strip_dirs().sort_stats("tottime")
        stats.print_stats(5)
        return

    before_ms, before_out = _median_ms(
        before_svc.process_manifest_batch, data, args.runs
    )
    after_ms, after_out = _median_ms(
        after_svc.process_manifest_batch, data, args.runs
    )
    b_hash = _digest(before_out)
    a_hash = _digest(after_out)
    parity = "IDENTICAL" if b_hash == a_hash else "MISMATCH"
    speedup = before_ms / max(after_ms, 0.001)

    print("Kestrel Dispatch Manifest Benchmark")
    print(
        f"Workload : {args.parcels:,} parcels x "
        f"{args.tiers:,} tiers x {args.hubs:,} hubs"
    )
    print(f"Before   : {before_ms:7.2f} ms  O(N^2) scan    sha256={b_hash}")
    print(f"After    : {after_ms:7.2f} ms  O(N) pre-index sha256={a_hash}")
    print(f"Speedup  : {speedup:7.1f}x faster")
    print(f"Parity   : {parity} ({len(after_out):,} rows verified)")
    if parity != "IDENTICAL":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

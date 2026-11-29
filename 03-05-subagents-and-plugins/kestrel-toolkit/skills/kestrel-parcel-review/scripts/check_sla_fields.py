#!/usr/bin/env python3
"""Static SLA checker for Kestrel Couriers parcel tracking modules.

Designed to be run by an Antigravity custom skill as a black-box helper:
inspect usage with `--help` first rather than loading source into context.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

REQUIRED_STATUSES = ("delivered", "exception")
HIGH_VALUE_THRESHOLD_USD = 100.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Check a Kestrel Couriers tracking module against SLA-01 (status contract), "
            "SLA-02 (high-value exceptions >= $100), and SLA-03 (module-level mutable state)."
        )
    )
    parser.add_argument(
        "target",
        help="Path to the Python tracking module to inspect (e.g., tracking_service.py).",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=HIGH_VALUE_THRESHOLD_USD,
        help="High-value parcel threshold in USD (default: 100.0).",
    )
    return parser.parse_args()


def _extract_literal(tree: ast.Module, name: str):
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return ast.literal_eval(node.value)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == name and node.value is not None:
                return ast.literal_eval(node.value)
    return None


def inspect_module(path: Path, threshold: float) -> dict:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))

    valid_statuses = _extract_literal(tree, "VALID_STATUSES")
    status_list = list(valid_statuses) if isinstance(valid_statuses, (list, tuple, set)) else []
    missing_statuses = [s for s in REQUIRED_STATUSES if s not in status_list]

    ledger = _extract_literal(tree, "PARCEL_LEDGER")
    has_global_mutable_ledger = isinstance(ledger, dict)

    high_value_exceptions: list[dict] = []
    if isinstance(ledger, dict):
        for tracking_id, record in ledger.items():
            if not isinstance(record, dict):
                continue
            status = record.get("status")
            value = float(record.get("declared_value_usd", 0.0))
            if status == "exception" and value >= threshold:
                high_value_exceptions.append(
                    {
                        "tracking_id": tracking_id,
                        "declared_value_usd": value,
                        "last_hub": record.get("last_hub", "UNKNOWN"),
                    }
                )

    return {
        "file": path.name,
        "sla_01_status_contract": "PASS" if not missing_statuses else "FAIL",
        "missing_statuses": missing_statuses,
        "sla_02_high_value_exceptions": high_value_exceptions,
        "sla_03_global_mutable_ledger": has_global_mutable_ledger,
    }


def main() -> int:
    args = parse_args()
    target = Path(args.target)
    if not target.is_file():
        print(f"Error: file not found: {target}", file=sys.stderr)
        return 2
    report = inspect_module(target, args.threshold)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

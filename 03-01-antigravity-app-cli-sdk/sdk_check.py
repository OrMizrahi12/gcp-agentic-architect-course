"""Minimal Google Antigravity Python SDK verification script for Kestrel Couriers.

Authenticates via Google Cloud Application Default Credentials (Pay As You Go
against your Google Cloud project on aiplatform.googleapis.com) and runs a
read-only inspection of tracking_service.py using BuiltinTools.read_only().

Install package (Python 3.10+):
    uv add google-antigravity   # or: pip install google-antigravity

Usage:
    uv run python sdk_check.py --dry-run
    uv run python sdk_check.py --project "$GOOGLE_CLOUD_PROJECT" --location global
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time

DEFAULT_MODEL = "gemini-4-hydrogen"
DEFAULT_LOCATION = "global"
DEFAULT_PROMPT = (
    "Inspect tracking_service.py in the current directory. "
    "Return three concise bullet points: (1) its three public functions, "
    "(2) what KSL-2088 currently shows, and (3) one legacy design risk to refactor."
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Verify Google Antigravity Python SDK with Google Cloud project auth."
    )
    parser.add_argument(
        "--project",
        default=os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("PROJECT_ID", ""),
        help="Google Cloud project ID (defaults to $GOOGLE_CLOUD_PROJECT or $PROJECT_ID).",
    )
    parser.add_argument(
        "--location",
        default=os.environ.get("GOOGLE_CLOUD_LOCATION", DEFAULT_LOCATION),
        help="Agent Platform location: global, us, eu, or regional endpoint (default: global).",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("ANTIGRAVITY_MODEL", DEFAULT_MODEL),
        help=f"Antigravity model ID (default: {DEFAULT_MODEL}).",
    )
    parser.add_argument(
        "--prompt",
        default=DEFAULT_PROMPT,
        help="Read-only prompt to send to the SDK agent.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print resolved SDK Pay-As-You-Go configuration without making a live API call.",
    )
    return parser.parse_args()


async def run_check(args: argparse.Namespace) -> int:
    project = args.project.strip()
    if not project and not args.dry_run:
        print(
            "Error: set GOOGLE_CLOUD_PROJECT or pass --project YOUR_PROJECT_ID.",
            file=sys.stderr,
        )
        return 2

    summary = {
        "surface": "antigravity-sdk",
        "package": "google-antigravity",
        "auth_mode": "google-cloud-adc-payg",
        "vertex": True,
        "project": project or "<set GOOGLE_CLOUD_PROJECT>",
        "location": args.location,
        "model": args.model,
        "tools": "BuiltinTools.read_only()",
    }

    if args.dry_run:
        print(json.dumps({**summary, "dry_run": True, "prompt": args.prompt}, indent=2))
        return 0

    try:
        from google.antigravity import Agent, CapabilitiesConfig, LocalAgentConfig
        from google.antigravity.types import BuiltinTools
    except ImportError as exc:
        print(
            "Error: google-antigravity is not installed. Run: uv add google-antigravity",
            file=sys.stderr,
        )
        print(f"Details: {exc}", file=sys.stderr)
        return 1

    # vertex=True routes requests through aiplatform.googleapis.com using Google Cloud ADC.
    config = LocalAgentConfig(
        vertex=True,
        project=project,
        location=args.location,
        model=args.model,
        system_instructions=(
            "You are a concise Kestrel Couriers reliability engineer. "
            "Use read-only tools only and answer in plain text."
        ),
        capabilities=CapabilitiesConfig(
            enabled_tools=BuiltinTools.read_only(),
        ),
    )

    started = time.monotonic()
    async with Agent(config) as agent:
        response = await agent.chat(args.prompt)
        answer = (await response.text()).strip()
    elapsed = round(time.monotonic() - started, 2)

    result = {
        **summary,
        "status": "SUCCESS",
        "duration_seconds": elapsed,
        "response": answer,
    }
    print(json.dumps(result, indent=2))
    return 0


def main() -> int:
    args = parse_args()
    return asyncio.run(run_check(args))


if __name__ == "__main__":
    raise SystemExit(main())

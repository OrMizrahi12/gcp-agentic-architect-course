#!/usr/bin/env python3
"""Lesson 4.8 — Configure Memory Bank TTL, custom topics, and GDPR purge.

Demonstrates Agent Platform Memory Bank lifecycle controls for Kestrel
Couriers Dispatch:
  1. Provision (or update) a standalone Memory Bank instance with explicit
     `ttl_config` (default 30d or granular per-operation TTLs) and a custom
     `kestrel_delivery_access` extraction topic + few-shot example.
  2. Write a short-lived (7-day) operational incident memory with explicit
     per-memory `ttl` / `expire_time` via `memories.create`.
  3. Run GDPR right-to-erasure via `memories.purge`: dry-run staging
     (`force=False`) to inspect `purge_count`, then live execution
     (`force=True`).

Live cloud usage (with Application Default Credentials on kestrel-paa-lab):
  python3 configure_memory_ttl.py --action setup
  python3 configure_memory_ttl.py --action incident --user cust-4082
  python3 configure_memory_ttl.py --action purge --user cust-4082
  python3 configure_memory_ttl.py --action purge --user cust-4082 --force

Offline unit-test verification ONLY (no live cloud calls):
  python3 configure_memory_ttl.py --action setup --dry-run
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

DEFAULT_PROJECT = "kestrel-paa-lab"
DEFAULT_LOCATION = "us-central1"
DEFAULT_DISPLAY_NAME = "kestrel-dispatch-memory-l48"
DEFAULT_ENV_FILE = ".memory_bank.env"
APP_NAME = "kestrel_dispatch"

DAYS_7_SECONDS = 7 * 24 * 60 * 60       # 604800s (active incident)
DAYS_30_SECONDS = 30 * 24 * 60 * 60     # 2592000s (delivery prefs)
DAYS_365_SECONDS = 365 * 24 * 60 * 60   # 31536000s (revision default)

TTL_RE = re.compile(r"^[1-9][0-9]*s$")


def format_ttl_seconds(days: int) -> str:
    """Convert positive whole days into protobuf Duration string (`<N>s`)."""
    if days <= 0:
        raise ValueError(f"TTL days must be positive, got {days}")
    return f"{days * 24 * 60 * 60}s"


def validate_ttl_duration(ttl: str) -> str:
    """Validate protobuf Duration string format (e.g. '2592000s')."""
    if not TTL_RE.match(ttl):
        raise ValueError(f"Invalid TTL duration {ttl!r}; expected '<N>s'")
    return ttl


def compute_expire_time_utc(
    days: int,
    *,
    now: datetime.datetime | None = None,
) -> datetime.datetime:
    """Compute UTC expiration timestamp `now + days`."""
    if days <= 0:
        raise ValueError(f"days must be positive, got {days}")
    base = now or datetime.datetime.now(tz=datetime.timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=datetime.timezone.utc)
    return base + datetime.timedelta(days=days)


def build_memory_bank_config(
    *,
    project: str,
    location: str,
    default_ttl_days: int = 30,
    incident_create_ttl_days: int = 7,
    revision_ttl_days: int = 30,
    granular: bool = False,
) -> dict[str, Any]:
    """Build ManagedSemanticMemoryConfig dict matching GEAP docs (2026-11).

    By default Memory Bank memories have NO TTL (never expire) while
    memory revisions default to 365 days. Setting `ttl_config` enforces
    automatic expiration across CreateMemory, UpdateMemory, and
    GenerateMemories.
    """
    gen_model = (
        f"projects/{project}/locations/global"
        "/publishers/google/models/gemini-3.5-flash"
    )
    emb_model = (
        f"projects/{project}/locations/{location}"
        "/publishers/google/models/text-embedding-005"
    )
    rev_ttl = format_ttl_seconds(revision_ttl_days)
    if granular:
        ttl_config: dict[str, Any] = {
            "granular_ttl": {
                "create_ttl": format_ttl_seconds(incident_create_ttl_days),
                "generate_created_ttl": format_ttl_seconds(default_ttl_days),
                "generate_updated_ttl": format_ttl_seconds(default_ttl_days),
            },
            "memory_revision_default_ttl": rev_ttl,
        }
    else:
        ttl_config = {
            "default_ttl": format_ttl_seconds(default_ttl_days),
            "memory_revision_default_ttl": rev_ttl,
        }

    custom_topic = {
        "custom_memory_topic": {
            "label": "kestrel_delivery_access",
            "description": (
                "Customer building drop-off rules, gate access notes, "
                "quiet hours, and preferred delivery alert channel "
                "(SMS or email) for Kestrel Couriers Dispatch."
            ),
        }
    }
    few_shot = {
        "conversationSource": {
            "events": [
                {
                    "content": {
                        "role": "user",
                        "parts": [
                            {
                                "text": (
                                    "Please leave parcels by the north "
                                    "side gate after 6 PM and alert me "
                                    "by SMS only."
                                )
                            }
                        ],
                    }
                }
            ]
        },
        "generatedMemories": [
            {
                "fact": (
                    "I prefer SMS-only delivery alerts and require "
                    "side-gate drop-off after 6 PM."
                )
            }
        ],
    }

    return {
        "generation_config": {"model": gen_model},
        "similarity_search_config": {"embedding_model": emb_model},
        "ttl_config": ttl_config,
        "unstructured_memory_configs": [
            {
                "memory_topics": [
                    {
                        "managed_memory_topic": {
                            "managed_topic_enum": "USER_PREFERENCES"
                        }
                    },
                    {
                        "managed_memory_topic": {
                            "managed_topic_enum": "EXPLICIT_INSTRUCTIONS"
                        }
                    },
                    custom_topic,
                ],
                "generate_memories_examples": [few_shot],
                "consolidation_config": {"revisions_per_candidate_count": 1},
                "enable_third_person_memories": False,
            }
        ],
        "disable_memory_revisions": False,
    }


def build_purge_filter(user_id: str, app_name: str | None = None) -> str:
    """Build EBNF purge filter string for a customer scope."""
    if not user_id or "*" in user_id or '"' in user_id:
        raise ValueError(f"Unsafe user_id for purge filter: {user_id!r}")
    clause = f'scope.user_id="{user_id}"'
    if app_name:
        if "*" in app_name or '"' in app_name:
            raise ValueError(f"Unsafe app_name for purge filter: {app_name!r}")
        clause = f'scope.app_name="{app_name}" AND {clause}'
    return clause


def _load_env_file(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        if "=" in line:
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def _write_env_file(
    env_path: Path,
    *,
    project: str,
    location: str,
    engine_id: str,
    resource_name: str,
) -> None:
    content = (
        f'export GOOGLE_CLOUD_PROJECT="{project}"\n'
        f'export MEMORY_BANK_LOCATION="{location}"\n'
        f'export AGENT_ENGINE_ID="{engine_id}"\n'
        f'export MEMORY_BANK_NAME="{resource_name}"\n'
    )
    env_path.write_text(content, encoding="utf-8")


def _print_banner(title: str) -> None:
    print("=" * 72)
    print(title)
    print("=" * 72)


def run_setup(args: argparse.Namespace) -> dict[str, Any]:
    """Create or update the Kestrel Memory Bank with TTL and topics."""
    config = build_memory_bank_config(
        project=args.project,
        location=args.location,
        default_ttl_days=args.default_ttl_days,
        incident_create_ttl_days=args.incident_ttl_days,
        revision_ttl_days=args.revision_ttl_days,
        granular=args.granular,
    )
    _print_banner("MEMORY BANK SETUP: TTL POLICY & CUSTOM TOPIC")
    print(f"Project      : {args.project}")
    print(f"Location     : {args.location}")
    print(f"Display Name : {args.display_name}")
    ttl_mode = "granular_ttl" if args.granular else "default_ttl"
    print(f"TTL Mode     : {ttl_mode}")
    if args.granular:
        gt = config["ttl_config"]["granular_ttl"]
        print(f"  create_ttl           : {gt['create_ttl']} (7d incident)")
        print(f"  generate_created_ttl : {gt['generate_created_ttl']} (30d)")
        print(f"  generate_updated_ttl : {gt['generate_updated_ttl']} (30d)")
    else:
        print(f"  default_ttl          : {config['ttl_config']['default_ttl']} (30d)")
    print(f"  revision_default_ttl : {config['ttl_config']['memory_revision_default_ttl']}")
    print("Topics       : USER_PREFERENCES, EXPLICIT_INSTRUCTIONS,")
    print("               custom:kestrel_delivery_access")

    if args.dry_run:
        res_name = (
            f"projects/{args.project}/locations/{args.location}"
            "/reasoningEngines/dry-run-mb-408"
        )
        print("[DRY ] Validated ManagedSemanticMemoryConfig payload.")
        print(f"[DRY ] Engine ID : dry-run-mb-408 ({args.location})")
        return {
            "action": "setup",
            "mode": "dry-run",
            "memory_bank_name": res_name,
            "agent_engine_id": "dry-run-mb-408",
            "ttl_config": config["ttl_config"],
        }

    import agentplatform  # noqa: PLC0415

    client = agentplatform.Client(project=args.project, location=args.location)
    env_vals = _load_env_file(Path(args.env_file))
    existing_name = args.memory_bank_name or env_vals.get("MEMORY_BANK_NAME")

    if existing_name:
        print(f"[UPDT] Updating Memory Bank TTL & topics on {existing_name.split('/')[-1]}")
        client.runtimes.update(
            name=existing_name,
            config={
                "context_spec": {
                    "memory_bank_config": {
                        "generation_config": config["generation_config"],
                        "similarity_search_config": config["similarity_search_config"],
                        "ttl_config": config["ttl_config"],
                        "customization_configs": config["unstructured_memory_configs"],
                        "disable_memory_revisions": False,
                    }
                }
            },
        )
        mb_name = existing_name
    else:
        print("[NEW ] Creating standalone Memory Bank (no code deploy)...")
        mb = client.memory_banks.create(
            config={"display_name": args.display_name},
            managed_semantic_memory_config=config,
        )
        mb_name = mb.name

    engine_id = mb_name.split("/")[-1]
    _write_env_file(
        Path(args.env_file),
        project=args.project,
        location=args.location,
        engine_id=engine_id,
        resource_name=mb_name,
    )
    print(f"[OK  ] Memory Bank ready: reasoningEngines/{engine_id}")
    print(f"[SAVE] Wrote {args.env_file}")
    return {
        "action": "setup",
        "mode": "cloud",
        "memory_bank_name": mb_name,
        "agent_engine_id": engine_id,
        "ttl_config": config["ttl_config"],
    }


def run_incident(args: argparse.Namespace) -> dict[str, Any]:
    """Write one 7-day incident memory directly with explicit per-memory TTL."""
    ttl_str = format_ttl_seconds(args.incident_ttl_days)
    exp_dt = compute_expire_time_utc(args.incident_ttl_days)
    fact = (
        "Active weather reroute on Route 14: allow 24-hour buffer on "
        "Hub 4 evening drops until snow advisory clears."
    )
    scope = {"app_name": APP_NAME, "user_id": args.user}

    _print_banner("PER-MEMORY TTL: 7-DAY ACTIVE INCIDENT CONTEXT")
    print(f"Scope       : {json.dumps(scope)}")
    print(f"TTL         : {ttl_str} ({args.incident_ttl_days} days)")
    print(f"Expire UTC  : {exp_dt.strftime('%Y-%m-%dT%H:%M:%SZ')}")
    print(f"Fact        : {fact[:60]}")
    print(f"              {fact[60:]}")

    if args.dry_run:
        print("[DRY ] Would call memories.create(..., config={'ttl': '604800s'})")
        return {
            "action": "incident",
            "mode": "dry-run",
            "scope": scope,
            "ttl": ttl_str,
            "expire_time_utc": exp_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "fact": fact,
        }

    import agentplatform  # noqa: PLC0415

    env_vals = _load_env_file(Path(args.env_file))
    mb_name = args.memory_bank_name or env_vals.get("MEMORY_BANK_NAME")
    if not mb_name:
        raise RuntimeError("MEMORY_BANK_NAME missing; run --action setup first.")

    client = agentplatform.Client(project=args.project, location=args.location)
    op = client.memory_banks.memories.create(
        name=mb_name,
        fact=fact,
        scope=scope,
        config={"ttl": ttl_str, "wait_for_completion": True},
    )
    mem_name = getattr(getattr(op, "response", None), "name", "(created)")
    print(f"[OK  ] Created incident memory: {str(mem_name).split('/')[-1]}")
    return {
        "action": "incident",
        "mode": "cloud",
        "scope": scope,
        "ttl": ttl_str,
        "expire_time_utc": exp_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "memory_name": str(mem_name),
    }


def run_purge(args: argparse.Namespace) -> dict[str, Any]:
    """Stage (force=False) or execute (force=True) GDPR user erasure."""
    filter_expr = build_purge_filter(args.user, app_name=APP_NAME)
    mode_label = "EXECUTE (force=True)" if args.force else "STAGE ONLY (force=False)"

    _print_banner(f"GDPR RIGHT-TO-ERASURE PURGE: {mode_label}")
    print(f"User ID : {args.user}")
    print(f"Filter  : {filter_expr}")
    print(f"Force   : {args.force}")

    if args.dry_run:
        sim_count = 2 if args.user == "cust-4082" else 0
        verb = "Purged" if args.force else "Would purge"
        print(f"[DRY ] {verb} {sim_count} memory record(s) for {args.user}.")
        if not args.force:
            print("[TIP ] Default force=False only stages; add --force to delete.")
        return {
            "action": "purge",
            "mode": "dry-run",
            "filter": filter_expr,
            "force": args.force,
            "purge_count": sim_count,
        }

    import agentplatform  # noqa: PLC0415

    env_vals = _load_env_file(Path(args.env_file))
    mb_name = args.memory_bank_name or env_vals.get("MEMORY_BANK_NAME")
    if not mb_name:
        raise RuntimeError("MEMORY_BANK_NAME missing; run --action setup first.")

    client = agentplatform.Client(project=args.project, location=args.location)
    op = client.memory_banks.memories.purge(
        name=mb_name,
        filter=filter_expr,
        force=bool(args.force),
        config={"wait_for_completion": True},
    )
    purge_count = getattr(getattr(op, "response", None), "purge_count", 0)
    verb = "Purged" if args.force else "Staged (would purge)"
    print(f"[OK  ] {verb}: {purge_count} memory record(s)")
    if not args.force:
        print("[TIP ] Re-run with --force to permanently delete these records.")
    return {
        "action": "purge",
        "mode": "cloud",
        "filter": filter_expr,
        "force": bool(args.force),
        "purge_count": int(purge_count or 0),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Configure Memory Bank TTL, topics, and GDPR purge."
    )
    p.add_argument(
        "--action",
        choices=("setup", "incident", "purge"),
        default="setup",
        help="Operation to run (default: setup).",
    )
    p.add_argument(
        "--project",
        default=os.environ.get("GOOGLE_CLOUD_PROJECT", DEFAULT_PROJECT),
    )
    p.add_argument(
        "--location",
        default=os.environ.get("MEMORY_BANK_LOCATION", DEFAULT_LOCATION),
    )
    p.add_argument("--display-name", default=DEFAULT_DISPLAY_NAME)
    p.add_argument("--env-file", default=DEFAULT_ENV_FILE)
    p.add_argument("--memory-bank-name", default=os.environ.get("MEMORY_BANK_NAME", ""))
    p.add_argument("--default-ttl-days", type=int, default=30)
    p.add_argument("--incident-ttl-days", type=int, default=7)
    p.add_argument("--revision-ttl-days", type=int, default=30)
    p.add_argument("--granular", action="store_true")
    p.add_argument("--user", default="cust-4082")
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--json-out", default="")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.action == "setup":
        result = run_setup(args)
    elif args.action == "incident":
        result = run_incident(args)
    else:
        result = run_purge(args)

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

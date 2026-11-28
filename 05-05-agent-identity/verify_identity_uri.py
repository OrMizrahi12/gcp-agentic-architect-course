#!/usr/bin/env python3
"""Validate Agent Identity URIs, lifecycle diffs, and bucket IAM rules.

Stdlib-only helper for Lesson L5.5 (Kestrel Couriers Dispatch lab).
Supports both organization trust domains (agents.global.org-ORG_ID) and
orgless project trust domains (agents.global.proj-PROJECT_NUMBER).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass

# Verified live 2026-11-26 from docs.cloud.google.com/iam/docs/
# agent-identity-overview and .../scale/runtime/agent-identity
AGENT_URI_RE = re.compile(
    r"^(?P<scheme>principal|spiffe)://"
    r"(?P<trust_domain>agents\.global\."
    r"(?P<scope_kind>org|proj)-(?P<scope_id>[0-9]+)\.system\.id\.goog)"
    r"/resources/(?P<service>aiplatform|discoveryengine|run|container)"
    r"/projects/(?P<project_number>[0-9]+)"
    r"/locations/(?P<location>[a-z0-9-]+)"
    r"/(?P<collection>reasoningEngines|engines|services|clusters)"
    r"/(?P<agent_id>[A-Za-z0-9._-]+)$"
)

PRINCIPAL_SET_RE = re.compile(
    r"^principalSet://"
    r"(?P<trust_domain>agents\.global\."
    r"(?P<scope_kind>org|proj)-(?P<scope_id>[0-9]+)\.system\.id\.goog)"
    r"/(?P<selector>(?:\*|attribute\.platform/[a-z0-9]+"
    r"|attribute\.platformContainer/[a-z0-9]+/projects/[0-9]+))$"
)

PAB_TARGET_RE = re.compile(
    r"^//"
    r"(?P<trust_domain>agents\.global\."
    r"(?P<scope_kind>org|proj)-(?P<scope_id>[0-9]+)\.system\.id\.goog)"
    r"/attribute\.container/projects/(?P<project_number>[0-9]+)$"
)

UNSUPPORTED_GCS_LEGACY_ROLES = frozenset(
    {
        "roles/storage.legacyBucketReader",
        "roles/storage.legacyBucketWriter",
        "roles/storage.legacyBucketOwner",
    }
)


@dataclass(frozen=True)
class ParsedAgentIdentity:
    """Structured components of a Google Cloud Agent Identity URI."""

    scheme: str
    trust_domain: str
    scope_kind: str
    scope_id: str
    service: str
    project_number: str
    location: str
    collection: str
    agent_id: str

    @property
    def iam_member(self) -> str:
        """Canonical IAM --member value (always principal://)."""
        return (
            f"principal://{self.trust_domain}/resources/{self.service}"
            f"/projects/{self.project_number}/locations/{self.location}"
            f"/{self.collection}/{self.agent_id}"
        )

    @property
    def spiffe_id(self) -> str:
        """Canonical SPIFFE ID (always spiffe://)."""
        return self.iam_member.replace("principal://", "spiffe://", 1)

    @property
    def has_organization(self) -> bool:
        """True when backed by an org-scoped trust domain."""
        return self.scope_kind == "org"


def normalize_effective_identity(raw_value: str) -> str:
    """Prepend principal:// to spec.effectiveIdentity when omitted.

    The Agent Runtime API and `gcloud ai reasoning-engines describe`
    return spec.effectiveIdentity WITHOUT the `principal://` prefix.
    """
    cleaned = raw_value.strip()
    if not cleaned:
        raise ValueError("effectiveIdentity is empty")
    if cleaned.startswith("principal://"):
        return cleaned
    if cleaned.startswith("spiffe://"):
        return "principal://" + cleaned.removeprefix("spiffe://")
    if cleaned.startswith("agents.global."):
        return "principal://" + cleaned
    raise ValueError(
        f"Not an Agent Identity (looks like a service account): {cleaned}"
    )


def parse_agent_identity(uri: str) -> ParsedAgentIdentity:
    """Parse and validate a single-agent principal:// or spiffe:// URI."""
    cleaned = uri.strip()
    match = AGENT_URI_RE.match(cleaned)
    if not match:
        raise ValueError(f"Invalid Agent Identity URI: {cleaned}")
    return ParsedAgentIdentity(**match.groupdict())


def validate_principal_set(uri: str) -> dict[str, str]:
    """Validate an IAM principalSet:// URI for project/org agent sets."""
    match = PRINCIPAL_SET_RE.match(uri.strip())
    if not match:
        raise ValueError(f"Invalid Agent Identity principalSet: {uri}")
    return match.groupdict()


def validate_pab_target(uri: str) -> dict[str, str]:
    """Validate a Principal Access Boundary target principal set URI."""
    match = PAB_TARGET_RE.match(uri.strip())
    if not match:
        raise ValueError(f"Invalid PAB agent target principal set: {uri}")
    return match.groupdict()


def validate_role_for_agent_identity(role: str) -> None:
    """Reject GCS legacy bucket roles unsupported on Agent Identities."""
    if role.strip() in UNSUPPORTED_GCS_LEGACY_ROLES:
        raise ValueError(
            f"Unsupported role for Agent Identity: {role}. "
            "Use standard IAM roles such as roles/storage.objectViewer."
        )


def compare_identities(before_uri: str, after_uri: str) -> dict[str, str]:
    """Compare Agent Identities across update vs delete+redeploy."""
    before = parse_agent_identity(normalize_effective_identity(before_uri))
    after = parse_agent_identity(normalize_effective_identity(after_uri))
    same_id = before.iam_member == after.iam_member
    if same_id:
        return {
            "verdict": "SAME_IDENTITY",
            "lifecycle": "IN_PLACE_UPDATE",
            "before_id": before.agent_id,
            "after_id": after.agent_id,
            "iam_impact": "Existing bucket IAM bindings stay active.",
        }
    return {
        "verdict": "NEW_IDENTITY",
        "lifecycle": "DELETE_AND_REDEPLOY",
        "before_id": before.agent_id,
        "after_id": after.agent_id,
        "iam_impact": (
            "Old IAM bindings orphaned; new principal gets 403 until bound."
        ),
    }


def check_bucket_access(
    principal_uri: str,
    bucket_name: str,
    bucket_bindings: dict[str, dict[str, set[str]]],
    required_role: str = "roles/storage.objectViewer",
) -> dict[str, str | int]:
    """Evaluate resource-level IAM binding for a single GCS bucket."""
    member = parse_agent_identity(
        normalize_effective_identity(principal_uri)
    ).iam_member
    validate_role_for_agent_identity(required_role)
    role_map = bucket_bindings.get(bucket_name, {})
    if member in role_map.get(required_role, set()):
        return {
            "bucket": bucket_name,
            "http_code": 200,
            "status": "OK",
            "reason": f"Matched {required_role} on gs://{bucket_name}",
        }
    return {
        "bucket": bucket_name,
        "http_code": 403,
        "status": "DENIED",
        "reason": f"403 PermissionDenied on gs://{bucket_name}",
    }


def _print_parsed_table(parsed: ParsedAgentIdentity) -> None:
    line = "-" * 72
    print(line)
    print("AGENT IDENTITY URI CHECK (VALID)")
    print(line)
    rows = [
        ("Trust Domain", parsed.trust_domain),
        ("Scope", "Organization (org-)" if parsed.has_organization
         else "Orgless Project (proj-)"),
        ("Service", parsed.service),
        ("Project Num", parsed.project_number),
        ("Location", parsed.location),
        ("Resource ID", parsed.agent_id),
    ]
    for label, value in rows:
        print(f"  {label:<14}: {value}")
    print(line)


def _print_diff_table(result: dict[str, str]) -> None:
    line = "-" * 72
    print(line)
    print(f"LIFECYCLE CHECK : {result['lifecycle']} -> {result['verdict']}")
    print(line)
    print(f"  Before ID     : {result['before_id']}")
    print(f"  After ID      : {result['after_id']}")
    print(f"  IAM Impact    : {result['iam_impact']}")
    print(line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uri", help="Single Agent Identity URI to check.")
    parser.add_argument("--before", help="Identity URI before operation.")
    parser.add_argument("--after", help="Identity URI after operation.")
    parser.add_argument("--json", action="store_true", help="JSON output.")
    args = parser.parse_args(argv)

    if args.before and args.after:
        diff = compare_identities(args.before, args.after)
        if args.json:
            print(json.dumps(diff, indent=2))
        else:
            _print_diff_table(diff)
        return 0

    if args.uri:
        norm = normalize_effective_identity(args.uri)
        parsed = parse_agent_identity(norm)
        if args.json:
            out = asdict(parsed)
            out["iam_member"] = parsed.iam_member
            print(json.dumps(out, indent=2))
        else:
            _print_parsed_table(parsed)
        return 0

    parser.error("Provide either --uri or both --before and --after.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

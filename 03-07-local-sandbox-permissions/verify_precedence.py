#!/usr/bin/env python3
"""Validate an Antigravity CLI settings.json file and evaluate permission rules.

Demonstrates Antigravity's documented rule grammar, implicit file rules, shell
exact-match guardrail, and strict precedence order: DENY > ASK > ALLOW.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any

RULE_RE = re.compile(
    r"^(command|read_file|write_file|read_url|execute_url|mcp|unsandboxed)\((.*)\)$"
)

# Shell constructs documented by Antigravity that disable prefix matching and
# require an exact full-line match (or fall back to ASK).
EXACT_MATCH_PATTERNS = [
    re.compile(r"\$\("),            # command substitution $(...)
    re.compile(r"`"),               # backtick substitution
    re.compile(r"<\("),             # process substitution <(...)
    re.compile(r"\$\(\("),          # arithmetic expansion $((...))
    re.compile(r"\{[^}\s]+,[^}\s]+\}"),  # brace expansion {a,b}
    re.compile(r"(?:^|\s)git\s+-c\s+core\.pager="),
    re.compile(r"--to-command\b"),
]


def normalize_path(path: str) -> str:
    """Mirror Antigravity cross-platform path normalization."""
    cleaned = re.sub(r"^[A-Za-z]:", "", path.strip()).replace("\\", "/")
    cleaned = re.sub(r"/+", "/", cleaned)
    return cleaned.lstrip("./") if cleaned.startswith("./") else cleaned


def parse_rule(rule: str) -> tuple[str, str]:
    match = RULE_RE.match(rule)
    if not match:
        raise ValueError(f"Invalid permissionRule syntax: {rule!r}")
    return match.group(1), match.group(2)


def requires_exact_command_match(cmd: str) -> bool:
    return any(pat.search(cmd) for pat in EXACT_MATCH_PATTERNS)


def match_command(pattern: str, cmd: str, exact_only: bool) -> bool:
    if pattern == "*":
        return not exact_only
    if pattern.startswith("regex:"):
        raw = pattern[len("regex:"):]
        if exact_only:
            return re.fullmatch(raw, cmd) is not None
        pat_tokens = shlex.split(raw)
        cmd_tokens = shlex.split(cmd)
        if len(cmd_tokens) < len(pat_tokens):
            return False
        return all(
            re.fullmatch(pt, ct) is not None
            for pt, ct in zip(pat_tokens, cmd_tokens)
        )
    if exact_only:
        return cmd == pattern
    pat_tokens = shlex.split(pattern)
    cmd_tokens = shlex.split(cmd)
    return len(cmd_tokens) >= len(pat_tokens) and cmd_tokens[: len(pat_tokens)] == pat_tokens


def match_path(pattern: str, target: str) -> bool:
    if pattern == "*":
        return True
    p = normalize_path(pattern)
    t = normalize_path(target)
    if p.endswith("/"):
        return t == p.rstrip("/") or t.startswith(p)
    return t == p or t.startswith(p + "/")


def match_domain(pattern: str, target: str) -> bool:
    if pattern == "*":
        return True
    p = pattern.lower().strip(".")
    t = target.lower().strip(".")
    return t == p or t.endswith("." + p)


def match_mcp(pattern: str, target: str) -> bool:
    if pattern == "*":
        return True
    if pattern.endswith("/*"):
        server = pattern[:-2]
        return target.startswith(server + "/")
    return target == pattern


def rule_matches(
    rule_action: str,
    rule_target: str,
    req_action: str,
    req_target: str,
    list_name: str,
    exact_only: bool,
) -> tuple[bool, str]:
    """Return (matched, note) including documented implicit file rules."""
    if rule_action == req_action:
        if req_action in ("command", "unsandboxed"):
            return match_command(rule_target, req_target, exact_only), ""
        if req_action in ("read_file", "write_file"):
            return match_path(rule_target, req_target), ""
        if req_action in ("read_url", "execute_url"):
            return match_domain(rule_target, req_target), ""
        if req_action == "mcp":
            return match_mcp(rule_target, req_target), ""

    # Documented implicit rules (antigravity.google/docs/permissions/):
    # 1. Allowing write_file(path) implicitly grants read_file(path).
    if list_name == "allow" and rule_action == "write_file" and req_action == "read_file":
        if match_path(rule_target, req_target):
            return True, "implicit: allow write_file -> read_file"

    # 2. Denying read_file(path) immediately blocks write_file(path).
    if list_name == "deny" and rule_action == "read_file" and req_action == "write_file":
        if match_path(rule_target, req_target):
            return True, "implicit: deny read_file -> deny write_file"

    return False, ""


def evaluate_request(
    permissions: dict[str, list[str]],
    req_action: str,
    req_target: str,
) -> dict[str, Any]:
    exact_only = req_action == "command" and requires_exact_command_match(req_target)
    hits: dict[str, list[str]] = {"deny": [], "ask": [], "allow": []}
    notes: list[str] = []

    if exact_only:
        notes.append("shell substitution detected -> prefix match disabled")

    for bucket in ("deny", "ask", "allow"):
        for raw_rule in permissions.get(bucket, []):
            r_action, r_target = parse_rule(raw_rule)
            matched, note = rule_matches(
                r_action, r_target, req_action, req_target, bucket, exact_only
            )
            if matched:
                hits[bucket].append(raw_rule)
                if note:
                    notes.append(note)

    # Strict documented precedence: DENY > ASK > ALLOW
    if hits["deny"]:
        verdict = "DENY"
        reason = f"DENY beats ASK/ALLOW ({', '.join(hits['deny'])})"
    elif hits["ask"]:
        verdict = "ASK"
        reason = f"ASK beats ALLOW ({', '.join(hits['ask'])})"
    elif hits["allow"]:
        verdict = "ALLOW"
        reason = f"Matched ALLOW ({', '.join(hits['allow'])})"
    else:
        verdict = "ASK"
        reason = "No allow match -> fallback to ASK"

    return {
        "action": req_action,
        "target": req_target,
        "hits": hits,
        "verdict": verdict,
        "reason": reason,
        "notes": notes,
    }


DEFAULT_CASES = [
    ("1. Safe workspace git read", "command", "git status"),
    ("2. Allow vs Ask collision", "command", "git push origin main"),
    ("3. Triple collision (Allow+Ask+Deny)", "command", "git push --force origin main"),
    ("4. Shell substitution guardrail", "command", "git log $(whoami)"),
    ("5. Implicit deny read -> write", "write_file", ".env"),
    ("6. MCP Ask vs Deny collision", "mcp", "kestrel-db/drop_table"),
]


def validate_settings(data: dict[str, Any]) -> None:
    valid_modes = {"", "accept-edits", "auto", "plan"}
    valid_tool_perms = {"request-review", "proceed-in-sandbox", "always-proceed", "strict"}

    if "agentMode" in data and data["agentMode"] not in valid_modes:
        raise ValueError(f"Invalid agentMode: {data['agentMode']!r}")
    if "toolPermission" in data and data["toolPermission"] not in valid_tool_perms:
        raise ValueError(f"Invalid toolPermission: {data['toolPermission']!r}")
    if "enableTerminalSandbox" in data and not isinstance(data["enableTerminalSandbox"], bool):
        raise ValueError("enableTerminalSandbox must be a boolean")

    perms = data.get("permissions", {})
    extra = set(perms.keys()) - {"allow", "ask", "deny"}
    if extra:
        raise ValueError(f"Unexpected keys in permissions: {sorted(extra)}")
    for bucket in ("allow", "ask", "deny"):
        for rule in perms.get(bucket, []):
            parse_rule(rule)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Antigravity permission precedence.")
    parser.add_argument(
        "--config",
        default="settings.sandbox.json",
        help="Path to Antigravity settings JSON (default: settings.sandbox.json)",
    )
    args = parser.parse_args()

    cfg_path = Path(args.config)
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    validate_settings(data)

    perms = data.get("permissions", {})
    sandbox = data.get("enableTerminalSandbox", False)
    tool_perm = data.get("toolPermission", "request-review")
    mode = data.get("agentMode", "") or "default"

    print(f"Config: {cfg_path.name}  [SCHEMA OK]")
    print(f"Sandbox: {sandbox}  |  toolPermission: {tool_perm}  |  agentMode: {mode}")
    print("Precedence: DENY > ASK > ALLOW")
    print("-" * 82)

    for label, action, target in DEFAULT_CASES:
        res = evaluate_request(perms, action, target)
        matched_parts = []
        for b in ("allow", "ask", "deny"):
            if res["hits"][b]:
                matched_parts.append(f"{b}={','.join(res['hits'][b])}")
        matched_str = " ; ".join(matched_parts) if matched_parts else "none"
        print(f"[{res['verdict']:<5}] {label}")
        print(f"        call   : {action}({target})")
        print(f"        matched: {matched_str}")
        if res["notes"]:
            print(f"        note   : {'; '.join(res['notes'])}")
    print("-" * 82)
    return 0


if __name__ == "__main__":
    sys.exit(main())

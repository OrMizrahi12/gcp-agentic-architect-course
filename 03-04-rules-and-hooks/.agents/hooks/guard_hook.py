#!/usr/bin/env python3
"""Deterministic Antigravity PreToolUse guard hook for Kestrel Couriers.

Reads an Antigravity PreToolUse JSON payload from stdin and writes a single
camelCase JSON decision object to stdout (`allow`, `ask`, or `deny`).

Policy hierarchy (Deny > Ask > Allow, fail-closed on malformed payloads):
  - DENY: Destructive shell commands (`rm`, `git reset --hard`, `git push --force`,
          `mkfs`, `dd`), shell writes touching protected policy/billing fixtures,
          or file-write tool calls targeting `billing_policy.json`, `fixtures/`,
          `.env`, or credential files.
  - ASK:  Edits to core tracking logic (`tracking_service.py`) or hook files
          (`.agents/hooks.json`, `guard_hook.py`), and any unapproved shell command.
  - ALLOW: Safe read-only test/inspection commands (with no shell chaining) and
           non-protected file operations.
"""

from __future__ import annotations

import json
import re
import sys
from typing import Any

WRITE_TOOLS = {
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "write_file",
    "edit_file",
}

READ_ONLY_TOOLS = {
    "view_file",
    "read_file",
    "list_dir",
    "find_by_name",
    "grep_search",
}

PROTECTED_PATH_PATTERNS = (
    re.compile(r"(^|/)fixtures(/|$)", re.IGNORECASE),
    re.compile(r"billing_policy\.json$", re.IGNORECASE),
    re.compile(r"(^|/)\.env(\.|$)", re.IGNORECASE),
    re.compile(r"application_default_credentials\.json$", re.IGNORECASE),
)

ASK_PATH_PATTERNS = (
    re.compile(r"(^|/)tracking_service\.py$"),
    re.compile(r"(^|/)\.agents/hooks\.json$"),
    re.compile(r"(^|/)guard_hook\.py$"),
)

DESTRUCTIVE_CMD_PATTERNS = (
    re.compile(r"\brm\s+"),
    re.compile(r"\bgit\s+reset\s+--hard\b"),
    re.compile(r"\bgit\s+push\s+.*--force\b"),
    re.compile(r"\bgit\s+clean\s+-[a-z]*f"),
    re.compile(r"\bmkfs(\.\w+)?\b"),
    re.compile(r"\bdd\s+if="),
    re.compile(r"\bchmod\s+777\b"),
    re.compile(r">\s*[^\s]*(billing_policy\.json|fixtures/)"),
    re.compile(r"\b(mv|cp|truncate|shred)\s+.*(billing_policy\.json|fixtures/)"),
)

SHELL_CHAINING_RE = re.compile(r"(;|&&|\|\||\||`|\$\(|<\(|>\()")

SAFE_READ_ONLY_CMD_PATTERNS = (
    re.compile(r"^python3?\s+-m\s+unittest(\s+-[a-zA-Z0-9]+|\s+[\w./-]+)*$"),
    re.compile(r"^pytest(\s+-[a-zA-Z0-9=]+|\s+[\w./-]+)*$"),
    re.compile(r"^git\s+(status|diff|log)(\s+-[a-zA-Z0-9=]+|\s+[\w./-]+)*$"),
    re.compile(r"^(ls|cat|head|tail|pwd|find)(\s+-[a-zA-Z0-9]+|\s+[\w./-]+)*$"),
)


def emit(decision: str, reason: str) -> None:
    """Write the Antigravity PreToolUse JSON decision to stdout."""
    payload = {"decision": decision, "reason": reason}
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def extract_target_path(args: dict[str, Any]) -> str:
    """Extract normalized target file path across Antigravity write tools."""
    for key in ("TargetFile", "Path", "AbsolutePath", "file_path", "path"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip().replace("\\", "/")
    return ""


def evaluate_command(command_line: str) -> tuple[str, str]:
    """Deterministically evaluate a run_command CommandLine."""
    cmd = command_line.strip()
    if not cmd:
        return ("deny", "Blocked by Kestrel guard hook: empty command line.")

    # 1. Explicit DENY checks always run first (Deny > Ask > Allow).
    for pattern in DESTRUCTIVE_CMD_PATTERNS:
        if pattern.search(cmd):
            return (
                "deny",
                "Blocked by Kestrel guard hook: destructive command or protected billing/policy fixture change denied.",
            )

    # 2. Reject shell chaining before checking safe allowlist prefixes.
    if SHELL_CHAINING_RE.search(cmd):
        return (
            "ask",
            "Confirmation required by Kestrel guard hook: chained or subshell command needs human review.",
        )

    # 3. Allow strictly matched read-only test and inspection commands.
    for pattern in SAFE_READ_ONLY_CMD_PATTERNS:
        if pattern.match(cmd):
            return (
                "allow",
                "Allowed by Kestrel guard hook: safe read-only test or inspection command.",
            )

    # 4. All other shell commands default to ASK for human approval.
    return (
        "ask",
        f"Confirmation required by Kestrel guard hook before running unapproved command: {cmd[:80]}",
    )


def evaluate_tool_call(payload: dict[str, Any]) -> tuple[str, str]:
    """Evaluate an Antigravity PreToolUse payload and return (decision, reason)."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return ("deny", "Blocked by Kestrel guard hook: missing toolCall object.")

    tool_name = str(tool_call.get("name", "")).strip()
    args = tool_call.get("args")
    if not tool_name or not isinstance(args, dict):
        return ("deny", "Blocked by Kestrel guard hook: malformed toolCall name or args.")

    if tool_name == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        return evaluate_command(cmd)

    if tool_name in WRITE_TOOLS:
        target = extract_target_path(args)
        if not target:
            return ("ask", "Confirmation required by Kestrel guard hook: unknown write target path.")

        for pattern in PROTECTED_PATH_PATTERNS:
            if pattern.search(target):
                return (
                    "deny",
                    f"Blocked by Kestrel guard hook: protected billing/policy fixture or secret path ({target}).",
                )

        for pattern in ASK_PATH_PATTERNS:
            if pattern.search(target):
                return (
                    "ask",
                    f"Confirmation required by Kestrel guard hook before modifying protected core file ({target}).",
                )

        return ("allow", f"Allowed by Kestrel guard hook: standard workspace write ({target}).")

    if tool_name in READ_ONLY_TOOLS:
        return ("allow", f"Allowed by Kestrel guard hook: read-only tool ({tool_name}).")

    return ("ask", f"Confirmation required by Kestrel guard hook for tool ({tool_name}).")


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        emit("deny", "Blocked by Kestrel guard hook: invalid JSON on stdin (fail closed).")
        return 0

    if not isinstance(payload, dict):
        emit("deny", "Blocked by Kestrel guard hook: expected JSON object on stdin (fail closed).")
        return 0

    decision, reason = evaluate_tool_call(payload)
    emit(decision, reason)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

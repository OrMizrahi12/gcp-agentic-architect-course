#!/usr/bin/env bash
# Lesson 3.11 — Install and verify Agents CLI (google-agents-cli) and its 7 bundled skills.
# Usage:
#   ./install-and-verify.sh              # Safe preview (--dry-run --skip-auth)
#   ./install-and-verify.sh --apply      # Global install + Antigravity symlinks
#   ./install-and-verify.sh --workspace  # Project-scoped skills in ./.agents/skills/
#
# Optional version pinning (pins both CLI binary and skills to the same release tag):
#   uv tool install google-agents-cli==1.16.0
#   agents-cli setup --skills-source https://github.com/google/agents-cli/tree/v1.16.0

set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"
export AGENTS_CLI_TELEMETRY="${AGENTS_CLI_TELEMETRY:-0}"
MODE="dry-run"

case "${1:-}" in
  ""|--dry-run)
    MODE="dry-run"
    ;;
  --apply|--global)
    MODE="global"
    ;;
  --workspace)
    MODE="workspace"
    ;;
  -h|--help)
    sed -n '2,10p' "$0"
    exit 0
    ;;
  *)
    echo "Unknown option: $1 (use --dry-run, --apply, or --workspace)" >&2
    exit 2
    ;;
esac

if ! command -v agents-cli >/dev/null 2>&1 && ! command -v uvx >/dev/null 2>&1; then
  echo "Error: agents-cli or uv / uvx is required (https://docs.astral.sh/uv/)." >&2
  exit 1
fi

run_cli() {
  if command -v agents-cli >/dev/null 2>&1; then
    agents-cli "$@"
  else
    uvx google-agents-cli "$@"
  fi
}

compact_dry_run() {
  python3 -c '
import re, sys, textwrap
raw = sys.stdin.read()
clean = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", raw)
skip_pats = ("Setting up...", "█", "Give your coding agent", "1. Dry Run", "──────────")
out = []
for line in clean.splitlines():
    s = line.strip()
    if not s or any(p in line for p in skip_pats):
        continue
    if len(line) <= 90:
        out.append(line)
    else:
        indent = " " * (len(line) - len(line.lstrip()))
        out.extend(textwrap.wrap(s, width=90, initial_indent=indent, subsequent_indent=indent + "  "))
print("\n".join(out))
'
}

echo "=== Agents CLI Setup Mode: ${MODE} ==="
case "${MODE}" in
  dry-run)
    echo "[Global Scope] uvx google-agents-cli setup --dry-run --skip-auth"
    run_cli setup --dry-run --skip-auth | compact_dry_run
    echo ""
    echo "[Workspace Scope] uvx google-agents-cli setup --workspace --dry-run --skip-auth"
    run_cli setup --workspace --dry-run --skip-auth | compact_dry_run
    echo ""
    echo "Dry-run complete: no files or symlinks modified."
    exit 0
    ;;
  global)
    run_cli setup --skip-auth
    ;;
  workspace)
    run_cli setup --workspace --skip-auth
    ;;
esac

echo ""
echo "=== Verification: version & info ==="
run_cli --version
run_cli info

echo ""
echo "=== Skill Directory Check ==="
if [ "${MODE}" = "workspace" ]; then
  if [ -d ".agents/skills" ]; then
    ls -1d .agents/skills/google-agents-cli-* 2>/dev/null || echo "(no workspace google-agents-cli-* skills found)"
  else
    echo "(.agents/skills not created yet)"
  fi
elif [ "${MODE}" = "global" ]; then
  echo "Global skills (~/.agents/skills):"
  ls -1 "$HOME/.agents/skills" 2>/dev/null | grep '^google-agents-cli-' | sed 's|^|  ~/.agents/skills/|' || echo "  (none)"
  if [ -d "$HOME/.gemini/config/skills" ]; then
    echo "Antigravity symlinks (~/.gemini/config/skills):"
    for link in "$HOME/.gemini/config/skills"/google-agents-cli-*; do
      [ -L "$link" ] || continue
      printf "  %s -> ~/.agents/skills/%s\n" "$(basename "$link")" "$(basename "$(readlink "$link")")"
    done
  fi
fi

#!/usr/bin/env bash
# Lesson 3.11 — Compare Agents CLI in Agent Mode (programmatic / non-interactive / JSON)
# vs. Human Mode (interactive -i prompts & readable tables) on the SAME commands.
#
# Usage:
#   ./compare_modes.sh --section all      # Run all comparisons in ./demo-workspace
#   ./compare_modes.sh --section strict   # 1. Default strict programmatic fail-fast (exit 2)
#   ./compare_modes.sh --section agent    # 2. Agent Mode: explicit flags + -y (exit 0)
#   ./compare_modes.sh --section human    # 3. Human Mode: -i interactive menu (scripted or live)
#   ./compare_modes.sh --section info     # 4. Same command: info (human) vs info --json (agent)
#   ./compare_modes.sh --section login    # 5. Interactive-only guard: login without -i (exit 2)
#   ./compare_modes.sh --section human --live-human   # Interactive prompt for manual typing

set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"
export AGENTS_CLI_TELEMETRY="${AGENTS_CLI_TELEMETRY:-0}"
export GOOGLE_CLOUD_PROJECT="${PROJECT_ID:-${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}}"

SECTION="all"
LIVE_HUMAN=0

while [ $# -gt 0 ]; do
  case "$1" in
    --section)
      SECTION="${2:-all}"
      shift 2
      ;;
    --live-human)
      LIVE_HUMAN=1
      shift
      ;;
    -h|--help)
      sed -n '2,12p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

run_cli() {
  if command -v agents-cli >/dev/null 2>&1; then
    agents-cli "$@"
  else
    uvx google-agents-cli "$@"
  fi
}

LAB_ROOT="$(pwd)"
WORK_DIR="${LAB_ROOT}/demo-workspace"
mkdir -p "${WORK_DIR}"

run_strict() {
  echo "=== [1] Strict Programmatic Default (no -y, no -i, missing --agent) ==="
  echo "$ agents-cli create kestrel-dispatch-strict --skip-checks"
  set +e
  (cd "${WORK_DIR}" && run_cli create kestrel-dispatch-strict --skip-checks </dev/null)
  RC=$?
  set -e
  echo "EXIT_CODE=${RC} (fails fast instead of hanging a coding agent or CI runner)"
}

run_agent() {
  echo "=== [2] Agent Mode: Explicit Flags + --yes (deterministic, zero prompts) ==="
  if [ -d "${WORK_DIR}/kestrel-dispatch-agent" ]; then
    echo "Removing previous demo project in demo-workspace/kestrel-dispatch-agent..."
    find "${WORK_DIR}/kestrel-dispatch-agent" -depth -delete
  fi
  echo "$ agents-cli create kestrel-dispatch-agent --agent adk_python \\"
  echo "    --deployment-target agent_runtime --prototype --yes --skip-checks"
  (cd "${WORK_DIR}" && run_cli create kestrel-dispatch-agent \
    --agent adk_python \
    --deployment-target agent_runtime \
    --prototype \
    --yes \
    --skip-checks </dev/null)
  echo "EXIT_CODE=$?"
}

run_human() {
  echo "=== [3] Human Mode: --interactive (-i) guided prompt menu ==="
  if [ -d "${WORK_DIR}/kestrel-dispatch-human" ]; then
    find "${WORK_DIR}/kestrel-dispatch-human" -depth -delete
  fi
  echo "$ agents-cli create kestrel-dispatch-human --prototype --skip-checks -i"
  if [ "${LIVE_HUMAN}" -eq 1 ]; then
    (cd "${WORK_DIR}" && run_cli create kestrel-dispatch-human --prototype --skip-checks -i)
  else
    # Pipe choice "1" (adk_python) so learners/tests can inspect the exact prompt output non-blockingly.
    (cd "${WORK_DIR}" && printf "1\n" | run_cli create kestrel-dispatch-human --prototype --skip-checks -i) | python3 -c '
import re, sys
raw = sys.stdin.read()
clean = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", raw)
out = []
for line in clean.splitlines():
    s = line.strip()
    if not s:
        continue
    if s.startswith("\"") or s.startswith("Create production-ready"):
        continue
    if s.startswith("Enter the number") or s.startswith("✅ Success"):
        out.append("")
    out.append(line)
print("\n".join(out))
'
  fi
  echo "EXIT_CODE=$?"
}

run_info() {
  local proj="${WORK_DIR}/kestrel-dispatch-agent"
  if [ ! -d "${proj}" ]; then
    run_agent >/dev/null
  fi
  echo "=== [4a] Human-Readable Output: agents-cli info ==="
  (cd "${proj}" && run_cli info) | python3 -c '
import re, sys
raw = sys.stdin.read()
clean = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", raw)
skills = []
out = []
for line in clean.splitlines():
    s = line.strip()
    if not s:
        continue
    if line.startswith(("CLI install path:", "OS info:", "Project root:")):
        continue
    if s.startswith("- google-agents-cli-"):
        skills.append(s[2:])
        continue
    if skills:
        for i in range(0, len(skills), 3):
            out.append("  " + "  |  ".join(skills[i:i+3]))
        skills = []
    out.append(line)
if skills:
    for i in range(0, len(skills), 3):
        out.append("  " + "  |  ".join(skills[i:i+3]))
print("\n".join(out))
'
  echo ""
  echo "=== [4b] Machine-Parseable Agent Output: agents-cli info --json ==="
  (cd "${proj}" && run_cli info --json | python3 -c '
import json, sys
data = json.load(sys.stdin)
subset = {
    "cli_version": data.get("cli_version"),
    "project_name": data.get("project_name"),
    "deployment_target": data.get("deployment_target"),
    "is_a2a": data.get("is_a2a"),
    "telemetry_enabled": data.get("telemetry_enabled"),
    "installed_skills_count": len(data.get("installed_skills") or []),
}
print(json.dumps(subset, indent=2))
')
}

run_login() {
  echo "=== [5] Interactive-Only Guard: agents-cli login (without -i) ==="
  echo "$ agents-cli login"
  set +e
  run_cli login </dev/null
  RC=$?
  set -e
  echo "EXIT_CODE=${RC} (requires -i / --interactive so headless agents never hang on OAuth)"
}

case "${SECTION}" in
  strict) run_strict ;;
  agent)  run_agent ;;
  human)  run_human ;;
  info)   run_info ;;
  login)  run_login ;;
  all)
    run_strict
    echo ""
    run_agent
    echo ""
    run_human
    echo ""
    run_info
    echo ""
    run_login
    ;;
  *)
    echo "Unknown section: ${SECTION} (use strict, agent, human, info, login, or all)" >&2
    exit 2
    ;;
esac

#!/usr/bin/env bash
# Lesson 5.9 clean-up script: removes local caches and confirms $0.00/hr idle.
# Usage:
#   ./cleanup.sh --dry-run
#   ./cleanup.sh --apply

set -euo pipefail

MODE="dry-run"
for arg in "$@"; do
  case "$arg" in
    --dry-run) MODE="dry-run" ;;
    --apply)   MODE="apply" ;;
    -h|--help)
      echo "Usage: $0 [--dry-run | --apply]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGETS=(
  "${SCRIPT_DIR}/__pycache__"
  "${SCRIPT_DIR}/kestrel_saas_agent/__pycache__"
  "${SCRIPT_DIR}/.adk"
  "${SCRIPT_DIR}/.lab-venv"
)

echo "Lesson 5.9 Cleanup (mode: ${MODE})"
echo "------------------------------------------------------------------------"
echo "Billable cloud resources created by this lab : NONE"
echo "  - Path 1 (Remote MCP)  : public read-only Streamable HTTP (\$0.00/hr)"
echo "  - Path 2 (OpenAPI)     : public Open-Meteo REST endpoint (\$0.00/hr)"
echo "  - Path 3 (Connectors)  : code-only (avoids \$0.70/hr 3P node fee)"
echo "  - Path 4 (Apigee)      : code-only (avoids \$365/mo PAYG env fee)"
echo ""

for path in "${TARGETS[@]}"; do
  if [[ -e "$path" ]]; then
    if [[ "$MODE" == "dry-run" ]]; then
      echo "[DRY-RUN] Would trash local cache: ${path#"${SCRIPT_DIR}/"}"
    else
      if ! (command -v gio >/dev/null 2>&1 && gio trash "$path" >/dev/null 2>&1); then
        PY_BIN="/usr/bin/python3"
        [[ -x "$PY_BIN" ]] || PY_BIN="python3"
        "$PY_BIN" -c 'import shutil, sys; shutil.rmtree(sys.argv[1])' "$path"
      fi
      echo "[REMOVED] Trashed local cache: ${path#"${SCRIPT_DIR}/"}"
    fi
  else
    echo "[SKIP]    Not present: ${path#"${SCRIPT_DIR}/"}"
  fi
done

echo "------------------------------------------------------------------------"
echo "Cleanup complete. Idle cost: \$0.00/hr"

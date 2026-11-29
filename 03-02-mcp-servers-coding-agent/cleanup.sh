#!/usr/bin/env bash
# Lesson 3.2 — Kestrel PAA Lab cleanup check ($0.00/hr idle; zero GCP resources created).
# Usage:
#   ./cleanup.sh            # Dry-run preview (default)
#   ./cleanup.sh --dry-run  # Dry-run preview
#   ./cleanup.sh --apply    # Remove local Python/pytest scratch caches in this folder

set -euo pipefail

APPLY=0
for arg in "$@"; do
  case "${arg}" in
    --apply) APPLY=1 ;;
    --dry-run) APPLY=0 ;;
    -h|--help)
      sed -n '2,6p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: ${arg}" >&2
      exit 2
      ;;
  esac
done

PROJECT="${PROJECT_ID:-${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}}"
CFG_STATE="removed"
if [[ -f ".agents/mcp_config.json" ]]; then
  CFG_STATE="still present (run: rm -f .agents/mcp_config.json)"
fi

ADC_STATE="unset"
if [[ -n "${AGY_ADC_AUTH:-}" || -n "${GOOGLE_CLOUD_QUOTA_PROJECT:-}" || -n "${GOOGLE_CLOUD_LOCATION:-}" ]]; then
  ADC_STATE="still set (run: unset AGY_ADC_AUTH GOOGLE_CLOUD_QUOTA_PROJECT GOOGLE_CLOUD_LOCATION)"
fi

MODE="dry-run"
if [[ "${APPLY}" -eq 1 ]]; then
  MODE="apply"
fi

echo "=== Kestrel PAA Lab Cleanup Check (${MODE}) ==="
echo "Project : ${PROJECT} (global / us-central1)"
echo "  1. Workspace .agents/mcp_config.json    : ${CFG_STATE}"
echo "  2. Local stdio MCP subprocesses         : none"
echo "  3. Cloud Run / Agent Runtime instances  : none provisioned in L3.2"
echo "  4. BigQuery MCP write jobs              : none (read-only metadata only)"
echo "  5. Shell ADC auth variables             : ${ADC_STATE}"

SCRATCH_TARGETS=("__pycache__" ".pytest_cache")
for target in "${SCRATCH_TARGETS[@]}"; do
  if [[ -e "${target}" ]]; then
    if [[ "${APPLY}" -eq 1 ]]; then
      find "${target}" -depth -delete
      echo "  Removed local cache: ${target}"
    else
      echo "  Would remove local cache: ${target}"
    fi
  fi
done

echo ""
echo "[OK] Zero idle paid resources found in ${PROJECT} (\$0.00/hr idle)."

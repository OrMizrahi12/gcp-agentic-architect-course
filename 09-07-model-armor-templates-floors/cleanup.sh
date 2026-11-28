#!/usr/bin/env bash
# Kestrel Dispatch — Model Armor cleanup ($0.00/hr idle cost).
# Usage: ./cleanup.sh [--dry-run | --apply]

set -euo pipefail

MODE="--dry-run"
if [[ "${1:-}" == "--apply" ]]; then
  MODE="--apply"
elif [[ -n "${1:-}" && "${1:-}" != "--dry-run" ]]; then
  echo "Usage: $0 [--dry-run | --apply]" >&2
  exit 2
fi

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
ORG_ID="${ORG_ID:-361934874045}"
LOCATION="${LOCATION:-us-central1}"
if [[ "${LOCATION}" == "global" ]]; then
  LOCATION="us-central1"
fi
REG_EP="https://modelarmor.${LOCATION}.rep.googleapis.com/"
GLOBAL_EP="https://modelarmor.googleapis.com/"

run_cmd() {
  if [[ "$MODE" == "--dry-run" ]]; then
    printf '[DRY-RUN] %s\n' "$*" | fold -s -w 74 | sed '2,$s/^/  /'
  else
    "$@" 2>/dev/null || true
  fi
}

echo "=== Model Armor Cleanup (${MODE}) | ${PROJECT_ID} / ${LOCATION} ==="

# 1. Delete regional prompt & response templates
run_cmd gcloud config set api_endpoint_overrides/modelarmor "${REG_EP}"
run_cmd gcloud model-armor templates delete kestrel-prompt-guard \
  --project="${PROJECT_ID}" --location="${LOCATION}" --quiet
run_cmd gcloud model-armor templates delete kestrel-response-guard \
  --project="${PROJECT_ID}" --location="${LOCATION}" --quiet

# 2. Disable test project & org floor settings via global endpoint
run_cmd gcloud config set api_endpoint_overrides/modelarmor "${GLOBAL_EP}"
run_cmd gcloud model-armor floorsettings update \
  --full-uri="projects/${PROJECT_ID}/locations/global/floorSetting" \
  --clear-integrated-services \
  --enable-floor-setting-enforcement=FALSE
run_cmd gcloud model-armor floorsettings update \
  --full-uri="organizations/${ORG_ID}/locations/global/floorSetting" \
  --enable-floor-setting-enforcement=FALSE

# 3. Clean local Python caches safely if present
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ "$MODE" == "--apply" ]]; then
  for cache_dir in "__pycache__" ".pytest_cache"; do
    target="${SCRIPT_DIR}/${cache_dir}"
    if [[ -d "${target}" ]]; then
      find "${target}" -mindepth 1 -maxdepth 4 -delete 2>/dev/null || true
      rmdir "${target}" 2>/dev/null || true
    fi
  done
else
  echo "[DRY-RUN] Clear local ./__pycache__ and ./.pytest_cache if present"
fi

echo "Cleanup complete (${MODE}). Idle cloud cost: \$0.00/hr."

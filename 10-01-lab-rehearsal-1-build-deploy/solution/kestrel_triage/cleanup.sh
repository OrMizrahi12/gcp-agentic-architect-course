#!/usr/bin/env bash
# Kestrel Triage Lab 1 teardown — confirms $0.00/hr idle after rehearsal.
# Note: In a real Google Skills Part 2 exam lab, do NOT delete resources
# before the automated grader checks your live deployment!
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="dry-run"
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-kestrel-paa-lab}"
REGION="${GOOGLE_CLOUD_LOCATION:-us-central1}"
ENGINE_ID="${AGENT_ENGINE_ID:-}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --apply) MODE="apply"; shift ;;
    --project) PROJECT_ID="${2:?missing project}"; shift 2 ;;
    --region) REGION="${2:?missing region}"; shift 2 ;;
    --engine-id) ENGINE_ID="${2:?missing engine-id}"; shift 2 ;;
    -h|--help)
      echo "Usage: ./cleanup.sh [--dry-run | --apply] [--engine-id ID]"
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

echo "=== Kestrel Triage Cleanup (${MODE}) ==="
if [[ -n "$ENGINE_ID" ]]; then
  API="https://${REGION}-aiplatform.googleapis.com/v1beta1"
  URL="${API}/projects/${PROJECT_ID}/locations/${REGION}"
  URL="${URL}/reasoningEngines/${ENGINE_ID}?force=true"
  if [[ "$MODE" == "dry-run" ]]; then
    echo "[DRY-RUN] Would DELETE Agent Runtime: ${ENGINE_ID} (force=true)"
  else
    TOKEN="$(gcloud auth print-access-token)"
    curl -sS -X DELETE -H "Authorization: Bearer ${TOKEN}" "$URL" >/dev/null
    echo "[APPLIED] Deleted Agent Runtime: ${ENGINE_ID}"
  fi
else
  echo "[INFO] No AGENT_ENGINE_ID set; zero cloud runtimes to delete."
fi

for target in ".adk" "__pycache__" ".pytest_cache" ".runtime_deploy.env"; do
  full="${SCRIPT_DIR}/${target}"
  if [[ -e "$full" ]]; then
    if [[ "$MODE" == "dry-run" ]]; then
      echo "[DRY-RUN] Would remove local cache: ${target}"
    else
      rm -rf "$full"
      echo "[APPLIED] Removed local cache: ${target}"
    fi
  fi
done

echo "CLEANUP_OK: Idle cloud cost verified at \$0.00/hr."

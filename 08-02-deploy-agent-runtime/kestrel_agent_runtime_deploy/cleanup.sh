#!/usr/bin/env bash
# Kestrel Couriers — Lesson L8.2 Safe Cleanup Script
# Default: --dry-run (read-only preview). Pass --apply to delete cloud state.
# Deletes deployed Agent Runtime (`?force=true` removes child Sessions &
# Memory Bank) and local staging artifacts -> confirms $0.00/hr idle spend.
set -euo pipefail

APPLY=0
LOCATION="${AGENT_LOCATION:-us-central1}"
if [[ "$LOCATION" == "global" ]]; then
  LOCATION="us-central1"
fi
ENV_FILE=".runtime_deploy.env"

usage() {
  cat <<'EOF'
Usage: ./cleanup.sh [--dry-run | --apply] [--location LOC]
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1; shift ;;
    --dry-run) APPLY=0; shift ;;
    --location) LOCATION="${2:?missing location}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown arg: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -f "$ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$ENV_FILE"
fi

PROJECT_ID="${PROJECT_ID:-${GOOGLE_CLOUD_PROJECT:-}}"
if [[ -z "$PROJECT_ID" ]]; then
  if [[ "$APPLY" -eq 0 ]]; then
    PROJECT_ID="kestrel-paa-lab"
  else
    PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
  fi
fi

ENGINE_ID="${AGENT_ENGINE_ID:-}"
API_HOST="https://${LOCATION}-aiplatform.googleapis.com"
API_BASE="${API_HOST}/v1beta1/projects/${PROJECT_ID}/locations/${LOCATION}"

if [[ "$APPLY" -eq 0 ]]; then
  echo "=== [DRY-RUN] Lesson L8.2 Agent Runtime Cleanup Preview ==="
  echo "Project:  ${PROJECT_ID}"
  echo "Region:   ${LOCATION}"
  if [[ -n "$ENGINE_ID" ]]; then
    echo "Delete:   DELETE ${API_BASE}/reasoningEngines/${ENGINE_ID}?force=true"
  else
    echo "Delete:   Any leftover 'kestrel-dispatch-runtime' engines (?force=true)"
  fi
  echo "Remove:   ${ENV_FILE}, live-runtime-query.json, temp staging dirs"
  echo "Post-run: Verify 0 running instances -> \$0.00/hr ongoing spend."
  echo "Re-run with --apply to execute teardown."
  exit 0
fi

echo "=== [APPLY] Tearing down Lesson L8.2 Agent Runtime resources ==="
TOKEN="$(gcloud auth print-access-token)"

list_kestrel_engines() {
  curl -fsS \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${API_BASE}/reasoningEngines" | python3 -c '
import json, sys
items = (json.load(sys.stdin) or {}).get("reasoningEngines") or []
for item in items:
    if item.get("displayName") == "kestrel-dispatch-runtime":
        print(item.get("name", "").rsplit("/", 1)[-1])
'
}

delete_engine_with_retry() {
  local eid="$1"
  local url="${API_BASE}/reasoningEngines/${eid}?force=true"
  local attempt code
  for attempt in 1 2 3 4; do
    code="$(curl -sS -o /tmp/l82_del_resp.json -w '%{http_code}' -X DELETE \
      -H "Authorization: Bearer ${TOKEN}" \
      -H "x-goog-user-project: ${PROJECT_ID}" "$url")"
    if [[ "$code" == "200" || "$code" == "204" || "$code" == "404" ]]; then
      echo "Deleted reasoningEngines/${eid} (HTTP ${code}, force=true)."
      return 0
    fi
    echo "Attempt ${attempt} returned HTTP ${code}; waiting 5s for drain..."
    sleep 5
  done
  echo "WARN: Delete returned HTTP ${code} for ${eid}:" >&2
  cat /tmp/l82_del_resp.json >&2 || true
  return 1
}

if [[ -n "$ENGINE_ID" ]]; then
  delete_engine_with_retry "$ENGINE_ID"
else
  IDS="$(list_kestrel_engines)"
  if [[ -z "$IDS" ]]; then
    echo "No leftover kestrel-dispatch-runtime engines found."
  else
    for id in $IDS; do
      delete_engine_with_retry "$id"
    done
  fi
fi

rm -f "$ENV_FILE" live-runtime-query.json /tmp/l82_del_resp.json
python3 - <<'PY'
import pathlib, shutil
for p in pathlib.Path(".").glob("kestrel_dispatch_tmp*"):
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p, ignore_errors=True)
PY

LEFT=""
for _wait in 1 2 3 4 5 6 7 8 9 10 11 12; do
  LEFT="$(list_kestrel_engines)"
  if [[ -z "$LEFT" ]]; then
    break
  fi
  sleep 5
done
if [[ -z "$LEFT" ]]; then
  echo "CLEANUP COMPLETE: 0 kestrel-dispatch-runtime engines -> \$0.00/hr."
else
  echo "WARN: Remaining engines: ${LEFT}" >&2
  exit 1
fi

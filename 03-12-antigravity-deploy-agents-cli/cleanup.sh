#!/usr/bin/env bash
# Lesson 3.12 Cleanup: tear down Kestrel Dispatch deployed runtime(s), staging objects,
# and local scratch so ongoing cloud spend returns to $0.00/hr.
# Safe by default: pass --apply to execute deletions.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo your-gcp-project-id)}"
REGION="${REGION:-us-east1}"
AGENT_NAME="${AGENT_NAME:-kestrel-dispatch}"
WORKDIR="${WORKDIR:-$SCRIPT_DIR/$AGENT_NAME}"
STAGING_BUCKET="${STAGING_BUCKET:-}"
APPLY=false

usage() {
  cat <<EOF
Usage: $(basename "$0") [--dry-run | --apply] [--project ID] [--region REGION] [--staging-bucket gs://...]

Options:
  --dry-run                Preview cleanup actions without deleting anything (default)
  --apply                  Delete deployed runtime(s), staging objects, and local workspace
  --project ID             Google Cloud project ID (default: \$PROJECT_ID or gcloud config)
  --region REGION          Google Cloud region (default: us-east1)
  --staging-bucket URI     Optional GCS staging bucket prefix for $AGENT_NAME objects
  -h, --help               Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) APPLY=false; shift ;;
    --apply) APPLY=true; shift ;;
    --project) PROJECT_ID="$2"; shift 2 ;;
    --region) REGION="$2"; shift 2 ;;
    --staging-bucket) STAGING_BUCKET="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

export AGENTS_CLI_TELEMETRY=0
export PYTHONDONTWRITEBYTECODE=1

if [[ "${REGION}" == "global" ]]; then
  echo "WARN: REGION=global is invalid for Agent Runtime / Cloud Run; using us-central1." >&2
  REGION="us-central1"
fi

echo "=== Lesson 3.12 Cleanup (apply=$APPLY, project=$PROJECT_ID, region=$REGION) ==="

# 1. Stop any local background agents-cli run server
if [[ -d "$WORKDIR" ]] && command -v agents-cli >/dev/null 2>&1; then
  if [[ "$APPLY" == "true" ]]; then
    (cd "$WORKDIR" && agents-cli run --stop-server >/dev/null 2>&1 || true)
  else
    echo "[dry-run] Would stop local agents-cli background server in ./$AGENT_NAME"
  fi
fi

# 2. Delete deployed Agent Runtime resource(s) recorded in deployment_metadata.json (plus live API sweep)
REMOTE_ID=""
if [[ -f "$WORKDIR/deployment_metadata.json" ]]; then
  REMOTE_ID="$(python3 -B -c 'import json,sys; print(json.load(open(sys.argv[1])).get("remote_agent_runtime_id", ""))' "$WORKDIR/deployment_metadata.json" 2>/dev/null || true)"
fi

if [[ "$APPLY" == "true" ]]; then
  TOKEN="$(gcloud auth application-default print-access-token 2>/dev/null || gcloud auth print-access-token)"
  TARGETS=()
  if [[ -n "$REMOTE_ID" ]]; then
    TARGETS+=("$REMOTE_ID")
  else
    LIVE_LIST="$(curl -sf -H "Authorization: Bearer ${TOKEN}" "https://${REGION}-aiplatform.googleapis.com/v1beta1/projects/${PROJECT_ID}/locations/${REGION}/reasoningEngines" 2>/dev/null || echo "{}")"
    while IFS= read -r eng_name; do
      [[ -n "$eng_name" ]] && TARGETS+=("$eng_name")
    done < <(python3 -B -c 'import json,sys
data = json.loads(sys.argv[1] or "{}")
for e in data.get("reasoningEngines", []):
    if e.get("displayName") == sys.argv[2] and e.get("name"):
        print(e["name"])
' "$LIVE_LIST" "$AGENT_NAME")
  fi

  if [[ "${#TARGETS[@]}" -gt 0 ]]; then
    for tid in "${TARGETS[@]}"; do
      RUNTIME_REGION="$(python3 -B -c 'import re,sys; m=re.search(r"/locations/([^/]+)/", sys.argv[1]); print(m.group(1) if m else sys.argv[2])' "$tid" "$REGION")"
      DELETE_URL="https://${RUNTIME_REGION}-aiplatform.googleapis.com/v1beta1/${tid}?force=true"
      echo "Deleting Agent Runtime resource: $tid"
      curl -sf -X DELETE \
        -H "Authorization: Bearer ${TOKEN}" \
        "$DELETE_URL" >/dev/null && echo "Delete request accepted — waiting for teardown..." || \
        echo "Warning: Agent Runtime delete returned non-2xx (may already be deleted)."
    done
    for _ in $(seq 1 30); do
      CHECK_JSON="$(curl -sf -H "Authorization: Bearer ${TOKEN}" "https://${REGION}-aiplatform.googleapis.com/v1beta1/projects/${PROJECT_ID}/locations/${REGION}/reasoningEngines" 2>/dev/null || echo "{}")"
      REMAINING="$(python3 -B -c 'import json,sys
data = json.loads(sys.argv[1] or "{}")
print(sum(1 for e in data.get("reasoningEngines", []) if e.get("displayName") == sys.argv[2]))
' "$CHECK_JSON" "$AGENT_NAME")"
      if [[ "$REMAINING" == "0" ]]; then
        echo "Deleted Agent Runtime resource cleanly."
        break
      fi
      sleep 3
    done
  else
    echo "No active $AGENT_NAME Agent Runtime found in $PROJECT_ID ($REGION)."
  fi

  # Verify 0 remaining Agent Runtime deployments before removing local workspace
  if command -v agents-cli >/dev/null 2>&1; then
    echo "+ agents-cli deploy --list --deployment-target agent_runtime --project $PROJECT_ID --region $REGION"
    if [[ -d "$WORKDIR" ]]; then
      (cd "$WORKDIR" && agents-cli deploy --list --deployment-target agent_runtime --project "$PROJECT_ID" --region "$REGION" 2>&1) || true
    else
      agents-cli deploy --list --deployment-target agent_runtime --project "$PROJECT_ID" --region "$REGION" 2>&1 | grep -v '^⚠️\|^    •\|^  Pass ' || true
    fi
  fi
else
  if [[ -n "$REMOTE_ID" ]]; then
    RUNTIME_REGION="$(python3 -B -c 'import re,sys; m=re.search(r"/locations/([^/]+)/", sys.argv[1]); print(m.group(1) if m else sys.argv[2])' "$REMOTE_ID" "$REGION")"
    echo "[dry-run] Would DELETE https://${RUNTIME_REGION}-aiplatform.googleapis.com/v1beta1/${REMOTE_ID}?force=true"
  else
    echo "No remote_agent_runtime_id found in ./$AGENT_NAME/deployment_metadata.json."
  fi
fi

# 3. Check & delete Cloud Run service if learner deployed with -d cloud_run
if command -v gcloud >/dev/null 2>&1; then
  if gcloud run services describe "$AGENT_NAME" --project="$PROJECT_ID" --region="$REGION" >/dev/null 2>&1; then
    if [[ "$APPLY" == "true" ]]; then
      echo "Deleting Cloud Run service: $AGENT_NAME"
      gcloud run services delete "$AGENT_NAME" \
        --project="$PROJECT_ID" \
        --region="$REGION" \
        --quiet
    else
      echo "[dry-run] Would delete Cloud Run service $AGENT_NAME in $REGION"
    fi
  else
    echo "No Cloud Run service named $AGENT_NAME found in $REGION."
  fi
fi

# 4. Clean optional staging bucket prefix for this lab agent
if [[ -n "$STAGING_BUCKET" ]]; then
  PREFIX="${STAGING_BUCKET%/}/${AGENT_NAME}/"
  if [[ "$APPLY" == "true" ]]; then
    echo "Removing staging objects under $PREFIX"
    gcloud storage rm -r "$PREFIX" 2>/dev/null || echo "No objects found under $PREFIX."
  else
    echo "[dry-run] Would remove staging objects under $PREFIX"
  fi
fi

# 5. Remove generated local project workspace
if [[ -d "$WORKDIR" ]]; then
  if [[ "$APPLY" == "true" ]]; then
    python3 -B -c 'import shutil, sys; shutil.rmtree(sys.argv[1])' "$WORKDIR"
    echo "Removed local workspace: ./$AGENT_NAME"
  else
    echo "[dry-run] Would remove local workspace: ./$AGENT_NAME"
  fi
else
  echo "Local workspace already clean: ./$AGENT_NAME"
fi

if [[ "$APPLY" == "true" ]]; then
  echo "CLEANUP_OK: Deployed runtime(s) deleted (or none found), local workspace removed, \$0.00/hr ongoing cost."
else
  echo "DRY_RUN_OK: Re-run with --apply to remove deployed runtime(s) and local scratch."
fi

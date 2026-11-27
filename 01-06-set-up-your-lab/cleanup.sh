#!/usr/bin/env bash
# Kestrel PAA Lab — Idempotent post-lab cleanup check & teardown script.
# Safe by default: runs in --dry-run mode unless --delete is passed explicitly.
#
# Usage:
#   ./scripts/cleanup.sh --dry-run
#   ./scripts/cleanup.sh --delete
#   ./scripts/cleanup.sh --dry-run --project kestrel-paa-lab --region us-central1

set -euo pipefail

MODE="dry-run"
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-}"
REGION="${GOOGLE_CLOUD_LOCATION:-us-central1}"
FOUND=0

usage() {
  cat <<'EOF'
Usage: cleanup.sh [--dry-run | --delete] [--project ID] [--region REGION]

Scans for idle paid Google Cloud resources from course Build labs:
  1. Cloud Run services
  2. Agent Runtime instances (reasoningEngines)
  3. Vertex AI / Agent Platform model endpoints
  4. Vector Search index endpoints and indexes
  5. GKE clusters
  6. Cloud Workstations clusters
  7. Cloud SQL and Memorystore Redis instances

Default mode is --dry-run (read-only). Pass --delete to remove active items.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --delete)  MODE="delete"; shift ;;
    --project) PROJECT_ID="${2:?Missing value for --project}"; shift 2 ;;
    --region)  REGION="${2:?Missing value for --region}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

command -v gcloud >/dev/null 2>&1 || {
  echo "Error: gcloud CLI not found on PATH." >&2; exit 1
}

if [[ -z "$PROJECT_ID" ]]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [[ -z "$PROJECT_ID" || "$PROJECT_ID" == "(unset)" ]]; then
  echo "Error: no project set. Use --project ID or gcloud config." >&2
  exit 1
fi

ENABLED_APIS="$(gcloud services list --enabled --project="$PROJECT_ID" \
  --format='value(config.name)' 2>/dev/null || true)"

api_enabled() { grep -qx "$1" <<< "$ENABLED_APIS"; }
section() { printf '\n== %s ==\n' "$1"; }

report_or_run() {
  local label="$1"; shift
  FOUND=$((FOUND + 1))
  if [[ "$MODE" == "dry-run" ]]; then
    echo "  [ACTIVE] $label"
    echo "           dry-run: $*"
  else
    echo "  [DELETE] $label"
    "$@"
  fi
}

echo "Kestrel Lab Cleanup | mode=$MODE | project=$PROJECT_ID | region=$REGION"

# 1. Cloud Run services
section "1. Cloud Run services"
if api_enabled "run.googleapis.com"; then
  rows="$(gcloud run services list --project="$PROJECT_ID" \
    --format='value(metadata.name,region)' 2>/dev/null || true)"
  if [[ -z "$rows" ]]; then echo "  none"; else
    while IFS=$'\t' read -r name reg; do
      [[ -n "$name" ]] || continue
      report_or_run "Cloud Run: $name ($reg)" \
        gcloud run services delete "$name" --region="$reg" \
        --project="$PROJECT_ID" --quiet
    done <<< "$rows"
  fi
else
  echo "  skipped (run.googleapis.com not enabled)"
fi

# 2. Agent Runtime instances (API resource: reasoningEngines)
section "2. Agent Runtime instances ($REGION)"
if api_enabled "aiplatform.googleapis.com"; then
  token="$(gcloud auth print-access-token 2>/dev/null || true)"
  base="https://${REGION}-aiplatform.googleapis.com/v1"
  json='{}'
  if [[ -n "$token" ]]; then
    json="$(curl -fsS -H "Authorization: Bearer ${token}" \
      -H "x-goog-user-project: ${PROJECT_ID}" \
      "${base}/projects/${PROJECT_ID}/locations/${REGION}/reasoningEngines" \
      2>/dev/null || echo '{}')"
    [[ -n "$json" ]] || json='{}'
  fi
  engines="$(python3 -c '
import json, sys
for x in json.load(sys.stdin).get("reasoningEngines", []):
    print(x.get("name", "") + "\t" + x.get("displayName", "unnamed"))
' <<< "$json")"
  if [[ -z "$engines" ]]; then echo "  none"; else
    while IFS=$'\t' read -r res disp; do
      [[ -n "$res" ]] || continue
      FOUND=$((FOUND + 1))
      if [[ "$MODE" == "dry-run" ]]; then
        echo "  [ACTIVE] Agent Runtime: $disp ($res)"
        echo "           dry-run: DELETE ${base}/${res}?force=true"
      else
        echo "  [DELETE] Agent Runtime: $disp ($res)"
        curl -fsS -X DELETE -H "Authorization: Bearer ${token}" \
          -H "x-goog-user-project: ${PROJECT_ID}" \
          "${base}/${res}?force=true" >/dev/null
      fi
    done <<< "$engines"
  fi
else
  echo "  skipped (aiplatform.googleapis.com not enabled)"
fi

# 3. Vertex AI / Agent Platform model endpoints
section "3. Model endpoints ($REGION)"
if api_enabled "aiplatform.googleapis.com"; then
  rows="$(gcloud ai endpoints list --project="$PROJECT_ID" --region="$REGION" \
    --format='value(name.basename(),displayName)' 2>/dev/null || true)"
  if [[ -z "$rows" ]]; then echo "  none"; else
    while IFS=$'\t' read -r ep disp; do
      [[ -n "$ep" ]] || continue
      report_or_run "Model endpoint: $disp ($ep)" \
        gcloud ai endpoints delete "$ep" --region="$REGION" \
        --project="$PROJECT_ID" --quiet
    done <<< "$rows"
  fi
else
  echo "  skipped (aiplatform.googleapis.com not enabled)"
fi

# 4. Vector Search index endpoints and indexes
section "4. Vector Search index endpoints & indexes ($REGION)"
if api_enabled "aiplatform.googleapis.com"; then
  ie_rows="$(gcloud ai index-endpoints list --project="$PROJECT_ID" \
    --region="$REGION" --format='value(name.basename(),displayName)' \
    2>/dev/null || true)"
  ix_rows="$(gcloud ai indexes list --project="$PROJECT_ID" --region="$REGION" \
    --format='value(name.basename(),displayName)' 2>/dev/null || true)"
  if [[ -z "$ie_rows" && -z "$ix_rows" ]]; then echo "  none"; else
    while IFS=$'\t' read -r id disp; do
      [[ -n "$id" ]] || continue
      report_or_run "Vector index endpoint: $disp ($id)" \
        gcloud ai index-endpoints delete "$id" --region="$REGION" \
        --project="$PROJECT_ID" --quiet
    done <<< "$ie_rows"
    while IFS=$'\t' read -r id disp; do
      [[ -n "$id" ]] || continue
      report_or_run "Vector index: $disp ($id)" \
        gcloud ai indexes delete "$id" --region="$REGION" \
        --project="$PROJECT_ID" --quiet
    done <<< "$ix_rows"
  fi
else
  echo "  skipped (aiplatform.googleapis.com not enabled)"
fi

# 5. GKE clusters
section "5. GKE clusters"
if api_enabled "container.googleapis.com"; then
  rows="$(gcloud container clusters list --project="$PROJECT_ID" \
    --format='value(name,location)' 2>/dev/null || true)"
  if [[ -z "$rows" ]]; then echo "  none"; else
    while IFS=$'\t' read -r name loc; do
      [[ -n "$name" ]] || continue
      report_or_run "GKE cluster: $name ($loc)" \
        gcloud container clusters delete "$name" --location="$loc" \
        --project="$PROJECT_ID" --quiet
    done <<< "$rows"
  fi
else
  echo "  skipped (container.googleapis.com not enabled)"
fi

# 6. Cloud Workstations clusters
section "6. Cloud Workstations clusters ($REGION)"
if api_enabled "workstations.googleapis.com"; then
  rows="$(gcloud workstations clusters list --project="$PROJECT_ID" \
    --region="$REGION" --format='value(name.basename())' 2>/dev/null || true)"
  if [[ -z "$rows" ]]; then echo "  none"; else
    while IFS= read -r name; do
      [[ -n "$name" ]] || continue
      report_or_run "Workstation cluster: $name ($REGION)" \
        gcloud workstations clusters delete "$name" --region="$REGION" \
        --project="$PROJECT_ID" --quiet
    done <<< "$rows"
  fi
else
  echo "  skipped (workstations.googleapis.com not enabled)"
fi

# 7. Cloud SQL and Memorystore Redis instances
section "7. Cloud SQL & Memorystore Redis"
db_found=0
if api_enabled "sqladmin.googleapis.com"; then
  rows="$(gcloud sql instances list --project="$PROJECT_ID" \
    --format='value(name)' 2>/dev/null || true)"
  while IFS= read -r name; do
    [[ -n "$name" ]] || continue
    db_found=1
    report_or_run "Cloud SQL: $name" \
      gcloud sql instances delete "$name" --project="$PROJECT_ID" --quiet
  done <<< "$rows"
fi
if api_enabled "redis.googleapis.com"; then
  rows="$(gcloud redis instances list --project="$PROJECT_ID" \
    --region="$REGION" --format='value(name.basename())' 2>/dev/null || true)"
  while IFS= read -r name; do
    [[ -n "$name" ]] || continue
    db_found=1
    report_or_run "Redis: $name ($REGION)" \
      gcloud redis instances delete "$name" --region="$REGION" \
      --project="$PROJECT_ID" --quiet
  done <<< "$rows"
fi
if [[ "$db_found" -eq 0 ]]; then
  echo "  none (or APIs not enabled)"
fi

printf '\n'
if [[ "$FOUND" -eq 0 ]]; then
  echo "[OK] Zero idle paid resources found in $PROJECT_ID ($REGION)."
elif [[ "$MODE" == "dry-run" ]]; then
  echo "[WARN] Found $FOUND active resource(s). Re-run with --delete to remove."
else
  echo "[DONE] Processed $FOUND resource(s). Re-run --dry-run to confirm clean."
fi

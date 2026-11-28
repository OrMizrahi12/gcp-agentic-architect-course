#!/usr/bin/env bash
# Lesson 5.6: Set up Kestrel Couriers BigQuery dataset, managed MCP API, and Dual-Gate IAM.
# Idempotent: safe to re-run. Supports --step dataset|enable-mcp|iam|all and --dry-run.
set -euo pipefail
export PYTHONWARNINGS="ignore"

PROJECT_ID="${PROJECT_ID:-kestrel-paa-lab}"
BQ_LOCATION="${BQ_LOCATION:-US}"
DATASET_ID="${DATASET_ID:-kestrel_ops}"
TABLE_ID="${TABLE_ID:-parcel_delays}"
STEP="all"
DRY_RUN=0
MEMBER=""

usage() {
  cat <<'USAGE'
Usage: ./setup_bigquery_mcp.sh [options]

Options:
  --step STEP       One of: enable-mcp | dataset | iam | all (default: all)
  --project ID      Google Cloud project ID (default: $PROJECT_ID or kestrel-paa-lab)
  --member PRINCIPAL IAM principal (e.g. user:you@domain or serviceAccount:...)
  --dry-run         Print commands without executing them
  -h, --help        Show this help
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --step) STEP="${2:-}"; shift 2 ;;
    --project) PROJECT_ID="${2:-}"; shift 2 ;;
    --member) MEMBER="${2:-}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

case "$STEP" in
  enable-mcp|dataset|iam|all) ;;
  *) echo "Invalid --step: $STEP (use enable-mcp|dataset|iam|all)" >&2; exit 2 ;;
esac

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '[dry-run] %s\n' "$*"
  else
    "$@"
  fi
}

resolve_member() {
  if [[ -n "$MEMBER" ]]; then
    printf '%s\n' "$MEMBER"
    return 0
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf 'user:%s\n' "${LAB_USER_EMAIL:-dispatch-lab@example.com}"
    return 0
  fi
  local acct
  acct="$(gcloud config get-value account 2>/dev/null || true)"
  if [[ -z "$acct" || "$acct" == "(unset)" ]]; then
    echo "ERROR: Pass --member PRINCIPAL or sign in with gcloud auth login." >&2
    exit 1
  fi
  printf 'user:%s\n' "$acct"
}

step_enable_mcp() {
  echo "== Step 1: Enable BigQuery API (auto-enables managed MCP endpoint) =="
  # Note: Since March 17, 2026, enabling a supported Google Cloud service API
  # automatically enables its managed remote MCP server at:
  #   https://bigquery.googleapis.com/mcp
  # (Supersedes the older preview command: gcloud beta services mcp enable.)
  run_cmd gcloud services enable bigquery.googleapis.com \
    --project="$PROJECT_ID"
  echo "Managed endpoint ready: https://bigquery.googleapis.com/mcp"
}

step_dataset() {
  echo "== Step 2: Create Kestrel BigQuery dataset and parcel_delays table =="
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '[dry-run] bq --project_id=%s mk --dataset --location=%s %s\n' \
      "$PROJECT_ID" "$BQ_LOCATION" "$DATASET_ID"
  else
    bq --project_id="$PROJECT_ID" mk --dataset --force \
      --location="$BQ_LOCATION" \
      --description="Kestrel Couriers Dispatch operations sample dataset (L5.6)" \
      "$PROJECT_ID:$DATASET_ID" >/dev/null
  fi

  local sql
  sql="$(cat <<SQL
CREATE OR REPLACE TABLE \`${PROJECT_ID}.${DATASET_ID}.${TABLE_ID}\` AS
SELECT 'KC-88412' AS parcel_id, 'BOS-HUB' AS hub, 'weather'    AS reason, 4  AS delay_hours, 'OPEN'     AS status UNION ALL
SELECT 'KC-88419',             'BOS-HUB',        'weather',              6,                  'OPEN'              UNION ALL
SELECT 'KC-88425',             'ORD-HUB',        'customs',             12,                  'HOLD'              UNION ALL
SELECT 'KC-88431',             'ORD-HUB',        'weather',              3,                  'OPEN'              UNION ALL
SELECT 'KC-88440',             'DEN-HUB',        'mechanical',           5,                  'REROUTED'          UNION ALL
SELECT 'KC-88447',             'BOS-HUB',        'label_scan',           2,                  'RESOLVED';
SQL
)"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '[dry-run] bq --project_id=%s query --use_legacy_sql=false <CREATE OR REPLACE %s.%s (6 rows)>\n' \
      "$PROJECT_ID" "$DATASET_ID" "$TABLE_ID"
  else
    bq --project_id="$PROJECT_ID" query --use_legacy_sql=false "$sql" >/dev/null
    echo "Loaded 6 rows into ${PROJECT_ID}.${DATASET_ID}.${TABLE_ID}"
  fi
}

step_iam() {
  echo "== Step 3: Grant Dual-Gate IAM roles (MCP + BigQuery read-only) =="
  local principal
  principal="$(resolve_member)"
  echo "Principal: Active lab principal (resolved via gcloud config)"
  echo "Gate 1 (MCP layer):  roles/mcp.toolUser"
  echo "Gate 2 (Data layer): roles/bigquery.jobUser + roles/bigquery.dataViewer"
  echo "Notice: roles/bigquery.dataEditor is intentionally NOT granted."

  local role
  for role in \
    "roles/mcp.toolUser" \
    "roles/bigquery.jobUser" \
    "roles/bigquery.dataViewer"; do
    if [[ "$DRY_RUN" -eq 1 ]]; then
      printf '[dry-run] gcloud projects add-iam-policy-binding %s --member=%s --role=%s --condition=None --format=none --quiet\n' \
        "$PROJECT_ID" "$principal" "$role"
    else
      gcloud projects add-iam-policy-binding "$PROJECT_ID" \
        --member="$principal" \
        --role="$role" \
        --condition=None \
        --format=none \
        --quiet
      echo "  [OK] Bound ${role}"
    fi
  done
}

case "$STEP" in
  enable-mcp) step_enable_mcp ;;
  dataset)    step_dataset ;;
  iam)        step_iam ;;
  all)
    step_enable_mcp
    step_dataset
    step_iam
    ;;
esac

echo "Setup step '${STEP}' complete for project '${PROJECT_ID}'."

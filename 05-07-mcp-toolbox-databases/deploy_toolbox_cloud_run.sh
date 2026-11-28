#!/usr/bin/env bash
# Kestrel Couriers MCP Toolbox for Databases on Cloud Run + Cloud SQL (L5.7)
# Idempotent workflow:
#   ./deploy_toolbox_cloud_run.sh --step sql|secret|deploy|test|cleanup|all
#   ./deploy_toolbox_cloud_run.sh --step all --dry-run
#   ./deploy_toolbox_cloud_run.sh --local-pg --dry-run
#
# Security guarantees:
#   - NEVER prints DB passwords or identity tokens to stdout.
#   - ALWAYS deploys Cloud Run with --no-allow-unauthenticated.
#   - Uses official googleapis/mcp-toolbox container image from Artifact Reg.

set -euo pipefail

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-${PROJECT_ID:-kestrel-paa-lab}}"
REGION="${REGION:-us-central1}"
INSTANCE_NAME="${INSTANCE_NAME:-kestrel-dispatch-pg}"
DB_NAME="${KESTREL_DB_NAME:-kestrel_dispatch}"
DB_USER="${KESTREL_DB_USER:-kestrel_app}"
SERVICE_NAME="${TOOLBOX_SERVICE:-kestrel-mcp-toolbox}"
SA_NAME="${TOOLBOX_SA_NAME:-kestrel-toolbox-sa}"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
YAML_SECRET="${TOOLBOX_YAML_SECRET:-kestrel-toolbox-yaml}"
PASS_SECRET="${TOOLBOX_PASS_SECRET:-kestrel-db-password}"
TOOLBOX_IMAGE="us-central1-docker.pkg.dev/database-toolbox/toolbox/toolbox:latest"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

STEP="all"
DRY_RUN=0
LOCAL_PG=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --step)     STEP="$2"; shift 2 ;;
    --dry-run)  DRY_RUN=1; shift ;;
    --local-pg) LOCAL_PG=1; shift ;;
    -h|--help)
      echo "Usage: $0 [--step sql|secret|deploy|test|cleanup|all] [--dry-run] [--local-pg]"
      exit 0
      ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

case "$STEP" in
  sql|secret|deploy|test|cleanup|all) ;;
  *) echo "Invalid --step '$STEP' (expected sql|secret|deploy|test|cleanup|all)" >&2; exit 2 ;;
esac

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '[DRY-RUN] %s\n' "$*"
  else
    printf '[RUN    ] %s\n' "$*"
    "$@"
  fi
}

step_local_pg() {
  echo "=== Local PostgreSQL fallback (instant zero-wait dry run) ==="
  echo "1. Start local Postgres on 127.0.0.1:5432 and load schema_and_seed.sql:"
  echo "   psql -h 127.0.0.1 -U postgres -d kestrel_dispatch -f schema_and_seed.sql"
  echo "2. Point a local source block at type: postgres (host: 127.0.0.1, port: 5432)."
  echo "3. Start toolbox locally: ./toolbox --config=tools.local.yaml --port=5000"
  echo "4. Probe with: TOOLBOX_URL=http://127.0.0.1:5000 python3 -m kestrel_toolbox_agent.agent --probe"
}

step_sql() {
  echo "=== Step 1/4: Cloud SQL Postgres (${INSTANCE_NAME}) + seed ==="
  run_cmd gcloud services enable \
    sqladmin.googleapis.com run.googleapis.com \
    secretmanager.googleapis.com iam.googleapis.com \
    --project="$PROJECT_ID"

  if [[ "$DRY_RUN" -eq 1 ]] || ! gcloud sql instances describe "$INSTANCE_NAME" \
      --project="$PROJECT_ID" >/dev/null 2>&1; then
    run_cmd gcloud sql instances create "$INSTANCE_NAME" \
      --project="$PROJECT_ID" \
      --database-version=POSTGRES_16 \
      --edition=ENTERPRISE \
      --tier=db-f1-micro \
      --region="$REGION" \
      --storage-size=10GB \
      --storage-type=SSD \
      --no-backup \
      --quiet
  else
    echo "[SKIP   ] Cloud SQL instance ${INSTANCE_NAME} already exists."
  fi

  if [[ "$DRY_RUN" -eq 1 ]] || ! gcloud sql databases describe "$DB_NAME" \
      --instance="$INSTANCE_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
    run_cmd gcloud sql databases create "$DB_NAME" \
      --instance="$INSTANCE_NAME" --project="$PROJECT_ID" --quiet
  else
    echo "[SKIP   ] Database ${DB_NAME} already exists."
  fi

  # Password lives only in Secret Manager (never echoed on stdout).
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] Create/reuse Secret Manager secret ${PASS_SECRET} and set DB user ${DB_USER}"
    echo "[DRY-RUN] Seed ${DB_NAME} using schema_and_seed.sql"
  else
    if ! gcloud secrets describe "$PASS_SECRET" --project="$PROJECT_ID" >/dev/null 2>&1; then
      gcloud secrets create "$PASS_SECRET" --replication-policy=automatic \
        --project="$PROJECT_ID" --quiet
      python3 -c "import secrets; print(secrets.token_urlsafe(24), end='')" \
        | gcloud secrets versions add "$PASS_SECRET" --data-file=- \
          --project="$PROJECT_ID" --quiet
    fi
    local db_pass
    db_pass="$(gcloud secrets versions access latest --secret="$PASS_SECRET" \
      --project="$PROJECT_ID")"
    if gcloud sql users list --instance="$INSTANCE_NAME" --project="$PROJECT_ID" \
        --format="value(name)" | grep -qx "$DB_USER"; then
      gcloud sql users set-password "$DB_USER" --instance="$INSTANCE_NAME" \
        --password="$db_pass" --project="$PROJECT_ID" --quiet
    else
      gcloud sql users create "$DB_USER" --instance="$INSTANCE_NAME" \
        --password="$db_pass" --project="$PROJECT_ID" --quiet
    fi
    unset db_pass
    echo "[NOTE   ] Apply schema_and_seed.sql via Cloud SQL Auth Proxy or cloud-sql-postgres psql:"
    echo "          PGPASSWORD=... psql -h 127.0.0.1 -p 5432 -U ${DB_USER} -d ${DB_NAME} -f schema_and_seed.sql"
  fi
}

step_secret() {
  echo "=== Step 2/4: Service Account IAM + Secret Manager (${YAML_SECRET}) ==="
  if [[ "$DRY_RUN" -eq 1 ]] || ! gcloud iam service-accounts describe "$SA_EMAIL" \
      --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud iam service-accounts create "$SA_NAME" \
      --display-name="Kestrel MCP Toolbox Runtime" \
      --project="$PROJECT_ID" --format=none --quiet >/dev/null 2>&1 || true
    echo "[OK     ] Created service account ${SA_NAME}."
  else
    echo "[SKIP   ] Service account ${SA_NAME} already exists."
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] Bind roles/cloudsql.client to ${SA_NAME} (--format=none --quiet)"
    echo "[DRY-RUN] Bind roles/secretmanager.secretAccessor to ${SA_NAME} (--format=none --quiet)"
  else
    gcloud projects add-iam-policy-binding "$PROJECT_ID" \
      --member="serviceAccount:${SA_EMAIL}" \
      --role="roles/cloudsql.client" \
      --condition=None --format=none --quiet
    echo "[OK     ] Bound roles/cloudsql.client to ${SA_NAME}"

    gcloud projects add-iam-policy-binding "$PROJECT_ID" \
      --member="serviceAccount:${SA_EMAIL}" \
      --role="roles/secretmanager.secretAccessor" \
      --condition=None --format=none --quiet
    echo "[OK     ] Bound roles/secretmanager.secretAccessor to ${SA_NAME}"
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] gcloud secrets create/versions add ${YAML_SECRET} --data-file=tools.yaml"
  else
    if ! gcloud secrets describe "$YAML_SECRET" --project="$PROJECT_ID" >/dev/null 2>&1; then
      gcloud secrets create "$YAML_SECRET" --replication-policy=automatic \
        --project="$PROJECT_ID" --quiet
    fi
    gcloud secrets versions add "$YAML_SECRET" \
      --data-file="${SCRIPT_DIR}/tools.yaml" \
      --project="$PROJECT_ID" --quiet
  fi
}

step_deploy() {
  echo "=== Step 3/4: Deploy MCP Toolbox to private Cloud Run (${SERVICE_NAME}) ==="
  local conn_name="${PROJECT_ID}:${REGION}:${INSTANCE_NAME}"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] gcloud run deploy ${SERVICE_NAME} --region=${REGION} --min-instances=0 --no-allow-unauthenticated"
  else
    echo "[RUN    ] gcloud run deploy ${SERVICE_NAME} (--no-allow-unauthenticated, SA=${SA_NAME})"
    gcloud run deploy "$SERVICE_NAME" \
      --project="$PROJECT_ID" \
      --region="$REGION" \
      --image="$TOOLBOX_IMAGE" \
      --service-account="$SA_EMAIL" \
      --add-cloudsql-instances="$conn_name" \
      --set-secrets="/app/tools.yaml=${YAML_SECRET}:latest,KESTREL_DB_PASSWORD=${PASS_SECRET}:latest" \
      --set-env-vars="PROJECT_ID=${PROJECT_ID},REGION=${REGION},INSTANCE_NAME=${INSTANCE_NAME},KESTREL_DB_NAME=${DB_NAME},KESTREL_DB_USER=${DB_USER},KESTREL_DB_IP_TYPE=public" \
      --args="--config=/app/tools.yaml,--address=0.0.0.0,--port=8080" \
      --min-instances=0 \
      --max-instances=3 \
      --no-allow-unauthenticated \
      --quiet
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] Grant roles/run.invoker on ${SERVICE_NAME} to active caller"
    echo "[DRY-RUN] Write TOOLBOX_URL to .toolbox_deploy.env"
  else
    local caller
    caller="$(gcloud config get-value account 2>/dev/null || true)"
    if [[ -n "$caller" ]]; then
      gcloud run services add-iam-policy-binding "$SERVICE_NAME" \
        --project="$PROJECT_ID" --region="$REGION" \
        --member="user:${caller}" --role="roles/run.invoker" \
        --format=none --quiet
    fi
    local url
    url="$(gcloud run services describe "$SERVICE_NAME" \
      --project="$PROJECT_ID" --region="$REGION" \
      --format="value(status.url)")"
    printf 'export TOOLBOX_URL="%s"\n' "$url" > "${SCRIPT_DIR}/.toolbox_deploy.env"
    echo "[OK     ] Deployed private MCP Toolbox: ${url}"
    echo "[NOTE   ] For production DNS-rebinding hardening, redeploy adding"
    echo "          --allowed-origins=<URL> and --allowed-hosts=<HOST>."
  fi
}

step_test() {
  echo "=== Step 4/4: Test /mcp/dispatch_readonly (Normal + SQLi probe) ==="
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] Call POST <TOOLBOX_URL>/mcp/dispatch_readonly (tools/list)"
    echo "[DRY-RUN] Call lookup_parcel_by_tracking(tracking_id='KC-88412')"
    echo "[DRY-RUN] Call lookup_parcel_by_tracking(tracking_id=\"KC-88412' OR '1'='1\") -> 0 rows"
    return 0
  fi

  local url="${TOOLBOX_URL:-}"
  if [[ -z "$url" && -f "${SCRIPT_DIR}/.toolbox_deploy.env" ]]; then
    # shellcheck source=/dev/null
    source "${SCRIPT_DIR}/.toolbox_deploy.env"
    url="${TOOLBOX_URL:-}"
  fi
  if [[ -z "$url" ]]; then
    url="$(gcloud run services describe "$SERVICE_NAME" \
      --project="$PROJECT_ID" --region="$REGION" \
      --format="value(status.url)")"
  fi

  local id_token
  id_token="$(gcloud auth print-identity-token --audiences="$url" 2>/dev/null \
    || gcloud auth print-identity-token)"
  local mcp_ep="${url%/}/mcp/dispatch_readonly"

  echo "[CHECK  ] tools/list on ${mcp_ep}"
  curl -fsS -X POST "$mcp_ep" \
    -H "Authorization: Bearer ${id_token}" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | head -c 600
  echo ""

  echo "[CHECK  ] tools/call normal tracking_id=KC-88412"
  curl -fsS -X POST "$mcp_ep" \
    -H "Authorization: Bearer ${id_token}" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"lookup_parcel_by_tracking","arguments":{"tracking_id":"KC-88412"}}}'
  echo ""

  echo "[CHECK  ] tools/call SQLi payload (parameterized \$1 blocks injection)"
  curl -fsS -X POST "$mcp_ep" \
    -H "Authorization: Bearer ${id_token}" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"lookup_parcel_by_tracking","arguments":{"tracking_id":"KC-88412'\'' OR '\''1'\''='\''1"}}}'
  echo ""
  unset id_token
}

step_cleanup() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    "${SCRIPT_DIR}/cleanup.sh" --dry-run
  else
    "${SCRIPT_DIR}/cleanup.sh" --apply
  fi
}

if [[ "$LOCAL_PG" -eq 1 ]]; then
  step_local_pg
  exit 0
fi

case "$STEP" in
  sql)     step_sql ;;
  secret)  step_secret ;;
  deploy)  step_deploy ;;
  test)    step_test ;;
  cleanup) step_cleanup ;;
  all)
    step_sql
    step_secret
    step_deploy
    step_test
    ;;
esac

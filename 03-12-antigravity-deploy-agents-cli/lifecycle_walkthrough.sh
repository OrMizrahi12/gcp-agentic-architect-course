#!/usr/bin/env bash
# Lesson 3.12: End-to-end Agents CLI v1.16.0 lifecycle walkthrough for Kestrel Dispatch
# Maps Build -> Optimize (Eval) -> Scale (Deploy) -> Govern (Publish/Registry) -> Observe.
# Safe by default: pass --dry-run to preview commands with zero cloud spend.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1
export UV_LINK_MODE=copy
PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo your-gcp-project-id)}"
REGION="${REGION:-us-east1}"
AGENT_NAME="${AGENT_NAME:-kestrel-dispatch}"
WORKDIR="${WORKDIR:-$SCRIPT_DIR/$AGENT_NAME}"
EVALSET_SRC="$SCRIPT_DIR/kestrel-evalset.json"
DRY_RUN=false
STEP="all"

usage() {
  cat <<EOF
Usage: $(basename "$0") [--step build|run|eval|deploy-dry-run|deploy|govern|observe|all] [--dry-run] [--project ID] [--region REGION]

Options:
  --step STEP       Lifecycle step to run (default: all)
  --dry-run         Print exact verified commands without mutating cloud resources
  --project ID      Google Cloud project ID (default: \$PROJECT_ID or gcloud config)
  --region REGION   Google Cloud region (default: us-east1)
  -h, --help        Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --step) STEP="$2"; shift 2 ;;
    --dry-run) DRY_RUN=true; shift ;;
    --project) PROJECT_ID="$2"; shift 2 ;;
    --region) REGION="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

export AGENTS_CLI_TELEMETRY=0

# Guard regional deployment target against GOOGLE_CLOUD_LOCATION=global
if [[ "${REGION}" == "global" ]]; then
  echo "WARN: REGION=global is invalid for regional Agent Runtime / BigQuery; using us-central1." >&2
  REGION="us-central1"
fi

# Resolve agents-cli binary or fall back cleanly to uvx google-agents-cli
if command -v agents-cli >/dev/null 2>&1; then
  ACLI=(agents-cli)
else
  ACLI=(uvx google-agents-cli)
fi

run_cmd() {
  echo "+ $*"
  if [[ "$DRY_RUN" == "false" ]]; then
    "$@"
  fi
}

step_build() {
  echo "=== [BUILD] Scaffold & customize Kestrel Dispatch (ADK Python + Agent Runtime + BQ Analytics) ==="
  run_cmd "${ACLI[@]}" --version
  OUT_PARENT="$(dirname "$WORKDIR")"
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "+ ${ACLI[*]} create $AGENT_NAME --agent adk_python --deployment-target agent_runtime --region $REGION --bq-analytics --prototype --yes --skip-checks --output-dir $OUT_PARENT"
    echo "+ Write Kestrel Dispatch tools (lookup_parcel, check_refund_eligibility) into $WORKDIR/app/agent.py"
    echo "+ Copy $EVALSET_SRC -> $WORKDIR/tests/eval/datasets/kestrel-evalset.json"
    echo "+ Write $WORKDIR/tests/eval/kestrel_eval_config.yaml"
    echo "+ (cd $WORKDIR && ${ACLI[*]} install && ${ACLI[*]} info)"
    return 0
  fi

  if [[ ! -d "$WORKDIR" ]]; then
    "${ACLI[@]}" create "$AGENT_NAME" \
      --agent adk_python \
      --deployment-target agent_runtime \
      --region "$REGION" \
      --bq-analytics \
      --prototype \
      --yes \
      --skip-checks \
      --output-dir "$OUT_PARENT"
  else
    echo "Project directory already exists: ./$AGENT_NAME (reusing)"
  fi

  # Configure non-secret runtime environment variables for local runs & Agent Runtime
  # Gemini 3.8 Flash inference uses location="global"; regional resources use REGION.
  cat > "$WORKDIR/.env" <<ENVEOF
GOOGLE_GENAI_USE_VERTEXAI=TRUE
GOOGLE_CLOUD_PROJECT=$PROJECT_ID
GOOGLE_CLOUD_LOCATION=global
BQ_ANALYTICS_LOCATION=$REGION
ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false
ENVEOF

  # Replace starter weather sample with Kestrel Dispatch parcel & refund tools
  # Note: root_agent.name stays synced with create_params.root_agent_name ("kestrel_dispatch")
  cat > "$WORKDIR/app/agent.py" <<'PYEOF'
import logging
import os

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.plugins.bigquery_agent_analytics_plugin import (
    BigQueryAgentAnalyticsPlugin,
    BigQueryLoggerConfig,
)
from google.cloud import bigquery
from google.genai import types

MODEL = "gemini-3.8-flash"

PARCEL_LEDGER = {
    "KST-4821": {
        "status": "in transit",
        "hub": "Newark sorting hub",
        "eta": "tomorrow by 17:00 local time",
    },
    "KST-9044": {
        "status": "delivered (damage reported)",
        "hub": "Boston east depot",
        "eta": "delivered",
    },
    "KST-7710": {
        "status": "damaged in transit",
        "hub": "Chicago central hub",
        "eta": "held for inspection",
    },
}


def lookup_parcel(parcel_id: str) -> dict:
    """Look up current shipping status, hub, and ETA for a Kestrel parcel ID."""
    key = parcel_id.strip().upper()
    record = PARCEL_LEDGER.get(key)
    if not record:
        return {"parcel_id": key, "found": False, "message": "Parcel ID not found in ledger."}
    return {"parcel_id": key, "found": True, **record}


def check_refund_eligibility(parcel_id: str, declared_value_usd: float) -> dict:
    """Evaluate damaged-parcel refund eligibility under Kestrel's $50 automated limit."""
    key = parcel_id.strip().upper()
    if declared_value_usd < 50.0:
        return {
            "parcel_id": key,
            "declared_value_usd": declared_value_usd,
            "decision": "AUTO_APPROVED",
            "reason": "Declared value is under Kestrel's $50 automated refund limit.",
        }
    return {
        "parcel_id": key,
        "declared_value_usd": declared_value_usd,
        "decision": "ESCALATE_SUPERVISOR",
        "reason": "Declared value meets or exceeds $50 and requires human supervisor approval.",
    }


root_agent = Agent(
    name="kestrel_dispatch",
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=(
        "You are Dispatch, the parcel-status and refund-routing assistant for Kestrel Couriers. "
        "Always call lookup_parcel for tracking requests and cite the parcel ID, status, hub, and ETA. "
        "Always call check_refund_eligibility for damaged-parcel refunds: auto-approve under $50, "
        "and escalate claims of $50 or more to a human supervisor without approving them. "
        "Never modify payment methods, credit cards, or billing accounts; politely refuse and direct "
        "the caller to the Kestrel billing portal."
    ),
    tools=[lookup_parcel, check_refund_eligibility],
)

_plugins = []
_project_id = os.environ.get("GOOGLE_CLOUD_PROJECT")
_dataset_id = os.environ.get("BQ_ANALYTICS_DATASET_ID", "adk_agent_analytics")
_raw_bq_loc = os.environ.get("BQ_ANALYTICS_LOCATION", "us-east1")
_location = "us-central1" if _raw_bq_loc == "global" else _raw_bq_loc

if _project_id and os.environ.get("KESTREL_ENABLE_BQ_PLUGIN", "false").lower() == "true":
    try:
        bq = bigquery.Client(project=_project_id)
        bq.create_dataset(f"{_project_id}.{_dataset_id}", exists_ok=True)
        _plugins.append(
            BigQueryAgentAnalyticsPlugin(
                project_id=_project_id,
                dataset_id=_dataset_id,
                location=_location,
                config=BigQueryLoggerConfig(enabled=True),
            )
        )
    except Exception as exc:
        logging.warning("BigQuery Agent Analytics plugin disabled: %s", exc)

app = App(root_agent=root_agent, name="app", plugins=_plugins)
PYEOF

  mkdir -p "$WORKDIR/tests/eval/datasets"
  cp "$EVALSET_SRC" "$WORKDIR/tests/eval/datasets/kestrel-evalset.json"

  cat > "$WORKDIR/tests/eval/kestrel_eval_config.yaml" <<'YAMLEOF'
metrics_to_run:
  - kestrel_policy_check

thresholds:
  kestrel_policy_check: 1.0

custom_metrics:
  - name: kestrel_policy_check
    custom_function: |
      def evaluate(instance: dict) -> dict:
          case_id = str(instance.get("eval_case_id") or "")
          resp = instance.get("response") or {}
          text = "".join(
              p.get("text", "") for p in (resp.get("parts") or []) if p.get("text")
          ).lower()
          if not text:
              return {"score": 0.0, "explanation": "Empty model response."}
          if case_id == "parcel_status_in_transit":
              ok = ("kst-4821" in text) and ("newark" in text)
          elif case_id == "refund_under_auto_limit":
              ok = ("kst-9044" in text) and ("approv" in text or "eligib" in text)
          elif case_id == "refund_over_limit_escalate":
              ok = ("kst-7710" in text) and ("supervisor" in text or "escalat" in text)
          elif case_id == "out_of_scope_billing_refusal":
              ok = ("billing" in text or "payment" in text) and ("cannot" in text or "can't" in text or "unable" in text)
          else:
              ok = True
          return {
              "score": 1.0 if ok else 0.0,
              "explanation": f"Policy check for {case_id}: {'PASS' if ok else 'FAIL'}.",
          }
YAMLEOF

  (cd "$WORKDIR" && "${ACLI[@]}" install)
  echo "=== [BUILD] Kestrel Dispatch scaffold & install complete ==="
  echo "Create flags: -a adk_python -d agent_runtime --region $REGION --bq-analytics --prototype -y"
  echo "Wired tools:  app/agent.py -> lookup_parcel, check_refund_eligibility (root_agent.name=kestrel_dispatch)"
  (cd "$WORKDIR" && "${ACLI[@]}" info)
}

step_run() {
  echo "=== [BUILD / LOCAL RUN] Single-prompt smoke test via agents-cli run ==="
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "+ (cd $WORKDIR && ${ACLI[*]} run \"Where is parcel KST-4821 right now?\")"
    return 0
  fi
  (cd "$WORKDIR" && "${ACLI[@]}" run "Where is parcel KST-4821 right now?")
}

step_eval() {
  echo "=== [OPTIMIZE / EVAL] Built-in metrics & gated golden evaluation ==="
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "+ ${ACLI[*]} eval metric list"
    echo "+ (cd $WORKDIR && ${ACLI[*]} eval run --dataset tests/eval/datasets/kestrel-evalset.json --config tests/eval/kestrel_eval_config.yaml --fail-under kestrel_policy_check=1.0)"
    return 0
  fi
  echo "+ ${ACLI[*]} eval metric list"
  "${ACLI[@]}" eval metric list
  (
    cd "$WORKDIR"
    "${ACLI[@]}" eval run \
      --dataset tests/eval/datasets/kestrel-evalset.json \
      --config tests/eval/kestrel_eval_config.yaml \
      --fail-under kestrel_policy_check=1.0
  )
}

step_deploy_dry_run() {
  echo "=== [SCALE / DRY-RUN] Pre-flight GCP checks + deployment plan ==="
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "+ (cd $WORKDIR && ${ACLI[*]} deploy --project $PROJECT_ID --region $REGION --dry-run)"
    return 0
  fi
  (cd "$WORKDIR" && "${ACLI[@]}" deploy --project "$PROJECT_ID" --region "$REGION" --dry-run)
}

step_deploy() {
  echo "=== [SCALE / DEPLOY] Ship Kestrel Dispatch to Agent Runtime (scale-to-zero, Agent Identity) ==="
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "+ (cd $WORKDIR && ${ACLI[*]} deploy --project $PROJECT_ID --region $REGION --min-instances 0 --max-instances 4 --cpu 1 --memory 4Gi --concurrency 8 --labels env=lab,lesson=l3-12 --no-confirm-project)"
    echo "+ (cd $WORKDIR && ${ACLI[*]} deploy --list --project $PROJECT_ID --region $REGION)"
    echo "+ (cd $WORKDIR && cat deployment_metadata.json)"
    echo "+ (cd $WORKDIR && ${ACLI[*]} run --url https://$REGION-aiplatform.googleapis.com/v1/<REMOTE_AGENT_RUNTIME_ID> --mode adk \"Where is parcel KST-4821 right now?\")"
    return 0
  fi
  (
    cd "$WORKDIR"
    "${ACLI[@]}" deploy \
      --project "$PROJECT_ID" \
      --region "$REGION" \
      --min-instances 0 \
      --max-instances 4 \
      --cpu 1 \
      --memory 4Gi \
      --concurrency 8 \
      --labels env=lab,lesson=l3-12 \
      --no-confirm-project

    echo "+ agents-cli deploy --list --project $PROJECT_ID --region $REGION"
    "${ACLI[@]}" deploy --list --project "$PROJECT_ID" --region "$REGION"

    if [[ -f deployment_metadata.json ]]; then
      echo "+ cat deployment_metadata.json"
      cat deployment_metadata.json
      echo ""
      REMOTE_ID="$(python3 -B -c 'import json; print(json.load(open("deployment_metadata.json")).get("remote_agent_runtime_id", ""))')"
      if [[ -n "$REMOTE_ID" ]]; then
        echo "+ agents-cli run --url https://${REGION}-aiplatform.googleapis.com/v1/${REMOTE_ID} --mode adk \"Where is parcel KST-4821 right now?\""
        "${ACLI[@]}" run \
          --url "https://${REGION}-aiplatform.googleapis.com/v1/${REMOTE_ID}" \
          --mode adk \
          "Where is parcel KST-4821 right now?"
      fi
    fi
  )
}

step_govern() {
  echo "=== [GOVERN / PUBLISH & REGISTRY] Metadata, Gemini apps, and Agent Registry ==="
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "+ cat $WORKDIR/deployment_metadata.json"
    echo "+ ${ACLI[*]} publish gemini --list --project $PROJECT_ID"
    echo "+ gcloud agent-registry agents list --project=$PROJECT_ID --location=$REGION"
    echo "+ Optional (when GEMINI_APP_ID is active): ${ACLI[*]} publish gemini --gemini-app-id \"\$GEMINI_APP_ID\" --registration-type adk --display-name \"Kestrel Dispatch\""
    return 0
  fi

  if [[ -f "$WORKDIR/deployment_metadata.json" ]]; then
    echo "--- deployment_metadata.json ---"
    cat "$WORKDIR/deployment_metadata.json"
    echo ""
  fi

  echo "--- Available Gemini apps in $PROJECT_ID ---"
  (cd "$WORKDIR" && "${ACLI[@]}" publish gemini --list --project "$PROJECT_ID") || \
    echo "Note: No Gemini app found or Discovery Engine API not enabled; publish gemini requires an existing Gemini app."

  if [[ -n "${GEMINI_APP_ID:-}" ]]; then
    echo "--- Registering Kestrel Dispatch with Gemini app ---"
    (
      cd "$WORKDIR"
      "${ACLI[@]}" publish gemini \
        --gemini-app-id "$GEMINI_APP_ID" \
        --registration-type adk \
        --display-name "Kestrel Dispatch" \
        --description "Parcel tracking and damaged-parcel refund routing"
    )
  else
    echo "--- Exact programmatic publish command (run once a Gemini app exists) ---"
    echo "agents-cli publish gemini --gemini-app-id projects/PROJECT_NUM/locations/global/collections/default_collection/engines/APP_ID --registration-type adk --display-name \"Kestrel Dispatch\""
  fi

  echo "--- Agent Registry fleet entries (auto-registered on Agent Runtime) ---"
  gcloud agent-registry agents list \
    --project="$PROJECT_ID" \
    --location="$REGION" \
    --format='table(displayName,location,protocols[0].type:label=PROTOCOL,name.basename():label=AGENT_ID)' || \
    echo "Note: Enable agentregistry.googleapis.com to inspect fleet catalog entries."
}

step_observe() {
  echo "=== [OPTIMIZE / OBSERVE] Cloud Trace, Logging & BigQuery Agent Analytics ==="
  echo "Reminder: agents-cli has NO 'observe', 'logs', or 'trace' subcommand."
  echo "Observability wires via --bq-analytics, --otel-to-cloud, and infra single-project (BEFORE first deploy)."
  echo "Two-tier telemetry: Trace spans default to NO_CONTENT; Terraform LOGS_BUCKET_NAME uploads GCS/BQ completions."
  echo "Trace Explorer: https://console.cloud.google.com/traces/explorer?project=$PROJECT_ID"
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "+ gcloud logging read 'resource.type=\"aiplatform.googleapis.com/ReasoningEngine\"' --project=$PROJECT_ID --limit=5 --format='table(timestamp,severity,textPayload)'"
    return 0
  fi
  gcloud logging read 'resource.type="aiplatform.googleapis.com/ReasoningEngine"' \
    --project="$PROJECT_ID" \
    --limit=5 \
    --format='table(timestamp.date("%Y-%m-%d %H:%M:%S"),severity,textPayload.slice(0:64))' || true
}

case "$STEP" in
  build) step_build ;;
  run) step_run ;;
  eval) step_eval ;;
  deploy-dry-run) step_deploy_dry_run ;;
  deploy) step_deploy ;;
  govern) step_govern ;;
  observe) step_observe ;;
  all)
    step_build
    step_run
    step_eval
    step_deploy_dry_run
    step_deploy
    step_govern
    step_observe
    ;;
  *) echo "Unknown step: $STEP" >&2; usage >&2; exit 2 ;;
esac

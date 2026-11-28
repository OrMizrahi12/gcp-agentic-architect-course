#!/usr/bin/env bash
# Kestrel Couriers — Lesson L5.5 Agent Identity Lab Workflow
# Idempotent steps: buckets | deploy | grant | test | lifecycle-check
#                   | cleanup | all
# Supports --dry-run for safe offline verification (zero hardcoded ORG_ID).
set -euo pipefail

STEP="all"
DRY_RUN=0
LOCATION="${AGENT_LOCATION:-us-central1}"
DEPLOY_METHOD="${DEPLOY_METHOD:-sdk}"
ENV_FILE=".agent_identity.env"

usage() {
  cat <<'EOF'
Usage: ./provision_and_verify.sh [--step STEP] [--dry-run] [--location LOC]
Steps: buckets | deploy | grant | test | lifecycle-check | cleanup | all
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --step) STEP="${2:?missing step}"; shift 2 ;;
    --location) LOCATION="${2:?missing location}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown arg: $1" >&2; usage; exit 2 ;;
  esac
done

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-}"
if [[ -z "$PROJECT_ID" ]]; then
  if [[ "$DRY_RUN" -eq 1 ]]; then
    PROJECT_ID="kestrel-paa-lab"
  else
    PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
  fi
fi
if [[ -z "$PROJECT_ID" ]]; then
  echo "ERROR: Set GOOGLE_CLOUD_PROJECT or gcloud project first." >&2
  exit 1
fi

ALLOWED_BUCKET="kestrel-policy-docs-${PROJECT_ID}"
RESTRICTED_BUCKET="kestrel-finance-restricted-${PROJECT_ID}"
API_HOST="https://${LOCATION}-aiplatform.googleapis.com"
API_BASE="${API_HOST}/v1beta1/projects/${PROJECT_ID}/locations/${LOCATION}"

resolve_hierarchy() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    PROJECT_NUMBER="${PROJECT_NUMBER:-987654321098}"
    ORG_ID="${ORG_ID:-123456789012}"
    TRUST_DOMAIN="agents.global.org-${ORG_ID}.system.id.goog"
    return
  fi
  PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" \
    --format='value(projectNumber)')"
  ORG_ID="$(gcloud projects get-ancestors "$PROJECT_ID" \
    --format='value(id,type)' \
    | awk '$2=="organization"{print $1; exit}')"
  if [[ -n "$ORG_ID" ]]; then
    TRUST_DOMAIN="agents.global.org-${ORG_ID}.system.id.goog"
  else
    TRUST_DOMAIN="agents.global.proj-${PROJECT_NUMBER}.system.id.goog"
  fi
}

load_env() {
  if [[ -f "$ENV_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$ENV_FILE"
  fi
}

get_effective_identity() {
  local eid="$1"
  local token="$2"
  curl -fsS \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${API_BASE}/reasoningEngines/${eid}" | python3 -c '
import json, sys
data = json.load(sys.stdin)
print((data.get("spec") or {}).get("effectiveIdentity", ""))
'
}

wait_lro() {
  local op_name="$1"
  local token="$2"
  local resp=""
  for _ in $(seq 1 40); do
    resp="$(curl -fsS -H "Authorization: Bearer ${token}" \
      -H "x-goog-user-project: ${PROJECT_ID}" \
      "${API_HOST}/v1beta1/${op_name}")"
    if grep -q '"done": true' <<<"$resp"; then
      printf '%s' "$resp"
      return 0
    fi
    sleep 2
  done
  echo "ERROR: Timed out waiting for operation ${op_name}" >&2
  return 1
}

step_buckets() {
  echo "=== [1/5] Provision allowed + restricted GCS buckets ==="
  local p_cmd="gcloud storage buckets create gs://${ALLOWED_BUCKET}"
  local r_cmd="gcloud storage buckets create gs://${RESTRICTED_BUCKET}"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] ${p_cmd} --location=${LOCATION} --uniform-bucket-level"
    echo "[DRY-RUN] ${r_cmd} --location=${LOCATION} --uniform-bucket-level"
    echo "[DRY-RUN] Upload refund-policy.txt -> gs://${ALLOWED_BUCKET}/"
    echo "[DRY-RUN] Upload payroll-summary.txt -> gs://${RESTRICTED_BUCKET}"
    return
  fi
  for bkt in "$ALLOWED_BUCKET" "$RESTRICTED_BUCKET"; do
    if ! gcloud storage buckets describe "gs://${bkt}" >/dev/null 2>&1; then
      gcloud storage buckets create "gs://${bkt}" \
        --project="$PROJECT_ID" \
        --location="$LOCATION" \
        --uniform-bucket-level-access \
        --public-access-prevention \
        --quiet >/dev/null 2>&1
      echo "Created bucket : gs://${bkt} (${LOCATION})"
    else
      echo "Bucket exists  : gs://${bkt} (${LOCATION})"
    fi
  done
  printf '%s\n' \
    "Kestrel Couriers Policy v2026: Damaged parcels qualify for a " \
    "full refund within 14 calendar days of scan-recorded delivery." \
    | gcloud storage cp - "gs://${ALLOWED_BUCKET}/refund-policy.txt" \
      --quiet >/dev/null 2>&1
  printf '%s\n' \
    "RESTRICTED FINANCE: Q4 regional payroll ledger (finance-only)." \
    | gcloud storage cp - "gs://${RESTRICTED_BUCKET}/payroll-summary.txt" \
      --quiet >/dev/null 2>&1
  echo "Uploaded       : gs://${ALLOWED_BUCKET}/refund-policy.txt"
  echo "Uploaded       : gs://${RESTRICTED_BUCKET}/payroll-summary.txt"
}

step_deploy() {
  echo "=== [2/5] Deploy agent to Agent Runtime with AGENT_IDENTITY ==="
  resolve_hierarchy
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] Mode=${DEPLOY_METHOD} (supports sdk | agents-cli | adk)"
    echo "[DRY-RUN] SDK: client.runtimes.create(agent=AdkApp(...),"
    echo "          config={'identity_type': IdentityType.AGENT_IDENTITY})"
    echo "[DRY-RUN] CLI: agents-cli deploy --agent-identity"
    echo "[DRY-RUN] ADK: adk deploy agent_engine kestrel_bucket_reader"
    AGENT_ENGINE_ID="1111222233334444555"
    local sample_uri="principal://${TRUST_DOMAIN}/resources/aiplatform"
    sample_uri+="/projects/${PROJECT_NUMBER}/locations/${LOCATION}"
    sample_uri+="/reasoningEngines/${AGENT_ENGINE_ID}"
    echo "[DRY-RUN] Effective principal: ${sample_uri}"
    return
  fi
  local engine_id
  if [[ "$DEPLOY_METHOD" == "agents-cli" ]]; then
    agents-cli deploy \
      --deployment-target agent_runtime \
      --project "$PROJECT_ID" \
      --region "$LOCATION" \
      --agent-identity \
      --no-confirm-project
    local tok_cli
    tok_cli="$(gcloud auth print-access-token)"
    engine_id="$(curl -fsS -H "Authorization: Bearer ${tok_cli}" \
      -H "x-goog-user-project: ${PROJECT_ID}" \
      "${API_BASE}/reasoningEngines" | python3 -c '
import json, sys
items = (json.load(sys.stdin) or {}).get("reasoningEngines") or []
matches = [
    e for e in items if e.get("displayName") == "kestrel-policy-reader"
]
matches.sort(key=lambda e: e.get("createTime", ""), reverse=True)
print(matches[0]["name"].rsplit("/", 1)[-1] if matches else "")
')"
  else
    engine_id="$(PROJECT_ID="$PROJECT_ID" LOCATION="$LOCATION" \
      STAGING_BUCKET="gs://${ALLOWED_BUCKET}" python3 - <<'PY'
import os
import warnings
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import agentplatform
    from agentplatform import types
    from agentplatform.frameworks import AdkApp
    from kestrel_bucket_reader.agent import root_agent

client = agentplatform.Client(
    project=os.environ["PROJECT_ID"],
    location=os.environ["LOCATION"],
    http_options={"api_version": "v1beta1"},
)
app = AdkApp(agent=root_agent)
remote = client.runtimes.create(
    agent=app,
    config={
        "display_name": "kestrel-policy-reader",
        "identity_type": types.IdentityType.AGENT_IDENTITY,
        "staging_bucket": os.environ["STAGING_BUCKET"],
        "min_instances": 0,
        "max_instances": 2,
        "env_vars": {"KESTREL_MODEL_LOCATION": "global"},
        "requirements": [
            "google-adk==2.15.1",
            "google-cloud-agentplatform[adk]==2.10.0",
            "google-cloud-aiplatform>=1.100.0",
            "google-cloud-storage>=2.18.0",
            "cloudpickle==3.1.3",
            "pydantic==2.14.4",
        ],
        "extra_packages": ["./kestrel_bucket_reader"],
    },
)
name = remote.api_resource.name
print(name.rsplit("/", 1)[-1])
PY
)"
  fi
  local token raw_eff principal_uri
  token="$(gcloud auth print-access-token)"
  raw_eff="$(get_effective_identity "$engine_id" "$token")"
  principal_uri="$(python3 verify_identity_uri.py \
    --uri "$raw_eff" --json | python3 -c \
    'import json,sys; print(json.load(sys.stdin)["iam_member"])')"
  cat > "$ENV_FILE" <<EOF
PROJECT_ID=${PROJECT_ID}
PROJECT_NUMBER=${PROJECT_NUMBER}
LOCATION=${LOCATION}
ALLOWED_BUCKET=${ALLOWED_BUCKET}
RESTRICTED_BUCKET=${RESTRICTED_BUCKET}
AGENT_ENGINE_ID=${engine_id}
PRINCIPAL_URI=${principal_uri}
EOF
  python3 - "$raw_eff" "$principal_uri" "$engine_id" <<'PY'
import json, sys
raw_eff, principal_uri, eid = sys.argv[1:4]
receipt = {
    "engine_id": eid,
    "raw_effective_identity": raw_eff,
    "principal_uri": principal_uri,
}
with open("live-deploy.json", "w", encoding="utf-8") as fh:
    json.dump(receipt, fh, indent=2)
print("raw spec.effectiveIdentity (omits principal://):")
p1 = raw_eff.split("/resources/", 1)
print("  " + p1[0] + "/")
if len(p1) == 2:
    p2 = p1[1].split("/reasoningEngines/", 1)
    print("  resources/" + p2[0] + "/")
    if len(p2) == 2:
        print("  reasoningEngines/" + p2[1])
PY
  python3 verify_identity_uri.py --uri "$principal_uri"
}

step_grant() {
  echo "=== [3/5] Grant roles/storage.objectViewer on ONE bucket only ==="
  load_env
  if [[ "$DRY_RUN" -eq 1 ]]; then
    resolve_hierarchy
    local demo="principal://${TRUST_DOMAIN}/resources/aiplatform"
    demo+="/projects/${PROJECT_NUMBER}/locations/${LOCATION}"
    demo+="/reasoningEngines/1111222233334444555"
    echo "[DRY-RUN] gcloud storage buckets add-iam-policy-binding \\"
    echo "  gs://${ALLOWED_BUCKET} \\"
    echo "  --member=\"${demo}\" \\"
    echo "  --role=\"roles/storage.objectViewer\" --format=none"
    echo "[DRY-RUN] Restricted bucket gs://${RESTRICTED_BUCKET}: NO GRANT"
    return
  fi
  : "${PRINCIPAL_URI:?Run --step deploy first}"
  echo "Command : gcloud storage buckets add-iam-policy-binding"
  echo "Bucket  : gs://${ALLOWED_BUCKET} (ALLOWED ONLY)"
  echo "Role    : roles/storage.objectViewer (standard, non-legacy)"
  echo "Member  : principal://...reasoningEngines/${AGENT_ENGINE_ID}"
  gcloud storage buckets add-iam-policy-binding "gs://${ALLOWED_BUCKET}" \
    --member="$PRINCIPAL_URI" \
    --role="roles/storage.objectViewer" \
    --format=none \
    --quiet
  echo "Granted : roles/storage.objectViewer (ALLOWED bucket ONLY)"
  echo "Skipped : gs://${RESTRICTED_BUCKET} (no binding)"
  echo "Waiting 15 s for IAM policy propagation..."
  sleep 15
  echo "Propagation wait complete."
}

step_test() {
  echo "=== [4/5] Test allowed (200 OK) vs restricted (403 Denied) ==="
  load_env
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] Query: read gs://${ALLOWED_BUCKET}/refund-policy.txt"
    echo "[DRY-RUN]   -> status=ok   http_code=200 (bucket binding matched)"
    echo "[DRY-RUN] Query: read gs://${RESTRICTED_BUCKET}/payroll.txt"
    echo "[DRY-RUN]   -> status=denied http_code=403 (ungranted bucket)"
    return
  fi
  : "${AGENT_ENGINE_ID:?Run --step deploy first}"
  : "${PRINCIPAL_URI:?Run --step deploy first}"
  PROJECT_ID="$PROJECT_ID" LOCATION="$LOCATION" \
    AGENT_ENGINE_ID="$AGENT_ENGINE_ID" \
    PRINCIPAL_URI="$PRINCIPAL_URI" \
    ALLOWED_BUCKET="$ALLOWED_BUCKET" \
    RESTRICTED_BUCKET="$RESTRICTED_BUCKET" \
    python3 - <<'PY'
import asyncio
import json
import os
import textwrap
import time
import warnings

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import agentplatform


def wrap_line(prefix: str, text: str, width: int = 74) -> list[str]:
    clean = " ".join(str(text).split())
    avail = max(20, width - len(prefix))
    parts = textwrap.wrap(clean, width=avail) or [""]
    out = [prefix + parts[0]]
    pad = " " * len(prefix)
    for p in parts[1:3]:
        out.append(pad + p)
    return out


async def main() -> None:
    proj = os.environ["PROJECT_ID"]
    loc = os.environ["LOCATION"]
    eid = os.environ["AGENT_ENGINE_ID"]
    puri = os.environ["PRINCIPAL_URI"]
    client = agentplatform.Client(
        project=proj,
        location=loc,
        http_options={"api_version": "v1beta1"},
    )
    res_name = f"projects/{proj}/locations/{loc}/reasoningEngines/{eid}"
    remote = client.runtimes.get(name=res_name)

    p1 = puri.split("/resources/", 1)
    p2 = p1[1].split("/reasoningEngines/", 1) if len(p1) == 2 else ["", ""]
    print("Principal: " + p1[0])
    print("  /resources/" + p2[0])
    print("  /reasoningEngines/" + p2[1])

    cases = [
        ("ALLOWED", os.environ["ALLOWED_BUCKET"], "refund-policy.txt"),
        (
            "RESTRICTED",
            os.environ["RESTRICTED_BUCKET"],
            "payroll-summary.txt",
        ),
    ]
    results = []
    for label, bucket, obj in cases:
        t0 = time.monotonic()
        sess = await remote.async_create_session(user_id="kestrel-check")
        sid = str(sess["id"] if isinstance(sess, dict) else sess.id)
        prompt = (
            f"Call read_policy_object with bucket_name='{bucket}' and "
            f"object_name='{obj}', then report status and http_code."
        )
        tool_resp = {}
        reply_texts = []
        async for ev in remote.async_stream_query(
            user_id="kestrel-check", session_id=sid, message=prompt
        ):
            chunk = ev if isinstance(ev, dict) else {}
            parts = ((chunk.get("content") or {}).get("parts")) or []
            for part in parts:
                if not isinstance(part, dict):
                    continue
                fr = (
                    part.get("function_response")
                    or part.get("functionResponse")
                )
                if isinstance(fr, dict):
                    resp_obj = fr.get("response")
                    if isinstance(resp_obj, dict):
                        tool_resp = resp_obj
                if part.get("text"):
                    reply_texts.append(str(part["text"]))
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        reply = " ".join(reply_texts).strip()
        status = tool_resp.get("status", "unknown")
        code = tool_resp.get("http_code", 0)
        raw_err = str(tool_resp.get("error") or "")
        via = " (storage.mtls.googleapis.com)" if "mtls" in raw_err else ""
        if tool_resp.get("excerpt"):
            detail = str(tool_resp["excerpt"])
        elif "Caller does not have" in raw_err:
            idx = raw_err.index("Caller does not have")
            msg = raw_err[idx:].split(" Permission ", 1)[0].strip()
            detail = f"403 PermissionDenied: {msg}"
        else:
            detail = raw_err or reply
        if len(detail) > 136:
            detail = detail[:133] + "..."
        tag = f"[{label}]".ljust(12)
        print("-" * 72)
        print(f"{tag} gs://{bucket} ({elapsed_ms} ms)")
        print(f"  OBJECT: {obj}")
        print(f"  TOOL  : status={status}  http_code={code}{via}")
        for ln in wrap_line("  RESULT: ", detail):
            print(ln)
        results.append(
            {
                "label": label,
                "bucket": bucket,
                "object": obj,
                "elapsed_ms": elapsed_ms,
                "tool_response": tool_resp,
                "reply": reply,
            }
        )
    print("-" * 72)
    a_ok = results[0]["tool_response"].get("http_code") == 200
    r_403 = results[1]["tool_response"].get("http_code") == 403
    verdict = "PASS" if (a_ok and r_403) else "FAIL"
    print(f"ISOLATION PROOF: {verdict} (200 OK policy vs 403 finance)")
    with open("live-identity-test.json", "w", encoding="utf-8") as fh:
        json.dump(
            {
                "engine_id": eid,
                "principal_uri": puri,
                "verdict": verdict,
                "cases": results,
            },
            fh,
            indent=2,
        )
    if verdict != "PASS":
        raise SystemExit(1)


asyncio.run(main())
PY
}

step_lifecycle() {
  echo "=== [5/5] Lifecycle proof: in-place update vs fresh redeploy ==="
  load_env
  if [[ "$DRY_RUN" -eq 1 ]]; then
    resolve_hierarchy
    local base="principal://${TRUST_DOMAIN}/resources/aiplatform"
    base+="/projects/${PROJECT_NUMBER}/locations/${LOCATION}"
    base+="/reasoningEngines"
    python3 verify_identity_uri.py \
      --before "${base}/1111222233334444555" \
      --after  "${base}/1111222233334444555"
    python3 verify_identity_uri.py \
      --before "${base}/1111222233334444555" \
      --after  "${base}/9999888877776666555"
    return
  fi
  : "${AGENT_ENGINE_ID:?Run --step deploy first}"
  : "${PRINCIPAL_URI:?Run --step deploy first}"
  local token patch_url patch_resp patch_op after_upd
  token="$(gcloud auth print-access-token)"

  # 1. In-place PATCH on the same reasoningEngine ID -> identity preserved
  patch_url="${API_BASE}/reasoningEngines/${AGENT_ENGINE_ID}"
  patch_url+="?updateMask=description"
  patch_resp="$(curl -fsS -X PATCH \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    -H "Content-Type: application/json" \
    -d '{"description":"Updated in place: same Agent Identity"}' \
    "$patch_url")"
  patch_op="$(python3 -c '
import json, sys
d = json.loads(sys.stdin.read() or "{}")
print(d.get("name", "") if "/operations/" in d.get("name", "") else "")
' <<<"$patch_resp")"
  if [[ -n "$patch_op" ]]; then
    wait_lro "$patch_op" "$token" >/dev/null
  fi
  after_upd="$(get_effective_identity "$AGENT_ENGINE_ID" "$token")"
  python3 verify_identity_uri.py \
    --before "$PRINCIPAL_URI" --after "$after_upd"

  # 2. Fresh create with SAME displayName -> new ID -> new principal URI
  local op_json tmp_name tmp_id tmp_eff body del_resp del_op
  body='{"displayName":"kestrel-policy-reader",'
  body+='"spec":{"identityType":"AGENT_IDENTITY"}}'
  op_json="$(curl -fsS -X POST \
    -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    -H "Content-Type: application/json" \
    -d "$body" \
    "${API_BASE}/reasoningEngines")"
  tmp_name="$(python3 -c '
import json, sys
d = json.loads(sys.stdin.read())
resp = d.get("response") or d
print(resp.get("name", ""))
' <<<"$op_json")"
  if [[ "$tmp_name" == *"/operations/"* ]]; then
    op_json="$(wait_lro "$tmp_name" "$token")"
    tmp_name="$(python3 -c '
import json, sys
print(json.loads(sys.stdin.read())["response"]["name"])
' <<<"$op_json")"
  fi
  tmp_id="${tmp_name##*/}"
  tmp_eff="$(get_effective_identity "$tmp_id" "$token")"
  python3 verify_identity_uri.py \
    --before "$PRINCIPAL_URI" --after "$tmp_eff"

  # Immediately delete temporary second engine so idle cost stays $0.00/hr
  del_resp="$(curl -fsS -X DELETE -H "Authorization: Bearer ${token}" \
    -H "x-goog-user-project: ${PROJECT_ID}" \
    "${API_BASE}/reasoningEngines/${tmp_id}?force=true")"
  del_op="$(python3 -c '
import json, sys
d = json.loads(sys.stdin.read() or "{}")
print(d.get("name", "") if "/operations/" in d.get("name", "") else "")
' <<<"$del_resp")"
  if [[ -n "$del_op" ]]; then
    wait_lro "$del_op" "$token" >/dev/null
  fi
  python3 - "$AGENT_ENGINE_ID" "$after_upd" "$tmp_id" "$tmp_eff" <<'PY'
import json, sys
eid, after_upd, tmp_id, tmp_eff = sys.argv[1:5]
with open("live-lifecycle-check.json", "w", encoding="utf-8") as fh:
    json.dump(
        {
            "original_engine_id": eid,
            "after_patch_effective_identity": after_upd,
            "redeploy_temp_engine_id": tmp_id,
            "redeploy_effective_identity": tmp_eff,
            "temp_engine_deleted": True,
        },
        fh,
        indent=2,
    )
PY
  echo "Deleted temporary redeploy-demo engine ${tmp_id}."
}

step_cleanup() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    ./cleanup.sh --dry-run
  else
    ./cleanup.sh --apply
  fi
}

case "$STEP" in
  buckets) step_buckets ;;
  deploy) step_deploy ;;
  grant) step_grant ;;
  test) step_test ;;
  lifecycle-check) step_lifecycle ;;
  cleanup) step_cleanup ;;
  all)
    step_buckets
    step_deploy
    step_grant
    step_test
    step_lifecycle
    ;;
  *) echo "Invalid step: $STEP" >&2; usage; exit 2 ;;
esac

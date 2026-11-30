# Antigravity Prompts: Kestrel Couriers Dispatch Lifecycle (Agents CLI v1.16.0)

Use these prompts inside **Antigravity** (with the seven `google-agents-cli-*` skills installed from Lesson 3.11) to drive the entire **Build -> Scale -> Govern -> Optimize** lifecycle for Kestrel Couriers' **Dispatch** parcel-status and refund-routing agent.

---

## Phase 0 — Spec (`.agents-cli-spec.md`)

Trigger skill: `google-agents-cli-workflow`

```markdown
Write a .agents-cli-spec.md for Kestrel Couriers' Dispatch agent:
- Purpose: answer parcel tracking questions and check damaged-parcel refund eligibility.
- Tools:
  1. lookup_parcel(parcel_id) -> status, hub, and ETA from Kestrel's dispatch ledger.
  2. check_refund_eligibility(parcel_id, declared_value_usd) -> auto-approve under $50; escalate to human supervisor at or above $50.
- Constraints:
  1. Never approve refunds of $50 or more autonomously.
  2. Never modify customer payment methods or billing accounts.
  3. Always state the parcel ID and current status returned by the tool.
- Deployment target: Agent Runtime in us-east1 with Agent Identity and BigQuery Agent Analytics enabled.
- Success criteria: 100% policy compliance on refund limits and out-of-scope refusals.
```

---

## Phase 1–2 — Build (Scaffold + ADK Code + Local Run)

Trigger skills: `google-agents-cli-scaffold`, `google-agents-cli-adk-code`

```text
Scaffold the kestrel-dispatch ADK Python project for Agent Runtime in us-east1 with BigQuery Agent Analytics enabled, wire lookup_parcel and check_refund_eligibility in app/agent.py keeping root_agent_name synced with agents-cli-manifest.yaml, install dependencies, and run a local smoke prompt for parcel KST-4821.
```

Underlying programmatic commands Antigravity runs:
```bash
agents-cli create kestrel-dispatch --agent adk_python --deployment-target agent_runtime --region us-east1 --bq-analytics --prototype --yes --skip-checks
cd kestrel-dispatch && agents-cli install
agents-cli run "Where is parcel KST-4821 right now?"
```

---

## Phase 3 — Optimize (Evaluate Before Ship)

Trigger skill: `google-agents-cli-eval`

```text
Run our Kestrel Dispatch golden dataset at tests/eval/datasets/kestrel-evalset.json with a deterministic policy check threshold of 1.0 and final_response_quality grading. Show any failing cases and compare against the previous run if we tighten instructions.
```

Underlying programmatic commands Antigravity runs:
```bash
agents-cli eval run \
  --dataset tests/eval/datasets/kestrel-evalset.json \
  --config tests/eval/kestrel_eval_config.yaml \
  --fail-under kestrel_policy_check=1.0
# After an instruction fix, verify improvement without regressions:
agents-cli eval compare artifacts/grade_results/baseline.json artifacts/grade_results/latest.json
```

---

## Phase 4 — Scale (Dry-Run + Managed Cloud Deploy)

Trigger skill: `google-agents-cli-deploy`

```text
Run an agents-cli deploy dry-run against $PROJECT_ID in us-east1 first to verify APIs and IAM permissions. Wait for my approval, then deploy kestrel-dispatch to Agent Runtime with scale-to-zero enabled (min-instances 0, max-instances 4, cpu 1, memory 4Gi, concurrency 8) and verify the live endpoint with agents-cli run.
```

Underlying programmatic commands Antigravity runs:
```bash
agents-cli deploy --project "$PROJECT_ID" --region us-east1 --dry-run
# After explicit human approval:
agents-cli deploy --project "$PROJECT_ID" --region us-east1 \
  --min-instances 0 --max-instances 4 --cpu 1 --memory 4Gi --concurrency 8 \
  --labels env=lab,lesson=l3-12 --no-confirm-project
agents-cli deploy --list --project "$PROJECT_ID" --region us-east1
agents-cli run --url "https://us-east1-aiplatform.googleapis.com/v1/$AGENT_RUNTIME_ID" --mode adk "Where is parcel KST-4821?"
```

---

## Phase 5 — Govern & Observe (Publish, Registry, Identity, Telemetry)

Trigger skills: `google-agents-cli-publish`, `google-agents-cli-observability`

```text
Check available Gemini apps in $PROJECT_ID, verify Agent Registry auto-registration for our Agent Runtime deployment, confirm Cloud Trace span content stays disabled (NO_CONTENT / ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false), and show the exact publish gemini command to register Dispatch for Gemini users.
```

Underlying programmatic commands Antigravity runs:
```bash
agents-cli publish gemini --list --project "$PROJECT_ID"
# When a Gemini app exists in the project:
agents-cli publish gemini \
  --gemini-app-id "$GEMINI_APP_ID" \
  --registration-type adk \
  --display-name "Kestrel Dispatch" \
  --description "Parcel tracking and damaged-parcel refund routing"
gcloud agent-registry agents list --project "$PROJECT_ID" --location us-east1
```

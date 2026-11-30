# Exam Section 2.2 Map: Agents CLI v1.16.0 (Build · Scale · Govern · Optimize)

## 1. Exam 2.2 Four-Verb Matrix

| Verb | Verified `agents-cli v1.16.0` Commands | Bundled Skills | Google Cloud Target | Exam Trigger |
|---|---|---|---|---|
| **Build** | `create`, `scaffold enhance/upgrade`, `install`, `lint`, `playground`, `run` | `workflow`, `scaffold`, `adk-code` | ADK, Gemini, FastAPI + A2A | Spec -> ~60-file project, local test & dev UI |
| **Scale** | `deploy [--dry-run \| --no-wait \| --status \| --list]`, `infra cicd` | `deploy` | Agent Runtime, Cloud Run, GKE, Cloud Build / GitHub Actions (WIF) | Container deploy, sizing (`--min-instances`, `--concurrency`, `--memory`), staging -> prod CI/CD |
| **Govern** | `publish gemini`, `deploy --agent-identity / --secrets / --agent-gateway-* / --key / --iap`, `infra single-project`, `gcloud agent-registry` | `publish`, `deploy` | Gemini app, Agent Registry (auto on Agent Runtime), Agent Identity, Secret Manager, Agent Gateway, Cloud KMS, IAP | Register for end users, per-agent principal, zero `.env` secrets, gateway ingress/egress, CMEK |
| **Optimize** | `eval run` (`generate` + `grade`), `eval compare`, `eval analyze`, `eval optimize`, `eval metric list`, `create --bq-analytics`, `run/playground --otel-to-cloud` | `eval`, `observability` | Gen AI Evaluation Service, Cloud Trace, Cloud Logging, BigQuery Agent Analytics (`v_llm_response`), GCS completions | Score regressions with `--fail-under`, GEPA prompt tuning, latency spans & token cost queries |

## 2. Deployment Target & Publish Mode Matrix

| Target (`-d`) | Runtime Scaling Flags | Identity Default | Rollback Path | `publish gemini` Mode | Agent Registry |
|---|---|---|---|---|---|
| `agent_runtime` | `--min-instances 0`, `--max-instances 10`, `--cpu 1`, `--memory 4Gi`, `--concurrency 8` | Agent Identity | Fix & redeploy (`agents-cli deploy`) | `adk` (`:streamQuery`, default) or `a2a` | Auto-registered on deploy |
| `cloud_run` | Same + `--timeout 300..3600`, `--iap`, `--ingress` (always `--no-allow-unauthenticated`) | Agent Identity | `gcloud run services update-traffic` | `a2a` only (`--agent-card-url` + `roles/run.servicesInvoker`) | Manual `gcloud agent-registry services create` |
| `gke` | Rejected on CLI — size in Terraform + HPA (`>= 2` replicas in scaffold) | Workload Identity (`app_sa`) | `kubectl rollout undo` | `a2a` only (`--agent-card-url`) | Manual `gcloud agent-registry services create` |

## 3. Five Exam Section 2.2 Lifecycle Traps

1. **Trap 1 — Deploy != Publish:** `agents-cli deploy` ships a private endpoint; `agents-cli publish gemini` is the separate step that exposes it in Gemini (`adk` `:streamQuery` on Agent Runtime; `a2a` only on Cloud Run & GKE).
2. **Trap 2 — Terraform Order:** Run `agents-cli infra single-project --apply` BEFORE your first `agents-cli deploy`, never after — Terraform cannot take over an imperatively created Agent Runtime engine.
3. **Trap 3 — `.env` Secret Leak:** `agents-cli deploy` copies every entry in project-root `.env` into deployed container env vars across all three targets — use Secret Manager with `--secrets ENV=SECRET` instead.
4. **Trap 4 — No `observe`/`logs`/`trace` Command & Two Telemetry Tiers:** Observability comes from `--bq-analytics`, `--otel-to-cloud`, and Terraform; `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false` + `NO_CONTENT` keeps prompts out of Cloud Trace, while Terraform's `LOGS_BUCKET_NAME` still logs full completions to GCS/BigQuery independently.
5. **Trap 5 — GKE Flags & Memory-Bounded Concurrency:** `--cpu`/`--memory`/`--min-instances` are rejected on GKE; generated Terraform pins `min_instances = 1` (`4` vCPU, `8Gi`) versus CLI's scale-to-zero default; raising `--concurrency` without `--memory` causes OOMs.

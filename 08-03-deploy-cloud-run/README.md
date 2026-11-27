# Lesson 8.3 — Deploy to Cloud Run

This folder contains the complete **Kestrel Couriers Dispatch** ADK (`google-adk[db]==2.15.1`) Cloud Run deployment lab, hardened non-root `Dockerfile`, private deployment and cleanup scripts, live container-restart session persistence verifier, unit test suite, and Exam Section `4.2` study card for **Lesson 8.3: Deploy to Cloud Run** in the *Google Cloud Certified Professional Agentic Architect* course.

All ADK `2.15.1` (`adk deploy cloud_run`, `DatabaseSessionService`, `VertexAiSessionService`) and Google Cloud Run (Services, Jobs, GA Worker Pools, Preview Instances, IAM `roles/run.invoker`, ingress layering, Direct VPC egress, Cloud SQL Auth Proxy, and Cloud SQL idle IPv4 pricing) facts were verified against official documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_dispatch/`](kestrel_dispatch/) — Stateful Kestrel Dispatch ADK agent (`gemini-3.8-flash`) with parcel lookup and SMS notification preference tools (`__init__.py`, `agent.py`, `requirements.txt`).
- [`main.py`](main.py) — FastAPI entrypoint wrapping `get_fast_api_app()` with a `/status` health endpoint and `validate_session_service_uri()` startup guardrails blocking silent `memory://` or sync-driver fallbacks.
- [`Dockerfile`](Dockerfile) & [`requirements.txt`](requirements.txt) — Hardened non-root container (`USER kestrel`, `PORT=8080`, `google-adk[db]==2.15.1`, `asyncpg`, `aiosqlite`, exec-form `CMD ["python", "main.py"]` for direct `SIGTERM` delivery).
- [`deploy_cloud_run.sh`](deploy_cloud_run.sh) — Private Cloud Run deployment script supporting both `--mode adk` (`adk deploy cloud_run ... -- <gcloud flags>`) and `--mode gcloud` (custom `Dockerfile` + `gcloud run deploy --source .`) with dedicated least-privilege runtime service account, `--no-allow-unauthenticated`, `--ingress`, Direct VPC egress, Cloud SQL Auth Proxy, and `HTTP 403` vs OIDC `HTTP 200` verification.
- [`session_demo.py`](session_demo.py) — Demonstrates real ADK `2.15.1` `InMemorySessionService` state loss vs `DatabaseSessionService` (`sqlite+aiosqlite`) restart survival, checks Cloud Run workload selection (`--workload-check`), and verifies private remote Cloud Run services (`--remote-url`).
- [`test_cloud_run_lab.py`](test_cloud_run_lab.py) — 9 unit tests validating `Dockerfile` hardening, Bash syntax and private deploy flags, dry-run output for both deploy modes, cleanup coverage, session URI guardrails, container-restart survival, workload selection, and runtime decision rules.
- [`cloud-run-workload-card.md`](cloud-run-workload-card.md) — Concise Exam Section `4.2` reference comparing Cloud Run Services, Jobs, Worker Pools, and Instances, contrasting Agent Runtime vs Cloud Run vs GKE, private security checklist, and four named exam traps.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default, `--apply` to delete) removing the Cloud Run service, Artifact Registry repositories, Cloud SQL instance (eliminating the `$0.01/hr` idle public IPv4 charge), optional secret, runtime service account, and local demo files back to `$0.00/hr`.

## Quick start (local, `$0.00/hr`)

```bash
# 1. Compare InMemorySessionService loss vs DatabaseSessionService restart survival
uv run --with "google-adk[db]==2.15.1" --with aiosqlite \
  python3 session_demo.py --backend compare

# 2. Preview both private deployment paths safely (dry-run, zero cloud changes)
./deploy_cloud_run.sh --mode adk --ingress-mode internal --step all --dry-run
./deploy_cloud_run.sh --mode gcloud --ingress-mode internal --step all --dry-run

# 3. Verify Cloud Run workload selection (Services vs Jobs vs Worker Pools)
python3 session_demo.py --workload-check

# 4. Run all 9 unit tests (works with stdlib unittest or uv + ADK 2.15.1)
uv run --with "google-adk[db]==2.15.1" --with aiosqlite --with pytest \
  pytest -v test_cloud_run_lab.py
```

## Live Cloud Run deploy & `$0.00/hr` cleanup

Set `PROJECT_ID` to your own Google Cloud lab project (default `kestrel-paa-lab`, region `us-central1`) and run:

```bash
# Deploy privately with hardened Dockerfile, dedicated SA, and Direct VPC egress
./deploy_cloud_run.sh --mode gcloud --ingress-mode all-iam \
  --session-uri "sqlite+aiosqlite:////tmp/kestrel_sessions.db" \
  --step all --apply

# Verify HTTP 403 unauthenticated, OIDC HTTP 200 /status, and live Gemini POST /run
source .cloud_run_deploy.env
python3 session_demo.py --remote-url "$SERVICE_URL"

# Tear down every cloud resource (and DELETE any Cloud SQL instance) back to $0.00/hr
./cleanup.sh --apply
```

> **Cost note:** Cloud Run scales to zero when `--min-instances=0`, and `./cleanup.sh --apply` deletes the Cloud Run service, Artifact Registry repositories, Cloud SQL instance, secret, and runtime service account. Always **delete** (never merely stop) lab Cloud SQL instances, because a stopped `db-f1-micro` still bills `$0.01/hr` for an idle public IPv4 address.

## Official documentation (verified 2026-11-26)

- **ADK — Deploy to Cloud Run:** https://adk.dev/deploy/cloud-run/
- **ADK — Sessions (`InMemorySessionService`, `DatabaseSessionService`, `VertexAiSessionService`):** https://adk.dev/sessions/session/
- **Cloud Run — What is Cloud Run (Services, Jobs, Worker Pools, Instances):** https://docs.cloud.google.com/run/docs/overview/what-is-cloud-run
- **Cloud Run — Service-to-Service Authentication (`roles/run.invoker` & OIDC):** https://docs.cloud.google.com/run/docs/authenticating/service-to-service
- **Cloud Run — Restrict Network Ingress:** https://docs.cloud.google.com/run/docs/securing/ingress
- **Cloud Run — Request Timeout (Services, 60 min max):** https://docs.cloud.google.com/run/docs/configuring/request-timeout
- **Cloud Run — Task Timeout (Jobs, 168 h / 7 d max):** https://docs.cloud.google.com/run/docs/configuring/task-timeout
- **Cloud Run — Deploy Worker Pools (GA):** https://docs.cloud.google.com/run/docs/deploy-worker-pools
- **Cloud Run — Direct VPC Egress:** https://docs.cloud.google.com/run/docs/configuring/vpc-direct-vpc
- **Cloud Run — Connect to Cloud SQL (Auth Proxy):** https://docs.cloud.google.com/sql/docs/postgres/connect-run
- **Cloud SQL Pricing (Idle IPv4):** https://cloud.google.com/sql/pricing
- **Cloud Architecture Center — Choose Agentic AI Architecture Components:** https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components

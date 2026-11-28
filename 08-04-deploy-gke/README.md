# Lesson 8.4 — Deploy to GKE

This folder contains the standalone `google-adk[db]==2.15.1` Kestrel Couriers `Dispatch` container package, six hardened Kubernetes manifests for **GKE Autopilot** (Restricted Pod Security Admission, direct **Workload Identity Federation for GKE**, Autopilot-compliant `1:2` CPU:memory ratio, private `ClusterIP` Service, `autoscaling/v2` HPA, and Dataplane V2 `NetworkPolicy`), an idempotent deployment and verification script, an Exam Section `4.2` GKE decision card, a 9-test validation suite, and a safe `--dry-run` / `--apply` teardown script for **Lesson 8.4: Deploy to GKE** in the *Google Cloud Certified Professional Agentic Architect* course.

All GKE Autopilot vs. Standard behaviors, `GOOGLE_GENAI_USE_ENTERPRISE=TRUE` routing, direct `principal://` Workload Identity Federation syntax, Dataplane V2 metadata server egress rules (`169.254.169.254:80` and `169.254.169.252:988`), Autopilot general-purpose CPU:memory ratio (`1:1` to `1:6.5`), GKE Free Tier credit (`$74.40/mo` for one Autopilot or zonal Standard cluster, `$0.10/cluster/hr` management fee), and Section `4.2` runtime selection triggers were verified against official Google Cloud and ADK `2.15.1` documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_gke/kestrel_dispatch/__init__.py`](kestrel_gke/kestrel_dispatch/__init__.py) — Standard ADK package export (`from .agent import root_agent`).
- [`kestrel_gke/kestrel_dispatch/agent.py`](kestrel_gke/kestrel_dispatch/agent.py) — Kestrel Couriers `Dispatch` ADK `2.15.1` agent (`gemini-3.8-flash`) with `lookup_parcel` and `check_delay_credit` tools for parcels `KST-4082` and `KST-7719`.
- [`kestrel_gke/main.py`](kestrel_gke/main.py) — Production FastAPI entrypoint calling `get_fast_api_app(..., web=SERVE_WEB_INTERFACE)` (`false` by default) to expose `/health`, `/list-apps`, session routes, and `/run_sse`, reading `SESSION_SERVICE_URI` from a Kubernetes Secret (with `/tmp` fallback for local smoke tests).
- [`kestrel_gke/requirements.txt`](kestrel_gke/requirements.txt) — Pinned `google-adk[db]==2.15.1` dependency for `DatabaseSessionService` support.
- [`kestrel_gke/Dockerfile`](kestrel_gke/Dockerfile) — Hardened non-root container (`python:3.13-slim`, `USER 10001:10001`, port `8080`).
- [`kestrel_gke/.dockerignore`](kestrel_gke/.dockerignore) — Excludes `sessions.db` and local artifacts to prevent ADK's read-only SQLite crash inside containers.
- [`kestrel_gke/manifests/namespace.yaml`](kestrel_gke/manifests/namespace.yaml) — `kestrel-agents` Namespace enforcing `pod-security.kubernetes.io/enforce: restricted`.
- [`kestrel_gke/manifests/serviceaccount.yaml`](kestrel_gke/manifests/serviceaccount.yaml) — Dedicated `dispatch-agent-ksa` ServiceAccount with zero legacy `iam.gke.io` annotations and zero static JSON keys.
- [`kestrel_gke/manifests/deployment.yaml`](kestrel_gke/manifests/deployment.yaml) — Non-root `UID 10001` Deployment (`readOnlyRootFilesystem: true`, capabilities dropped, `emptyDir` at `/tmp`, `500m`/`1Gi` `1:2` Autopilot ratio, `GOOGLE_GENAI_USE_ENTERPRISE: "TRUE"`, `/health` startup/readiness/liveness probes, `5s` `preStop` drain, zero Standard-only metadata `nodeSelector`).
- [`kestrel_gke/manifests/service.yaml`](kestrel_gke/manifests/service.yaml) — Private `ClusterIP` Service (`port: 80` -> `targetPort: http`).
- [`kestrel_gke/manifests/hpa.yaml`](kestrel_gke/manifests/hpa.yaml) — `autoscaling/v2` HorizontalPodAutoscaler (`minReplicas: 2`, `maxReplicas: 10`).
- [`kestrel_gke/manifests/networkpolicy.yaml`](kestrel_gke/manifests/networkpolicy.yaml) — Dataplane V2 `NetworkPolicy` permitting only labeled ingress on `8080`, cluster DNS (`53`), GKE metadata server (`169.254.169.254:80` & `169.254.169.252:988`), and HTTPS `443` while blocking RFC 1918 lateral egress.
- [`kestrel_gke/deploy_gke.sh`](kestrel_gke/deploy_gke.sh) — Step-by-step deploy & verification helper (`--dry-run` supported; steps: `apis`, `cluster`, `iam`, `build`, `apply`, `verify`, `all`).
- [`kestrel_gke/cleanup.sh`](kestrel_gke/cleanup.sh) — Safe teardown script (`--dry-run` default; pass `--apply` to delete the Autopilot cluster, direct WIF IAM binding, and Artifact Registry repository back to `$0.00/hr` idle).
- [`kestrel_gke/gke-decision-card.md`](kestrel_gke/gke-decision-card.md) — Exam Section `4.2` field reference: 4-way runtime selection matrix, required GKE triggers, Workload Identity Federation cheat sheet, and four named Section `4.2` GKE traps.
- [`kestrel_gke/test_gke_lab.py`](kestrel_gke/test_gke_lab.py) — 9 unit tests validating all 6 Kubernetes manifests, Autopilot `1:2` ratio, Restricted PSS, Dataplane V2 metadata rules, direct WIF dry-run commands, agent tools, container hygiene, and zero static keys.

## Quick start (offline, `$0.00/hr`)

```bash
cd kestrel_gke

# 1. Run all 9 unit tests (stdlib Python 3.12+ or with PyYAML + pytest)
python3 -m unittest -v test_gke_lab.py
uv run --with pyyaml --with pytest pytest -v test_gke_lab.py

# 2. Preview every gcloud/kubectl command without touching Google Cloud
./deploy_gke.sh --dry-run all
./cleanup.sh --dry-run
```

## Live Google Cloud deployment (optional, paid compute while running)

Authenticate locally with `gcloud auth login` and `gcloud auth application-default login`, ensure `kubectl` and `gke-gcloud-auth-plugin` are installed, and export `PROJECT_ID=<your-project-id>` (default region: `us-central1`).

```bash
cd kestrel_gke

# 1. Enable APIs and provision private-nodes GKE Autopilot cluster
./deploy_gke.sh apis
./deploy_gke.sh cluster

# 2. Bind dispatch-agent-ksa directly to roles/aiplatform.user (zero JSON keys)
./deploy_gke.sh iam

# 3. Build & push container via Cloud Build, then apply all 6 manifests
./deploy_gke.sh build
./deploy_gke.sh apply

# 4. Verify 2/2 Running pods, private port-forward /health, /list-apps, & KST-4082
./deploy_gke.sh verify

# 5. Mandatory cleanup back to $0.00/hr idle
./cleanup.sh --dry-run
./cleanup.sh --apply
gcloud container clusters list --project="$PROJECT_ID"
```

## Cost & cleanup

- **Offline / test cost:** `$0.00/hr` (`unittest`, `pytest`, and `--dry-run` provision zero cloud resources).
- **Live GKE cost:** Each billing account receives `$74.40/month` in GKE Free Tier credit (covering one Autopilot or zonal Standard cluster management fee; extra clusters bill `$0.10/cluster/hr` plus Autopilot Pod compute). Always run `./cleanup.sh --apply` after completing the lab so the cluster, IAM binding, and container images are deleted and idle spend returns to `$0.00/hr`.

## Official documentation (verified 2026-11-26)

- **ADK — Deploy to GKE:** https://adk.dev/deploy/gke/
- **GKE Autopilot overview:** https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-overview
- **About GKE modes of operation:** https://docs.cloud.google.com/kubernetes-engine/docs/concepts/choose-cluster-mode
- **Resource requests in GKE Autopilot:** https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-resource-requests
- **GKE pricing & Free Tier:** https://cloud.google.com/kubernetes-engine/pricing
- **Workload Identity Federation for GKE (How-to):** https://docs.cloud.google.com/kubernetes-engine/docs/how-to/workload-identity
- **About Workload Identity Federation for GKE:** https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
- **Security in GKE Autopilot:** https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-security
- **Plan an architecture for AI agent workloads on GKE:** https://docs.cloud.google.com/kubernetes-engine/docs/concepts/machine-learning/agent-workloads
- **About GKE Inference Gateway (`llm-d`):** https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-gke-inference-gateway
- **Isolate workloads with GKE Sandbox (`gVisor`):** https://docs.cloud.google.com/kubernetes-engine/docs/concepts/sandbox-pods
- **Choose your agentic AI architecture components:** https://docs.cloud.google.com/architecture/choose-agentic-ai-architecture-components

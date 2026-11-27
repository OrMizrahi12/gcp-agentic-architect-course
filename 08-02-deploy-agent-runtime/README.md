# Lesson 8.2 — Deploy to Agent Runtime

This folder contains the standalone `google-adk 2.15.1` Kestrel Couriers `Dispatch` deployment package (including hidden `.agent_engine_config.json`), idempotent deploy/verify/query/cost workflow script, live & offline `:streamQuery` + cross-session Memory Bank verifier, 6-test unit suite, Exam Section `4.2` field reference card, and safe `--dry-run` / `--apply` teardown script for **Lesson 8.2: Deploy to Agent Runtime** in the *Google Cloud Certified Professional Agentic Architect* course.

All Agent Runtime deployment sources (`adk deploy agent_engine`, `agents-cli deploy -d agent_runtime`, and `google-cloud-agentplatform==2.10.0` `client.runtimes.create`), `AGENT_IDENTITY` SPIFFE principal & default IAM roles, `GOOGLE_CLOUD_AGENT_ENGINE_ID` auto-wiring for `VertexAiSessionService` and `VertexAiMemoryBankService`, scaling/concurrency/resource limits (`min_instances`, `max_instances`, `container_concurrency`, `resource_limits`, `keep_alive_probe`), `us-central1` pricing (`$0.085/vCPU-hr`, `$0.009/GiB-hr`, `$0.30/GiB-mo`), regional quotas (`90 QPM`), PSC-I (`/28` subnet + DNS peering, `max_instances` cap `100`), single-region CMEK residency, and update-in-place vs `DELETE ?force=true` lifecycle rules were verified against official Google Cloud documentation and live package releases on **November 26, 2026**.

## Files in this kit

- [`kestrel_agent_runtime_deploy/kestrel_dispatch/__init__.py`](kestrel_agent_runtime_deploy/kestrel_dispatch/__init__.py) — Standard ADK package export (`from .agent import root_agent`).
- [`kestrel_agent_runtime_deploy/kestrel_dispatch/agent.py`](kestrel_agent_runtime_deploy/kestrel_dispatch/agent.py) — Deployable ADK `2.15.1` Kestrel `Dispatch` agent (`gemini-3.8-flash`) with `lookup_parcel`, `check_delay_credit`, `PreloadMemoryTool()`, `route_gemini_global` `before_model_callback`, and `persist_turn_to_memory` `after_agent_callback`.
- [`kestrel_agent_runtime_deploy/kestrel_dispatch/.agent_engine_config.json`](kestrel_agent_runtime_deploy/kestrel_dispatch/.agent_engine_config.json) — Declarative Agent Runtime config (`identity_type: "AGENT_IDENTITY"`, `min_instances: 0`, `max_instances: 5`, `container_concurrency: 8`, `resource_limits: {"cpu": "2", "memory": "4Gi"}`, `python_version: "3.12"`).
- [`kestrel_agent_runtime_deploy/kestrel_dispatch/requirements.txt`](kestrel_agent_runtime_deploy/kestrel_dispatch/requirements.txt) — Pinned runtime dependencies (`google-adk==2.15.1`, `google-cloud-agentplatform[adk]==2.10.0`).
- [`kestrel_agent_runtime_deploy/deploy_and_query.sh`](kestrel_agent_runtime_deploy/deploy_and_query.sh) — Idempotent workflow (`--step config|deploy|verify-identity|query|scale-cost|cleanup|all`, `--method adk|sdk|agents-cli`, `--dry-run`).
- [`kestrel_agent_runtime_deploy/query_deployed_agent.py`](kestrel_agent_runtime_deploy/query_deployed_agent.py) — Queries the deployed runtime across two distinct managed sessions (`cust-4082`) to verify cross-session Memory Bank recall (`parcel locker B-12` + `email`), checks mid-stream camelCase `errorCode` terminal frames after HTTP `200 OK`, computes exact monthly warm-instance costs (`--cost-report`), and supports zero-network `--offline-test`.
- [`kestrel_agent_runtime_deploy/agent-runtime-deploy-card.md`](kestrel_agent_runtime_deploy/agent-runtime-deploy-card.md) — Exam Section `4.2` field reference covering all three deployment paths, scaling/concurrency/quota levers, built-in services, PSC-I/CMEK constraints, Update-in-Place vs `DELETE ?force=true`, and four named Section `4.2` exam traps.
- [`kestrel_agent_runtime_deploy/cleanup.sh`](kestrel_agent_runtime_deploy/cleanup.sh) — Safe teardown script (`--dry-run` default; pass `--apply` to `DELETE .../reasoningEngines/{id}?force=true` with retry on `FAILED_PRECONDITION`, remove local runtime receipt files, and confirm `$0.00/hr` idle spend).
- [`kestrel_agent_runtime_deploy/test_agent_runtime_deploy.py`](kestrel_agent_runtime_deploy/test_agent_runtime_deploy.py) — 6 unit tests covering config bounds & Pydantic schema, ADK packaging & tool logic, scaling cost math, stream error-frame classification, shell dry-runs, card line width (`<= 76` chars), and zero-leak checks.

## Quick start (offline, `$0.00/hr`)

```bash
cd kestrel_agent_runtime_deploy

# 1. Validate config bounds and compare all 3 deployment paths (offline)
./deploy_and_query.sh --step config

# 2. Run the exact monthly scaling & warm-instance cost table (offline)
./deploy_and_query.sh --step scale-cost

# 3. Run the 6-test suite (stdlib Python 3.12+ or with ADK + Agent Platform SDK)
python3 -m unittest test_agent_runtime_deploy.py -v
uv run --with google-adk==2.15.1 --with "google-cloud-agentplatform[adk]==2.10.0" \
  python3 -m unittest test_agent_runtime_deploy.py -v

# 4. Preview full workflow & cleanup without touching Google Cloud
./deploy_and_query.sh --step all --dry-run
./cleanup.sh --dry-run
```

## Live Google Cloud deployment (optional, paid compute while warm)

Authenticate locally with `gcloud auth login` and `gcloud auth application-default login`, set `GOOGLE_CLOUD_PROJECT=<your-project-id>`, and ensure the Vertex AI / Agent Platform API (`aiplatform.googleapis.com`) is enabled in `us-central1`.

```bash
cd kestrel_agent_runtime_deploy

# 1. Deploy kestrel_dispatch with AGENT_IDENTITY + min=0/max=5/conc=8/2c/4Gi
./deploy_and_query.sh --step deploy

# 2. Verify live spec.effectiveIdentity (prepend principal:// for IAM) & scaling spec
./deploy_and_query.sh --step verify-identity

# 3. Run Session 1 + Session 2 cross-session Memory Bank recall & live in-place PATCH
./deploy_and_query.sh --step query

# 4. Mandatory cleanup: delete runtime (?force=true) and confirm $0.00/hr
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- **Offline / test cost:** `$0.00/hr` (`--step config`, `--step scale-cost`, `--dry-run`, and `unittest` provision zero cloud resources).
- **Live runtime cost:** With `min_instances: 0`, idle containers scale to zero after 15 minutes (`$0.00/hr` idle; active Agent Compute is `$0.085/vCPU-hr` and Agent Memory is `$0.009/GiB-hr`). Always run `./cleanup.sh --apply` after live labs to destroy child Sessions, Memory Bank, and the Agent Runtime resource (`?force=true`) and confirm `0` leftover engines.

## Official documentation (verified 2026-11-26)

- **Deploy an Agent on Agent Runtime:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/deploy-an-agent
- **Optimize & Scale Agent Runtime Performance:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/optimize-and-scale
- **Use an ADK Agent (`:streamQuery` & `run_query_job`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/use-an-adk-agent
- **Manage Deployed Agents (Update vs Delete):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/manage-deployed-agents
- **Agent Identity with Agent Runtime:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-identity
- **Private Service Connect Interface (PSC-I):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/private-service-connect-interface
- **Agent Runtime SDK Migration (`client.runtimes`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/runtime/sdk-migration
- **Agent Quotas & Limits:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/agent-quotas
- **Locations & CMEK Residency:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/agent-locations
- **Gemini Enterprise Agent Platform Pricing:** https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
- **ADK Deploy to Agent Runtime:** https://adk.dev/deploy/agent-runtime/
- **Agents CLI Deployment Guide (`v1.16.0`):** https://google.github.io/agents-cli/guide/deployment/

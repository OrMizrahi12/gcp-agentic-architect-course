# Lesson 8.5 — Ship safely: staging, approvals, revisions and traffic splitting

This folder contains the complete **Kestrel Couriers Dispatch** release-safety workbench, Cloud Deploy (`deploy.cloud.google.com/v1`) and Cloud Run Knative manifests, Skaffold verification config, digest-pinning and IAM separation-of-duties release CLI, unit test suite, cleanup script, and Exam Section `4.2` study card for **Lesson 8.5: Ship safely: staging, approvals, revisions and traffic splitting** in the *Google Cloud Certified Professional Agentic Architect* course.

All Cloud Deploy (`deploy.cloud.google.com/v1`), Cloud Run revisions and traffic migration, IAM separation-of-duties roles (`roles/clouddeploy.releaser`, `roles/clouddeploy.operator`, `roles/clouddeploy.approver`, `roles/clouddeploy.jobRunner`), Agent Runtime (`v1beta1` Preview) revision/traffic rules, `google-agents-cli==1.16.0` (`agents-cli infra cicd`), and Cloud Deploy pricing facts were verified against official documentation on **November 26, 2026**.

## Files in this kit

- [`clouddeploy.yaml`](clouddeploy.yaml) — `DeliveryPipeline` (`kestrel-dispatch-pipeline`) promoting `kestrel-staging` (`strategy.standard.verify: true`) to `kestrel-prod` (`kind: Target` with `requireApproval: true`, `automaticTrafficControl: true`, `percentages: [10, 50]` omitting `100`, `verify: true`, user-managed `kestrel-deploy-exec-sa`).
- [`skaffold.yaml`](skaffold.yaml) — `skaffold/v4beta7` config with `staging` and `prod` profiles, `deploy.cloudrun: {}`, and `kestrel-eval-verify` reading `$CLOUD_RUN_SERVICE_URLS`, `$CLOUD_RUN_REVISION`, and `$CLOUD_DEPLOY_TARGET`.
- [`service-staging.yaml`](service-staging.yaml) & [`service-prod.yaml`](service-prod.yaml) — Private Cloud Run Knative Service manifests (`kestrel-dispatch-staging` and `kestrel-dispatch-prod`), dedicated `kestrel-dispatch-run-sa`, placeholder `kestrel-dispatch-image`, and omitted `traffic:` stanza so Cloud Deploy steers canary weights cleanly.
- [`release_ops.py`](release_ops.py) — Runnable Python CLI (`--mode demo|live`, `--step stage|approve|split|rollback|all`, `--dry-run`, `--json`) enforcing `@sha256:<64-hex>` digest pinning (rejecting mutable `:latest`), dark staging verification (`--no-traffic --tag canary`), Cloud Deploy IAM separation of duties (`releaser` and `operator` denied, `approver` approved), `90/10` canary regression catch, and instant `100%` traffic-split rollback with zero rebuilds.
- [`release-safety-card.md`](release-safety-card.md) — Exam Section `4.2` reference comparing Cloud Deploy, Cloud Run Native, and Agent Runtime controls, Cloud Deploy IAM separation-of-duties matrix, rollback and revision rules, and four named exam traps.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default, `--apply` to delete) removing the Cloud Deploy pipeline (`--force`), staging and production targets, both Cloud Run services, Artifact Registry test tags and repo, and Cloud Deploy staging bucket back to `$0.00/hr`.
- [`test_release_pipeline.py`](test_release_pipeline.py) — 9 unit tests validating YAML schemas, `:latest` rejection vs `@sha256:` enforcement, IAM separation of duties, `90/10` traffic math, end-to-end rollback state transitions, Bash cleanup syntax/dry-run, line widths, and hygiene.

## Quick start (local, `$0.00/hr`)

```bash
# 1. Verify mutable :latest tag is rejected immediately
python3 release_ops.py --mode demo --step stage \
  --image us-central1-docker.pkg.dev/kestrel-paa-lab/kestrel-agents/kestrel-dispatch:latest

# 2. Run the full safe-release walkthrough locally (stage -> approve -> 90/10 split -> 100% rollback)
python3 release_ops.py --mode demo --step all

# 3. Preview teardown commands safely (zero cloud changes)
./cleanup.sh --dry-run

# 4. Run all 9 unit tests
python3 -m unittest test_release_pipeline.py -v
```

## Live Cloud Deploy & Cloud Run walkthrough (`$0.00/hr` after cleanup)

Set `PROJECT_ID` to your own Google Cloud lab project (default `kestrel-paa-lab`, region `us-central1`) and run:

```bash
# Step 1: Pin @sha256 digest & verify dark in staging
python3 release_ops.py --mode live --step stage

# Step 2: Promote to kestrel-prod behind Target requireApproval & IAM separation check
python3 release_ops.py --mode live --step approve

# Step 3: Split traffic 90/10 and observe canary regression telemetry
python3 release_ops.py --mode live --step split

# Step 4: Instant 100% Cloud Run traffic rollback (0 rebuilds) + Cloud Deploy targets rollback
python3 release_ops.py --mode live --step rollback

# Step 5: Delete pipeline (--force), targets, services, AR repo & staging bucket -> $0.00/hr
./cleanup.sh --apply
```

> **Cost note:** Your first active multi-target Cloud Deploy delivery pipeline per billing account is free (`$5.00/mo` for each additional active multi-target pipeline). Always run `./cleanup.sh --apply` when finished so Cloud Run services, Artifact Registry repositories, and Cloud Deploy staging buckets return idle cost to `$0.00/hr`.

## Official documentation (verified 2026-11-26)

- **Cloud Deploy — Deploy to Cloud Run:** https://docs.cloud.google.com/deploy/docs/deploy-app-run
- **Cloud Deploy — Configuration files (`deploy.cloud.google.com/v1`):** https://docs.cloud.google.com/deploy/docs/config-files
- **Cloud Deploy — Canary deployments to Cloud Run:** https://docs.cloud.google.com/deploy/docs/deployment-strategies/canary/cloud-run
- **Cloud Deploy — Verify your deployment:** https://docs.cloud.google.com/deploy/docs/verify-deployment
- **Cloud Deploy — Promote a release & manual approvals:** https://docs.cloud.google.com/deploy/docs/promote-release
- **Cloud Deploy — Roll back a target:** https://docs.cloud.google.com/deploy/docs/roll-back
- **Cloud Deploy — IAM roles and permissions:** https://docs.cloud.google.com/deploy/docs/iam-roles-permissions
- **Cloud Deploy — Delete a delivery pipeline:** https://docs.cloud.google.com/deploy/docs/delete-pipeline
- **Cloud Deploy — Pricing:** https://cloud.google.com/deploy/pricing
- **Cloud Run — Rollbacks, gradual rollouts, and traffic migration:** https://docs.cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration
- **Agent Runtime (`v1beta1` Preview) — Manage revisions and traffic:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/manage-revisions-and-traffic
- **Agents CLI — CI/CD and production (`agents-cli infra cicd`):** https://google.github.io/agents-cli/guide/cicd/

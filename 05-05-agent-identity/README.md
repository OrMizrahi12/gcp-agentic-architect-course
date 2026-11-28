# Lesson 5.5 — Agent Identity: Permissions That Belong to the Agent

This folder contains the standalone Kestrel Couriers `Dispatch` ADK `2.15.1` bucket-reader agent (`kestrel_bucket_reader/`), end-to-end Agent Identity deployment and verification workflow (`provision_and_verify.sh`), SPIFFE / `principal://` / `principalSet://` / PAB target URI validator (`verify_identity_uri.py`), Exam Section `3.2` comparison and traps reference card (`agent-identity-vs-sa-card.md`), stdlib unit test suite (`7` tests), and mandatory cloud teardown script (`cleanup.sh` -> `$0.00/hr` idle) for **Lesson 5.5: Agent Identity: permissions that belong to the agent** in the *Google Cloud Certified Professional Agentic Architect* course.

All Agent Identity APIs (`google-adk 2.15.1`, `google-cloud-agentplatform 2.x`, `google-agents-cli 1.16.0`, SPIFFE `org-` and orgless `proj-` trust domains, `spec.effectiveIdentity` prefix normalization, `24h` auto-rotated X.509 certificates with Context-Aware Access mTLS + DPoP token binding, single-bucket `roles/storage.objectViewer` isolation vs unsupported legacy GCS bucket roles, in-place `PATCH` vs delete-and-redeploy lifecycle semantics, `principalSet://` baseline bindings, and organization-level Principal Access Boundary targets) were verified live against official Google Cloud documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_bucket_reader/`](kestrel_bucket_reader/) — Minimal ADK `2.15.1` agent (`kestrel_policy_reader`):
  - [`kestrel_bucket_reader/agent.py`](kestrel_bucket_reader/agent.py) — Defines `read_policy_object(bucket_name, object_name)` using Application Default Credentials (`google.cloud.storage.Client()` with zero keys), returning structured `200 ok` or `403 denied` dictionaries.
  - [`kestrel_bucket_reader/.agent_engine_config.json`](kestrel_bucket_reader/.agent_engine_config.json) — Configures `{"identity_type": "AGENT_IDENTITY"}` for `adk deploy agent_engine`.
  - [`kestrel_bucket_reader/requirements.txt`](kestrel_bucket_reader/requirements.txt) — Pinned runtime dependencies (`google-adk`, `google-cloud-agentplatform`, `google-cloud-aiplatform`, `google-cloud-storage`).
  - [`kestrel_bucket_reader/__init__.py`](kestrel_bucket_reader/__init__.py) — Package export for `root_agent`.
- [`provision_and_verify.sh`](provision_and_verify.sh) — Idempotent workflow script supporting `--step buckets | deploy | grant | test | lifecycle-check | cleanup | all`, `--location`, and offline `--dry-run`.
- [`verify_identity_uri.py`](verify_identity_uri.py) — Stdlib validator for `principal://` (`org-` and orgless `proj-` trust domains), `spiffe://`, `principalSet://`, and PAB `//.../attribute.container/...` targets, plus `spec.effectiveIdentity` normalization, in-place update vs delete-and-redeploy diffing, and legacy GCS bucket role rejection.
- [`agent-identity-vs-sa-card.md`](agent-identity-vs-sa-card.md) — One-page Exam Section `3.2` quick-reference card covering Service Account vs Agent Identity comparison, all four verified URI patterns, lifecycle table, enablement & default-role caveats, and four named Section `3.2` exam traps.
- [`test_agent_identity.py`](test_agent_identity.py) — `7` pure-stdlib unit tests verifying URI parsing (`org-` and `proj-`), rejection of shared service accounts and malformed URIs, `principalSet://` and PAB target validation, `200 OK` vs `403 PermissionDenied` bucket isolation, rejection of legacy GCS bucket roles, update vs redeploy lifecycle semantics, and script syntax / dry-run checks.
- [`cleanup.sh`](cleanup.sh) — Safe teardown script (`--dry-run` default; `--apply` explicitly removes the bucket IAM binding first to prevent orphaned grants, deletes both lab GCS buckets, deletes the deployed Agent Runtime instance with `?force=true`, and clears local state files to return idle cost to `$0.00/hr`).

## Quick start (offline, `$0.00/hr`)

Works out of the box with Python 3 standard library only (no Google Cloud project or billing required):

```bash
# 1. Run all 7 offline unit tests
python3 -m unittest test_agent_identity.py -v

# 2. Preview all five lab steps offline (buckets, deploy, grant, test, lifecycle-check)
./provision_and_verify.sh --step all --dry-run

# 3. Review the Exam Section 3.2 reference card and dry-run cleanup
cat agent-identity-vs-sa-card.md
./cleanup.sh --dry-run
```

## Live Google Cloud run (Python 3.12+, `google-adk`, `google-cloud-agentplatform`)

Authenticate with `gcloud auth login` and `gcloud auth application-default login`, enable `agentidentity.googleapis.com`, `aiplatform.googleapis.com`, `agentregistry.googleapis.com`, `apphub.googleapis.com`, and `storage.googleapis.com` on your lab project, and select a supported Agent Identity region (for example `us-central1`):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r kestrel_bucket_reader/requirements.txt

export GOOGLE_CLOUD_PROJECT="<your-project-id>"
export AGENT_LOCATION="us-central1"

# 1. Create the allowed policy bucket and restricted finance bucket
./provision_and_verify.sh --step buckets

# 2. Deploy Dispatch to Agent Runtime with IdentityType.AGENT_IDENTITY and verify its principal:// URI
./provision_and_verify.sh --step deploy

# 3. Grant roles/storage.objectViewer on the policy bucket ONLY (never legacy GCS bucket roles)
./provision_and_verify.sh --step grant

# 4. Query the deployed agent live to prove 200 OK (policy) vs 403 PermissionDenied (finance)
./provision_and_verify.sh --step test

# 5. Prove in-place PATCH preserves AGENT_ENGINE_ID while fresh deploy mints a NEW_IDENTITY
./provision_and_verify.sh --step lifecycle-check

# 6. Mandatory teardown: remove IAM binding first, delete both buckets & engine -> $0.00/hr
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cleanup & IAM hygiene

- **Orphaned IAM bindings:** Deleting an Agent Runtime instance revokes its X.509 certificates immediately, but Google Cloud does **not** remove IAM policy bindings referencing that principal. Always remove resource-level bindings when decommissioning an agent — `./cleanup.sh --apply` removes the bucket binding first, then deletes both GCS buckets and deletes the engine with `?force=true` to return idle spend to **`$0.00/hr`**.
- **No Organization required for Agent Identity:** Projects without a Google Cloud Organization still get full Agent Identity under `agents.global.proj-PROJECT_NUMBER.system.id.goog`. Organization-level **Principal Access Boundary (PAB)** policies (`//agents.global.org-ORG_ID.system.id.goog/attribute.container/projects/PROJECT_NUMBER`) do require an Organization.

## Official documentation (verified 2026-11-26)

- **Use Agent Identity with Agent Runtime:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-identity
- **Agent Identity Overview (IAM):** https://docs.cloud.google.com/iam/docs/agent-identity-overview
- **Compare Agent Identity and Service Accounts:** https://docs.cloud.google.com/iam/docs/compare-agent-identity-service-accounts
- **Authenticate Using an Agent's Own Identity:** https://docs.cloud.google.com/iam/docs/auth-agent-own-identity
- **Create and Deploy an Agent with Agent Identity:** https://docs.cloud.google.com/iam/docs/create-and-deploy-agent
- **Supported Locations for Agent Identity:** https://docs.cloud.google.com/iam/docs/agent-identity-locations
- **IAM Principals Overview (Allow, Deny, UAP, PAB):** https://docs.cloud.google.com/iam/docs/principals-overview
- **Principal Access Boundary Policies:** https://docs.cloud.google.com/iam/docs/principal-access-boundary-policies
- **Agent Runtime `reasoningEngines` REST Reference:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/reference/rest/v1/projects.locations.reasoningEngines
- **Manage Deployed Agents (`update` / `delete`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/manage-deployed-agents
- **Google Agents CLI (`1.16.0`) Reference:** https://google.github.io/agents-cli/cli/index.md

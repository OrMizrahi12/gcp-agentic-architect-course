# Lesson 9.3 — Principal Access Boundary with Agent Identity

This folder contains the standalone IAM v3 Principal Access Boundary (PAB) and Agent Identity workbench, dry-run `gcloud` deployment and cleanup scripts, Exam Section `5.1` quick-reference card, and automated unit test suite for **Lesson 9.3: Principal access boundary and agent identity** in the *Google Cloud Certified Professional Agentic Architect* course.

Every Google Cloud IAM v3 PAB limit (`1,000` policies/org, `500` rules and resources/policy, `10` boundaries/principal set, `effect: "ALLOW"`, additive union, fail-closed evaluation, Google-owned org `433637338589`), exact principal URI format (`principal://`, `spec.effectiveIdentity` prefix gotcha, IAM `principalSet://` with `attribute.platformContainer`, PAB `--target-principal-set` with `//.../attribute.container/projects/PROJECT_NUMBER`), required IAM roles, CEL binding attributes (`principal.type`, `principal.subject`), `enforcementVersion: "4"`, and four-layer evaluation order (**PAB -> IAM Deny -> IAM Allow -> VPC Service Controls**) was verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`pab_policy.json`](pab_policy.json) — Valid IAM v3 Principal Access Boundary policy (`enforcementVersion: "4"`, `effect: "ALLOW"`) making Kestrel lab (`100100200300`) and shared catalog (`100100200400`) eligible while excluding HR/Finance (`100100200999`).
- [`apply_pab.sh`](apply_pab.sh) — `--dry-run` / `--apply` / `--with-cel` script with a strict numeric `ORG_ID` preflight check (fails cleanly when orgless) that creates the org-level PAB policy and binds it to the project-wide agent `principalSet` with optional `principal.type == 'iam.googleapis.com/AgentPoolIdentity'` CEL condition.
- [`pab_eval_lab.py`](pab_eval_lab.py) — Stdlib Python 3 CLI (`--step identity | policy | evaluate [--case 1..6] | matrix | all`) contrasting Agent Identity vs shared Service Accounts, validating `pab_policy.json`, evaluating all 6 Kestrel cases across **PAB -> IAM Deny -> IAM Allow -> VPC-SC**, and printing the 4-way stack table and 4 named Exam Section 5.1 traps.
- [`pab-iam-stack-card.md`](pab-iam-stack-card.md) — One-page Exam Section `5.1` field card covering the 4-layer stack matrix, Agent Identity vs Service Account comparison, exact URI formats, required IAM roles, and 4 named exam traps.
- [`cleanup.sh`](cleanup.sh) — `--dry-run` / `--apply` cleanup script that deletes the project policy binding **first** and the org-level PAB policy **second** so stale bindings never consume the 10-binding limit (`$0.00/hr` idle cloud spend).
- [`test_pab_lab.py`](test_pab_lab.py) — 6 unit tests verifying the IAM v3 policy schema, all 6 evaluation cases, URI & org requirements, shell syntax/dry-run/orgless preflight/binding-first cleanup order, CLI screen bounds, and file hygiene.

## Quick start (local, `$0.00`)

Works out of the box with Python 3 standard library only (no cloud project or paid API required):

```bash
# 1. Step 1: Contrast Agent Identity vs Service Account & exact 3 URIs
python3 pab_eval_lab.py --step identity

# 2. Step 2: Inspect and validate pab_policy.json
cat pab_policy.json
python3 pab_eval_lab.py --step policy

# 3. Verify orgless preflight fails cleanly, then preview org PAB + project binding with CEL
ORG_ID="" ./apply_pab.sh --dry-run || true
./apply_pab.sh --dry-run --with-cel

# 4. Step 3: Evaluate individual cases (1..6) and the full 6-case 4-layer scoreboard
python3 pab_eval_lab.py --step evaluate --case 2
python3 pab_eval_lab.py --step evaluate --case 3
python3 pab_eval_lab.py --step evaluate

# 5. Step 4: Inspect the 4-layer comparison table and 4 named Exam Section 5.1 traps
python3 pab_eval_lab.py --step matrix
cat pab-iam-stack-card.md

# 6. Run all 6 unit tests (stdlib Python 3 or pytest via uv)
python3 -m unittest test_pab_lab.py -v
# Optional with pytest:
# uv run --with pytest pytest -v test_pab_lab.py

# 7. Dry-run binding-first cleanup and confirm $0.00/hr idle cost
./cleanup.sh --dry-run
```

## Cost & cleanup

- **Local execution cost:** `$0.00` (pure local stdlib CLI and dry-run scripts; zero cloud resources provisioned).
- If you run `./apply_pab.sh --apply` against your own Google Cloud Organization, run `./cleanup.sh --apply` afterward to delete the project policy binding first and the org PAB policy second (`$0.00/hr` idle).

## Official documentation (verified 2026-11-26)

- **Principal Access Boundary Policies Overview:** https://docs.cloud.google.com/iam/docs/principal-access-boundary-policies
- **Create and Apply PAB Policies:** https://docs.cloud.google.com/iam/docs/principal-access-boundary-policies-create
- **Remove PAB Policies:** https://docs.cloud.google.com/iam/docs/principal-access-boundary-policies-remove
- **Permissions Blocked by Enforcement Versions:** https://docs.cloud.google.com/iam/docs/pab-blocked-permissions
- **IAM Principals Overview (Individual vs Set of Agent Identities):** https://docs.cloud.google.com/iam/docs/principals-overview
- **IAM Policy Types & Evaluation Order:** https://docs.cloud.google.com/iam/docs/policy-types
- **IAM Deny Policies Overview:** https://docs.cloud.google.com/iam/docs/deny-overview
- **IAM Conditions Attribute Reference (PAB CEL):** https://docs.cloud.google.com/iam/docs/conditions-attribute-reference
- **Agent Identity Overview:** https://docs.cloud.google.com/iam/docs/agent-identity-overview
- **Compare Agent Identity and Service Accounts:** https://docs.cloud.google.com/iam/docs/compare-agent-identity-service-accounts
- **Authenticate Using an Agent's Own Identity:** https://docs.cloud.google.com/iam/docs/auth-agent-own-identity
- **Runtime Agent Identity (`spec.effectiveIdentity`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-identity
- **VPC Service Controls Overview:** https://docs.cloud.google.com/vpc-service-controls/docs/overview

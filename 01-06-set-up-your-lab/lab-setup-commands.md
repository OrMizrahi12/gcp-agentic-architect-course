# Lesson 1.6 — Set Up Your Lab: Starter Commands & Reference

Verified against official Google Cloud, ADK, and `uv` documentation on **2026-11-25**.

---

## 1. Install the Google Cloud CLI (`gcloud`) on Linux (x86_64)

Official guide: https://cloud.google.com/sdk/docs/install  
(Bundled Python included; no `sudo` required.)

```bash
curl -O https://dl.google.com/dl/cloudsdk/channels/rapid/downloads/google-cloud-cli-linux-x86_64.tar.gz
tar -xf google-cloud-cli-linux-x86_64.tar.gz
./google-cloud-sdk/install.sh --quiet --usage-reporting=false --path-update=true --command-completion=true
source ~/.bashrc
gcloud --version
```

> Alternative interactive installer (Linux / macOS): `curl https://sdk.cloud.google.com | bash`  
> For ARM Linux, macOS, or Windows installers, see https://cloud.google.com/sdk/docs/install.

---

## 2. Sign in to the `gcloud` CLI (User Credentials)

```bash
gcloud auth login
gcloud auth list
```

This authorizes the `gcloud` command-line tool only. Python libraries and ADK do **not** read credentials from `gcloud auth login` (see Step 7 below).

---

## 3. Create a Dedicated Lab Project & Link Billing

Pick a globally unique Project ID (6–30 lowercase letters, digits, or hyphens).

```bash
export PROJECT_ID="kestrel-paa-lab"

# Without an organization (most learners):
gcloud projects create "$PROJECT_ID" --name="Kestrel PAA Lab" --set-as-default

# With an organization (optional — covered in Lesson 1.7):
# gcloud projects create "$PROJECT_ID" --name="Kestrel PAA Lab" \
#   --organization=YOUR_ORG_ID --set-as-default
```

Find your billing account ID locally (`gcloud billing accounts list`) and store it in a private environment variable (never commit it to Git):

```bash
export BILLING_ACCOUNT_ID="01XXXX-XXXXXX-XXXXXX"

gcloud billing projects link "$PROJECT_ID" \
  --billing-account="$BILLING_ACCOUNT_ID" \
  --format="table(projectId,billingEnabled)"
```

---

## 4. Enable the Foundational APIs

```bash
gcloud services enable \
  aiplatform.googleapis.com \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  logging.googleapis.com \
  monitoring.googleapis.com \
  billingbudgets.googleapis.com \
  serviceusage.googleapis.com
```

Verify the enabled APIs:

```bash
gcloud services list --enabled \
  --filter="config.name:(aiplatform OR run OR cloudbuild OR artifactregistry OR logging OR monitoring OR billingbudgets OR serviceusage)"
```

---

## 5. Create a 50% / 80% / 100% Budget Alert

Creates an alerts-only monthly budget scoped to `$PROJECT_ID` using your billing account's default currency (300 USD on a US billing account), tracking gross usage before credits (`exclude-all-credits`) so alerts fire while spending new-customer credits too:

```bash
gcloud billing budgets create \
  --billing-account="$BILLING_ACCOUNT_ID" \
  --billing-project="$PROJECT_ID" \
  --display-name="kestrel-paa-lab-budget" \
  --budget-amount=300 \
  --calendar-period=month \
  --credit-types-treatment=exclude-all-credits \
  --filter-projects="projects/$PROJECT_ID" \
  --threshold-rule=percent=0.50 \
  --threshold-rule=percent=0.80 \
  --threshold-rule=percent=1.00 \
  --no-user-output-enabled
```

Verify the alert exists:

```bash
gcloud billing budgets list \
  --billing-account="$BILLING_ACCOUNT_ID" \
  --billing-project="$PROJECT_ID" \
  --filter="displayName=kestrel-paa-lab-budget" \
  --format="table(displayName,amount.specifiedAmount.units:label=AMOUNT,thresholdRules.thresholdPercent:label=THRESHOLDS)"
```

> **Important:** An alerts-only budget sends notification emails when thresholds are crossed; it does **not** automatically stop running resources. Always run `scripts/cleanup.sh` after every Build lesson.

---

## 6. Install `uv`, Python 3.12, and `google-adk`

Official docs: https://docs.astral.sh/uv/getting-started/installation/ and https://adk.dev/get-started/installation/

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uv --version

mkdir -p ~/kestrel-lab && cd ~/kestrel-lab
uv init --python 3.12
uv add google-adk
uv run python --version
uv run adk --version
```

---

## 7. Set Up Application Default Credentials (ADC) & Quota Project

Running `gcloud auth login` alone causes Python SDKs and ADK to fail with `DefaultCredentialsError`. Authenticate ADC and bind your quota project:

```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project "$PROJECT_ID"
```

Verify that Python's `google.auth.default()` resolves your credentials and quota project:

```bash
uv run python -c "import google.auth; creds, proj = google.auth.default(); print(type(creds).__name__, proj)"
```

Local `.env` variables used by ADK when connecting to Gemini Enterprise Agent Platform (never commit `.env` to Git):

```bash
GOOGLE_GENAI_USE_ENTERPRISE=TRUE
GOOGLE_CLOUD_PROJECT=kestrel-paa-lab
GOOGLE_CLOUD_LOCATION=us-central1
```

> Note: `GOOGLE_GENAI_USE_ENTERPRISE` is the current variable name in ADK 2.x; `GOOGLE_GENAI_USE_VERTEXAI` is its older equivalent and still works.

---

## 8. Install and Test the Post-Lab Cleanup Script

Place `cleanup.sh` at `~/kestrel-lab/scripts/cleanup.sh` and make it executable:

```bash
mkdir -p ~/kestrel-lab/scripts
chmod +x ~/kestrel-lab/scripts/cleanup.sh

# Dry run (read-only — lists active paid resources and prints delete commands):
./scripts/cleanup.sh --dry-run

# Teardown (deletes listed idle resources after a Build lab):
./scripts/cleanup.sh --delete
```

---

## Key Exam & Real-World Facts (L1.6)

| Concept | Fact to Remember |
|---|---|
| `gcloud auth login` | Authenticates the **`gcloud` CLI** only; Python client libraries and ADK do **not** read it. |
| `gcloud auth application-default login` | Writes user credentials to `~/.config/gcloud/application_default_credentials.json` for **local development** with Cloud Client Libraries and ADK. (In production on Agent Runtime, Cloud Run, or GKE, attach a service account or Agent Identity instead.) |
| Quota project | The project billed and counted against API quotas when calling Google Cloud APIs with local ADC user credentials (`gcloud auth application-default set-quota-project`). |
| Alerts-only budget | Sends email/Pub/Sub notifications at configured thresholds (50%, 80%, 100%); does **not** automatically cap or stop spend. |
| Idempotent cleanup | A teardown check that can be run safely after every lab, skips disabled APIs, defaults to `--dry-run`, and leaves zero idle paid resources behind. |

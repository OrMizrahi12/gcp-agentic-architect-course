# Google Cloud Organization Setup Guide (Optional Lab Checklist)

**Course:** Google Cloud Certified Professional Agentic Architect (Exam Prep)  
**Lesson:** 1.7 — An organization for your lab: what it is and when you need it  
**Verified against official Google Cloud documentation:** 2026-11-25  

---

## Before You Start: Do You Need an Organization?

**Short answer: creating an organization is completely optional.**

- **Not exam content:** Setting up Cloud Identity or buying a domain is never tested on
  Part 1 or Part 2 of the exam.
- **Part 2 labs are provided:** The hands-on labs in Google Skills run inside a
  Google-provided environment.
- **Most course labs work without one:** Modules 2 through 9 run on a standard
  standalone project under **No organization**, with three specific exceptions:

| Lessons | Feature That Requires an Organization |
|---|---|
| **2.8** | Org Policy (`allowedDataSources`) to restrict enterprise connectors |
| **9.3** | Principal Access Boundary (PAB) policies for Agent Identity sets |
| **9.4 – 9.6** | Agent Gateway org-level policy checks (`disableAccessPolicyBindings`) |

If you only want to watch those three exercises and run every other lab by hand, stay on
your standalone project and spend **$0**. If you want to reproduce **2.8**, **9.3**, and
**9.4–9.6** hands-on in your own Google Cloud account, follow the steps below.

---

## Cost Summary

| Item | Cost | Notes |
|---|---|---|
| Domain (`.com`) | ~$12 / yr | Bring an existing domain, or register one (Cloud Domains: $12/yr) |
| **Cloud Identity Free** | **$0** | Core identity + GCP Organization resource; no Workspace seat |
| Existing Billing Account | $0 extra | Share your existing billing account with your new org admin |

---

## Step 1: Register or Bring a Domain

An Organization resource in Google Cloud requires a verified domain name. You can use:

1. **A domain you already own** at any registrar (Cloudflare, Namecheap, Route 53,
   Squarespace, GoDaddy, etc.) where you can add a DNS `TXT` record.
2. **A new dedicated lab domain** (for example, `example.com`), registered through
   your preferred registrar or **Google Cloud Domains** (`~$12/yr` for `.com`).

> **Tip:** Make sure you have login access to your domain's DNS settings before starting
> Step 2, because you will paste one `TXT` verification record there.

---

## Step 2: Sign Up for Cloud Identity Free ($0)

Use the direct **Cloud Identity Free** sign-up URL (notice `sku=identitybasic`, so you do
not land in a paid Google Workspace or Cloud Identity Premium trial):

```text
https://workspace.google.com/gcpidentity/signup?sku=identitybasic
```

Complete the setup wizard:

1. **About you:** Enter your first and last name.
2. **Current email address you use for work:** Enter an existing email address you can
   check right now. Google uses this as your **recovery address** — it must be different
   from the new admin username you create in step 5.
3. **About your business:** Enter a display name for your lab (for example,
   `YourName Cloud Lab`) and choose your country or region.
4. **Your Cloud Identity domain:** Enter the domain from Step 1 (for example,
   `example.com`).
5. **Create your Cloud Identity account:** Choose an administrator username and strong
   password — Google recommends the pattern `admin@example.com`.
6. Review and accept the **Cloud Identity Agreement**.

> **Important:** Cloud Identity Free manages Google identities and Cloud access without
> Gmail inbox hosting. Your `admin@example.com` address signs you in to Google Cloud
> Console and `admin.google.com`, while recovery messages go to your existing email from
> step 2 (unless you configure external email forwarding on your domain).

---

## Step 3: Verify Domain Ownership with a DNS TXT Record

Proving domain ownership unlocks your Organization resource and stops anyone else from
claiming your domain.

1. Sign in to the Google Admin console (`https://admin.google.com`) with
   `admin@example.com`.
2. Open **Account → Domains → Manage domains** (or continue in the guided Setup tool) and
   select **Verify domain**.
3. Copy the unique `TXT` record value starting with `google-site-verification=...`.
4. Open your domain registrar's **DNS Records** page (or **Cloud DNS** if you registered
   through Cloud Domains) and add a new record:
   - **Type:** `TXT`
   - **Host / Name:** `@` (or leave blank for the root domain)
   - **Value:** `google-site-verification=<your-unique-token>`
   - **TTL:** default (for example, 300 seconds or Automatic)
5. Save the record, return to the Google Admin console, and click **Verify / Confirm**.
   DNS propagation usually finishes in a few minutes (officially up to 72 hours).

---

## Step 4: Sign In to Google Cloud Console & Confirm Provisioning

Once your domain is verified:

1. Open `https://console.cloud.google.com` in a clean browser profile signed in as
   `admin@example.com` and accept the Google Cloud Terms of Service.
2. Google Cloud automatically provisions your **Organization resource** linked to your
   domain and assigns it a numeric **Organization ID**.
3. Open **IAM & Admin → Manage Resources** (or the top project picker) and confirm your
   domain appears at the root of the hierarchy.
4. Confirm from your terminal with the gcloud CLI:

```bash
gcloud auth login admin@example.com
gcloud organizations list
```

You should see your domain name and numeric `ID` (no leading zeros).

5. Confirm that `admin@example.com` holds **Organization Administrator**
   (`roles/resourcemanager.organizationAdmin`) at the organization level (in IAM & Admin
   → IAM with your organization selected). For production teams, Google recommends
   delegating daily work to a separate user or group instead of staying signed in as the
   Super Admin; for a solo learning lab, keep MFA enabled and limit who can sign in.

> **Note on existing projects:** Any project you created earlier under a personal
> Gmail account stays under **No organization**. Leave unrelated personal projects
> untouched, and create your new lab projects directly inside your new organization.

---

## Step 5: Share Your Existing Billing Account Safely

You do **not** need a second credit card or a second Cloud Billing account. Share your
existing billing account with your new organization admin:

1. Sign in to Google Cloud Console with the account that already owns your active Cloud
   Billing account.
2. Open **Billing → Account management** for that billing account.
3. Click **Add principal**, enter `admin@example.com`, and grant:
   - **Billing Account User** (`roles/billing.user`) — enough to link new lab projects to
     the billing account, **or**
   - **Billing Account Administrator** (`roles/billing.admin`) — if you also want to
     manage budgets and alerts from the new admin account.
4. Sign back in as `admin@example.com`, create a fresh lab project inside your
   organization, link that shared billing account, and attach a budget alert (covered in
   Lesson 1.6).

---

## Step 6: Inspect the Security Baseline (Organization Policies)

Organizations created after May 3, 2024 receive Google Cloud's **security baseline
constraints** automatically. Expect roughly two dozen active policies right out of the
box — knowing they are there prevents surprise permission errors later.

### View active policies in the Console
Open **IAM & Admin → Organization Policies** with your organization selected at the top,
and filter by **Status: Active**.

### View active policies from the CLI
```bash
export ORG_ID=$(gcloud organizations list --format="value(ID)")
gcloud resource-manager org-policies list --organization="$ORG_ID"
```

### Common baseline policies to recognize in labs

| Constraint | What It Enforces by Default | Why It Matters in Labs |
|---|---|---|
| `constraints/iam.managed.disableServiceAccountKeyCreation` | Blocks creating downloadable JSON keys for service accounts | Prefer ADC and Agent Identity; older tutorials asking for JSON keys will fail by design |
| `constraints/iam.disableServiceAccountKeyUpload` | Blocks uploading external public keys to service accounts | Same: keeps credentials short-lived and managed |
| `constraints/iam.automaticIamGrantsForDefaultServiceAccounts` | Stops default Compute/App Engine service accounts from getting `Editor` automatically | Grant explicit least-privilege roles when a service needs access |
| `constraints/iam.allowedPolicyMemberDomains` | Limits IAM principals to identities inside your own domain | Blocks adding an outside Gmail account or `allUsers` unless adjusted on a specific lab project |
| `constraints/storage.uniformBucketLevelAccess` | Disables legacy per-object ACLs on Cloud Storage buckets | Manage bucket permissions cleanly with IAM |
| `constraints/essentialcontacts.managed.allowedContactDomains` | Limits Essential Contacts to your verified domain | Protects system notification routing |

### Adjusting one constraint safely (when a specific lab requires it)
1. Grant yourself **Organization Policy Administrator** (`roles/orgpolicy.policyAdmin`) at
   the organization level if you do not have it yet.
2. Override a constraint **only on the specific lab project** rather than disabling it
   across the entire organization, and restore inheritance when you finish the lab.

---

## Keeping Costs at Zero After Setup

- **Cloud Identity Free** has **$0** recurring monthly charges.
- If you registered a dedicated domain solely for exam study and do not plan to reuse it
  next year, disable **Auto-renew** at your registrar so you are not billed again in 12
  months.
- Follow each Build lesson's clean-up checklist so no compute, database, or agent
  resources stay running between sessions.

---

## Official Documentation References (Checked 2026-11-25)

- Resource Hierarchy: `https://cloud.google.com/resource-manager/docs/cloud-platform-resource-hierarchy`
- Set Up an Organization Resource: `https://cloud.google.com/resource-manager/docs/creating-managing-organization`
- Cloud Identity Editions: `https://cloud.google.com/identity/docs/editions`
- Set Up Cloud Identity as a Google Cloud Admin: `https://cloud.google.com/identity/docs/set-up-cloud-identity-admin`
- Verify Your Domain: `https://cloud.google.com/identity/docs/how-to/verify-domain`
- Manage Security Baseline Constraints: `https://cloud.google.com/resource-manager/docs/manage-baseline-constraints`
- Organization Policy Overview: `https://cloud.google.com/resource-manager/docs/organization-policy/overview`

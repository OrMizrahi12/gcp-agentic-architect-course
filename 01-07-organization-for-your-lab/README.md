# Lesson 1.7 — An Organization for Your Lab: What It Is and When You Need It

This folder contains the standalone reference kit for **Lesson 1.7: An organization for your lab: what it is and when you need it** in the *Google Cloud Certified Professional Agentic Architect* course.

## Files in this kit

- [`organization-setup-guide.md`](organization-setup-guide.md) — Complete optionality decision table (Lessons **2.8**, **9.3**, and **9.4–9.6**), zero-monthly-cost **Cloud Identity Free** (`sku=identitybasic`) 4-step walkthrough, DNS `TXT` verification steps, safe existing billing account sharing (`roles/billing.user` / `roles/billing.admin`), and CLI commands to inspect and manage Google Cloud's security baseline Organization Policies.

## Quick decision check

Creating a Google Cloud Organization is **completely optional** for this course:

- Buying a domain or configuring Cloud Identity Free is **never exam content**.
- Part 2 hands-on labs in Google Skills run in a Google-provided environment.
- Almost every Build lesson in Modules 2 through 9 runs cleanly on a standalone project under **No organization**.
- You only need an organization if you want to repeat **Lesson 2.8** (connector Org Policy), **Lesson 9.3** (Principal Access Boundary), and **Lessons 9.4–9.6** (Agent Gateway org-level policy checks) hands-on in your own account.

## Quick CLI commands (after setup)

```bash
# Confirm your organization resource and numeric ID
gcloud auth login admin@example.com
gcloud organizations list

# Inspect active baseline organization policies
export ORG_ID=$(gcloud organizations list --format="value(ID)")
gcloud resource-manager org-policies list --organization="$ORG_ID"
```

## Official references (verified 2026-11-25)

- **Resource Hierarchy:** https://cloud.google.com/resource-manager/docs/cloud-platform-resource-hierarchy
- **Set Up an Organization Resource:** https://cloud.google.com/resource-manager/docs/creating-managing-organization
- **Cloud Identity Editions:** https://cloud.google.com/identity/docs/editions
- **Set Up Cloud Identity as a Google Cloud Admin:** https://cloud.google.com/identity/docs/set-up-cloud-identity-admin
- **Direct Cloud Identity Free Sign-Up (`$0`):** https://workspace.google.com/gcpidentity/signup?sku=identitybasic
- **Verify Your Domain:** https://cloud.google.com/identity/docs/how-to/verify-domain
- **Manage Security Baseline Constraints:** https://cloud.google.com/resource-manager/docs/manage-baseline-constraints
- **Organization Policy Overview:** https://cloud.google.com/resource-manager/docs/organization-policy/overview

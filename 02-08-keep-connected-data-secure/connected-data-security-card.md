# Exam 1.2 Field Card: Keep Connected Data Secure (Gemini Enterprise)
========================================================================

## 1. Gate 1 — Identity Provider (IdP) & Identity Mapping
| Enterprise Setup                | Choice                       | Rule  |
|---------------------------------|------------------------------|-------|
| Google Workspace / Cloud ID     | Google Identity              | Req.* |
| Okta / Entra ID (no Google sync)| Workforce Identity Fed (WIF) | Org   |
| M365 SharePoint/OneDrive ingest | WIF + Microsoft Entra ID     | Req.  |
| 3P SaaS local IDs / custom roles| Identity Mapping Store       | Bind* |

* Key rules (checked 2026-11-26):
  - Workforce Identity Pool MUST be org-level in `--location=global`
    (even for `us` / `eu` apps; regional pool fails INVALID_ARGUMENT).
  - Map `google.subject=assertion.email.lowerAscii()` (never Entra GUID!).
  - Switching IdP type or workforce pool wipes chat history and requires
    deleting & recreating existing ingested data stores.
  - `identityMappingStore` binding is immutable after DataStore creation.

## 2. Gate 2 — Org Policy Connector Allowlist + Defense in Depth
- Constraint : `discoveryengine.managed.allowedDataSources`
- Parameters : `allowedDataSources` (e.g. `gcs`, `bigquery`, `jira`)
               `enforcedProjects` (needed if project lacks VPC-SC!)
- Companions : `discoveryengine.managed.allowedEgressFqdns` (tenant URLs)
               `discoveryengine.managed.disableCustomMcpServerConnector`
- Perimeter  : VPC-SC (`discoveryengine.googleapis.com`) + CMEK (US/EU,
               registered BEFORE creating apps/stores; immutable key).

## 3. Gate 3 — Custom Data Source ACLs (GCS & BigQuery)
- Creation lock : `aclEnabled: true` MUST be set at DataStore creation
                  (cannot toggle later; non-PUBLIC_WEBSITE, GENERIC only).
- Document JSON : `aclInfo.readers[].principals[]` union:
                  `userId` | `groupId` | `externalEntityId`
                  Sibling boolean `idpWide: true` = all users in IdP.
- Hard limits   : Max 3,000 readers/doc; Data > Documents tab & Get/List
                  API disabled on ACL stores; missing/empty aclInfo =
                  DEFAULT-DENY (zero leakage).

## 4. Four Named Exam Section 1.2 Traps
1. Flipping `aclEnabled=true` after creation -> FAILED_PRECONDITION.
2. Omitting `aclInfo` for public SOPs -> hidden (default-deny); use
   `idpWide: true` explicitly.
3. Relying on GCS bucket IAM viewer roles -> Agent Search queries its
   own index using ingested `aclInfo` + IdP, NOT bucket IAM.
4. Relying on training to stop shadow connectors -> enforce Org Policy
   `discoveryengine.managed.allowedDataSources` (+ VPC-SC or
   `enforcedProjects`!).

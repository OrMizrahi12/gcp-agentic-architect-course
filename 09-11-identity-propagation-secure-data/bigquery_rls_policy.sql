-- Kestrel Couriers — BigQuery Row-Level Security (RLS) Policy
-- Lesson L9.11: Identity propagation and secure access to data
-- Checked against Google Cloud BigQuery RLS docs (2026-11-26).
--
-- When an agent propagates the signed-in user's identity via 3LO,
-- SESSION_USER() resolves to that user (e.g., alice@example.com),
-- so BigQuery enforces per-user row isolation inside the database engine.
--
-- BigQuery auto-grants system role bigquery.filteredDataViewer to grantees
-- and returns ZERO rows by default to any caller matching no policy.

-- [1] Maintainer full-access policy (official two-policy best practice)
CREATE OR REPLACE ROW ACCESS POLICY kestrel_shipments_maint_full
ON `kestrel-paa-lab.kestrel_ops.shipments`
GRANT TO ('group:kestrel-bq-maint@example.com')
FILTER USING (TRUE);

-- [2] Per-user owner policy enforced on propagated user identity
CREATE OR REPLACE ROW ACCESS POLICY kestrel_shipments_owner_rls
ON `kestrel-paa-lab.kestrel_ops.shipments`
GRANT TO ('domain:example.com')
FILTER USING (owner_email = SESSION_USER());

-- [3] Optional dynamic region lookup pattern (avoids per-user sprawl)
-- CREATE OR REPLACE ROW ACCESS POLICY kestrel_shipments_region_rls
-- ON `kestrel-paa-lab.kestrel_ops.shipments`
-- GRANT TO ('domain:example.com')
-- FILTER USING (
--   region IN (
--     SELECT allowed_region
--     FROM `kestrel-paa-lab.kestrel_ops.user_region_map`
--     WHERE user_email = SESSION_USER()
--   )
-- );

-- Note: Sensitive columns (such as customs_tax_id) additionally require
-- BigQuery Column-Level Access Control policy tags plus IAM role
-- roles/datacatalog.categoryFineGrainedReader on the policy tag.

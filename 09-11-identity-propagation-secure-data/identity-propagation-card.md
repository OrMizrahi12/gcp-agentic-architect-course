# Exam Section 5.2 Field Card: Identity Propagation & Secure Data

## 1. Shared 2LO vs Raw Passthrough vs Delegated Propagation
| Pattern         | aud / scope    | User ACL | Audit Trail   | Verdict |
|-----------------|----------------|----------|---------------|---------|
| Shared 2LO SA   | Broad SA scope | BYPASSED | SA only       | LEAK    |
| Raw Passthrough | Wrong aud (FE) | Spoofed  | Broken hops   | BANNED  |
| Delegated 3LO   | Target aud/min | Enforced | User + Agent  | SAFE    |

## 2. Permission Intersection Formula (Least-Privilege Rule)
  Effective = User ACL ∩ Tool Registered Scope ∩ Agent Policy / PAB
- Admin with roles/bigquery.dataEditor still gets 403 INSUFFICIENT_SCOPE
  when calling a tool registered with bigquery.readonly ONLY.
- Even a multi-region agent cannot return Bob's rows to Alice when
  BigQuery RLS runs FILTER USING (owner_email = SESSION_USER()).
- Column-Level Security adds Data Catalog policy tags requiring
  roles/datacatalog.categoryFineGrainedReader alongside dataset IAM.
- Grounding/RAG: Agent Search enforces acl_info.readers per user via
  Google Identity or Workforce Identity Federation (aclEnabled=true).
- MCP Toolbox: authServices + authenticated parameters inject verified
  JWT claims server-side (LLM never supplies user_id); scopesRequired
  caps tool-level access at the MCP transport layer.
- BigQuery MCP: execute_sql_readonly blocks DML/DDL; deny policies can
  restrict read-write execute_sql even for privileged principals.

## 3. Dual-Attribution Cloud Audit Log Checklist (protoPayload)
- Log Stream   : cloudaudit.googleapis.com/data_access (BQ or /mcp)
- End User     : authenticationInfo.principalEmail & originalPrincipal
- Acting Agent : principal://agents.global... + callerAgent + is_agentic
- OAuth / Trace: authenticationInfo.oauthInfo.oauthClientId + trace_id
- Opt-In Rule  : Data Access logs are OFF by default except BigQuery;
                 enable DATA_READ on mcp.googleapis.com in AuditConfig.
- Viewer Role  : roles/logging.privateLogViewer is REQUIRED to read Data
                 Access logs in _Default (roles/logging.viewer hides it).

## 4. Four Named Exam Section 5.2 Traps
1. Shared Privileged SA for Multi-User Queries:
   A single 2LO service account bypasses per-user RLS/ACLs, causing
   cross-tenant leaks and hiding which human triggered the read.
2. Raw Token Passthrough Across Tools/MCP:
   Forwarding an ingress JWT straight to downstream APIs violates
   RFC 8707 audience binding and the MCP ban (must fail 401).
3. Assuming Tools Inherit Full Admin Rights:
   Access is ALWAYS User ACL ∩ Tool Registered Scope ∩ PAB. A read-only
   tool registration blocks admin writes/deletes with 403.
4. Forgetting Data Access Opt-In or privateLogViewer:
   Assuming MCP/Auth Manager Data Access logs are on by default or that
   roles/logging.viewer can view them leaves security auditors blind.

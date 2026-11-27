# Memory Bank Decision Card (Exam Section 3.1)

Verified against Google Cloud Agent Platform & ADK 2.15.1 docs (2026-11-26).
Project: Kestrel Couriers Dispatch (`kestrel-paa-lab`).

## 1. Sessions vs Memory Bank vs RAG Engine

| Layer      | ADK / GCP Service           | Lifetime & Behavior        |
|------------|-----------------------------|----------------------------|
| Short-term | `VertexAiSessionService`    | One chat transcript+state  |
| (working)  | Agent Platform Sessions     | Default TTL: 365 days      |
| Long-term  | `VertexAiMemoryBankService` | Extracted, consolidated    |
| (user mem) | Agent Platform Memory Bank  | user facts across sessions |
|            |                             | Default memory TTL: NONE   |
| Static KB  | RAG Engine / Agent Search   | Static enterprise corpus   |
| (docs)     | (`VertexAiRagMemoryService`)| Indexed PDFs & policies    |

## 2. Retrieval Tools: PreloadMemoryTool vs LoadMemoryTool

| Criterion     | `PreloadMemoryTool`        | `LoadMemoryTool`           |
|---------------|----------------------------|----------------------------|
| Base Class    | `BaseTool` (not callable)  | `FunctionTool` (callable)  |
| Trigger       | Automatic BEFORE every LLM | Model decides when to call |
|               | (`process_llm_request`)    | `load_memory(query=...)`   |
| Query Source  | Current user turn text     | LLM-authored search query  |
| Context Cost  | Read + tokens EVERY turn   | Zero cost when skipped     |
| Risk Profile  | Higher token overhead      | Model may skip a key rule  |
| Best Use Case | Invariants: delivery rules,| Large optional history,    |
|               | allergies, compliance      | general FAQ + deep archive |

## 3. Scoping, Isolation & Governance

- Exact-match scope dict: max 5 key-value pairs, NO `*` wildcards, immutable
  after creation, order-independent (`{"app_name": ..., "user_id": ...}`).
- Tenant isolation: `cust-9999` retrieves 0 memories stored for `cust-4082`.
- IAM Conditions: CEL attribute `aiplatform.googleapis.com/memoryScope` with
  positive checks + `roles/aiplatform.memoryViewer`, `memoryEditor`,
  and `memoryUser`.
- Data residency & CMEK: regional or multi-regional (`us`, `eu`) instances +
  `gcp.resourceLocations` org policy. CMEK via `encryption_spec` is NOT
  allowed on `location="global"`, key cannot be changed later, and deployed
  Agent Runtime requires a single region for CMEK.
- Memory poisoning defense: Model Armor screening + adversarial red-teaming.

## 4. Expiry (TTL), Revisions, Erasure & Pricing

- Memories have NO default TTL; revisions default to 365 days
  (`memory_revision_default_ttl`), with 48-hour recovery after delete.
- Instance policy (`ttl_config`): `default_ttl` (all create/update/generate)
  or `granular_ttl` (`create_ttl`, `generate_created_ttl`,
  `generate_updated_ttl`). Per-memory `ttl` / `expire_time` on `create`.
- GDPR erasure: `memories.delete` (single ID) or `memories.purge(filter=...,
  force=True)` — `force=False` only stages and returns `purge_count`.
- Pricing (from 2026-09-01): Storage `$0.30/GiB-month` (with revisions),
  Reads `$0.085` / 3M ops, Writes `$0.085` / 1M ops + LLM/embedding SKUs.
- Quotas: 100 writes/min, 300 reads/min per region (or non-regional).

## 5. Four Named Section 3.1 Exam Traps

1. **Omitting `user_id` (or reusing a shared scope):** Putting only
   `{"app_name": "kestrel_dispatch"}` leaks Customer A's memories to
   Customer B during both retrieval and consolidation.
2. **Assuming memories auto-generate without a callback:** Passing
   `memory_service` to `Runner` does NOT write memories automatically; you
   must call `add_events_to_memory` / `add_session_to_memory` in a callback
   or explicitly after a session.
3. **Assuming Memory Bank has a 365-day default TTL:** Sessions default to
   365 days, and Memory *Revisions* default to 365 days, but Memory Bank
   *memories* have NO default TTL — set `ttl_config` for PII compliance.
4. **Running `memories.purge` without `force=True`:** Default `force=False`
   is a staging dry-run returning `purge_count` without deleting records.

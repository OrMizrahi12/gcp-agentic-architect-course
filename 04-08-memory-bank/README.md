# Lesson 4.8 — Memory Bank: Long-Term Memory Across Sessions

This folder contains the standalone `google-adk 2.15.1` and `google-cloud-agentplatform` Kestrel Couriers `Dispatch` Memory Bank lab, TTL & GDPR purge lifecycle manager, end-to-end cross-session demo (`PreloadMemoryTool` vs `LoadMemoryTool` + exact-match scope isolation), stdlib unit test suite, Exam Section `3.1` decision card, and zero-cost cleanup script for **Lesson 4.8: Memory Bank: long-term memory across sessions** in the *Google Cloud Certified Professional Agentic Architect* course.

All Agent Platform Memory Bank APIs (`managed_semantic_memory_config`, `ttl_config` default vs granular TTLs, custom topics + few-shot examples, `memories.create`, `memories.purge(force=False|True)`, exact-match immutable scopes, IAM Conditions on `memoryScope`, pricing, quotas) and `google-adk 2.15.1` interfaces (`VertexAiMemoryBankService`, `callback_context.add_events_to_memory`, `PreloadMemoryTool`, `LoadMemoryTool`) were verified against official Google Cloud and ADK documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_memory_bank/configure_memory_ttl.py`](kestrel_memory_bank/configure_memory_ttl.py) — Provisions a standalone Agent Platform Memory Bank instance in `us-central1` with explicit 30-day `default_ttl` (or `--granular` 7-day / 30-day TTLs), managed topics, and the custom `kestrel_delivery_access` extraction topic + few-shot example; writes a 7-day (`604800s`) operational incident memory via `memories.create`; and runs staged (`force=False`) vs live (`force=True`) GDPR erasure via `memories.purge`.
- [`kestrel_memory_bank/kestrel_memory_demo.py`](kestrel_memory_bank/kestrel_memory_demo.py) — End-to-end `google-adk 2.15.1` (`gemini-3.8-flash`) + `VertexAiMemoryBankService` demonstration covering:
  1. **Session 1 (`session1`):** Explicit `after_agent_callback` (`callback_context.add_events_to_memory` with `wait_for_completion=True`) extracting Maya Chen's delivery rules (`cust-4082`).
  2. **Consolidation (`consolidate`):** Updating alerts from SMS-only to email-only while keeping the side-gate drop-off rule intact (`UPDATED` consolidation + immutable revision).
  3. **Session 2 (`session2-compare`):** Fresh session IDs comparing deterministic `PreloadMemoryTool` (0 model tool calls) against model-decided `LoadMemoryTool` (1 `load_memory` call on delivery turn, 0 calls on general hub-hours FAQ turn).
  4. **Scope Isolation (`isolation`):** Querying as `cust-9999` and proving exact-match scope isolation (`Search Hits: 0`).
- [`kestrel_memory_bank/test_memory_bank_lab.py`](kestrel_memory_bank/test_memory_bank_lab.py) — 7 zero-dependency stdlib unit tests validating Python/shell syntax, scope constraints (max 5 keys, no `*` wildcards, order-independent equality, 0-leak tenant isolation), contradiction consolidation, `PreloadMemoryTool` vs `LoadMemoryTool` behavior, TTL duration formatting & configs, staged vs forced GDPR purge CLI, and `cleanup.sh --dry-run`.
- [`kestrel_memory_bank/memory-bank-decision-card.md`](kestrel_memory_bank/memory-bank-decision-card.md) — Exam Section `3.1` cheat sheet comparing Sessions vs Memory Bank vs RAG, `PreloadMemoryTool` vs `LoadMemoryTool`, scoping & IAM Conditions, TTL/revisions/GDPR purge/pricing/quotas, and four named Section `3.1` exam traps.
- [`kestrel_memory_bank/cleanup.sh`](kestrel_memory_bank/cleanup.sh) — Safe teardown script (`--dry-run` default, `--apply` to execute) that purges `cust-4082` test memories, deletes the temporary `reasoningEngines/{id}?force=true` instance (retrying on `FAILED_PRECONDITION` drain), cleans local receipts, and confirms `$0.00/hr` idle cost.

## Quick start (offline, `$0.00/hr`)

```bash
cd kestrel_memory_bank

# 1. Run all 7 stdlib unit tests (no API calls or cloud resources needed)
python3 -m unittest test_memory_bank_lab.py -v

# 2. Preview Memory Bank TTL, incident, and GDPR purge payloads offline
python3 configure_memory_ttl.py --action setup --dry-run
python3 configure_memory_ttl.py --action purge --user cust-4082 --dry-run

# 3. Preview all four cross-session demo steps offline
python3 kestrel_memory_demo.py --dry-run --step all

# 4. Preview cleanup
./cleanup.sh --dry-run
```

## Live Google Cloud / ADK runs (Python 3.11+, `google-adk==2.15.1`, `google-cloud-agentplatform>=2.10.0`)

Authenticate with Application Default Credentials (`gcloud auth application-default login`), enable `aiplatform.googleapis.com`, and export your Google Cloud project ID (`export GOOGLE_CLOUD_PROJECT="your-project-id"`).

```bash
cd kestrel_memory_bank

# 1. Provision standalone Memory Bank (us-central1, 30d default TTL, custom topic)
python3 configure_memory_ttl.py --action setup --json-out live-setup.json
source .memory_bank.env

# 2. Extract Session 1 preferences and consolidate SMS-only -> email-only
python3 kestrel_memory_demo.py --mode cloud --step session1 --json-out live-session1.json
python3 kestrel_memory_demo.py --mode cloud --step consolidate --json-out live-consolidate.json

# 3. Brand-new Session 2 (PreloadMemoryTool vs LoadMemoryTool) & cust-9999 isolation proof
python3 kestrel_memory_demo.py --mode cloud --step session2-compare --json-out live-session2-compare.json
python3 kestrel_memory_demo.py --mode cloud --step isolation --json-out live-isolation.json

# 4. Write 7-day incident memory and run staged -> forced GDPR erasure purge
python3 configure_memory_ttl.py --action incident --user cust-4082 --json-out live-incident.json
python3 configure_memory_ttl.py --action purge --user cust-4082 --json-out live-purge-stage.json
python3 configure_memory_ttl.py --action purge --user cust-4082 --force --json-out live-purge-apply.json

# 5. Tear down temporary Memory Bank back to $0.00/hr idle
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- **Offline tests & dry runs:** `$0.00/hr` (zero API calls, zero cloud resources).
- **Live cloud run:** Standard pay-per-use Agent Platform Memory Bank storage (`$0.30/GiB-month`), read/write operations (`$0.085` per 3M reads / 1M writes), and Gemini extraction/embedding tokens. Always run `./cleanup.sh --apply` when finished to purge test records and delete the temporary `reasoningEngines/{id}` instance back to `$0.00/hr` idle.

## Official documentation (verified 2026-11-26)

- **Agent Platform Memory Bank Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank
- **Set up Memory Bank (TTL, Custom Topics & Models):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/setup
- **Generate & Consolidate Memories:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/generate-memories
- **Fetch & Filter Memories:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/fetch-memories
- **Use Memory Bank with ADK:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/use-with-adk
- **Memory Bank API Quickstart (Scopes & `memories.purge`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/api-quickstart
- **Memory Revisions & 48-Hour Recovery:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/revisions
- **IAM Conditions on `memoryScope`:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank/iam-conditions
- **Agent Platform Pricing:** https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing
- **Agent Platform Quotas:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/agent-quotas
- **ADK Memory Services (`BaseMemoryService`):** https://adk.dev/sessions/memory/

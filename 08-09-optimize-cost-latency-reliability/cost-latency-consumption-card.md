# Exam Section 4.2 Card: Cost, Latency & Consumption (2026-11-26)

## 1. Six Model Consumption Options (Agent Platform)
Option                | Rate       | Endpoints      | Best Fit / Limit
----------------------+------------+----------------+-----------------------
Provisioned Thruput   | GSU commit | global, reg    | Steady SLA baseline;
(1wk/1m/3m/1yr -26%)  | fixed/hr   | (+10% non-glb) | spill peaks to PayGo
Priority PayGo (GA)   | 1.8x Std   | global, us, eu | Spiky critical; 10M/
                      | per-token  | (0 ramp-up)    | 50M TPM; ON_DEMAND_PRI
Standard PayGo (DSQ)  | 1.0x Std   | global (best), | Everyday variable;
                      | per-token  | reg (+10%)     | 30d org Usage Tiers
Flex PayGo (Preview)  | 0.5x (-50%)| global ONLY    | Sync 30m slow jobs;
                      | per-token  |                | 3.8F & earlier ONLY!
Deferred Tier (GA)    | 0.5x (-50%)| global ONLY    | Async multi-turn
(Interactions API)    | per-token  | (reg -> 400!)  | agents, 7d state, G4!
Batch Inference (GA)  | 0.5x (-50%)| global, reg    | Bulk <=200K reqs/job,
(GCS JSONL / BigQuery)| +cache 95% | (residency OK) | 24h run, NO SLA/expl.

Global vs Regional: Global = 1.0x base + worldwide pool (fewest 429s).
Non-global (us/eu/single-reg) = +10% inference; needed for residency/CMEK.

## 2. Four Optimization Levers (Kestrel Dispatch Numbers)
1) Context Caching (Prefix Rule: Static FIRST, Dynamic timestamp/ID LAST!)
   - Gemini 4 (Neon/Hydrogen/Argon): Implicit-only (in-mem + durable 24h),
     95% off read, $0 storage, 4,096 min tok (TTL control Jan 12, 2027).
   - Gemini 3.8 Flash: Implicit in-mem+durable (90%, 6,144 min) + Explicit
     (90%, 4,096 min, $1/1M tok-hr, 60m default TTL).
   - ADK 2.15.1: LlmAgent.static_instruction + ContextCacheConfig on App.
2) ADK Context Compaction (EventsCompactionConfig on App)
   - Token safety net (token_threshold + event_retention_size; runs
     pre-call & wins) + Sliding window (compaction_interval + overlap).
   - Attach LlmEventSummarizer(Gemini("gemini-3.5-flash-lite")) cheaply.
3) Model Tiering & Thinking Control
   - 80% 3.5-flash-lite (MINIMAL) / 15% 3.8-flash (LOW) / 5% 4-neon (HIGH):
     $3,000 -> $395/mo (-86.8%) & p95 5.4s -> 1.4s across 100K turns/mo.
   - Thinking tokens bill at OUTPUT rate (5x-8.3x input!).
   - thinking_budget -> HTTP 400 on G4! MINIMAL -> HTTP 400 on 3.8F & G4!
4) Scaling & Concurrency (Agent Runtime & Cloud Run)
   - Cold ~4.7s vs warm ~0.4s; async ADK container_concurrency 9 -> 36
     cuts 300-req burst max latency 60s -> 7s (too high risks OOM).
   - Dev/test: min_instances=0 ($0.00/hr idle) vs AR 4vCPU $274.48/mo.

## 3. Four Named Exam Section 4.2 Traps
- Trap 1: Buying Provisioned Throughput for bursty/offline batch instead
  of Batch (bulk/residency), Deferred (G4 async agents), or Flex (3.x).
- Trap 2: Putting timestamps or session IDs on line 1 of the system prompt
  (busts 90-95% prefix cache) OR trying Explicit caching on Gemini 4.
- Trap 3: Routing 100% of simple triage to a flagship HIGH-thinking model
  or sending deprecated thinking_budget to Gemini 4 (HTTP 400).
- Trap 4: Leaving min_instances >= 1 (or keep_alive_probe) warm in dev
  burning idle compute instead of min_instances=0 ($0.00/hr idle).

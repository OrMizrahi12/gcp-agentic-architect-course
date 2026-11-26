# Lesson 8.9 — Optimize Cost, Latency and Reliability

This folder contains the local Python `3.12+` / `google-adk==2.15.1` optimization workbench, live ADK `EventsCompactionConfig` + `ContextCacheConfig` App, unit test suite, cleanup script, and Exam Section `4.2` quick-reference card for **Lesson 8.9: Optimize cost, latency and reliability** in the *Google Cloud Certified Professional Agentic Architect* course.

All Gemini Enterprise Agent Platform rates, context caching tiers (Gemini 4 `95%` implicit-only in-memory + 24-hour durable vs Gemini 3.8 Flash implicit `6,144` / explicit `4,096` + `$1/1M tok-hr`), ADK `2.15.1` signatures (`LlmAgent.static_instruction`, `EventsCompactionConfig`, `ContextCacheConfig`, `LlmEventSummarizer`), `thinking_level` constraints (`thinking_budget` HTTP 400 on Gemini 4; `MINIMAL` unsupported on `gemini-3.8-flash` and Gemini 4), Agent Runtime `container_concurrency=36` benchmarks (`60s -> 7s`), global vs regional (`+10%`) endpoint rules, and all six Google Cloud model consumption options (`Provisioned Throughput`, `Priority PayGo`, `Standard PayGo / DSQ`, `Flex PayGo`, `Deferred Tier`, `Batch Inference`) were verified live against official documentation on **November 26, 2026**.

## Files in this kit

- [`adk_compaction_cache_app.py`](adk_compaction_cache_app.py) — Live `google-adk==2.15.1` `App` wiring `EventsCompactionConfig` (`token_threshold=8000`, `event_retention_size=4`, `compaction_interval=4`, `overlap_size=1`, `LlmEventSummarizer(Gemini("gemini-3.5-flash-lite"))`), `ContextCacheConfig` (`min_tokens=4096`, `ttl_seconds=1800`, `cache_intervals=10`, `timeout=10000ms`), immutable `static_instruction` prefix ordering, and three tiered sub-agents (`gemini-3.5-flash-lite` `MINIMAL`, `gemini-3.8-flash` `LOW`, `gemini-4-neon` `HIGH`).
- [`optimize_workbench.py`](optimize_workbench.py) — Stdlib Python CLI (`--step scoreboard | cache | compact | tier | scale | consumption | all`) modeling Kestrel Dispatch's prefix cache audit (`-85.5%` / `-90.2%`), 20-turn compaction curve (`160,500 -> 79,500` tokens, `-50.5%`), 100K-turn 80/15/5 tiering (`$3,000 -> $394.75/mo`, `-86.8%`, p95 `5.4s -> 1.4s`), scaling & concurrency math (`$0.00/mo` dev vs `$274.48/mo` AR 4-vCPU default; `concurrency 9 -> 36` cuts `60s -> 7s`; `+10%` regional), and all six live consumption verdicts.
- [`cost-latency-consumption-card.md`](cost-latency-consumption-card.md) — Concise Exam Guide Section `4.2` quick-reference card covering all six consumption options, all four optimization levers, and all four named exam traps.
- [`test_optimize_lab.py`](test_optimize_lab.py) — 7 unit tests verifying live ADK `2.15.1` `App` / `EventsCompactionConfig` / `ContextCacheConfig` instantiation, prefix cache detection & savings, `> 40%` compaction savings, `> 50%` tiering savings, scaling & endpoint math, all six consumption verdicts (including Gemini 4 Flex and regional Deferred fallbacks), `cleanup.sh` syntax, and `<= 76`-column width hygiene.
- [`cleanup.sh`](cleanup.sh) — Idempotent local cleanup script (`--dry-run` / `--apply`) verifying zero provisioned cloud resources and `$0.00/hr` idle cost.

## Quick start (local, `$0.00/hr`)

```bash
# 1. Inspect the live ADK 2.15.1 App (EventsCompactionConfig + ContextCacheConfig + tiered sub-agents)
uv run --with "google-adk==2.15.1" python adk_compaction_cache_app.py --inspect

# 2. Run each optimization lever step by step (or --step all)
python3 optimize_workbench.py --step cache
python3 optimize_workbench.py --step compact
python3 optimize_workbench.py --step tier
python3 optimize_workbench.py --step scale
python3 optimize_workbench.py --step consumption
python3 optimize_workbench.py --step scoreboard

# 3. Review the Exam Section 4.2 quick-reference card
cat cost-latency-consumption-card.md

# 4. Run all 7 unit tests under live google-adk==2.15.1 (or stdlib unittest)
uv run --with "google-adk==2.15.1" --with pytest pytest -v test_optimize_lab.py
python3 -m unittest -v test_optimize_lab.py

# 5. Verify $0.00/hr local cleanup
./cleanup.sh --dry-run
./cleanup.sh --apply
```

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (runs locally with Python `3.12+` and optional `uv run --with "google-adk==2.15.1"`; zero cloud resources provisioned, `0` GSUs reserved, `min_instances=0`).
- Run `./cleanup.sh --apply` to remove local `__pycache__` and `.pytest_cache` directories.

## Official documentation (verified 2026-11-26)

- **Gemini Enterprise Agent Platform — Consumption Options:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/deploy/consumption-options
- **Gemini Enterprise Agent Platform — Provisioned Throughput:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/provisioned-throughput
- **Gemini Enterprise Agent Platform — Priority PayGo:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/priority-paygo
- **Gemini Enterprise Agent Platform — Standard PayGo (formerly DSQ):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/standard-paygo
- **Gemini Enterprise Agent Platform — Flex PayGo:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/flex-paygo
- **Gemini Enterprise Agent Platform — Deferred Tier:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/deferred-tier
- **Gemini Enterprise Agent Platform — Batch Inference:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/batch-inference
- **Gemini Enterprise Agent Platform — Context Caching Overview:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/context-cache/context-cache-overview
- **Gemini Enterprise Agent Platform — Thinking (`thinking_level`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/thinking
- **Gemini Enterprise Agent Platform — Optimize and Scale Runtime:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/optimize-and-scale
- **Gemini Enterprise Agent Platform — Locations (Global vs Regional):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/locations
- **Model Garden Pricing:** https://cloud.google.com/model-garden/pricing
- **Agent Development Kit (ADK) — Context Compaction:** https://adk.dev/context/compaction/
- **Agent Development Kit (ADK) — Context Caching:** https://adk.dev/context/caching/

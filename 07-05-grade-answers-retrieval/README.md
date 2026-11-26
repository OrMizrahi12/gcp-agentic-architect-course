# Lesson 7.5 — Grade Answers and Retrieval Against a Golden Dataset

This folder contains the local Python `3.12+` stdlib RAG evaluation and 2×2 failure localization lab for Kestrel Couriers' `Dispatch` policy desk, unit tests, safe cleanup script, and Exam Section `4.1` diagnosis card for **Lesson 7.5: Grade answers and retrieval against a golden dataset** in the *Google Cloud Certified Professional Agentic Architect* course.

All Agent Search search-quality evaluation metrics (`docRecall`, `docPrecision`, `docNdcg`, `pageRecall`), Agent Search `CheckGrounding` API parameters (`google.cloud.discoveryengine_v1`, `<500 ms`, up to `200` facts of `10k` chars, `citation_threshold=0.6`, `enable_claim_level_score=True`), Gemini Enterprise Agent Platform managed rubric metrics (`RubricMetric.GROUNDING` / `grounding_v2`, `HALLUCINATION` / `hallucination_v2`, `FINAL_RESPONSE_MATCH` / `final_response_match_v3`), and ADK evaluation criteria (`hallucinations_v1`, `final_response_match_v2`) were verified live against official public documentation on **November 26, 2026**.

## Files in this kit

- [`kestrel_rag_eval/kestrel_rag_golden.jsonl`](kestrel_rag_eval/kestrel_rag_golden.jsonl) — 8 Kestrel Couriers Dispatch RAG policy cases spanning all four quadrants of the 2×2 RAG Failure Localization Matrix (`3 SHIP`, `2 RETRIEVAL_FIX`, `2 GENERATION_FIX`, `1 PARAMETRIC_LEAK`), pairing each query with `golden_chunk_ids`, `golden_answer`, ranked top-3 `retrieved_chunks`, and `model_answer`.
- [`kestrel_rag_eval/rag_diagnostics_runner.py`](kestrel_rag_eval/rag_diagnostics_runner.py) — Python 3.12+ CLI (`--step retrieval | groundedness | diagnose | all`, `--mode offline | live`):
  - `retrieval`: scores deterministic `Recall@K`, `Precision@K`, `MRR`, and `NDCG@K` at `$0` LLM judge cost (dataset means: `R@3 0.625`, `P@3 0.250`, `MRR 0.500`, `NDCG 0.523`).
  - `groundedness`: measures claim-level faithfulness against retrieved chunks separately from final-answer correctness (`Mean Groundedness: 0.625` vs `Mean Final-Answer Correctness: 0.500`), exposing `rag_04`/`rag_05` (`GND 1.00 / CORR 0.00`) and `rag_08` (`GND 0.00 / CORR 1.00`).
  - `diagnose`: maps every case onto the 2×2 RAG Failure Localization Matrix (`SHIP=3`, `RETRIEVAL_FIX=2`, `GENERATION_FIX=2`, `PARAMETRIC_LEAK=1`) and demonstrates the `4/8` vs `3/8` correctness-only trap.
  - Optional `--mode live` integrates `google.cloud.discoveryengine_v1.GroundedGenerationServiceClient.check_grounding` and Gen AI Evaluation Service `FINAL_RESPONSE_MATCH`.
- [`kestrel_rag_eval/test_rag_eval_lab.py`](kestrel_rag_eval/test_rag_eval_lab.py) — 11 stdlib `unittest` checks verifying exact IR math (`Rank #1`, `Rank #2`, multi-gold `Ranks #1 & #3`, `MISS`), all four Kestrel quadrants, `PARAMETRIC_LEAK` signature, wrong-chunk faithful & abstention classification, 76-column CLI and exam card width, syntax checks, and hygiene.
- [`kestrel_rag_eval/rag-failure-diagnosis-card.md`](kestrel_rag_eval/rag-failure-diagnosis-card.md) — Exam Section `4.1` study card summarizing the three separate RAG dimensions, Google Cloud evaluation surfaces, the 2×2 RAG Failure Localization Matrix, and four named Section `4.1` exam traps.
- [`kestrel_rag_eval/cleanup.sh`](kestrel_rag_eval/cleanup.sh) — Safe local cache cleanup script (`--dry-run` preview and default execute mode; confirms zero cloud resources provisioned and `$0.00/hr` ongoing idle cost).

## Quick start (local, `$0.00/hr` idle)

```bash
cd kestrel_rag_eval

# 1. Inspect the first two golden RAG records
head -n 2 kestrel_rag_golden.jsonl | python3 -c "import sys,json; [print(c['case_id'], '| gold:', c['golden_chunk_ids'], '| top3:', [x['chunk_id'] for x in c['retrieved_chunks']]) for c in map(json.loads, sys.stdin)]"

# 2. Step 1 — Deterministic retrieval quality ($0 LLM judge cost)
python3 rag_diagnostics_runner.py --step retrieval

# 3. Step 2 — Claim-level groundedness vs final-answer correctness
python3 rag_diagnostics_runner.py --step groundedness

# 4. Step 3 — Full 2x2 RAG failure localization matrix (4/8 vs 3/8 trap)
python3 rag_diagnostics_runner.py --step diagnose

# 5. Run all 11 stdlib unit tests
python3 test_rag_eval_lab.py

# 6. Preview and run clean local cache cleanup
./cleanup.sh --dry-run
./cleanup.sh
```

To test live Google Cloud grounding calls against your own project, install `google-cloud-discoveryengine`, authenticate with Application Default Credentials, set `GOOGLE_CLOUD_PROJECT`, and run `python3 rag_diagnostics_runner.py --step diagnose --mode live`.

## Cost & cleanup

- **Local execution cost:** `$0.00/hr` (100% Python 3.12+ standard library offline lab; zero Google Cloud resources provisioned).
- **Cleanup:** Run `./cleanup.sh --dry-run` to preview or `./cleanup.sh` to remove local `__pycache__` / `.pytest_cache` directories and verify `$0.00/hr` idle cost.

## Official documentation (verified 2026-11-26)

- **Agent Search — Evaluate Search Quality:** https://docs.cloud.google.com/generative-ai-app-builder/docs/evaluate-search-quality
- **Agent Search — Check Grounding with RAG (`CheckGrounding` API):** https://docs.cloud.google.com/generative-ai-app-builder/docs/check-grounding
- **Gemini Enterprise Agent Platform — Rubric-Based Metrics (`GROUNDING`, `HALLUCINATION`, `FINAL_RESPONSE_MATCH`):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/rubric-metric-details
- **Gemini Enterprise Agent Platform — Metric Prompt Templates:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/metrics-templates
- **Gemini Enterprise Agent Platform — Define Your Evaluation Metrics:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/determine-eval
- **Gemini Enterprise Agent Platform — Prepare Your Evaluation Dataset:** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/evaluation-dataset
- **ADK Evaluation Criteria (`hallucinations_v1`, `final_response_match_v2`):** https://adk.dev/evaluate/criteria/

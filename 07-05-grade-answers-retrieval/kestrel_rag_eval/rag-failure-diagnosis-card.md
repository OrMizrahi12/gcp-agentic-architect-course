# Exam Section 4.1 Card — RAG Retrieval & Groundedness Evaluation

## 1. Three Separate RAG Dimensions (Never Collapse Into One Score)
1. RETRIEVAL QUALITY (Deterministic IR vs golden chunk IDs — $0 LLM):
   - Recall@K    : Did golden evidence enter top-K? (Critical gate!)
   - Precision@K : Fraction of top-K chunks relevant (noise check).
   - MRR / NDCG  : How close to Rank #1 evidence landed (reranker lift).
   - Agent Search: `docRecall`, `docPrecision`, `docNdcg`, `pageRecall`.
2. GENERATION GROUNDEDNESS / FAITHFULNESS (vs retrieved chunks):
   - `CheckGrounding` (`discoveryengine_v1`): `<500ms`, <=200 facts (10k),
     `citation_threshold=0.6`, strict whole-claim entailment (offline/live).
   - Eval Service `GROUNDING` (`grounding_v2`, 1 call): any unsupported or
     contradictory sentence drops score to `0`; `HALLUCINATION` (`v2`) &
     ADK `hallucinations_v1` check claims over tool outputs.
3. FINAL-ANSWER CORRECTNESS (vs golden reference answer):
   - `FINAL_RESPONSE_MATCH` (`v3`, 1/0) & ADK `final_response_match_v2`.

## 2. The 2x2 RAG Failure Localization Matrix
| Recall | Ground | Correct | Diagnosis       | Exact Engineering Fix    |
|---|---|---|---|---|
| HIGH   | HIGH   | HIGH    | SHIP            | Healthy RAG -> CI gate   |
| LOW    | HIGH   | LOW     | RETRIEVAL_FIX   | Chunk/hybrid/RRF/rerank  |
| HIGH   | LOW    | LOW     | GENERATION_FIX  | Prompt/Prec@K/guardrail  |
| LOW    | LOW    | HIGH    | PARAMETRIC_LEAK | Retriever + grounding!   |

## 3. Four Named Exam Section 4.1 Traps
1. Prompt-Tweaking a Missing Chunk:
   When Recall@K = 0, no prompt edit can invent missing policy evidence.
   Fix chunking, embeddings, hybrid search + RRF, top-K, or reranking.
2. Lucky Parametric Hallucination (`PARAMETRIC_LEAK`):
   Correctness = 1 with Recall@K = 0 and Groundedness = 0 means the model
   guessed from pretraining memory — hiding a broken retriever until policy
   changes break production silently.
3. High Groundedness != Correct Answer:
   Faithfully citing the wrong retrieved chunk (or honestly abstaining)
   scores Groundedness = 1.0 yet Correctness = 0.0 -> RETRIEVAL_FIX.
4. Precision@K vs Recall@K Confusion:
   Recall@K checks whether golden chunks arrived; Precision@K measures
   distractor noise that tricks generation into wrong-chunk conflation.

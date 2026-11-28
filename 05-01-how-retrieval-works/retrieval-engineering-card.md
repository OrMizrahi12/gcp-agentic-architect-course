# Exam Section 3.2 Cheat Sheet: Retrieval Engineering (L5.1)

Verified against official Google Cloud docs: 2026-11-26.

## 1. Chunking & Overlap Trade-Offs
- Too small (<200 ch): slices clauses & negations ("does NOT apply") apart.
- Too large (>1500 tok): dilutes vector meaning & wastes LLM context budget.
- Overlap (10-25%): prevents boundary loss across rules and exceptions.
- Strategies: Fixed-size < Heading/Recursive < Document AI Layout Parser.
- RAG Engine defaults: chunk_size=1,024 tokens, chunk_overlap=256 tokens.

## 2. Active GA Google Cloud Embedding Models (2026-11-26)
Model                          Dims      Max Tok  Notes / Online Price
-----------------------------  --------  -------  -------------------------
gemini-embedding-001           up 3072   2,048    MRL; manual L2 if <3072d;
                                                  $0.00015 / 1K tok
gemini-embedding-2 (GA Apr 26) up 3072   8,192    Multimodal; auto-L2 MRL;
                                                  $0.20 / 1M text tok
text-embedding-005             up 768    2,048    English & code;
                                                  $0.000025 / 1K chars
text-multilingual-embedding-002 up 768   2,048    Multilingual;
                                                  $0.000025 / 1K chars
multimodalembedding@001        1408/512  short    Text+Image+Video legacy

Asymmetric task_type (CRITICAL for RAG):
- Corpus chunks: RETRIEVAL_DOCUMENT (+ optional title field)
- User queries : RETRIEVAL_QUERY (or QUESTION_ANSWERING / FACT_VERIFICATION)
- Code search  : CODE_RETRIEVAL_QUERY against RETRIEVAL_DOCUMENT code blocks
- NEVER use SEMANTIC_SIMILARITY for RAG (symmetric STS scoring only!).

## 3. Distance / Similarity Measures
- Cosine similarity : Angle only; invariant to vector length (magnitude).
- Dot product       : Faster in ANN; diverges if vectors aren't unit-norm!
- Euclidean (L2)    : Sensitive to length; L2^2 = 2*(1 - cos) on unit vecs.
- Unit-L2 rule      : On ||v||_2 = 1 vectors, Cosine == Dot == L2 ranking!
- Vector Search tip : Prefer DOT_PRODUCT_DISTANCE + UNIT_L2_NORM over COSINE
  (faster hardware-optimized ANN with identical mathematical ranking).

## 4. Two-Stage Retrieval & Cross-Encoder Reranking
- Stage 1 (Bi-encoder + ANN): Fast O(log N) over millions -> Top-K (K=20).
- Stage 2 (Cross-encoder)   : Joint cross-attention over (query, chunk).
- API    : Discovery Engine Ranking API (discoveryengine.googleapis.com)
- Client : discoveryengine_v1.RankServiceClient (stateless; no indexing!)
- Config : projects/{p}/locations/global/rankingConfigs/
           default_ranking_config
- Models : semantic-ranker-default@latest (-> -005, 1024 tok, GA Sep 2026)
           semantic-ranker-fast@latest    (-> -005, 1024 tok, lower latency)
- Limits : Max 1,000 records/call; 1,024 tokens/record (004/005).
- Speed  : <100 ms (vs LLM reranker 1-2 s + LLM token pricing).
- Price  : $1.00 / 1,000 queries (<=100 docs/query; +1 query per 100 docs);
           Agent Retrieval VertexRanker includes 80,000 free units / 30d.

## 5. Four Named Section 3.2 Exam Traps
1. Switching embedding models without re-indexing the entire corpus:
   text-embedding-005 and gemini-embedding-001 vectors are incompatible.
2. Using Dot Product or L2 on unnormalized truncated MRL vectors:
   gemini-embedding-001 at <3072d is NOT unit-norm; always L2-normalize.
3. Omitting asymmetric task_type (or picking SEMANTIC_SIMILARITY for RAG):
   questions & answers differ semantically; pair DOCUMENT with QUERY.
4. Running a cross-encoder directly over the full corpus:
   O(N) cost & 1,000-record cap; ALWAYS fetch Top-K via ANN, then rerank.

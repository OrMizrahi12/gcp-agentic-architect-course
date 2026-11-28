# RAG Engine Architecture & Exam Card (Section 3.2)

## 1. Deployment Modes & Regions (Verified 2026-11-26)
- Regions allowlisted for new projects: us-central1, us-east1,
  us-east4, europe-west1 (exception: Serverless mode open in us-central1).
- Open GA regions (no allowlist): europe-west3, europe-west4.
- Open Preview regions (no allowlist): us-west1, us-east5, us-south1, etc.

| Mode        | Backend / Isolation      | CMEK | Scaling & Cost           |
|-------------|--------------------------|------|--------------------------|
| Serverless  | Preview (us-central1)    | No   | Free orchestration;      |
|             | Shared; VS 2.0 default   |      | pay vector DB directly   |
| Spanner     | Default; GA in GA regs   | Yes  | Basic: 100 PUs (~$0.12/h)|
| (RagManaged)| Physical tenant Spanner  |      | Scaled: 1-10 nodes       |
|             | Unprovisioned = delete   |      | ($1.23-$12.30/h US Ent.) |

Mode isolation: switching Serverless <-> Spanner does NOT move or delete
data; APIs see only corpora created under the currently active mode.

## 2. Vector Database Choices Inside RAG Engine
| Vector DB                  | Stage   | Search / Metrics      | Pick When |
|----------------------------|---------|-----------------------|-----------|
| RagManagedDb (Spanner)     | GA      | KNN (<10k), ANN (>10k)| Zero ops, |
|                            |         | cosine; CMEK enabled  | CMEK req. |
| RagManagedVertexVectorSrch | Preview | KNN (<=100k chunks),  | Serverless|
| (Vector Search 2.0 Coll.)  | us-cnt1 | optional COSINE Index | visibility|
| VertexVectorSearch (1.0)   | GA      | ANN; cosine, dot      | BYO ScaNN,|
|                            |         | (manage index/endpt)  | VPC/PSC   |
| Feature Store              | Preview | ANN; cos/dot/L2sq     | BigQuery  |
|                            |         | (manual online sync)  | ML tables |
| Pinecone                   | GA      | ANN; cos/eucl/dot     | Existing  |
|                            |         | (multi-cloud SaaS)    | Pinecone  |
| Weaviate                   | Preview | ANN + Hybrid search   | Existing /|
|                            |         | (5 distance metrics)  | hybrid OSS|

## 3. Parsing, Chunking, Retrieval & Reranking
- Sources: upload_file (<=25 MB sync); import_files from GCS, Google Drive
  (share w/ RAG Service Agent), Slack, Jira, SharePoint (Secret Manager).
- Parsers: Default (free; 50 MB PDF/DOCX, 10 MB MD/TXT) | Layout Parser
  (Document AI tables/lists/headings; <=20 MB, <=500p) | LLM Parser
  (Gemini multimodal PDFs/charts/images; billed in tokens).
- Chunking: default 1024 tokens / 256 overlap; Kestrel lab uses 128 / 25.
- Embedding model is IMMUTABLE per corpus (default text-embedding-005).
- Filter (mutually exclusive): vector_distance_threshold (LOWER = closer,
  cosine distance < T) vs vector_similarity_threshold (HIGHER = closer,
  similarity > T); cosine_distance = 1.0 - cosine_similarity.
- Rerankers: RankService (semantic-ranker-default@latest, <100 ms, needs
  Discovery Engine API) vs LlmRanker (Gemini only, 1-2 s, token pricing).
- Quotas: 60 RPM data mgmt, 600 RPM retrieve, 3 concurrent imports,
  max 10,000 files per import. Security: VPC-SC + CMEK (no Data Res/AXT).
- Billing: default parse/chunk free; US Spanner $1.23/node-hr
  (Basic ~$0.12/h, Scaled $1.23-$12.30/h); embeddings/ranker per use.

## 4. ADK Integration (google-adk 2.15.1)
- VertexAiRagRetrieval(BaseRetrievalTool) injects Gemini's built-in
  Retrieval(vertex_rag_store=...) tool on Gemini models.
- Single-tool-per-agent limit: CANNOT mix with custom tools on one Gemini
  agent! Fix: isolate in a specialist Agent wrapped via AgentTool(), OR
  call client.rag.retrieve_contexts() in a custom FunctionTool (also
  unlocks RankService reranking inside a multi-tool agent).

## 5. Four Named Section 3.2 Exam Traps
1. Deleting corpora without unprovisioning Spanner: RagManagedDb Basic
   (100 PUs) or Scaled (1-10 nodes) keeps billing until set Unprovisioned.
2. Reversing vector_distance_threshold vs vector_similarity_threshold:
   distance 0.80 accepts weak 0.20 similarity chunks (lower = stricter!).
3. Ignoring the new-project regional allowlist or ADK single-tool limit:
   us-central1/us-east1/us-east4/europe-west1 need allowlist (except
   Serverless in us-central1); wrap VertexAiRagRetrieval in AgentTool.
4. Assuming CMEK in Serverless or hybrid search on VS 2.0 RAG corpora:
   Serverless lacks CMEK; VS 2.0 RAG collections lack sparse vectors and
   fail past 100,000 chunks without a COSINE_DISTANCE Index.

# Multimodal Ingestion Decision Matrix (Lesson 2.9 Exam Reference)

*Facts verified against official Google Cloud documentation on **2026-11-25**.*

---

## 1. Agent Search Document Parsers (Quick Comparison)

```text
Parser        | Formats      | Extracts               | List Cost
--------------+--------------+------------------------+------------------
Digital (def) | PDF/HTML/DOC | Digital text only      | $0 (free)
OCR for PDFs  | PDF <=500 pp | Flat scanned text      | $1.50 / 1k pp
Layout Parser | PDF/DOC/XLS  | OCR+tables+imgs+heads  | $10.00 / 1k pp

Layout Add-Ons & Immutable Rules (Max 200 MB/file, 100k files/import):
- Document Chunking: IMMUTABLE after creation; required by Layout Parser
- Layout Chunking  : 100-500 tokens (def 500) + includeAncestorHeadings
- Table Annotation : GA -- searchable description + table in chunk
- Image Annotation : GA -- searchable description + image (PNG/JPG/etc.)
- Gemini Enhance   : Public Preview -- high-accuracy PDF table order
- Parser Edits     : Processing config edits apply ONLY to NEW imports!
- Format Overrides : Keep Digital ($0) default; override PDF -> Layout
```

Console path: **Gemini Enterprise** (**AI Applications**) -> **Data stores** -> **Create data store** -> **Cloud Storage** -> **Unstructured documents** -> **Document processing options**.
OCR Parser first 1,000 pp/mo free, then `$1.50 / 1,000` pages (up to 5M); `useNativeText: true` merges native PDF text. Layout Parser (`layoutParsingConfig`) supports PDF, HTML, DOCX, PPTX, XLSX, XLSM at `$10.00 / 1,000` pages (includes initial chunking); Image Annotation supports BMP, GIF, JPEG, PNG, TIFF.

---

## 2. Gemini Native Multimodal Ingestion (Images, Audio, Video, PDFs)

Agent Search unstructured data stores **do not** index raw audio or video files. Use **Gemini** natively on Gemini Enterprise Agent Platform (`google-genai` SDK or an ADK tool) with `Part.from_uri("gs://...", mime_type=...)` or `Part.from_bytes(...)`.

| Modality | Verified MIME Types (Gemini 3.8 / 3.7 / 3.5 Flash) | Limits per Prompt | Size Limits | Tokenization Notes |
|---|---|---|---|---|
| **Images** | `image/png`, `image/jpeg`, `image/webp`, `image/heic`, `image/heif` | Up to **3,000** (shared with PDFs) | **256 MB** inline · **2 GiB − 500 KiB** GCS · **15 MiB** public URL | Default **1,120 tokens** (tunable via `media_resolution`) |
| **Audio** | `audio/wav`, `audio/mp3`, `audio/mpeg`, `audio/flac`, `audio/ogg`, `audio/x-aac`, `audio/m4a`, `audio/mp4`, `audio/pcm`, `audio/webm` | Up to **~8.4 hours** (or 1M tokens), up to **1,000 files** | Same (**256 MB** inline / **~2 GiB** GCS / **15 MiB** URL) | Native transcription, summarization, and translation in one pass |
| **Video** | `video/mp4`, `video/quicktime`, `video/webm`, `video/mpeg`, `video/mpg`, `video/wmv`, `video/x-flv`, `video/3gpp` | **~45 min** with audio (**~1 hr** without), up to **10 videos** | Same (**256 MB** inline / **~2 GiB** GCS / **15 MiB** URL) | Default **1 FPS** (**70 tokens/frame**; `HIGH` = 280 tokens/frame) |
| **PDFs (direct)** | `application/pdf`, `text/plain` | Up to **3,000 PDFs** (shared with images), **3,000 pages/file** | Same (**256 MB** inline / **~2 GiB** GCS / **15 MiB** URL) | `LOW` 280 / `MEDIUM` 560 (default) / `HIGH` 1,120 tokens/page |

*Note: Cloud Storage objects passed via `file_uri` must be in the same project or publicly readable, and `mime_type` is required.*

---

## 3. Exam Decision Trade-Offs & Traps (Section 1.2)

```text
[1] 10,000 scanned PDFs with tables & embedded photos:
    RIGHT: Agent Search + Chunking + Layout Parser (Table & Image Annot)
    TRAP : Default Digital Parser (drops scans/tables) or raw prompt
[2] Cost-sensitive flat scanned PDFs (<500 pp, prose only, no tables):
    RIGHT: Agent Search + OCR Parser for PDFs ($1.50/1k vs $10/1k)
    TRAP : Paying for Layout Parser on prose scans, or Digital Parser
[3] Triage voice notes + unboxing videos + photos into structured JSON:
    RIGHT: Native Gemini multimodal via Part.from_uri("gs://...") in ADK
    TRAP : Chaining Speech-to-Text + Translation + Vision + FFmpeg glue
[4] Adding chunking / Layout Parser to an EXISTING non-chunked store:
    RIGHT: Create a NEW data store with chunking + Layout & re-import
    TRAP : Trying to toggle chunking (blocked) or expecting re-parse
```

---

## 4. Verified Lab Cost & Cleanup Routine

- **Lab cost estimate (checked 2026-11-25):**
  - Layout Parser: **$10.00 / 1,000 pages** → 2-page `kestrel_claim_KSL-2088.pdf` ≈ **$0.02**.
  - Agent Search: **10,000 free trial queries/mo** + **10 GiB free index storage/mo** (`$0.006849 / GiB-hr` above free tier).
  - Gemini 3.8 Flash (`global`): **$0.75 / 1M input** & **$3.75 / 1M output** through Dec 31, 2026 (**$1.50 / $7.50** starting Jan 1, 2027) → one multimodal triage call < **$0.01**.
- **Cleanup commands after lab:**
  1. Delete the `kestrel-claims-layout` data store in **Gemini Enterprise (AI Applications) -> Data stores** (or via the Discovery Engine REST API shown by `cleanup.sh`).
  2. Delete the temporary Cloud Storage folder:
     ```bash
     gcloud storage rm --recursive "gs://${BUCKET}/kestrel-multimodal/"
     ```
  3. Confirm zero idle paid resources remain:
     ```bash
     bash cleanup.sh --dry-run
     ```

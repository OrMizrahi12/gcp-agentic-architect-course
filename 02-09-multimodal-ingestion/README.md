# Lesson 2.9 — Multimodal ingestion: documents, images, audio and video

This folder contains the standalone lab kit for **Lesson 2.9: Multimodal ingestion: documents, images, audio and video** in the *Google Cloud Certified Professional Agentic Architect* course (**Exam Section 1.2**).

Using **Kestrel Couriers'** escalated damage claim for parcel **`KSL-2088`** (`$125.00` ceramic mug set, above Kestrel's `$50.00` self-service refund cap), this kit lets you generate a zero-copyright multimodal evidence packet locally, inspect the exact **Agent Search** Layout Parser vs. OCR Parser configurations, validate single-call **native Gemini multimodal ingestion** (`gemini-3.8-flash` on `location="global"`), run offline unit tests (`$0.00/hr`), and optionally execute the live Google Cloud steps and tear down cleanly:

1. **Synthetic Multimodal Evidence Generator (`generate_samples.py`):** Builds all five `KSL-2088` evidence files locally with zero copyrighted assets or personal data:
   - `kestrel_parcel_KSL-2088.png` — 1280×720 parcel damage inspection photo
   - `kestrel_claim_KSL-2088.pdf` — valid 2-page PDF 1.4 with a multi-column valuation table (Page 1) and embedded JPEG parcel photo (Page 2)
   - `kestrel_claim_KSL-2088_scanned.pdf` — rasterized image-only PDF (no text layer)
   - `kestrel_voicenote_KSL-2088.wav` — customer voice note (`espeak-ng`/`espeak` spoken audio, or clean 16 kHz stdlib tone fallback)
   - `kestrel_unboxing_KSL-2088.mp4` — 6-second 720p H.264/AAC unboxing clip (when `ffmpeg` is on `PATH`)
2. **Agent Search Document Parser & Chunking Configs (`layout_datastore_config.json`, `ocr_parser_config.json`):** Discovery Engine `v1` schemas contrasting the **Layout Parser** (`layoutBasedChunkingConfig`: `chunkSize: 500` in the `100–500` range, `includeAncestorHeadings: true`, locked at creation time; `enableTableAnnotation: true`; `enableImageAnnotation: true`; `txt` override to free `digitalParsingConfig`) against the lower-cost **OCR Parser for PDFs** (`ocrParsingConfig.useNativeText: true`, `500`-page cap, `$1.50 / 1,000` pages after 1,000 free pages/mo).
3. **Single-Call Native Gemini Multimodal Triage (`multimodal_triage.py`):** Passes the parcel photo (`image/png`), customer voice note (`audio/wav`), and unboxing clip (`video/mp4`) in **one** `generate_content` call to **`gemini-3.8-flash`** on **`location="global"`** via `types.Part.from_uri` (Cloud Storage up to `2 GiB − 500 KiB`) or `types.Part.from_bytes` (inline up to `256 MB`), enforces strict Pydantic JSON (`ParcelDamageReport`), and exposes `build_adk_triage_agent` to wrap `inspect_damage_evidence` as an ADK agent tool.
4. **Exam Decision Matrix & Clean Teardown (`parser-decision-matrix.md`, `cleanup.sh`):** One-page Section `1.2` quick-reference card comparing Digital vs. OCR vs. Layout Parser, Gemini modality limits, the two classic exam traps, verified lab costs, and `$0.00/hr` cleanup commands.

All Agent Search parser specs, Gemini multimodal limits, and pricing figures were verified against official Google Cloud documentation on **November 25, 2026**.

## Files in this kit

- [`generate_samples.py`](generate_samples.py) — Local synthetic generator producing all five `KSL-2088` evidence files (rich 2-page PDF, scanned PDF, parcel PNG, WAV voice note, and 6-second MP4 unboxing clip).
- [`multimodal_triage.py`](multimodal_triage.py) — Single-call native Gemini multimodal triage script (`gemini-3.8-flash` on `global`, `Part.from_uri` / `Part.from_bytes`, `ParcelDamageReport`, `--dry-run`, and `build_adk_triage_agent`).
- [`layout_datastore_config.json`](layout_datastore_config.json) — Discovery Engine `v1` DataStore config for `kestrel-claims-layout` with creation-locked `layoutBasedChunkingConfig` (`500` tokens + `includeAncestorHeadings`), `layoutParsingConfig` (`enableTableAnnotation`, `enableImageAnnotation`), and `.txt` Digital Parser override.
- [`ocr_parser_config.json`](ocr_parser_config.json) — Companion Discovery Engine `v1` config for cost-sensitive scanned prose PDFs (`ocrParsingConfig`, `useNativeText: true`, `500`-page cap).
- [`parser-decision-matrix.md`](parser-decision-matrix.md) — One-page Exam Section `1.2` quick-reference card (parsers, modality limits, traps, pricing, and cleanup).
- [`test_multimodal_ingestion.py`](test_multimodal_ingestion.py) — Offline unit test suite (`unittest` + `pytest`) verifying JSON schemas, `gemini-3.8-flash` `global` guard, `--dry-run` manifests, sample packet generation, cleanup syntax, and kit hygiene.
- [`cleanup.sh`](cleanup.sh) — Safe local sample/cache teardown helper (`--dry-run` default; `--apply` clears local `samples/`, `__pycache__`, and `.pytest_cache`) plus optional Discovery Engine & Cloud Storage teardown commands confirming `$0.00/hr` idle cost.

## Quick start (100% offline, `$0.00/hr`)

```bash
# 1. Run offline unit tests (Python 3.12+ standard library; Pillow enables full 5-file check)
python3 -B -m unittest discover -v
# Or with pytest (add --with pillow --with pydantic to exercise full schema & asset generation):
uv run --with pillow --with pydantic --with pytest pytest -q

# 2. Generate all 5 KSL-2088 evidence files locally (requires Pillow; ffmpeg for MP4; optional espeak-ng for spoken WAV)
python3 generate_samples.py

# 3. Preview the single-call Gemini 3.8 Flash multimodal request manifest without billing an API call
python3 multimodal_triage.py --samples-dir ./samples --dry-run
python3 multimodal_triage.py --gcs-prefix "gs://YOUR-BUCKET/kestrel-multimodal" --dry-run

# 4. Preview clean teardown ($0.00/hr idle)
bash cleanup.sh --dry-run
```

## Optional live Google Cloud run & teardown

To run both paths live in your own Google Cloud project (`us` multi-region for Agent Search, `global` for `gemini-3.8-flash`):

```bash
# 1. Stage all 5 generated files in Cloud Storage
export GOOGLE_CLOUD_PROJECT="your-project-id"
export BUCKET="your-unique-kestrel-bucket"
export VERTEX_GEMINI_LOCATION="global"
gcloud storage cp samples/* "gs://${BUCKET}/kestrel-multimodal/"

# 2. Create `kestrel-claims-layout` in Gemini Enterprise (AI Applications) -> Data stores
#    using Cloud Storage -> Unstructured documents and the settings in layout_datastore_config.json
#    (Document chunking 500 tokens + Include ancestor headings + Layout Parser + Table & Image annotation).

# 3. Run single-call native Gemini multimodal triage against the staged Cloud Storage URIs
uv run --with google-genai --with pydantic python multimodal_triage.py \
  --gcs-prefix "gs://${BUCKET}/kestrel-multimodal"

# 4. Delete the data store, remove the Cloud Storage prefix, and clean local artifacts ($0.00/hr idle)
bash cleanup.sh --apply
```

## Official documentation (verified 2026-11-25)

- **Parse and chunk documents (Agent Search):** https://docs.cloud.google.com/generative-ai-app-builder/docs/parse-chunk-documents
- **Prepare data for ingesting (Agent Search):** https://docs.cloud.google.com/generative-ai-app-builder/docs/prepare-data
- **Create a search data store (Agent Search):** https://docs.cloud.google.com/generative-ai-app-builder/docs/create-data-store-es
- **Agent Search release notes:** https://docs.cloud.google.com/generative-ai-app-builder/docs/release-notes
- **Image understanding (Gemini Enterprise Agent Platform):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/image-understanding
- **Audio understanding (Gemini Enterprise Agent Platform):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/audio-understanding
- **Video understanding (Gemini Enterprise Agent Platform):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/video-understanding
- **Document understanding (Gemini Enterprise Agent Platform):** https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/document-understanding
- **Document AI pricing:** https://cloud.google.com/products/document-ai/pricing
- **Agent Search pricing:** https://cloud.google.com/generative-ai-app-builder/pricing
- **Model Garden / Gemini pricing:** https://cloud.google.com/model-garden/pricing

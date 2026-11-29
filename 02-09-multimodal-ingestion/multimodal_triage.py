#!/usr/bin/env python3
"""Native multimodal parcel-damage triage with Gemini on Google Cloud.

Inspects Kestrel Couriers' damaged parcel photo, customer voice note, and
unboxing video in ONE native Gemini call (via Cloud Storage URIs or local
inline bytes) and returns structured JSON ready for an ADK agent workflow.

Usage:
  # Preview request payload without calling the API:
  python3 multimodal_triage.py --samples-dir ./samples --dry-run

  # Live run reading files directly from Cloud Storage (supports up to 2 GiB):
  python3 multimodal_triage.py \
    --gcs-prefix gs://YOUR-BUCKET/kestrel-multimodal

  # Live run reading local sample files inline (up to 256 MB per request):
  python3 multimodal_triage.py --samples-dir ./samples
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Literal

try:
    from pydantic import BaseModel, Field
except ImportError:  # Allows --dry-run on bare Python before `uv add google-genai`
    BaseModel = None  # type: ignore[assignment]
    Field = None  # type: ignore[assignment]

DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_LOCATION = "global"
SELF_SERVICE_CAP_USD = 50.0

REPORT_FIELDS = [
    "tracking_id",
    "declared_value_usd",
    "damage_detected",
    "visual_evidence",
    "audio_summary",
    "recommended_route",
    "rationale",
]

TRIAGE_PROMPT = """You are Kestrel Couriers' multimodal damage triage analyst.
Inspect ALL attached evidence (parcel photograph, customer audio voice note,
and unboxing video clip) for this shipment.

Rules:
1. Extract the tracking_id and declared_value_usd visible or spoken in evidence.
2. Describe the physical damage visible in the image and video frames (<= 85 chars).
3. Summarize what the customer states in the audio track (<= 85 chars).
4. Apply Kestrel refund policy:
   - If damage_detected is false -> "decline_ineligible"
   - If declared_value_usd <= 50.0 -> "auto_refund"
   - If declared_value_usd > 50.0 -> "supervisor_review"
Return strictly valid JSON matching the schema (rationale <= 85 chars)."""

EVIDENCE_FILES = [
    ("kestrel_parcel_KSL-2088.png", "image/png"),
    ("kestrel_voicenote_KSL-2088.wav", "audio/wav"),
    ("kestrel_unboxing_KSL-2088.mp4", "video/mp4"),
]


if BaseModel is not None:

    class ParcelDamageReport(BaseModel):
        """Structured triage output returned to Kestrel's support workflow."""

        tracking_id: str = Field(description="Kestrel tracking code, e.g. KSL-2088")
        declared_value_usd: float = Field(description="Declared value in USD")
        damage_detected: bool = Field(description="True if damage is corroborated")
        visual_evidence: str = Field(description="Findings from image and video")
        audio_summary: str = Field(description="Key facts from voice note")
        recommended_route: Literal[
            "auto_refund", "supervisor_review", "decline_ineligible"
        ]
        rationale: str = Field(description="One-sentence policy justification")

else:
    ParcelDamageReport = None  # type: ignore[misc,assignment]


def resolve_project(explicit_project: str | None) -> str:
    """Resolve Google Cloud project ID from flag, env var, or gcloud config."""
    project = explicit_project or os.environ.get("GOOGLE_CLOUD_PROJECT", "")
    if project:
        return project
    try:
        out = subprocess.check_output(
            ["gcloud", "config", "get-value", "project"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out and out != "(unset)":
            return out
    except Exception:
        pass
    return "kestrel-paa-lab"


def inspect_damage_evidence(
    *,
    gcs_prefix: str | None = None,
    samples_dir: Path = Path("samples"),
    model: str = DEFAULT_MODEL,
    project: str | None = None,
    location: str = DEFAULT_LOCATION,
    dry_run: bool = False,
) -> dict:
    """Inspect image, audio, and video natively in one Gemini request.

    Designed as a clean function tool that can also be attached directly to
    an ADK Agent: `Agent(name="damage_triage", tools=[inspect_damage_evidence])`.
    """
    if model.startswith("gemini-3") and location != "global":
        raise ValueError(
            f"Gemini 3.x model {model!r} requires location='global' "
            f"(got {location!r}); keep regional vars separate."
        )
    resolved_project = resolve_project(project)
    manifest: list[dict] = []

    if gcs_prefix:
        prefix = gcs_prefix.rstrip("/")
        for filename, mime in EVIDENCE_FILES:
            manifest.append(
                {
                    "source": "gcs_uri",
                    "uri": f"{prefix}/{filename}",
                    "mime_type": mime,
                }
            )
    else:
        for filename, mime in EVIDENCE_FILES:
            file_path = samples_dir / filename
            if not file_path.exists():
                raise FileNotFoundError(
                    f"Missing sample file: {file_path}. "
                    "Run generate_samples.py first."
                )
            manifest.append(
                {
                    "source": "inline_bytes",
                    "path": str(file_path),
                    "bytes": file_path.stat().st_size,
                    "mime_type": mime,
                }
            )

    if dry_run:
        return {
            "mode": "dry_run",
            "api_calls": 1,
            "endpoint": f"vertexai ({resolved_project} / {location})",
            "model": model,
            "media_parts": [
                f"{m['mime_type']} -> {m.get('uri') or m.get('path')}"
                for m in manifest
            ],
            "schema": ", ".join(REPORT_FIELDS),
        }

    # Deferred import so --dry-run works even before `uv add google-genai`.
    if ParcelDamageReport is None:
        raise RuntimeError(
            "Install dependencies inside your lab venv first: "
            "uv add google-genai pydantic"
        )
    from google import genai
    from google.genai import types

    parts: list[types.Part | str] = []
    for item in manifest:
        if item["source"] == "gcs_uri":
            parts.append(
                types.Part.from_uri(
                    file_uri=item["uri"],
                    mime_type=item["mime_type"],
                )
            )
        else:
            raw = Path(item["path"]).read_bytes()
            parts.append(
                types.Part.from_bytes(
                    data=raw,
                    mime_type=item["mime_type"],
                )
            )
    parts.append(TRIAGE_PROMPT)

    client = genai.Client(
        vertexai=True,
        project=resolved_project,
        location=location,
        http_options=types.HttpOptions(api_version="v1"),
    )
    response = client.models.generate_content(
        model=model,
        contents=parts,
        config=types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=ParcelDamageReport,
        ),
    )

    report = ParcelDamageReport.model_validate_json(response.text)
    usage = getattr(response, "usage_metadata", None)
    return {
        "api_calls": 1,
        "model": model,
        "location": location,
        "source_mode": "gcs_uri" if gcs_prefix else "inline_bytes",
        "triage": report.model_dump(),
        "tokens": {
            "prompt": getattr(usage, "prompt_token_count", None),
            "output": getattr(usage, "candidates_token_count", None),
            "total": getattr(usage, "total_token_count", None),
        },
    }


def build_adk_triage_agent(model: str = DEFAULT_MODEL) -> Any:
    """Wrap inspect_damage_evidence as an ADK agent tool for workflows."""
    from google.adk.agents import Agent

    return Agent(
        name="kestrel_multimodal_triage",
        model=model,
        instruction=(
            "Inspect customer damage evidence stored in Cloud Storage using "
            "inspect_damage_evidence, then route claims above $50 to a "
            "Kestrel supervisor."
        ),
        tools=[inspect_damage_evidence],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gcs-prefix",
        help="Cloud Storage prefix (e.g. gs://my-bucket/kestrel-multimodal).",
    )
    parser.add_argument(
        "--samples-dir",
        type=Path,
        default=Path("samples"),
        help="Local folder containing generated KSL-2088 media files.",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--project", default=None)
    parser.add_argument(
        "--location",
        default=os.environ.get("VERTEX_GEMINI_LOCATION", DEFAULT_LOCATION),
        help="Vertex AI location (Gemini 3.x inference requires 'global').",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the multimodal request manifest without calling the API.",
    )
    args = parser.parse_args()

    result = inspect_damage_evidence(
        gcs_prefix=args.gcs_prefix,
        samples_dir=args.samples_dir,
        model=args.model,
        project=args.project,
        location=args.location,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

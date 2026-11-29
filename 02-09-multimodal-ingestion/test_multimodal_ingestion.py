#!/usr/bin/env python3
"""Offline unit tests for Kestrel multimodal ingestion lab (Lesson L2.9).

Runs cleanly under BOTH:
  - python3 -B -m unittest discover -v
  - uv run --with pytest pytest -q
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import multimodal_triage as triage  # noqa: E402

FORBIDDEN_PATTERNS = (
    re.compile(r"[\u0590-\u05FF]"),  # Zero Hebrew
    re.compile(r"\bbon" + r"us\b", re.I),
    re.compile(r"\bt" + r"ts\b", re.I),
    re.compile(r"billing\." + r"cloud\.google\.com", re.I),
    re.compile(r"kestrel" + r"couriers\.com", re.I),
)


def _python_with_pillow() -> str | None:
    """Return a Python executable that has Pillow installed, if available."""
    if importlib.util.find_spec("PIL") is not None:
        return sys.executable
    sys_py = shutil.which("python3")
    if sys_py and Path(sys_py).resolve() != Path(sys.executable).resolve():
        probe = subprocess.run(
            [sys_py, "-B", "-c", "import PIL"],
            capture_output=True,
            check=False,
        )
        if probe.returncode == 0:
            return sys_py
    return None


class TestMultimodalIngestionKit(unittest.TestCase):
    """Verify Layout/OCR configs, Gemini 3.8 Flash triage, asset gen & cleanup."""

    def test_layout_datastore_config_schema(self) -> None:
        cfg = json.loads(
            (LAB_DIR / "layout_datastore_config.json").read_text(encoding="utf-8")
        )
        self.assertEqual(cfg["dataStoreId"], "kestrel-claims-layout")
        self.assertEqual(cfg["industryVertical"], "GENERIC")
        self.assertEqual(cfg["contentConfig"], "CONTENT_REQUIRED")
        self.assertIn("SOLUTION_TYPE_SEARCH", cfg["solutionTypes"])

        dpc = cfg["documentProcessingConfig"]
        chunking = dpc["chunkingConfig"]["layoutBasedChunkingConfig"]
        self.assertGreaterEqual(chunking["chunkSize"], 100)
        self.assertLessEqual(chunking["chunkSize"], 500)
        self.assertTrue(chunking["includeAncestorHeadings"])

        layout = dpc["defaultParsingConfig"]["layoutParsingConfig"]
        self.assertTrue(layout["enableTableAnnotation"])
        self.assertTrue(layout["enableImageAnnotation"])

        overrides = dpc["parsingConfigOverrides"]
        self.assertIn("txt", overrides)
        self.assertIn("digitalParsingConfig", overrides["txt"])

        gcs = cfg["gcsImportSource"]
        self.assertEqual(gcs["maxFileSizeMb"], 200)
        self.assertEqual(gcs["maxFilesPerImport"], 100000)

    def test_ocr_parser_config_schema(self) -> None:
        cfg = json.loads(
            (LAB_DIR / "ocr_parser_config.json").read_text(encoding="utf-8")
        )
        self.assertEqual(cfg["industryVertical"], "GENERIC")
        self.assertEqual(cfg["contentConfig"], "CONTENT_REQUIRED")
        ocr = cfg["documentProcessingConfig"]["defaultParsingConfig"][
            "ocrParsingConfig"
        ]
        self.assertTrue(ocr["useNativeText"])
        self.assertIn(
            "digitalParsingConfig",
            cfg["documentProcessingConfig"]["parsingConfigOverrides"]["txt"],
        )
        constraints = cfg["constraints"]
        self.assertEqual(constraints["supportedFormats"], ["pdf"])
        self.assertEqual(constraints["maxPagesPerPdf"], 500)
        self.assertAlmostEqual(constraints["listCostPer1000PagesUsd"], 1.5)
        self.assertEqual(constraints["freeMonthlyPages"], 1000)
        self.assertFalse(constraints["extractsTablesOrImages"])

    def test_multimodal_triage_gcs_dry_run_and_cli(self) -> None:
        self.assertEqual(triage.DEFAULT_MODEL, "gemini-3.8-flash")
        self.assertEqual(triage.DEFAULT_LOCATION, "global")
        self.assertEqual(triage.SELF_SERVICE_CAP_USD, 50.0)

        res = triage.inspect_damage_evidence(
            gcs_prefix="gs://example-kestrel-bucket/kestrel-multimodal/",
            project="example-kestrel-project",
            dry_run=True,
        )
        self.assertEqual(res["mode"], "dry_run")
        self.assertEqual(res["api_calls"], 1)
        self.assertEqual(res["model"], "gemini-3.8-flash")
        self.assertIn("example-kestrel-project / global", res["endpoint"])
        self.assertEqual(len(res["media_parts"]), 3)
        joined = "\n".join(res["media_parts"])
        self.assertIn("image/png -> gs://example-kestrel-bucket/kestrel-multimodal/kestrel_parcel_KSL-2088.png", joined)
        self.assertIn("audio/wav -> gs://example-kestrel-bucket/kestrel-multimodal/kestrel_voicenote_KSL-2088.wav", joined)
        self.assertIn("video/mp4 -> gs://example-kestrel-bucket/kestrel-multimodal/kestrel_unboxing_KSL-2088.mp4", joined)
        for field in triage.REPORT_FIELDS:
            self.assertIn(field, res["schema"])

        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["GOOGLE_CLOUD_PROJECT"] = "example-kestrel-project"
        env.pop("VERTEX_GEMINI_LOCATION", None)
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(LAB_DIR / "multimodal_triage.py"),
                "--gcs-prefix",
                "gs://example-kestrel-bucket/kestrel-multimodal",
                "--dry-run",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        cli_out = json.loads(proc.stdout)
        self.assertEqual(cli_out["api_calls"], 1)
        self.assertEqual(cli_out["model"], "gemini-3.8-flash")
        self.assertIn("/ global)", cli_out["endpoint"])

    def test_gemini3_requires_global_location_guard(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            triage.inspect_damage_evidence(
                gcs_prefix="gs://example-kestrel-bucket/kestrel-multimodal",
                model="gemini-3.8-flash",
                location="us-central1",
                project="example-kestrel-project",
                dry_run=True,
            )
        self.assertIn("global", str(ctx.exception))

    def test_inline_bytes_dry_run_and_missing_files_guard(self) -> None:
        with tempfile.TemporaryDirectory(prefix="l29-empty-") as empty_tmp:
            with self.assertRaises(FileNotFoundError):
                triage.inspect_damage_evidence(
                    samples_dir=Path(empty_tmp),
                    project="example-kestrel-project",
                    dry_run=True,
                )

        with tempfile.TemporaryDirectory(prefix="l29-inline-") as tmp:
            tmp_dir = Path(tmp)
            for fname, _mime in triage.EVIDENCE_FILES:
                (tmp_dir / fname).write_bytes(b"synthetic-evidence-bytes")
            res = triage.inspect_damage_evidence(
                samples_dir=tmp_dir,
                project="example-kestrel-project",
                dry_run=True,
            )
            self.assertEqual(res["mode"], "dry_run")
            self.assertEqual(res["api_calls"], 1)
            self.assertEqual(len(res["media_parts"]), 3)

    def test_triage_policy_rules_and_pydantic_schema(self) -> None:
        self.assertIn("decline_ineligible", triage.TRIAGE_PROMPT)
        self.assertIn("auto_refund", triage.TRIAGE_PROMPT)
        self.assertIn("supervisor_review", triage.TRIAGE_PROMPT)
        self.assertIn("50.0", triage.TRIAGE_PROMPT)

        if triage.ParcelDamageReport is not None:
            sample_json = json.dumps(
                {
                    "tracking_id": "KSL-2088",
                    "declared_value_usd": 125.0,
                    "damage_detected": True,
                    "visual_evidence": "Crushed top-right corner and cracked mug handle.",
                    "audio_summary": "Customer reports crushed box corner and $125 value.",
                    "recommended_route": "supervisor_review",
                    "rationale": "Damage corroborated and $125 exceeds $50 self-service cap.",
                }
            )
            report = triage.ParcelDamageReport.model_validate_json(sample_json)
            self.assertEqual(report.tracking_id, "KSL-2088")
            self.assertEqual(report.recommended_route, "supervisor_review")
            with self.assertRaises(Exception):
                triage.ParcelDamageReport.model_validate_json(
                    sample_json.replace("supervisor_review", "invalid_route")
                )

    def test_generate_samples_compiles_and_builds_packet(self) -> None:
        gen_path = LAB_DIR / "generate_samples.py"
        src = gen_path.read_text(encoding="utf-8")
        compile(src, str(gen_path), "exec")
        self.assertIn("K S L two zero eight eight", src)
        self.assertIn("one hundred twenty five dollars", src)

        pil_py = _python_with_pillow()
        if pil_py is None:
            return

        with tempfile.TemporaryDirectory(prefix="l29-samples-") as tmp:
            out_dir = Path(tmp) / "samples"
            proc = subprocess.run(
                [pil_py, "-B", str(gen_path), "--output-dir", str(out_dir)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("KSL-2088", proc.stdout)

            png = out_dir / "kestrel_parcel_KSL-2088.png"
            rich_pdf = out_dir / "kestrel_claim_KSL-2088.pdf"
            scan_pdf = out_dir / "kestrel_claim_KSL-2088_scanned.pdf"
            wav = out_dir / "kestrel_voicenote_KSL-2088.wav"
            mp4 = out_dir / "kestrel_unboxing_KSL-2088.mp4"

            self.assertTrue(png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
            rich_bytes = rich_pdf.read_bytes()
            self.assertTrue(rich_bytes.startswith(b"%PDF-1.4"))
            self.assertIn(b"/Count 2", rich_bytes)
            self.assertIn(b"/Subtype /Image", rich_bytes)
            self.assertTrue(scan_pdf.read_bytes().startswith(b"%PDF-"))

            with wave.open(str(wav), "rb") as wf:
                self.assertGreater(wf.getnframes(), 0)
                self.assertEqual(wf.getnchannels(), 1)

            if shutil.which("ffmpeg"):
                self.assertTrue(mp4.is_file())
                self.assertGreater(mp4.stat().st_size, 4096)

    def test_cleanup_script_docs_and_zero_leaks(self) -> None:
        cleanup = LAB_DIR / "cleanup.sh"
        subprocess.run(["bash", "-n", str(cleanup)], check=True)
        dry = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("$0.00/hr", dry.stdout)
        self.assertIn("kestrel-claims-layout", dry.stdout)

        kit_files = (
            "README.md",
            "generate_samples.py",
            "multimodal_triage.py",
            "layout_datastore_config.json",
            "ocr_parser_config.json",
            "parser-decision-matrix.md",
            "cleanup.sh",
            "test_multimodal_ingestion.py",
        )
        for fname in kit_files:
            fp = LAB_DIR / fname
            self.assertTrue(fp.is_file(), f"Missing kit file: {fname}")
            content = fp.read_text(encoding="utf-8")
            for pat in FORBIDDEN_PATTERNS:
                self.assertIsNone(
                    pat.search(content), f"Forbidden pattern {pat.pattern} in {fname}"
                )


if __name__ == "__main__":
    unittest.main()

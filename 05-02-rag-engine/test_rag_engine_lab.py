#!/usr/bin/env python3
"""Local stdlib unit tests for Lesson L5.2 (RAG Engine starter assets)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
DEMO_PY = LAB_DIR / "rag_pipeline_demo.py"
CARD_MD = LAB_DIR / "rag-engine-architecture-card.md"
CLEANUP_SH = LAB_DIR / "cleanup.sh"
DOCS_DIR = LAB_DIR / "docs"

if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

import rag_pipeline_demo as demo  # noqa: E402

FORBIDDEN_PATTERNS = (
    r"kestrel" + r"couriers\.com",
    r"aiza" + r"sy",
    r"sk-" + r"ant-",
    r"\b" + "bon" + r"us\b",
    r"[\u0590-\u05FF]",
)


class TestRagEngineLab(unittest.TestCase):
    def test_syntax_py_compile_and_bash_n(self) -> None:
        for py_path in (DEMO_PY, Path(__file__)):
            compile(py_path.read_text(encoding="utf-8"), str(py_path), "exec")

        sh_res = subprocess.run(
            ["bash", "-n", str(CLEANUP_SH)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(sh_res.returncode, 0, sh_res.stderr)

    def test_policy_docs_exist_and_encode_override_scenario(self) -> None:
        refund = (DOCS_DIR / "kestrel_refund_and_sla_policy.md").read_text()
        cold = (DOCS_DIR / "kestrel_cold_chain_exceptions.md").read_text()
        self.assertIn("POL-REF-2026-04", refund)
        self.assertIn("$150.00", refund)
        self.assertIn("POL-COLD-2026-09", cold)
        self.assertIn("45 minutes", cold)
        self.assertIn("$750.00", cold)

    def test_chunking_config_validation(self) -> None:
        spec = demo.build_chunking_spec(chunk_size=512, chunk_overlap=100)
        self.assertEqual(spec.chunk_size, 512)
        self.assertEqual(spec.chunk_overlap, 100)
        with self.assertRaises(ValueError):
            demo.build_chunking_spec(chunk_size=256, chunk_overlap=256)
        with self.assertRaises(ValueError):
            demo.build_chunking_spec(chunk_size=0, chunk_overlap=0)

    def test_distance_vs_similarity_conversion_and_exclusivity(self) -> None:
        self.assertAlmostEqual(demo.distance_to_similarity(0.45), 0.55)
        self.assertAlmostEqual(demo.similarity_to_distance(0.75), 0.25)
        # Lower distance is stricter -> higher similarity floor
        self.assertGreater(
            demo.distance_to_similarity(0.30),
            demo.distance_to_similarity(0.80),
        )
        with self.assertRaises(ValueError):
            demo.build_retrieval_spec(
                top_k=5,
                vector_distance_threshold=0.45,
                vector_similarity_threshold=0.55,
            )

    def test_reranker_config_validation(self) -> None:
        rank_cfg = demo.build_retrieval_spec(
            top_k=3,
            vector_distance_threshold=0.45,
            ranker_kind="rank_service",
            ranker_model="semantic-ranker-default@latest",
        )
        self.assertEqual(rank_cfg.ranker_kind, "rank_service")
        llm_cfg = demo.build_retrieval_spec(
            top_k=3,
            ranker_kind="llm_ranker",
            ranker_model="gemini-3.5-flash",
        )
        self.assertEqual(llm_cfg.ranker_kind, "llm_ranker")
        with self.assertRaises(ValueError):
            demo.build_retrieval_spec(top_k=3, ranker_kind="rank_service")

    def test_deployment_mode_and_vector_db_decisions(self) -> None:
        cmek_rec = demo.recommend_rag_architecture(
            requires_cmek=True, high_qps_production=True
        )
        self.assertIn("Spanner", cmek_rec["deployment_mode"])
        self.assertIn("Scaled", cmek_rec["deployment_mode"])
        self.assertIn("RagManagedDb", cmek_rec["vector_db"])

        srv_rec = demo.recommend_rag_architecture(
            zero_ops_serverless_us_central1=True
        )
        self.assertIn("Serverless", srv_rec["deployment_mode"])
        self.assertIn("RagManagedVertexVectorSearch", srv_rec["vector_db"])

        vs_rec = demo.recommend_rag_architecture(billion_scale_byo_vpc=True)
        self.assertIn("VertexVectorSearch", vs_rec["vector_db"])

        fs_rec = demo.recommend_rag_architecture(bigquery_ml_features=True)
        self.assertIn("Feature Store", fs_rec["vector_db"])

        wv_rec = demo.recommend_rag_architecture(requires_hybrid_in_rag_engine=True)
        self.assertIn("Weaviate", wv_rec["vector_db"])

        pc_rec = demo.recommend_rag_architecture(existing_vendor="Pinecone")
        self.assertIn("Pinecone", pc_rec["vector_db"])

    def test_adk_vertex_ai_rag_retrieval_single_tool_isolation(self) -> None:
        corpus = "projects/kestrel-paa-lab/locations/us-west1/ragCorpora/123"
        solo = demo.build_adk_agent_spec(corpus_name=corpus)
        self.assertEqual(solo["wrapper_pattern"], "solo_rag_agent")
        self.assertEqual(len(solo["root_agent"]["tools"]), 1)

        mixed = demo.build_adk_agent_spec(
            corpus_name=corpus,
            extra_custom_tools=["lookup_parcel_telemetry"],
        )
        self.assertEqual(mixed["wrapper_pattern"], "agent_tool_isolation")
        self.assertEqual(len(mixed["specialist_agent"]["tools"]), 1)
        self.assertEqual(mixed["root_agent"]["tools"][0]["type"], "AgentTool")

    def test_dry_run_and_cleanup_width_and_zero_leaks(self) -> None:
        res = subprocess.run(
            [sys.executable, str(DEMO_PY), "--dry-run", "--step", "all"],
            capture_output=True,
            text=True,
            env={**os.environ, "GOOGLE_CLOUD_PROJECT": "kestrel-paa-lab"},
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("POL-COLD-2026-09", res.stdout)
        for line in res.stdout.splitlines():
            self.assertLessEqual(
                len(line), 76, f"Demo output line > 76 chars: {line!r}"
            )

        cl = subprocess.run(
            ["bash", str(CLEANUP_SH), "--dry-run"],
            capture_output=True,
            text=True,
            env={**os.environ, "GOOGLE_CLOUD_PROJECT": "kestrel-paa-lab"},
        )
        self.assertEqual(cl.returncode, 0, cl.stderr)
        self.assertIn("$0.00/hr", cl.stdout)
        for line in cl.stdout.splitlines():
            self.assertLessEqual(
                len(line), 76, f"Cleanup line > 76 chars: {line!r}"
            )

        for idx, line in enumerate(CARD_MD.read_text().splitlines(), start=1):
            self.assertLessEqual(
                len(line), 76, f"Architecture card L{idx} > 76 chars: {line!r}"
            )

        # Leak scan across all lab assets
        for path in [
            DEMO_PY,
            CARD_MD,
            CLEANUP_SH,
            *sorted(DOCS_DIR.glob("*.md")),
        ]:
            content = path.read_text()
            for pat in FORBIDDEN_PATTERNS:
                self.assertIsNone(
                    re.search(pat, content, re.IGNORECASE),
                    f"Forbidden token {pat!r} found in {path.name}",
                )


if __name__ == "__main__":
    unittest.main()

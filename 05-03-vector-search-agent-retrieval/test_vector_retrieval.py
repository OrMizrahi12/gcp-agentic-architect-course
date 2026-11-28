#!/usr/bin/env python3
"""Local stdlib unit tests for Lesson L5.3 starter assets (zero cloud calls)."""

from __future__ import annotations

import json
import py_compile
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import agent_retrieval_demo as ar  # noqa: E402
import vector_search_1_compare as vs1  # noqa: E402

RFC1035_RE = re.compile(r"^[a-z](?:[-a-z0-9]{0,61}[a-z0-9])?$")


class TestKestrelVectorRetrieval(unittest.TestCase):
    def test_catalog_schema_and_privacy(self) -> None:
        raw = (HERE / "kestrel_catalog_docs.json").read_text(encoding="utf-8")
        self.assertNotIn("kestrel" + "couriers.com", raw.lower())
        docs = json.loads(raw)
        self.assertGreaterEqual(len(docs), 10)
        allowed_keys = set(ar.COLLECTION_DATA_SCHEMA["properties"].keys())
        seen_ids: set[str] = set()
        for doc in docs:
            self.assertEqual(set(doc.keys()), allowed_keys)
            doc_id = doc["doc_id"]
            self.assertRegex(doc_id, RFC1035_RE)
            self.assertNotIn(doc_id, seen_ids)
            seen_ids.add(doc_id)
            self.assertIsInstance(doc["priority"], int)
            self.assertIsInstance(doc["tags"], list)
            self.assertTrue(all(isinstance(t, str) for t in doc["tags"]))

    def test_rrf_formula_exact_math(self) -> None:
        list_a = [("doc-a", 0.99), ("doc-b", 0.50)]
        list_b = [("doc-b", 24.0), ("doc-c", 18.0)]
        fused = dict(ar.reciprocal_rank_fusion([list_a, list_b], weights=[1.0, 1.0], k=60))
        expected_b = round(1.0 / 62 + 1.0 / 61, 6)
        expected_a = round(1.0 / 61, 6)
        expected_c = round(1.0 / 62, 6)
        self.assertAlmostEqual(fused["doc-b"], expected_b, places=6)
        self.assertAlmostEqual(fused["doc-a"], expected_a, places=6)
        self.assertAlmostEqual(fused["doc-c"], expected_c, places=6)
        # Rank-based fusion beats incompatible raw scores (0.99 vs 24.0)
        self.assertGreater(fused["doc-b"], fused["doc-a"])
        self.assertGreater(fused["doc-a"], fused["doc-c"])

    def test_q1_exact_code_dense_misses_hybrid_rerank_wins(self) -> None:
        docs = ar.load_docs()
        docs_by_id = {d["doc_id"]: d for d in docs}
        query = ar.HERO_QUERIES[0][1]
        sem = ar.local_semantic_search(query, docs, top_k=6)
        txt = ar.local_text_search(query, docs, top_k=6)
        rrf = ar.reciprocal_rank_fusion([sem, txt], weights=[1.0, 1.0], k=60, top_k=6)
        reranked = ar.local_rerank(query, rrf, docs_by_id, top_k=3)

        # Dense semantic alone misses exact code sop-coldchain-409 at Rank #1
        self.assertNotEqual(sem[0][0], "sop-coldchain-409")
        # Text search hits exact code; RRF pulls it into top-2; Rerank locks #1
        self.assertEqual(txt[0][0], "sop-coldchain-409")
        self.assertIn("sop-coldchain-409", [doc_id for doc_id, _ in rrf[:2]])
        self.assertEqual(reranked[0][0], "sop-coldchain-409")

    def test_q2_paraphrase_lexical_misses_hybrid_rerank_wins(self) -> None:
        docs = ar.load_docs()
        docs_by_id = {d["doc_id"]: d for d in docs}
        query = "frozen vaccine box arrived warm after customs hold"
        sem = ar.local_semantic_search(query, docs, top_k=6)
        txt = ar.local_text_search(query, docs, top_k=6)
        rrf = ar.reciprocal_rank_fusion([sem, txt], weights=[1.0, 1.0], k=60, top_k=6)
        reranked = ar.local_rerank(query, rrf, docs_by_id, top_k=3)

        # Lexical search alone gets fooled by dry-apparel box + frozen account decoy
        self.assertEqual(txt[0][0], "sop-customs-dry-box")
        self.assertNotEqual(txt[0][0], "sop-biologics-3002")
        # Semantic and Hybrid+RRF+Rerank put sop-biologics-3002 at Rank #1
        self.assertEqual(sem[0][0], "sop-biologics-3002")
        self.assertEqual(reranked[0][0], "sop-biologics-3002")

    def test_vs1_sparse_vector_and_id_hydration(self) -> None:
        sparse = vs1.build_sparse_vector("ERR-409-COLDCHAIN parcel KC-88412")
        self.assertEqual(len(sparse["dimensions"]), len(sparse["values"]))
        self.assertTrue(all(d >= 0 for d in sparse["dimensions"]))
        self.assertEqual(len(sparse["dimensions"]), len(set(sparse["dimensions"])))

        docs_map = vs1.load_docs_map()
        raw = vs1.simulate_vs1_find_neighbors("ERR-409-COLDCHAIN KC-88412", docs_map)
        self.assertTrue(all("title" not in r and "body" not in r for r in raw))
        hydrated = vs1.hydrate_from_doc_store(raw, docs_map)
        self.assertEqual(hydrated[0]["id"], "sop-coldchain-409")
        self.assertEqual(hydrated[0]["code"], "ERR-409-COLDCHAIN")

    def test_cli_outputs_fit_76_chars_for_capture(self) -> None:
        for cmd in (
            [sys.executable, str(HERE / "agent_retrieval_demo.py"), "--mode", "dry-run", "--action", "compare"],
            [sys.executable, str(HERE / "vector_search_1_compare.py"), "--show-flow"],
        ):
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            lines = res.stdout.splitlines()
            self.assertGreater(len(lines), 10)
            for idx, line in enumerate(lines, start=1):
                self.assertLessEqual(
                    len(line),
                    76,
                    f"{cmd[1]} line {idx} exceeds 76 chars ({len(line)}): {line}",
                )

    def test_scripts_compile_and_cleanup_dry_run(self) -> None:
        for script in ("agent_retrieval_demo.py", "vector_search_1_compare.py", "test_vector_retrieval.py"):
            path = HERE / script
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        cleanup = HERE / "cleanup.sh"
        subprocess.run(["bash", "-n", str(cleanup)], check=True)
        res = subprocess.run(
            ["bash", str(cleanup), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("DRY-RUN", res.stdout)
        self.assertIn("undeploy-index", res.stdout)


if __name__ == "__main__":
    unittest.main()

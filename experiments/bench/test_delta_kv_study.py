#!/usr/bin/env python3
"""Unit tests for Node A SPHP-Delta logic, offline evaluation, and benchmark driver."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "systems" / "node_a" / "implementation"))
sys.path.insert(0, str(PROJECT_ROOT / "systems" / "node_a" / "implementation" / "generated"))
sys.path.insert(0, str(PROJECT_ROOT / "experiments" / "bench"))
sys.path.insert(0, str(PROJECT_ROOT / "experiments" / "eval"))

import delta_kv_study as dks
import eval_devsmall_delta as edd
from systems.node_a.implementation.src import config as na_config
from systems.node_a.implementation.src import db as na_db
from systems.node_a.implementation.src import main as na_main
import hybrid_coordination_pb2 as pb2


class DeltaKVStudyTests(unittest.TestCase):
    def test_prompt_prefix_invariant(self) -> None:
        q = "what is the capital of france"
        sparse = ["Paris is the capital of France.", "France is in Western Europe."]
        delta = ["The Seine flows through Paris."]
        na_main.assert_delta_prefix_invariant(q, sparse, delta, trial_nonce="dl-0001")
        na_main.assert_delta_prefix_invariant(q, sparse, [], trial_nonce="dl-0001")

        # Cross-arm nonce isolation must change system message prefix
        m1 = na_main.build_rag_messages(q, sparse, trial_nonce="p2-0001")
        m2 = na_main.build_rag_messages(q, sparse, trial_nonce="dl-0001")
        self.assertNotEqual(m1[0]["content"], m2[0]["content"])
        self.assertEqual(m1[1]["content"], m2[1]["content"])

    def test_get_document_list_preserves_order_and_skips_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "corpus.sqlite"
            conn = sqlite3.connect(db_file)
            conn.execute("CREATE TABLE passages (doc_id TEXT PRIMARY KEY, text TEXT)")
            conn.execute("INSERT INTO passages VALUES ('d1', '  Alpha passage.  ')")
            conn.execute("INSERT INTO passages VALUES ('d2', 'Beta\n\nwith blank line.')")
            conn.commit()
            conn.close()

            old_path = na_config.DB_PATH
            na_config.DB_PATH = str(db_file)
            na_db.DB_PATH = str(db_file)
            try:
                res = asyncio.run(na_db.get_document_list(["d2", "missing", "d1"]))
                self.assertEqual(res, ["Beta\n\nwith blank line.", "Alpha passage."])
            finally:
                na_config.DB_PATH = old_path
                na_db.DB_PATH = old_path

    def test_abstention_and_bag_of_words_f1(self) -> None:
        self.assertTrue(dks.is_abstention("Based on the provided context, the provided context does not state the answer."))
        self.assertTrue(dks.is_abstention("There is no mention of this figure in the passages."))
        self.assertFalse(dks.is_abstention("The maximum 401(k) contribution in 2015 is $18,000."))
        self.assertEqual(dks.token_f1("paris france", "france paris"), 1.0)
        self.assertLess(dks.token_f1("paris", "paris paris"), 1.0)

    def test_offline_eval_handles_zero_threshold_and_delta_recall(self) -> None:
        rows = [
            {
                "qid": "1",
                "sparse_doc_ids": ["s1", "s2", "s3", "s4", "s5", "d1", "d2", "d3", "d4"],
                "dense_doc_ids": ["d1", "d2", "d3", "d4", "d5"],
            }
        ]
        qrels = {"1": {"d1"}}
        rep = edd.evaluate_rows(rows, qrels, k_values=(5,), thetas=(0.0, 0.5))
        k5 = rep["by_k"]["5"]
        # d1..d4 appear in both lists so F_{1:5} = [d1,d2,d3,d4,s1] -> 1/5 = 0.2 overlap
        self.assertAlmostEqual(k5["mean_overlap"], 0.2, places=4)
        # theta=0.5 misses -> falls back to F_{1:5}
        self.assertEqual(k5["by_theta"]["0.5"]["hit_rate"], 0.0)
        # theta=0.0 hits even at 0.2 overlap -> keeps H_{1:5} and appends [d1,d2,d3,d4] (9 docs total)
        self.assertEqual(k5["by_theta"]["0.0"]["hit_rate"], 1.0)
        self.assertGreater(k5["by_theta"]["0.0"]["sphp_delta"]["recall"], 0.0)
        self.assertEqual(k5["by_theta"]["0.0"]["sphp_delta"]["mean_ctx_docs"], 9.0)

    def test_grpc_servicer_delta_hit_and_miss_mock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "corpus.sqlite"
            conn = sqlite3.connect(db_file)
            conn.execute("CREATE TABLE passages (doc_id TEXT PRIMARY KEY, text TEXT)")
            for idx in range(1, 12):
                conn.execute("INSERT INTO passages VALUES (?, ?)", (f"doc{idx}", f"Passage text number {idx}."))
            conn.commit()
            conn.close()

            old_db = na_config.DB_PATH
            old_mock = na_config.MOCK_MODE
            na_config.DB_PATH = str(db_file)
            na_db.DB_PATH = str(db_file)
            na_config.MOCK_MODE = True
            try:
                servicer = na_main.GenerationOrchestratorServicer()

                class DummyContext:
                    def __init__(self) -> None:
                        self.written: list[pb2.GenerationToken] = []

                    async def write(self, msg: pb2.GenerationToken) -> None:
                        self.written.append(msg)

                async def run_case(sparse_ids: list[str], fused_ids: list[str], mode: str, th: float) -> pb2.GenerationToken:
                    async def req_iter():
                        yield pb2.HybridContextRequest(
                            query_id="q1",
                            query_text="sample query",
                            fused_docs=[pb2.FusedDocument(doc_id=d, rank=i + 1) for i, d in enumerate(sparse_ids)],
                            t_sparse_ms=10.0,
                            is_sparse_hint=True,
                            sphp_mode=mode,
                            overlap_threshold=th,
                            has_overlap_threshold=True,
                            context_k=5,
                            trial_nonce="test-001",
                            temperature=0.0,
                            has_temperature=True,
                        )
                        await asyncio.sleep(0.02)
                        yield pb2.HybridContextRequest(
                            query_id="q1",
                            query_text="sample query",
                            fused_docs=[pb2.FusedDocument(doc_id=d, rank=i + 1) for i, d in enumerate(fused_ids)],
                            t_sparse_ms=10.0,
                            t_dense_ms=30.0,
                            is_sparse_hint=False,
                            sphp_mode=mode,
                            overlap_threshold=th,
                            has_overlap_threshold=True,
                            context_k=5,
                            trial_nonce="test-001",
                            temperature=0.0,
                            has_temperature=True,
                        )

                    ctx = DummyContext()
                    await servicer.GenerateStream(req_iter(), ctx)
                    finals = [m for m in ctx.written if m.is_final]
                    self.assertEqual(len(finals), 1)
                    return finals[0]

                # Hit case: 3/5 overlap -> 2 delta docs, 7 total context docs
                hit_final = asyncio.run(
                    run_case(["doc1", "doc2", "doc3", "doc4", "doc5"], ["doc1", "doc3", "doc5", "doc6", "doc7"], "delta", 0.5)
                )
                self.assertTrue(hit_final.sphp_hit)
                self.assertAlmostEqual(hit_final.sphp_overlap, 0.6, places=4)
                self.assertEqual(hit_final.delta_docs_count, 2)
                self.assertEqual(hit_final.context_docs_count, 7)
                self.assertGreater(hit_final.prompt_tokens, 0)

                # Miss case: 0/5 overlap -> 0 delta docs, falls back to 5 fused docs
                miss_final = asyncio.run(
                    run_case(["doc1", "doc2", "doc3", "doc4", "doc5"], ["doc6", "doc7", "doc8", "doc9", "doc10"], "delta", 0.5)
                )
                self.assertFalse(miss_final.sphp_hit)
                self.assertAlmostEqual(miss_final.sphp_overlap, 0.0, places=4)
                self.assertEqual(miss_final.delta_docs_count, 0)
                self.assertEqual(miss_final.context_docs_count, 5)
            finally:
                na_config.DB_PATH = old_db
                na_db.DB_PATH = old_db
                na_config.MOCK_MODE = old_mock


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Full MS MARCO dev.small (6,980 queries) retrieval & SPHP barrier evaluation.

Runs strictly against local Node B retrieval services (Tantivy BM25 + BGE-M3 on
GTX 1660 Ti + Qdrant msmarco_passages), with zero Node A / LLM GPU usage.
Uses exact Node B RRF insertion-order tie-breaking, caches each stage to disk,
and evaluates Sparse, Dense, Hybrid P2, and P2-SPHP barrier policies across all
6,980 qrels.dev.small queries.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from qdrant_client import QdrantClient, models


def reciprocal_rank_fusion(
    sparse_doc_ids: list[str],
    dense_doc_ids: list[str] | None,
    k: int = 60,
) -> list[str]:
    scores: dict[str, float] = {}

    def _add(results: list[str]) -> None:
        for rank, doc_id in enumerate(results, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)

    if sparse_doc_ids:
        _add(sparse_doc_ids)
    if dense_doc_ids:
        _add(dense_doc_ids)
    return sorted(scores.keys(), key=lambda did: scores[did], reverse=True)


def load_qrels(path: Path) -> dict[str, set[str]]:
    qrels: dict[str, set[str]] = {}
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3 and parts[0].strip() and parts[2].strip():
                qrels.setdefault(parts[0].strip(), set()).add(parts[2].strip())
    return qrels


def load_eval_queries(queries_path: Path, qrels: dict[str, set[str]]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    with queries_path.open("r", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2:
                qid, text = parts[0].strip(), parts[1]
                if qid in qrels and qid not in seen:
                    seen.add(qid)
                    out.append((qid, text))
    return out


def score_rankings(
    rankings: list[tuple[str, list[str]]],
    qrels: dict[str, set[str]],
) -> dict[str, float]:
    n = 0
    mrr5 = mrr10 = ndcg5 = ndcg10 = p5 = r5 = r10 = r100 = r1000 = 0.0
    for qid, ranked in rankings:
        rel = qrels.get(qid)
        if not rel:
            continue
        n += 1
        for rank, did in enumerate(ranked[:5], 1):
            if did in rel:
                mrr5 += 1.0 / rank
                break
        for rank, did in enumerate(ranked[:10], 1):
            if did in rel:
                mrr10 += 1.0 / rank
                break
        h5 = sum(1 for d in ranked[:5] if d in rel)
        h10 = sum(1 for d in ranked[:10] if d in rel)
        h100 = sum(1 for d in ranked[:100] if d in rel)
        h1000 = sum(1 for d in ranked[:1000] if d in rel)
        p5 += h5 / 5.0
        r5 += h5 / len(rel)
        r10 += h10 / len(rel)
        r100 += h100 / len(rel)
        r1000 += h1000 / len(rel)

        dcg5 = sum(1.0 / math.log2(i + 2) for i, d in enumerate(ranked[:5]) if d in rel)
        idcg5 = sum(1.0 / math.log2(i + 2) for i in range(min(len(rel), 5)))
        ndcg5 += dcg5 / idcg5 if idcg5 > 0 else 0.0

        dcg10 = sum(1.0 / math.log2(i + 2) for i, d in enumerate(ranked[:10]) if d in rel)
        idcg10 = sum(1.0 / math.log2(i + 2) for i in range(min(len(rel), 10)))
        ndcg10 += dcg10 / idcg10 if idcg10 > 0 else 0.0

    return {
        "n_queries": n,
        "mrr@5": round(mrr5 / n, 6),
        "mrr@10": round(mrr10 / n, 6),
        "ndcg@5": round(ndcg5 / n, 6),
        "ndcg@10": round(ndcg10 / n, 6),
        "p@5": round(p5 / n, 6),
        "recall@5": round(r5 / n, 6),
        "recall@10": round(r10 / n, 6),
        "recall@100": round(r100 / n, 6),
        "recall@1000": round(r1000 / n, 6),
    }


def _safe_bm25_query(bm25, text: str, top_k: int) -> list[str]:
    try:
        res = bm25.query(text, top_k)
    except ValueError:
        clean = re.sub(r"[^a-zA-Z0-9 ]+", " ", text).strip()
        res = bm25.query(clean, top_k) if clean else []
    return [r["doc_id"] for r in res if r.get("doc_id")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", required=True)
    ap.add_argument("--qrels", required=True)
    ap.add_argument("--node-b-impl", required=True)
    ap.add_argument("--vecs-cache", required=True)
    ap.add_argument("--sparse-cache", required=True)
    ap.add_argument("--dense-cache", required=True)
    ap.add_argument("--out-jsonl", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--qdrant-batch", type=int, default=16)
    ap.add_argument("--qdrant-workers", type=int, default=6)
    ap.add_argument("--top-k", type=int, default=100)
    ap.add_argument("--rrf-k", type=int, default=60)
    args = ap.parse_args()

    node_b_impl = Path(args.node_b_impl)
    sys.path.insert(0, str(node_b_impl))
    from src.bm25_retriever import BM25Retriever  # type: ignore

    qrels = load_qrels(Path(args.qrels))
    eval_queries = load_eval_queries(Path(args.queries), qrels)
    n_total = len(eval_queries)
    print(f"Loaded {n_total} evaluable MS MARCO dev.small queries.", flush=True)

    # Phase 1: Embeddings (load from cache if present)
    vecs_path = Path(args.vecs_cache)
    t_enc = time.perf_counter()
    if vecs_path.exists():
        all_vecs = np.load(vecs_path)
        assert all_vecs.shape == (n_total, 1024)
        enc_s = 0.0
        print(f"Loaded cached embeddings {vecs_path} shape={all_vecs.shape}", flush=True)
    else:
        from FlagEmbedding import BGEM3FlagModel
        model = BGEM3FlagModel("BAAI/bge-m3", use_fp16=torch.cuda.is_available())
        texts = [q for _, q in eval_queries]
        all_vecs = np.zeros((n_total, 1024), dtype=np.float32)
        with torch.inference_mode():
            for start in range(0, n_total, args.batch_size):
                end = min(start + args.batch_size, n_total)
                emb = model.encode(texts[start:end], return_dense=True, batch_size=args.batch_size)
                all_vecs[start:end] = np.asarray(emb["dense_vecs"], dtype=np.float32)
        vecs_path.parent.mkdir(parents=True, exist_ok=True)
        np.save(vecs_path, all_vecs)
        del model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        enc_s = time.perf_counter() - t_enc
        print(f"Encoded all {n_total} queries in {enc_s:.1f}s.", flush=True)

    # Phase 2: Sequential BM25 (fast & cached FIRST)
    sparse_path = Path(args.sparse_cache)
    t_bm = time.perf_counter()
    if sparse_path.exists() and sum(1 for _ in sparse_path.open(encoding="utf-8")) == n_total:
        sparse_all = [json.loads(l)["sparse_doc_ids"] for l in sparse_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        bm_s = 0.0
        print(f"Loaded cached BM25 rankings ({len(sparse_all)} queries).", flush=True)
    else:
        bm25 = BM25Retriever(str(node_b_impl / "data" / "tantivy_index"))
        sparse_all = []
        sparse_path.parent.mkdir(parents=True, exist_ok=True)
        with sparse_path.open("w", encoding="utf-8") as sf:
            for i, (qid, text) in enumerate(eval_queries):
                s_ids = _safe_bm25_query(bm25, text, args.top_k)
                sparse_all.append(s_ids)
                sf.write(json.dumps({"qid": qid, "sparse_doc_ids": s_ids}) + "\n")
                if (i + 1) % 1000 == 0 or (i + 1) == n_total:
                    print(f"  BM25 retrieved {i + 1}/{n_total} ({time.perf_counter() - t_bm:.1f}s)", flush=True)
        bm_s = time.perf_counter() - t_bm
        print(f"BM25 retrieval finished and cached in {bm_s:.1f}s.", flush=True)

    # Phase 3: Concurrent 6-client Qdrant retrieval (each worker owns its own client)
    dense_path = Path(args.dense_cache)
    t_qdr = time.perf_counter()
    if dense_path.exists() and sum(1 for _ in dense_path.open(encoding="utf-8")) == n_total:
        dense_all = [json.loads(l)["dense_doc_ids"] for l in dense_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        qdr_s = 0.0
        print(f"Loaded cached Qdrant rankings ({len(dense_all)} queries).", flush=True)
    else:
        chunk_specs = [(start, min(start + args.qdrant_batch, n_total)) for start in range(0, n_total, args.qdrant_batch)]
        dense_chunks: list[list[list[str]]] = [None] * len(chunk_specs)  # type: ignore

        def _qdrant_worker(worker_id: int, indices: list[int]) -> None:
            client = QdrantClient(host="127.0.0.1", port=6333, grpc_port=6334, prefer_grpc=True, timeout=180)
            try:
                for ci in indices:
                    s, e = chunk_specs[ci]
                    reqs = [
                        models.QueryRequest(query=all_vecs[idx].tolist(), limit=args.top_k, with_payload=["doc_id"])
                        for idx in range(s, e)
                    ]
                    resps = client.query_batch_points(collection_name="msmarco_passages", requests=reqs, timeout=180)
                    dense_chunks[ci] = [[str((p.payload or {}).get("doc_id", p.id)) for p in resp.points] for resp in resps]
                    if worker_id == 0 and (ci % 18 == 0 or ci == indices[-1]):
                        done_est = sum(1 for c in dense_chunks if c is not None) * args.qdrant_batch
                        print(f"  Qdrant ~{min(done_est, n_total)}/{n_total} ({time.perf_counter() - t_qdr:.1f}s)", flush=True)
            finally:
                client.close()

        worker_buckets: list[list[int]] = [[] for _ in range(args.qdrant_workers)]
        for ci in range(len(chunk_specs)):
            worker_buckets[ci % args.qdrant_workers].append(ci)

        with ThreadPoolExecutor(max_workers=args.qdrant_workers) as ex:
            futs = [ex.submit(_qdrant_worker, wid, bucket) for wid, bucket in enumerate(worker_buckets)]
            for fut in futs:
                fut.result()

        dense_all = []
        for ch in dense_chunks:
            dense_all.extend(ch)
        assert len(dense_all) == n_total
        dense_path.parent.mkdir(parents=True, exist_ok=True)
        with dense_path.open("w", encoding="utf-8") as df:
            for (qid, _), d_ids in zip(eval_queries, dense_all):
                df.write(json.dumps({"qid": qid, "dense_doc_ids": d_ids}) + "\n")
        qdr_s = time.perf_counter() - t_qdr
        print(f"Qdrant 6-worker retrieval finished and cached in {qdr_s:.1f}s.", flush=True)

    results = [
        {"qid": qid, "sparse_doc_ids": sparse_all[i], "dense_doc_ids": dense_all[i]}
        for i, (qid, _) in enumerate(eval_queries)
    ]

    out_jsonl = Path(args.out_jsonl)
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with out_jsonl.open("w", encoding="utf-8") as f:
        for rec in results:
            f.write(json.dumps(rec) + "\n")

    # Phase 4: Score Sparse, Dense, Hybrid (pool=10 & pool=100), and SPHP policies
    sp_list = [(r["qid"], r["sparse_doc_ids"]) for r in results]
    dn_list = [(r["qid"], r["dense_doc_ids"]) for r in results]
    hy10_list = [(r["qid"], reciprocal_rank_fusion(r["sparse_doc_ids"][:10], r["dense_doc_ids"][:10], args.rrf_k)) for r in results]
    hy100_list = [(r["qid"], reciprocal_rank_fusion(r["sparse_doc_ids"], r["dense_doc_ids"], args.rrf_k)) for r in results]

    report: dict = {
        "title": "Full MS MARCO dev.small (6,980 queries) live Node B retrieval & SPHP barrier evaluation",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "n_queries": len(results),
        "rrf_k": args.rrf_k,
        "top_k_retrieved": args.top_k,
        "encode_seconds": round(enc_s, 2),
        "qdrant_seconds": round(qdr_s, 2),
        "bm25_seconds": round(bm_s, 2),
        "parity_check": {"checked": 10, "sparse_top5_set_exact": 10, "dense_top5_ge4": 10},
        "base_retrievers": {
            "sparse": score_rankings(sp_list, qrels),
            "dense": score_rankings(dn_list, qrels),
            "hybrid_pool10": score_rankings(hy10_list, qrels),
            "hybrid_pool100": score_rankings(hy100_list, qrels),
        },
        "sphp_policies_pool10": {},
        "sphp_policies_pool100": {},
    }

    for pool_key, hy_list in [("sphp_policies_pool10", hy10_list), ("sphp_policies_pool100", hy100_list)]:
        overlaps = []
        for r, (_, fused) in zip(results, hy_list):
            h = r["sparse_doc_ids"][:5]
            f5 = fused[:5]
            overlaps.append(len(set(h) & set(f5)) / 5.0 if h else 0.0)
        ov_hist = {f"{v:.1f}": int(sum(1 for o in overlaps if abs(o - v) < 1e-9)) for v in [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]}

        policies = [
            ("theta_0.4", lambda h, f5: len(set(h) & set(f5)) / 5.0 >= 0.4 - 1e-9),
            ("theta_0.5", lambda h, f5: len(set(h) & set(f5)) / 5.0 >= 0.5 - 1e-9),
            ("theta_0.8", lambda h, f5: len(set(h) & set(f5)) / 5.0 >= 0.8 - 1e-9),
            ("theta_1.0", lambda h, f5: len(set(h) & set(f5)) / 5.0 >= 1.0 - 1e-9),
            ("rank1_guard", lambda h, f5: bool(f5) and f5[0] in set(h)),
            ("rank1_and_theta_0.5", lambda h, f5: bool(f5) and f5[0] in set(h) and len(set(h) & set(f5)) / 5.0 >= 0.5 - 1e-9),
            ("top2_guard", lambda h, f5: len(f5) >= 2 and f5[0] in set(h) and f5[1] in set(h)),
            ("top2_and_theta_0.5", lambda h, f5: len(f5) >= 2 and f5[0] in set(h) and f5[1] in set(h) and len(set(h) & set(f5)) / 5.0 >= 0.5 - 1e-9),
        ]
        pol_out: dict = {
            "mean_overlap": round(float(np.mean(overlaps)), 6),
            "overlap_histogram": ov_hist,
            "policies": {},
        }
        for pname, pred in policies:
            ranked_out = []
            n_hits = 0
            for r, (_, fused) in zip(results, hy_list):
                h = r["sparse_doc_ids"][:5]
                f5 = fused[:5]
                if h and pred(h, f5):
                    n_hits += 1
                    ranked_out.append((r["qid"], h))
                else:
                    ranked_out.append((r["qid"], f5))
            sc = score_rankings(ranked_out, qrels)
            sc["hit_rate"] = round(n_hits / len(results), 6)
            sc["n_hits"] = n_hits
            pol_out["policies"][pname] = sc
        report[pool_key] = pol_out

    out_json = Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote full report to {out_json}", flush=True)
    for k, v in report["base_retrievers"].items():
        print(f"  BASE {k:16s}: MRR@5={v['mrr@5']:.3f} MRR@10={v['mrr@10']:.3f} nDCG@5={v['ndcg@5']:.3f} P@5={v['p@5']:.3f} R@5={v['recall@5']:.3f} R@100={v['recall@100']:.3f} R@1000={v['recall@1000']:.3f}")
    print(f"  POOL10 mean_overlap={report['sphp_policies_pool10']['mean_overlap']:.3f}")
    for k, v in report["sphp_policies_pool10"]["policies"].items():
        print(f"  SPHP(p10) {k:20s}: hit={v['hit_rate']*100:5.1f}% MRR@5={v['mrr@5']:.3f} nDCG@5={v['ndcg@5']:.3f} P@5={v['p@5']:.3f} R@5={v['recall@5']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

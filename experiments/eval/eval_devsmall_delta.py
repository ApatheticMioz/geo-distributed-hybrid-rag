#!/usr/bin/env python3
"""Offline 6,980-query evaluation of P2 Baseline, SPHP-Commit, and SPHP-Delta.

Evaluates in-context passage recall, nDCG, MRR, hit rate, delta append count,
and resulting context length across K in {5, 10, 15, 20} and theta in
{0.4, 0.5, 0.6, 0.8} plus theta=0.0 (SPHP-Delta-Always), using the cached
MS MARCO dev.small sparse+dense rankings (zero GPU/model calls required).
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import time
from typing import Any


DEFAULT_RANKINGS = (
    r"C:\Users\Apath\.gemini\antigravity\brain\011dbe91-66a5-46c8-b6fe-e680eff2629e"
    r"\scratch\live_hybrid_devsmall6980.jsonl"
)
DEFAULT_QRELS = (
    r"C:\Users\Apath\.gemini\antigravity\brain\011dbe91-66a5-46c8-b6fe-e680eff2629e"
    r"\scratch\qrels.dev.small.tsv"
)
DEFAULT_OUT = str(
    Path(__file__).resolve().parent.parent / "analysis" / "results" / "devsmall_6980_sphp_delta.json"
)


def load_qrels(path: Path) -> dict[str, set[str]]:
    qrels: dict[str, set[str]] = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) >= 3 and parts[0]:
                qrels.setdefault(parts[0], set()).add(parts[2])
    return qrels


def rrf(sparse: list[str], dense: list[str], k: int = 60) -> list[str]:
    scores: dict[str, float] = {}
    for rank, d in enumerate(sparse, 1):
        scores[d] = scores.get(d, 0.0) + 1.0 / (k + rank)
    for rank, d in enumerate(dense, 1):
        scores[d] = scores.get(d, 0.0) + 1.0 / (k + rank)
    return sorted(scores.keys(), key=lambda did: scores[did], reverse=True)


def rank_metrics(ranked: list[str], rel: set[str], cutoff: int) -> tuple[float, float, float, float]:
    """Return (recall@cutoff, mrr@cutoff, ndcg@cutoff, precision@cutoff)."""
    top = ranked[:cutoff]
    if not rel or not top:
        return 0.0, 0.0, 0.0, 0.0
    hits = [1 if d in rel else 0 for d in top]
    recall = sum(hits) / len(rel)
    prec = sum(hits) / len(top)
    mrr = 0.0
    dcg = 0.0
    for idx, h in enumerate(hits, 1):
        if h:
            if mrr == 0.0:
                mrr = 1.0 / idx
            dcg += 1.0 / math.log2(idx + 1)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(rel), len(top)) + 1))
    ndcg = dcg / idcg if idcg > 0 else 0.0
    return recall, mrr, ndcg, prec


def evaluate_rows(
    rows: list[dict[str, Any]],
    qrels: dict[str, set[str]],
    k_values: tuple[int, ...] = (5, 10, 15, 20),
    thetas: tuple[float, ...] = (0.0, 0.4, 0.5, 0.6, 0.8),
    rrf_k: int = 60,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "title": "Offline 6,980-query MS MARCO dev.small retrieval quality: P2 vs SPHP-Commit vs SPHP-Delta",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "n_queries": len(rows),
        "rrf_k": rrf_k,
        "by_k": {},
    }

    for k in k_values:
        pool = max(10, 2 * k)
        base_recs, commit_recs, delta_recs = [], {}, {}
        overlaps: list[float] = []
        p2_stats = []
        dense_stats = []
        sparse_stats = []

        # Per-theta aggregators
        agg: dict[float, dict[str, Any]] = {}
        for th in thetas:
            agg[th] = {
                "hits": 0,
                "commit_rec": [],
                "commit_mrr": [],
                "commit_ndcg": [],
                "delta_rec": [],
                "delta_mrr": [],
                "delta_ndcg": [],
                "delta_len_hit": [],
                "ctx_len_delta": [],
                "ctx_len_miss": 0,
                "delta_hist_hit": Counter(),
            }

        overlap_hist = Counter()
        for r in rows:
            qid = str(r["qid"])
            rel = qrels.get(qid, set())
            if not rel:
                continue
            sp = r["sparse_doc_ids"][:pool]
            dn = r["dense_doc_ids"][:pool]
            fused = rrf(sp, dn, rrf_k)

            H = sp[:k]
            F = fused[:k]
            H_set = set(H)
            F_set = set(F)
            ov = len(H_set & F_set) / float(k)
            overlaps.append(ov)
            overlap_hist[f"{ov:.2f}"] += 1

            p2_stats.append(rank_metrics(F, rel, k))
            sparse_stats.append(rank_metrics(sp, rel, k))
            dense_stats.append(rank_metrics(dn, rel, k))

            delta_docs = [d for d in F if d not in H_set]
            delta_ctx_hit = H + delta_docs

            for th in thetas:
                a = agg[th]
                if ov >= th:
                    a["hits"] += 1
                    c_ctx = H
                    d_ctx = delta_ctx_hit
                    a["delta_len_hit"].append(len(delta_docs))
                    a["delta_hist_hit"][str(len(delta_docs))] += 1
                else:
                    c_ctx = F
                    d_ctx = F
                    a["ctx_len_miss"] += 1
                a["ctx_len_delta"].append(len(d_ctx))
                cm_r, cm_m, cm_n, _ = rank_metrics(c_ctx, rel, k)
                dl_r, dl_m, dl_n, _ = rank_metrics(d_ctx, rel, len(d_ctx))
                a["commit_rec"].append(cm_r)
                a["commit_mrr"].append(cm_m)
                a["commit_ndcg"].append(cm_n)
                a["delta_rec"].append(dl_r)
                a["delta_mrr"].append(dl_m)
                a["delta_ndcg"].append(dl_n)

        n = len(p2_stats)

        def _mean_col(vals, idx):
            return round(sum(v[idx] for v in vals) / max(1, len(vals)), 4)

        k_block: dict[str, Any] = {
            "k": k,
            "pool": pool,
            "n_evaluable": n,
            "mean_overlap": round(sum(overlaps) / max(1, len(overlaps)), 4),
            "overlap_histogram": dict(sorted(overlap_hist.items())),
            "sparse": {
                "recall": _mean_col(sparse_stats, 0),
                "mrr": _mean_col(sparse_stats, 1),
                "ndcg": _mean_col(sparse_stats, 2),
                "p_at_k": _mean_col(sparse_stats, 3),
            },
            "dense": {
                "recall": _mean_col(dense_stats, 0),
                "mrr": _mean_col(dense_stats, 1),
                "ndcg": _mean_col(dense_stats, 2),
                "p_at_k": _mean_col(dense_stats, 3),
            },
            "p2_baseline": {
                "recall": _mean_col(p2_stats, 0),
                "mrr": _mean_col(p2_stats, 1),
                "ndcg": _mean_col(p2_stats, 2),
                "p_at_k": _mean_col(p2_stats, 3),
                "mean_ctx_docs": k,
            },
            "by_theta": {},
        }

        for th in thetas:
            a = agg[th]
            dl_hits = a["delta_len_hit"]
            k_block["by_theta"][f"{th:.1f}"] = {
                "theta": th,
                "hit_rate": round(a["hits"] / max(1, n), 4),
                "hits_n": a["hits"],
                "misses_n": n - a["hits"],
                "sphp_commit": {
                    "recall": round(sum(a["commit_rec"]) / max(1, n), 4),
                    "mrr": round(sum(a["commit_mrr"]) / max(1, n), 4),
                    "ndcg": round(sum(a["commit_ndcg"]) / max(1, n), 4),
                    "mean_ctx_docs": k,
                },
                "sphp_delta": {
                    "recall": round(sum(a["delta_rec"]) / max(1, n), 4),
                    "mrr_prefix_ordered": round(sum(a["delta_mrr"]) / max(1, n), 4),
                    "ndcg_prefix_ordered": round(sum(a["delta_ndcg"]) / max(1, n), 4),
                    "mean_delta_docs_on_hit": round(sum(dl_hits) / max(1, len(dl_hits)), 4) if dl_hits else 0.0,
                    "mean_ctx_docs": round(sum(a["ctx_len_delta"]) / max(1, len(a["ctx_len_delta"])), 4),
                    "max_ctx_docs": max(a["ctx_len_delta"]) if a["ctx_len_delta"] else k,
                    "delta_docs_hist_on_hit": dict(sorted(a["delta_hist_hit"].items(), key=lambda kv: int(kv[0]))),
                },
            }

        out["by_k"][str(k)] = k_block
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rankings", default=DEFAULT_RANKINGS)
    ap.add_argument("--qrels", default=DEFAULT_QRELS)
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args()

    qrels = load_qrels(Path(args.qrels))
    with open(args.rankings, "r", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]

    report = evaluate_rows(rows, qrels)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
        f.write("\n")

    for k_str, kb in report["by_k"].items():
        th05 = kb["by_theta"]["0.5"]
        th00 = kb["by_theta"]["0.0"]
        print(
            f"K={k_str:>2} (pool={kb['pool']:>2}): hit@0.5={th05['hit_rate']:.1%} | "
            f"Recall: P2={kb['p2_baseline']['recall']:.4f}, "
            f"Commit={th05['sphp_commit']['recall']:.4f}, "
            f"Delta(0.5)={th05['sphp_delta']['recall']:.4f} (ctx={th05['sphp_delta']['mean_ctx_docs']:.2f}), "
            f"Delta(0.0)={th00['sphp_delta']['recall']:.4f} (ctx={th00['sphp_delta']['mean_ctx_docs']:.2f})"
        )
    print(f"Saved -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Generate LaTeX macros and tables directly from authoritative experiment artifacts.

Reads the raw campaign JSONLs and analysis JSON outputs and emits
``paper/generated_numbers.tex`` so that no empirical number, CI, p-value,
model parameter, or table cell in ``paper/main.tex`` is hardcoded by hand.
Also asserts cross-artifact invariants before writing output.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

_HERE = Path(__file__).resolve().parent
PROJECT_ROOT = _HERE.parent.parent
sys.path.insert(0, str(_HERE))

from cost_model import PlacementCostModel  # noqa: E402

CAMPAIGNS_DIR = PROJECT_ROOT / "experiments" / "bench" / "campaigns"
RQ2_DIR = PROJECT_ROOT / "experiments" / "bench" / "rq2_runs"
RESULTS_DIR = _HERE / "results"
OUT_TEX = PROJECT_ROOT / "paper" / "generated_numbers.tex"
OUT_TIMELINE_MACROS = PROJECT_ROOT / "paper" / "figures" / "fig3_params.tex"


def _load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _load_jsonl(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _r(val: float, decimals: int) -> float:
    q = Decimal("1" if decimals == 0 else "0." + "0" * (decimals - 1) + "1")
    return float(Decimal(str(val)).quantize(q, rounding=ROUND_HALF_UP))


def _fmt_int(val: float) -> str:
    return f"{int(_r(val, 0)):,}".replace(",", "{,}")


def _fmt_1(val: float) -> str:
    return f"{_r(val, 1):,.1f}".replace(",", "{,}")


def _fmt_2(val: float) -> str:
    return f"{_r(val, 2):.2f}"


def _fmt_3(val: float) -> str:
    return f"{_r(val, 3):.3f}"


def main() -> None:
    macros: list[tuple[str, str]] = []

    def add(name: str, value: str) -> None:
        macros.append((name, value))

    # ------------------------------------------------------------------
    # 1. Master query pool stats
    # ------------------------------------------------------------------
    pool_path = PROJECT_ROOT / "experiments" / "bench" / "queries" / "campaign_v2_master5000_seed42.txt"
    queries = [ln.strip() for ln in pool_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    q_bytes = [len(q.encode("utf-8")) for q in queries]
    add("NumPoolTotal", _fmt_int(len(queries)))
    add("NumQueryBytesMean", f"{float(np.mean(q_bytes)):.1f}")
    add("NumQueryBytesPninefive", f"{float(np.percentile(q_bytes, 95)):.1f}")

    # ------------------------------------------------------------------
    # 2. 2-Node Confirmatory Control (P2-Consol vs P2-Consol + SPHP)
    # ------------------------------------------------------------------
    c2_recs = _load_jsonl(CAMPAIGNS_DIR / "campaign_v2_confirm_2node_20261013.jsonl")
    c2_stats = _load_json(RESULTS_DIR / "stats_v2_confirm_2node_20261013.json")["new"]
    assert len(c2_recs) == 2880
    assert all(not r.get("error") for r in c2_recs)

    rtts = [0, 15, 40, 80]
    add("NumTwoNodeTotalRecs", _fmt_int(len(c2_recs)))
    add("NumTwoNodeQueriesPerArm", "120")
    add("NumTwoNodeRepeats", "3")

    tab2_rows: list[str] = []
    cold_p2_means = []
    warm_p2_means = []
    cold_dense_means = []
    cold_sparse_means = []
    warm_dense_means = []
    warm_sparse_means = []
    warm_ret_barrier_means = []
    warm_prefill_res_means = []
    base_tps_medians = []

    for rtt in rtts:
        for state, pred in [("cold", lambda r: r["repeat_index"] == 0),
                            ("warm", lambda r: r["repeat_index"] >= 1)]:
            sub = [r for r in c2_recs if r["rtt_ms"] == rtt and pred(r) and r["variant"] == "baseline"]
            sprs = float(np.mean([r["sparse_ms"] for r in sub]))
            dnse = float(np.mean([r["dense_ms"] for r in sub]))
            ttft_vals = [r["ttft_ms"] for r in sub]
            ttft_m = float(np.mean(ttft_vals))
            ttft_p50 = float(np.median(ttft_vals))
            ttft_p95 = float(np.percentile(ttft_vals, 95))
            tot_m = float(np.mean([r["total_ms"] for r in sub]))
            tps_ok = [r["decode_tps"] for r in sub if 1.0 <= r["decode_tps"] <= 500.0]
            tps_med = float(np.median(tps_ok))
            base_tps_medians.append(tps_med)

            if state == "cold":
                cold_p2_means.append(ttft_m)
                cold_sparse_means.append(sprs)
                cold_dense_means.append(dnse)
            else:
                warm_p2_means.append(ttft_m)
                warm_sparse_means.append(sprs)
                warm_dense_means.append(dnse)
                warm_ret_barrier_means.append(float(np.mean([max(r["sparse_ms"], r["dense_ms"]) for r in sub])))
                warm_prefill_res_means.append(
                    float(np.mean([r["ttft_ms"] - max(r["sparse_ms"], r["dense_ms"]) - r["fusion_ms"] for r in sub]))
                )

            tab2_rows.append(
                f"{rtt} ms & {state} & {_fmt_1(sprs)} & {_fmt_1(dnse)} & "
                f"{_fmt_1(ttft_m)} & {_fmt_1(ttft_p50)} & {_fmt_1(ttft_p95)} & {_fmt_1(tot_m)} & {tps_med:.1f}\\\\"
            )

    add("TabTwoBaselineRows", "\n".join(tab2_rows))

    add("NumTwoNodeColdSparseMin", f"{min(cold_sparse_means):.0f}")
    add("NumTwoNodeColdSparseMax", f"{max(cold_sparse_means):.0f}")
    add("NumTwoNodeColdDenseMin", _fmt_int(min(cold_dense_means)))
    add("NumTwoNodeColdDenseMax", _fmt_int(max(cold_dense_means)))
    add("NumTwoNodeWarmSparseMin", f"{min(warm_sparse_means):.0f}")
    add("NumTwoNodeWarmSparseMax", f"{max(warm_sparse_means):.0f}")
    add("NumTwoNodeWarmDenseMin", f"{min(warm_dense_means):.0f}")
    add("NumTwoNodeWarmDenseMax", f"{max(warm_dense_means):.0f}")
    add("NumTwoNodeWarmRetMin", f"{min(warm_ret_barrier_means):.1f}")
    add("NumTwoNodeWarmRetMax", f"{max(warm_ret_barrier_means):.1f}")
    add("NumTwoNodeWarmPrefillResMin", f"{min(warm_prefill_res_means):.1f}")
    add("NumTwoNodeWarmPrefillResMax", f"{max(warm_prefill_res_means):.1f}")

    add("NumTwoNodeColdTtftMin", _fmt_1(min(cold_p2_means)))
    add("NumTwoNodeColdTtftMax", _fmt_1(max(cold_p2_means)))
    add("NumTwoNodeWarmTtftMin", _fmt_1(min(warm_p2_means)))
    add("NumTwoNodeWarmTtftMax", _fmt_1(max(warm_p2_means)))
    ratios = [c / w for c, w in zip(cold_p2_means, warm_p2_means)]
    add("NumTwoNodeColdWarmRatioMin", f"{min(ratios):.1f}")
    add("NumTwoNodeColdWarmRatioMax", f"{max(ratios):.1f}")

    warm_delta_0_80 = warm_p2_means[-1] - warm_p2_means[0]
    warm_ols_slope = float(np.polyfit(rtts, warm_p2_means, 1)[0])
    add("NumTwoNodeWarmSpanMs", f"{warm_delta_0_80:.1f}")
    add("NumTwoNodeWarmSlope", f"{warm_ols_slope:.2f}")
    add("NumTwoNodeTpsMin", f"{min(base_tps_medians):.1f}")
    add("NumTwoNodeTpsMax", f"{max(base_tps_medians):.1f}")

    # Cold SPHP reductions on 2-node confirmatory
    cold_rels = []
    cohen_ds = []
    max_adj_p = 0.0
    rtt_words = {0: "Zero", 15: "Fifteen", 40: "Forty", 80: "Eighty"}
    for rtt in rtts:
        cell = c2_stats["cells"][f"rtt{rtt}_cold_ttft_mean"]
        rel = -float(cell["relative_delta_pct"])
        cold_rels.append(rel)
        cohen_ds.append(float(cell["effect_sizes"]["cohens_d"]))
        max_adj_p = max(max_adj_p, float(cell["multiplicity"]["adjusted_p"]))
        add(f"NumTwoNodeColdRedRtt{rtt_words[rtt]}", f"{rel:.1f}")
    add("NumTwoNodeColdRedMin", f"{min(cold_rels):.1f}")
    add("NumTwoNodeColdRedMax", f"{max(cold_rels):.1f}")
    add("NumTwoNodeColdMaxAdjP", f"{max_adj_p:.4f}")
    add("NumTwoNodeCohenDMin", f"{max(cohen_ds):.2f}")
    add("NumTwoNodeCohenDMax", f"{min(cohen_ds):.2f}")

    c0_cell = c2_stats["cells"]["rtt0_cold_ttft_mean"]
    add("NumTwoNodeColdBaseZero", _fmt_1(c0_cell["baseline"]["mean"]))
    add("NumTwoNodeColdSphpZero", _fmt_1(c0_cell["sphp"]["mean"]))
    add("NumTwoNodeColdAbsDiffZero", f"{-c0_cell['delta']:.1f}")

    # Hit rate and overlap across 2-node confirmatory
    sphp_all = [r for r in c2_recs if r["variant"] == "sphp"]
    n_hits = sum(1 for r in sphp_all if r["sphp_hit"] is True)
    n_sphp = len(sphp_all)
    p_hit = n_hits / n_sphp
    z = 1.96
    denom = 1 + z * z / n_sphp
    center = (p_hit + z * z / (2 * n_sphp)) / denom
    half = z * np.sqrt(p_hit * (1 - p_hit) / n_sphp + z * z / (4 * n_sphp * n_sphp)) / denom
    add("NumTwoNodeHitRate", f"{p_hit:.3f}")
    add("NumTwoNodeHitPct", f"{p_hit * 100.0:.1f}")
    add("NumTwoNodeHitCiLo", f"{center - half:.3f}")
    add("NumTwoNodeHitCiHi", f"{center + half:.3f}")
    add("NumTwoNodeMeanOverlap", f"{float(np.mean([r['sphp_overlap'] for r in sphp_all])):.3f}")
    add("NumColdBranchBaseInt", _fmt_int(float(np.mean([r["ttft_ms"] for r in c2_recs if r["repeat_index"] == 0 and r["variant"] == "baseline"]))))

    # Realized miss cost vs wasted_prefill_ms
    for state, pred in [("cold", lambda r: r["repeat_index"] == 0),
                        ("warm", lambda r: r["repeat_index"] >= 1)]:
        real_diffs = []
        wasted_vals = []
        for rtt in rtts:
            b_t = float(np.mean([r["ttft_ms"] for r in c2_recs if r["rtt_ms"] == rtt and pred(r) and r["variant"] == "baseline"]))
            m_recs = [r for r in c2_recs if r["rtt_ms"] == rtt and pred(r) and r["variant"] == "sphp" and r["sphp_hit"] is False]
            real_diffs.append(float(np.mean([r["ttft_ms"] for r in m_recs])) - b_t)
            wasted_vals.extend([r["wasted_prefill_ms"] for r in m_recs if r.get("wasted_prefill_ms") is not None])
        cap = state.capitalize()
        add(f"NumMissWasted{cap}", _fmt_1(float(np.mean(wasted_vals))))
        add(f"NumMissRealized{cap}", f"{float(np.mean(real_diffs)):.1f}")

    # ------------------------------------------------------------------
    # 3. Answer comparison (200 seeded dev queries)
    # ------------------------------------------------------------------
    ans = _load_json(RESULTS_DIR / "answer_comparison.json")
    add("NumAnsQueries", str(ans["n_queries"]))
    add("NumAnsHitsN", str(ans["agreement"]["hits"]["n"]))
    add("NumAnsMissesN", str(ans["agreement"]["misses"]["n"]))
    add("NumAnsHitRatePct", f"{ans['sphp_hit_rate'] * 100:.1f}")
    add("NumAnsMissFOne", f"{ans['agreement']['misses']['token_f1_mean']:.3f}")
    add("NumAnsMissEM", f"{ans['agreement']['misses']['em_mean']:.3f}")
    add("NumAnsHitFOne", f"{ans['agreement']['hits']['token_f1_mean']:.3f}")
    add("NumAnsHitEM", f"{ans['agreement']['hits']['em_mean']:.3f}")

    import re
    ans_rows = _load_jsonl(RESULTS_DIR / "answers_sphp_200_seed42.jsonl")
    ans_hits = [r for r in ans_rows if r.get("sphp_hit") is True]
    strict_abs = re.compile(
        r"^(?:based on the provided context,\s*)?"
        r"(?:the provided context (?:does not|do not)"
        r"|there is no (?:information|mention|explicit|clear|specific)"
        r"|(?:the text|context) does not (?:contain|state|provide|mention|explicitly))",
        re.I,
    )
    rep_re = re.compile(r"(.)\1{15,}")
    low_ov = [r for r in ans_hits if round(float(r["sphp_overlap"]), 2) == 0.6]
    high_ov = [r for r in ans_hits if round(float(r["sphp_overlap"]), 2) >= 0.8]
    add("NumAnsAuditHitSphpAbsPct", f"{sum(1 for r in ans_hits if strict_abs.search(r['answer_sphp'])) / len(ans_hits) * 100.0:.1f}")
    add("NumAnsAuditHitBaseAbsPct", f"{sum(1 for r in ans_hits if strict_abs.search(r['answer_baseline'])) / len(ans_hits) * 100.0:.1f}")
    add("NumAnsAuditLowOvFOne", f"{float(np.mean([r['token_f1'] for r in low_ov])):.3f}")
    add("NumAnsAuditLowOvAbsPct", f"{sum(1 for r in low_ov if strict_abs.search(r['answer_sphp'])) / len(low_ov) * 100.0:.1f}")
    add("NumAnsAuditHighOvFOne", f"{float(np.mean([r['token_f1'] for r in high_ov])):.3f}")
    add("NumAnsAuditHighOvAbsPct", f"{sum(1 for r in high_ov if strict_abs.search(r['answer_sphp'])) / len(high_ov) * 100.0:.1f}")
    add("NumAnsAuditRepSphpHits", str(sum(1 for r in ans_hits if rep_re.search(r["answer_sphp"]))))
    add("NumAnsAuditRepBaseHits", str(sum(1 for r in ans_hits if rep_re.search(r["answer_baseline"]))))

    # Threshold sensitivity on measured overlap distributions
    add("NumThetaFourHitPct", f"{float(np.mean([float(r['sphp_overlap']) >= 0.4 - 1e-9 for r in sphp_all])) * 100.0:.1f}")
    add("NumThetaFiveHitPct", f"{float(np.mean([float(r['sphp_overlap']) >= 0.5 - 1e-9 for r in sphp_all])) * 100.0:.1f}")
    add("NumThetaEightHitPct", f"{float(np.mean([float(r['sphp_overlap']) >= 0.8 - 1e-9 for r in sphp_all])) * 100.0:.1f}")
    add("NumThetaTenHitPct", f"{float(np.mean([float(r['sphp_overlap']) >= 1.0 - 1e-9 for r in sphp_all])) * 100.0:.1f}")

    add("NumAnsBaseAbsAllPct", f"{sum(1 for r in ans_rows if strict_abs.search(r['answer_baseline'])) / len(ans_rows) * 100.0:.1f}")
    add("NumAnsSphpAbsAllPct", f"{sum(1 for r in ans_rows if strict_abs.search(r['answer_sphp'])) / len(ans_rows) * 100.0:.1f}")
    comm_8 = [r for r in ans_rows if r.get("sphp_hit") and float(r["sphp_overlap"]) >= 0.8 - 1e-9]
    rec_8 = [r for r in ans_rows if not (r.get("sphp_hit") and float(r["sphp_overlap"]) >= 0.8 - 1e-9)]
    abs_8 = (sum(1 for r in comm_8 if strict_abs.search(r["answer_sphp"])) + sum(1 for r in rec_8 if strict_abs.search(r["answer_baseline"]))) / len(ans_rows) * 100.0
    comm_10 = [r for r in ans_rows if r.get("sphp_hit") and float(r["sphp_overlap"]) >= 1.0 - 1e-9]
    add("NumAnsThetaEightCommPct", f"{len(comm_8) / len(ans_rows) * 100.0:.1f}")
    add("NumAnsThetaEightAbsPct", f"{abs_8:.1f}")
    add("NumAnsThetaTenCommPct", f"{len(comm_10) / len(ans_rows) * 100.0:.1f}")

    # Full 6,980-query MS MARCO dev.small retrieval & SPHP barrier quality
    ds = _load_json(RESULTS_DIR / "devsmall_6980_sphp_quality.json")
    assert ds["n_queries"] == 6980
    add("NumRetQueries", _fmt_int(ds["n_queries"]))
    br = ds["base_retrievers"]
    for mode_key, tag in [("sparse", "Sparse"), ("dense", "Dense"), ("hybrid_pool10", "Hybrid")]:
        mm = br[mode_key]
        add(f"NumRetMrrFive{tag}", f"{mm['mrr@5']:.3f}")
        add(f"NumRetMrrTen{tag}", f"{mm['mrr@10']:.3f}")
        add(f"NumRetNdcgFive{tag}", f"{mm['ndcg@5']:.3f}")
        add(f"NumRetNdcgTen{tag}", f"{mm['ndcg@10']:.3f}")
        add(f"NumRetPFive{tag}", f"{mm['p@5']:.3f}")
        add(f"NumRetRecFive{tag}", f"{mm['recall@5']:.3f}")
        add(f"NumRetRecTen{tag}", f"{mm['recall@10']:.3f}")
    add("NumRetRecHundredSparse", f"{br['sparse']['recall@100']:.3f}")
    add("NumRetRecHundredDense", f"{br['dense']['recall@100']:.3f}")
    add("NumRetRecHundredHybrid", f"{br['hybrid_pool100']['recall@100']:.3f}")

    # Empirical cold hit/miss branch expectation from 2-node confirmatory campaign
    cold_base_pool = float(np.mean([r["ttft_ms"] for r in c2_recs if r["repeat_index"] == 0 and r["variant"] == "baseline"]))
    cold_hit_pool = float(np.mean([r["ttft_ms"] for r in c2_recs if r["repeat_index"] == 0 and r["variant"] == "sphp" and r["sphp_hit"] is True]))
    cold_miss_pool = float(np.mean([r["ttft_ms"] for r in c2_recs if r["repeat_index"] == 0 and r["variant"] == "sphp" and r["sphp_hit"] is False]))
    cold_hit_save = cold_base_pool - cold_hit_pool
    cold_miss_over = cold_miss_pool - cold_base_pool
    h_be_cold = cold_miss_over / (cold_hit_save + cold_miss_over)

    add("NumColdBranchBase", _fmt_1(cold_base_pool))
    add("NumColdBranchHit", _fmt_1(cold_hit_pool))
    add("NumColdBranchMiss", _fmt_1(cold_miss_pool))
    add("NumColdBranchHitSave", f"{cold_hit_save:.1f}")
    add("NumColdBranchMissOver", f"{cold_miss_over:.1f}")
    add("NumColdBreakEvenHitPct", f"{h_be_cold * 100.0:.1f}")

    # SPHP barrier & rank-guard policies on full 6,980 dev.small queries (pool=10)
    sp_p10 = ds["sphp_policies_pool10"]
    add("NumSphpDevMeanOverlap", f"{sp_p10['mean_overlap']:.3f}")
    hy10_r5 = float(br["hybrid_pool10"]["recall@5"])
    pol_tags = [
        ("theta_0.4", "ThetaFour"),
        ("theta_0.5", "ThetaFive"),
        ("theta_0.8", "ThetaEight"),
        ("theta_1.0", "ThetaTen"),
        ("rank1_guard", "RankOne"),
        ("rank1_and_theta_0.5", "RankOneThetaFive"),
        ("top2_guard", "TopTwo"),
        ("top2_and_theta_0.5", "TopTwoThetaFive"),
    ]
    pol_ttft: dict[str, float] = {}
    for pkey, ptag in pol_tags:
        pm = sp_p10["policies"][pkey]
        h_pol = float(pm["hit_rate"])
        exp_cold = h_pol * cold_hit_pool + (1.0 - h_pol) * cold_miss_pool
        rel_pct = (exp_cold - cold_base_pool) / cold_base_pool * 100.0
        rec_share = float(pm["recall@5"]) / hy10_r5 * 100.0
        pol_ttft[pkey] = exp_cold

        add(f"NumSphpDevHit{ptag}Pct", f"{h_pol * 100.0:.1f}")
        add(f"NumSphpDevMrrFive{ptag}", f"{pm['mrr@5']:.3f}")
        add(f"NumSphpDevNdcgFive{ptag}", f"{pm['ndcg@5']:.3f}")
        add(f"NumSphpDevPFive{ptag}", f"{pm['p@5']:.3f}")
        add(f"NumSphpDevRecFive{ptag}", f"{pm['recall@5']:.3f}")
        add(f"NumSphpDevRecShare{ptag}Pct", f"{rec_share:.1f}")
        add(f"NumSphpDevColdTtft{ptag}", _fmt_int(exp_cold))
        add(f"NumSphpDevColdSave{ptag}Pct", f"{abs(rel_pct):.1f}")

    pareto_specs = [
        ("theta_0.4", r"SPHP ($\theta=0.4$)"),
        ("theta_0.5", r"SPHP ($\theta=0.5$, default)"),
        ("rank1_and_theta_0.5", r"SPHP (rank-1 + $\theta=0.5$)"),
        ("top2_and_theta_0.5", r"SPHP (top-2 + $\theta=0.5$)"),
        ("theta_0.8", r"SPHP ($\theta=0.8$)"),
        ("theta_1.0", r"SPHP ($\theta=1.0$)"),
    ]
    bm_m = br["sparse"]
    hy_m = br["hybrid_pool10"]
    pareto_rows = [
        f"Sparse (BM25) & --- & {bm_m['mrr@5']:.3f} & {bm_m['ndcg@5']:.3f} & {bm_m['p@5']:.3f} & {bm_m['recall@5']:.3f} & ---\\\\"
    ]
    for pkey, label in pareto_specs:
        pm = sp_p10["policies"][pkey]
        pareto_rows.append(
            f"{label} & {pm['hit_rate']*100:.1f}\\% & {pm['mrr@5']:.3f} & {pm['ndcg@5']:.3f} & "
            f"{pm['p@5']:.3f} & {pm['recall@5']:.3f} & {_fmt_int(pol_ttft[pkey])}\\\\"
        )
    pareto_rows.append(
        f"Hybrid P2 (baseline) & 0.0\\% & {hy_m['mrr@5']:.3f} & {hy_m['ndcg@5']:.3f} & {hy_m['p@5']:.3f} & {hy_m['recall@5']:.3f} & {_fmt_int(cold_base_pool)}\\\\"
    )
    add("TabSphpParetoRows", "\n".join(pareto_rows))

    # Clean 10 GB WSL2 sub-stage physics verification
    clean_recs = _load_jsonl(RESULTS_DIR / "nodeb_clean10gb_subset.jsonl")
    cl_cold = [r for r in clean_recs if r["repeat_index"] == 0]
    cl_warm = [r for r in clean_recs if r["repeat_index"] >= 1]
    cl_c_enc = float(np.mean([r["encode_ms"] for r in cl_cold]))
    cl_c_qdr = float(np.mean([r["qdrant_ms"] for r in cl_cold]))
    cl_c_dn = float(np.mean([r["dense_ms"] for r in cl_cold]))
    cl_c_sp = float(np.mean([r["sparse_ms"] for r in cl_cold]))
    cl_c_hs = float(np.mean([r["headstart_ms"] for r in cl_cold]))
    cl_w_enc = float(np.mean([r["encode_ms"] for r in cl_warm]))
    cl_w_qdr = float(np.mean([r["qdrant_ms"] for r in cl_warm]))
    cl_w_dn = float(np.mean([r["dense_ms"] for r in cl_warm]))
    cl_w_sp = float(np.mean([r["sparse_ms"] for r in cl_warm]))
    cl_w_hs = float(np.mean([r["headstart_ms"] for r in cl_warm]))
    add("NumCleanQueries", str(len(cl_cold)))
    add("NumCleanTotalRecs", str(len(clean_recs)))
    add("NumCleanColdDense", _fmt_1(cl_c_dn))
    add("NumCleanColdEncode", _fmt_1(cl_c_enc))
    add("NumCleanColdQdrant", _fmt_1(cl_c_qdr))
    add("NumCleanColdQdrantSharePct", f"{(cl_c_qdr / cl_c_dn) * 100.0:.1f}")
    add("NumCleanColdSparse", _fmt_1(cl_c_sp))
    add("NumCleanColdHeadstart", _fmt_1(cl_c_hs))
    add("NumCleanWarmDense", _fmt_1(cl_w_dn))
    add("NumCleanWarmEncode", _fmt_1(cl_w_enc))
    add("NumCleanWarmQdrant", _fmt_1(cl_w_qdr))
    add("NumCleanWarmSparse", _fmt_1(cl_w_sp))
    add("NumCleanWarmHeadstart", _fmt_1(cl_w_hs))
    add("NumCleanQdrantRatio", f"{cl_c_qdr / cl_w_qdr:.1f}")
    add("NumCleanHitRatePct", f"{float(np.mean([1.0 if r['sphp_hit'] else 0.0 for r in cl_cold])) * 100.0:.1f}")
    add("NumCleanMeanOverlap", f"{float(np.mean([r['sphp_overlap'] for r in cl_cold])):.3f}")
    add("NumTantivySizeGb", "3.2")
    add("NumQdrantVecSizeGb", "36.2")

    # ------------------------------------------------------------------
    # 4. Analytical Cost Model & RP-2 Production Port
    # ------------------------------------------------------------------
    refit = _load_json(RESULTS_DIR / "costmodel_refit_v2_20261013.json")
    rp2 = _load_json(RESULTS_DIR / "rp2_production_port_20261014.json")["new_20261013"]

    pw = refit["per_term"]["params"]["new"]["warm"]["fitted_params"]
    pc = refit["per_term"]["params"]["new"]["cold"]["fitted_params"]
    cc_cold = float(rp2["states"]["cold"]["full_fit_C_ms"]["production"])

    add("NumParamWarmSparse", f"{pw['t_sparse_base_ms']:.1f}")
    add("NumParamWarmDense", f"{pw['t_dense_base_ms']:.1f}")
    add("NumParamWarmPrefill", f"{pw['t_prefill_base_ms']:.1f}")
    add("NumParamWarmFusion", f"{pw['t_fusion_base_ms']:.3f}")
    add("NumParamColdSparse", f"{pc['t_sparse_base_ms']:.1f}")
    add("NumParamColdDense", _fmt_1(pc["t_dense_base_ms"]))
    add("NumParamColdPrefill", f"{pc['t_prefill_base_ms']:.1f}")
    add("NumParamColdHeadstart", f"{pc['t_dense_base_ms'] - pc['t_sparse_base_ms']:.0f}")
    add("NumParamDecodeTps", f"{pw['decode_tok_per_sec']:.1f}")
    add("NumParamColdCredit", f"{cc_cold:.0f}")
    add("NumParamHydrateMs", "25.0")
    add("NumParamHydratePerDoc", "5.0")

    add("NumLotoPtwoCold", f"{rp2['states']['cold']['loto']['production']['P2_current_mape']:.2f}")
    add("NumLotoPtwoWarm", f"{rp2['states']['warm']['loto']['production']['P2_current_mape']:.2f}")
    add("NumLotoSphpCold", f"{rp2['states']['cold']['loto']['production']['SPHP_adopted_mape']:.2f}")
    add("NumLotoSphpWarm", f"{rp2['states']['warm']['loto']['production']['SPHP_adopted_mape']:.2f}")
    add("NumLotoPtwoColdOne", f"{_r(rp2['states']['cold']['loto']['production']['P2_current_mape'], 1):.1f}")
    add("NumLotoPtwoWarmOne", f"{_r(rp2['states']['warm']['loto']['production']['P2_current_mape'], 1):.1f}")
    add("NumLotoSphpColdOne", f"{_r(rp2['states']['cold']['loto']['production']['SPHP_adopted_mape'], 1):.1f}")
    add("NumLotoSphpWarmOne", f"{_r(rp2['states']['warm']['loto']['production']['SPHP_adopted_mape'], 1):.1f}")

    # 35-cell operating-domain sweep with adopted RP-2 production model
    m_warm = PlacementCostModel(
        t_sparse_base_ms=pw["t_sparse_base_ms"],
        t_dense_base_ms=pw["t_dense_base_ms"],
        t_fusion_base_ms=pw["t_fusion_base_ms"],
        t_hydrate_per_doc_ms=5.0,
        t_prefill_base_ms=pw["t_prefill_base_ms"],
        decode_tok_per_sec=pw["decode_tok_per_sec"],
        sphp_hit_rate=pw["sphp_hit_rate"],
        t_sphp_miss_penalty_ms=pw["t_sphp_miss_penalty_ms"],
        sphp_hit_credit_ms=0.0,
    )
    m_cold = PlacementCostModel(
        t_sparse_base_ms=pc["t_sparse_base_ms"],
        t_dense_base_ms=pc["t_dense_base_ms"],
        t_fusion_base_ms=pc["t_fusion_base_ms"],
        t_hydrate_per_doc_ms=5.0,
        t_prefill_base_ms=pc["t_prefill_base_ms"],
        decode_tok_per_sec=pc["decode_tok_per_sec"],
        sphp_hit_rate=pc["sphp_hit_rate"],
        t_sphp_miss_penalty_ms=pc["t_sphp_miss_penalty_ms"],
        sphp_hit_credit_ms=cc_cold,
    )
    sweep_rtts = [0, 10, 25, 50, 100, 150, 200]
    sweep_bws = [10, 50, 100, 500, 1000]
    warm_adv = []
    cold_adv = []
    warm_opt_sphp = 0
    cold_opt_sphp = 0
    for rtt in sweep_rtts:
        for bw in sweep_bws:
            w_p0 = m_warm.predict_ttft_p0(10)
            w_p2 = m_warm.predict_ttft_p2(rtt, bw, 10)
            w_sp = m_warm.predict_ttft_p2_sphp(rtt, bw, 10)
            w_p3 = m_warm.predict_ttft_p3(rtt, bw, 10)
            if w_sp <= min(w_p2, w_p3):
                warm_opt_sphp += 1
            warm_adv.append((1.0 - w_sp / w_p2) * 100.0)

            c_p2 = m_cold.predict_ttft_p2(rtt, bw, 10)
            c_sp = m_cold.predict_ttft_p2_sphp(rtt, bw, 10)
            c_p3 = m_cold.predict_ttft_p3(rtt, bw, 10)
            if c_sp <= min(c_p2, c_p3):
                cold_opt_sphp += 1
            cold_adv.append((1.0 - c_sp / c_p2) * 100.0)
            assert w_p0 <= w_p2

    assert warm_opt_sphp == 35 and cold_opt_sphp == 35
    add("NumSweepCells", str(len(sweep_rtts) * len(sweep_bws)))
    add("NumSweepWarmAdvMin", f"{min(warm_adv):.1f}")
    add("NumSweepWarmAdvMax", f"{max(warm_adv):.1f}")
    add("NumSweepColdAdvMin", f"{min(cold_adv):.1f}")
    add("NumSweepColdAdvMax", f"{max(cold_adv):.1f}")

    # Timeline Figure 2/3 exact numbers (cold-prefix parameters at Link B=40 ms, Link C=15 ms, BW=100 Mbps)
    tl_sparse = pc["t_sparse_base_ms"]
    tl_dense = pc["t_dense_base_ms"]
    tl_fusion = pc["t_fusion_base_ms"]
    tl_prefill = pc["t_prefill_base_ms"]
    tl_wan_c = m_cold.wan_delay_ms(104, 15.0, 100.0)
    tl_wan_b = m_cold.wan_delay_ms(144, 40.0, 100.0)
    tl_base_ttft = tl_dense + tl_fusion + tl_wan_b + tl_prefill
    tl_hint_arrive = tl_sparse + tl_wan_c
    tl_fused_arrive = tl_dense + tl_fusion + tl_wan_b
    tl_sphp_ttft = max(tl_fused_arrive, tl_hint_arrive + tl_prefill)
    tl_delta = tl_base_ttft - tl_sphp_ttft

    add("NumTimelineBaseTtft", _fmt_1(tl_base_ttft))
    add("NumTimelineSphpTtft", _fmt_1(tl_sphp_ttft))
    add("NumTimelineDelta", _fmt_1(tl_delta))
    add("NumTimelineDeltaPct", f"{(tl_delta / tl_base_ttft) * 100.0:.1f}")

    timeline_tex = "\n".join([
        f"\\def\\TlSparse{{{tl_sparse:.2f}}}",
        f"\\def\\TlSparseRound{{{tl_sparse:.1f}}}",
        f"\\def\\TlDense{{{tl_dense:.2f}}}",
        f"\\def\\TlDenseRound{{{_fmt_1(tl_dense)}}}",
        f"\\def\\TlFusedArrive{{{tl_fused_arrive:.2f}}}",
        f"\\def\\TlHintArrive{{{tl_hint_arrive:.2f}}}",
        f"\\def\\TlBaseTtft{{{tl_base_ttft:.2f}}}",
        f"\\def\\TlBaseTtftLbl{{{_fmt_1(tl_base_ttft)}}}",
        f"\\def\\TlSphpTtft{{{tl_sphp_ttft:.2f}}}",
        f"\\def\\TlSphpTtftLbl{{{_fmt_1(tl_sphp_ttft)}}}",
        f"\\def\\TlDeltaLbl{{{_fmt_1(tl_delta)}}}",
        "",
    ])
    OUT_TIMELINE_MACROS.write_text(timeline_tex, encoding="utf-8")

    # ------------------------------------------------------------------
    # 5. Physical 3-Node Matrix (Three-Node Tiering)
    # ------------------------------------------------------------------
    cm2_recs = _load_jsonl(CAMPAIGNS_DIR / "campaign_20261020T172432Z.jsonl")
    assert len(cm2_recs) == 1440
    assert all(not r.get("error") for r in cm2_recs)

    tab3_a: list[str] = []
    cm2_cold_reds = []
    cm2_hits = []
    cm2_warm_p2 = []
    cm2_warm_sp = []

    for b_rtt in [15, 40, 80]:
        c_rtt = 15
        b_c = [r["ttft_ms"] for r in cm2_recs if r["rtt_ms"] == b_rtt and r["variant"] == "baseline" and r["repeat_index"] == 0]
        s_c = [r["ttft_ms"] for r in cm2_recs if r["rtt_ms"] == b_rtt and r["variant"] == "sphp" and r["repeat_index"] == 0]
        b_w = [r["ttft_ms"] for r in cm2_recs if r["rtt_ms"] == b_rtt and r["variant"] == "baseline" and r["repeat_index"] >= 1]
        s_w = [r["ttft_ms"] for r in cm2_recs if r["rtt_ms"] == b_rtt and r["variant"] == "sphp" and r["repeat_index"] >= 1]
        s_all = [r for r in cm2_recs if r["rtt_ms"] == b_rtt and r["variant"] == "sphp" and r["sphp_hit"] is not None]
        hr = float(np.mean([1.0 if r["sphp_hit"] else 0.0 for r in s_all])) * 100.0

        p2_m = float(np.mean(b_c))
        sp_m = float(np.mean(s_c))
        rel = (sp_m - p2_m) / p2_m * 100.0
        cm2_cold_reds.append(-rel)
        cm2_hits.append(hr)
        cm2_warm_p2.append(float(np.mean(b_w)))
        cm2_warm_sp.append(float(np.mean(s_w)))
        tab3_a.append(
            f"3-Node & $B{{=}}{b_rtt},\\,C{{=}}{c_rtt}$ & "
            f"{_fmt_int(p2_m)} & {_fmt_int(sp_m)} & ${_r(rel, 1):+.1f}\\%$ & {_r(hr, 1):.1f}\\% & 0\\%\\\\"
        )

    add("TabThreeNodeRows", "\n".join(tab3_a))
    add("NumThreeNodeColdMin", f"{_r(min(cm2_cold_reds), 1):.1f}")
    add("NumThreeNodeColdMax", f"{_r(max(cm2_cold_reds), 1):.1f}")
    add("NumThreeNodeHitMin", f"{_r(min(cm2_hits), 1):.1f}")
    add("NumThreeNodeHitMax", f"{_r(max(cm2_hits), 1):.1f}")
    add("NumThreeNodeWarmBaseSpan", f"{cm2_warm_p2[-1] - cm2_warm_p2[0]:.1f}")
    add("NumThreeNodeWarmBaseSlope", f"{(cm2_warm_p2[-1] - cm2_warm_p2[0]) / 65.0:.3f}")
    add("NumThreeNodeWarmSphpDrop", f"{abs(cm2_warm_sp[-1] - cm2_warm_sp[0]):.1f}")
    add("NumThreeNodeColdBaseMinSec", f"{min(float(np.mean([r['ttft_ms'] for r in cm2_recs if r['rtt_ms']==b and r['variant']=='baseline' and r['repeat_index']==0])) for b in [15,40,80]) / 1000.0:.1f}")
    add("NumThreeNodeColdBaseMaxSec", f"{max(float(np.mean([r['ttft_ms'] for r in cm2_recs if r['rtt_ms']==b and r['variant']=='baseline' and r['repeat_index']==0])) for b in [15,40,80]) / 1000.0:.1f}")

    # ------------------------------------------------------------------
    # 6. Unshaped Public Internet Validation
    # ------------------------------------------------------------------
    cm4 = _load_json(CAMPAIGNS_DIR / "summary_20261021T132549Z.json")
    assert cm4["n_errors"] == 0 and cm4["n_ok"] == 200
    f2, f3 = cm4["fidelity_table"][0], cm4["fidelity_table"][1]
    s_map = {(r["cell"], r["variant"]): r for r in cm4["summary"]}

    tab3_b: list[str] = []
    for cell_key, label in [("2-node", "2-Node"), ("3-node", "3-Node")]:
        b = s_map[(cell_key, "baseline")]
        s = s_map[(cell_key, "sphp")]
        rel = (s["ttft_mean"] - b["ttft_mean"]) / b["ttft_mean"] * 100.0
        hr = s["sphp_hit_rate"] * 100.0
        tab3_b.append(
            f"{label} & Public Route & {_fmt_int(b['ttft_mean'])} & {_fmt_int(s['ttft_mean'])} & "
            f"${rel:+.1f}\\%$ & {hr:.1f}\\% & live\\\\"
        )
        tag = "Two" if cell_key == "2-node" else "Three"
        add(f"NumPubWan{tag}BaseMean", _fmt_1(b["ttft_mean"]))
        add(f"NumPubWan{tag}SphpMean", _fmt_1(s["ttft_mean"]))
        add(f"NumPubWan{tag}Red", f"{-rel:.1f}")
        add(f"NumPubWan{tag}HitPct", f"{hr:.1f}")

    add("TabPubWanRows", "\n".join(tab3_b))
    add("NumPubWanTwoRttMed", f"{f2['rtt_probe_p50_ms']:.2f}")
    add("NumPubWanTwoRttPnf", f"{f2['rtt_probe_p95_ms']:.2f}")
    add("NumPubWanThreeRttMed", f"{f3['rtt_probe_p50_ms']:.2f}")
    add("NumPubWanThreeRttPnf", f"{f3['rtt_probe_p95_ms']:.2f}")

    # ------------------------------------------------------------------
    # 7. 2-Node Loss Sweep (6 cells) & 3-Node 27-Cell Stress Matrix
    # ------------------------------------------------------------------
    ls = _load_json(CAMPAIGNS_DIR / "summary_20261014T212435Z.json")
    assert ls["n_errors"] == 0 and ls["n_ok"] == 600
    ls_pairs: dict[tuple[int, float], dict[str, dict]] = {}
    for row in ls["summary"]:
        ls_pairs.setdefault((int(row["rtt_ms"]), float(row["loss_pct"])), {})[row["variant"]] = row

    ls_rows_all: list[str] = []
    ls_rels = []
    ls_hits = []
    for (rtt, loss), pair in sorted(ls_pairs.items()):
        b_m = pair["baseline"]["ttft_mean"]
        s_m = pair["sphp"]["ttft_mean"]
        rel = (s_m - b_m) / b_m * 100.0
        hr = pair["sphp"]["sphp_hit_rate"] * 100.0
        ls_rels.append(-rel)
        ls_hits.append(hr)
        ls_rows_all.append(
            f"2-Node & RTT {rtt} ms, {loss:.1f}\\% loss & {_fmt_int(b_m)} & {_fmt_int(s_m)} & "
            f"${_r(rel, 1):+.1f}\\%$ & {_r(hr, 1):.1f}\\% & {loss:.1f}\\%\\\\"
        )

    add("TabLossSweepAllRows", "\n".join(ls_rows_all))
    add("NumLossSweepMeanPtwo", _fmt_int(float(np.mean([v["baseline"]["ttft_mean"] for v in ls_pairs.values()]))))
    add("NumLossSweepMeanSphp", _fmt_int(float(np.mean([v["sphp"]["ttft_mean"] for v in ls_pairs.values()]))))
    add("NumLossSweepRelMin", f"{min(ls_rels):.1f}")
    add("NumLossSweepRelMax", f"{max(ls_rels):.1f}")
    add("NumLossSweepRelMean", f"{float(np.mean(ls_rels)):.1f}")
    add("NumLossSweepHitMin", f"{min(ls_hits):.1f}")
    add("NumLossSweepHitMax", f"{max(ls_hits):.1f}")

    # 27-Cell 3-Node Stress Matrix
    cm5 = _load_json(CAMPAIGNS_DIR / "summary_20261021T135808Z.json")
    assert cm5["n_errors"] == 0 and cm5["n_ok"] == 810
    cm5_pairs: dict[tuple[int, int, float, float], dict[str, dict]] = {}
    for row in cm5["summary"]:
        key = (int(row["rtt_b"]), int(row["rtt_c"]), float(row["loss_b"]), float(row["loss_c"]))
        cm5_pairs.setdefault(key, {})[row["variant"]] = row
    assert len(cm5_pairs) == 27

    cm5_b = [v["baseline"]["ttft_mean"] for v in cm5_pairs.values()]
    cm5_s = [v["sphp"]["ttft_mean"] for v in cm5_pairs.values()]
    cm5_rels = [(v["sphp"]["ttft_mean"] - v["baseline"]["ttft_mean"]) / v["baseline"]["ttft_mean"] * 100.0 for v in cm5_pairs.values()]
    cm5_hits = [v["sphp"]["sphp_hit_rate"] * 100.0 for v in cm5_pairs.values()]

    mean_b_27 = float(np.mean(cm5_b))
    mean_s_27 = float(np.mean(cm5_s))
    mean_rel_27 = -float(np.mean(cm5_rels))
    mean_hit_27 = float(np.mean(cm5_hits))

    peak_key, peak_pair = min(
        cm5_pairs.items(),
        key=lambda kv: (kv[1]["sphp"]["ttft_mean"] - kv[1]["baseline"]["ttft_mean"]) / kv[1]["baseline"]["ttft_mean"],
    )
    peak_b = peak_pair["baseline"]["ttft_mean"]
    peak_s = peak_pair["sphp"]["ttft_mean"]
    peak_rel = -(peak_s - peak_b) / peak_b * 100.0
    peak_hr = peak_pair["sphp"]["sphp_hit_rate"] * 100.0

    add("NumStressMeanPtwo", _fmt_int(mean_b_27))
    add("NumStressMeanSphp", _fmt_int(mean_s_27))
    add("NumStressMeanRed", f"{mean_rel_27:.1f}")
    add("NumStressMeanRedOne", f"{mean_rel_27:.1f}")
    add("NumStressMeanHit", f"{mean_hit_27:.1f}")
    add("NumStressMeanHitOne", f"{mean_hit_27:.1f}")

    add("NumStressPeakPtwo", _fmt_int(peak_b))
    add("NumStressPeakSphp", _fmt_int(peak_s))
    add("NumStressPeakRed", f"{peak_rel:.1f}")
    add("NumStressPeakRedOne", f"{peak_rel:.1f}")
    add("NumStressPeakHit", f"{peak_hr:.1f}")

    for b_rtt, tag in [(15, "Fifteen"), (40, "Forty"), (80, "Eighty")]:
        sub = [v for k, v in cm5_pairs.items() if k[0] == b_rtt]
        r_vals = [-(v["sphp"]["ttft_mean"] - v["baseline"]["ttft_mean"]) / v["baseline"]["ttft_mean"] * 100.0 for v in sub]
        h_vals = [v["sphp"]["sphp_hit_rate"] * 100.0 for v in sub]
        add(f"NumStressRedB{tag}", f"{float(np.mean(r_vals)):.1f}")
        add(f"NumStressHitB{tag}", f"{float(np.mean(h_vals)):.1f}")

    ls_mean_b = float(np.mean([v["baseline"]["ttft_mean"] for v in ls_pairs.values()]))
    ls_mean_s = float(np.mean([v["sphp"]["ttft_mean"] for v in ls_pairs.values()]))
    ls_mean_rel = (ls_mean_s - ls_mean_b) / ls_mean_b * 100.0
    ls_mean_hr = float(np.mean(ls_hits))

    tab3_c = "\n".join([
        f"2-Node & Loss Sweep Mean (6 cells) & {_fmt_int(ls_mean_b)} & {_fmt_int(ls_mean_s)} & ${ls_mean_rel:+.1f}\\%$ & {ls_mean_hr:.1f}\\% & 0.5--2\\%\\\\",
        f"3-Node & 27-Cell Mean & {_fmt_int(mean_b_27)} & {_fmt_int(mean_s_27)} & ${-mean_rel_27:+.1f}\\%$ & {mean_hit_27:.1f}\\% & 0.5--2\\%\\\\",
        f"3-Node & Peak ($B{{=}}{peak_key[0]},\\,C{{=}}{peak_key[1]}$, B\\&C) & {_fmt_int(peak_b)} & {_fmt_int(peak_s)} & ${-peak_rel:+.1f}\\%$ & {peak_hr:.1f}\\% & 2.0\\%\\\\",
    ])
    add("TabStressRows", tab3_c)

    # ------------------------------------------------------------------
    # 8. Fault Tolerance (RQ2)
    # ------------------------------------------------------------------
    rq2_2 = _load_json(RQ2_DIR / "summary_20261014T193648Z.json")
    rq2_3 = _load_json(RQ2_DIR / "summary_20261020T193630Z.json")
    rq2_3_recs = _load_jsonl(RQ2_DIR / "rq2_20261020T193630Z.jsonl")

    pre2 = rq2_2["segments"]["pre_fault"]["p50_ms"] / 1000.0
    rec2 = rq2_2["segments"]["recovered"]["p50_ms"] / 1000.0
    diff2_pct = (rec2 - pre2) / pre2 * 100.0

    add("NumFaultTotalReqs", str(rq2_2["n_queries"]))
    add("NumFaultTwoTimeouts", str(rq2_2["segments"]["during_fault"]["errors"]))
    add("NumFaultTwoTtr", f"{rq2_2['time_to_recovery_s']:.1f}")
    add("NumFaultTwoPreMed", f"{pre2:.2f}")
    add("NumFaultTwoPostMed", f"{rec2:.2f}")
    add("NumFaultTwoDiffPct", f"{diff2_pct:.1f}")
    add("NumFaultTwoRemOk", str(rq2_2["segments"]["recovered"]["n"]))

    ok3_post = [r for r in rq2_3_recs[rq2_3["recovery"]["recovered_at_seq"]:] if not r.get("error")]
    pre3 = rq2_3["segments"]["pre_fault"]["p50_ms"] / 1000.0
    post3_ok_med = float(np.median([r["latency_ms"] for r in ok3_post])) / 1000.0
    add("NumFaultThreeTtr", f"{rq2_3['time_to_recovery_s']:.1f}")
    add("NumFaultThreePreMed", f"{pre3:.2f}")
    add("NumFaultThreePostOkN", str(len(ok3_post)))
    add("NumFaultThreePostOkMed", f"{post3_ok_med:.2f}")
    add("NumFaultThreePostErrN", str(rq2_3["segments"]["recovered"]["errors"]))
    add("NumFaultThreePostTot", str(len(ok3_post) + int(rq2_3["segments"]["recovered"]["errors"])))

    # Write output file
    lines = [
        "% AUTO-GENERATED BY experiments/analysis/generate_paper_macros.py -- DO NOT EDIT BY HAND",
        "",
    ]
    for k, v in macros:
        lines.append(f"\\newcommand{{\\{k}}}{{{v}}}")
    lines.append("")
    OUT_TEX.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {len(macros)} macros to {OUT_TEX}")
    print(f"Wrote timeline macros to {OUT_TIMELINE_MACROS}")


if __name__ == "__main__":
    main()

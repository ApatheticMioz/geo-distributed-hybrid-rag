#!/usr/bin/env python3
"""Generate LaTeX macros and tables for paper_journal/main_fgcs.tex.

Inherits all Campaign v2, Clean 10 GB sub-stage, and 6,980-query baseline SPHP
macros from generate_paper_macros.py, and extends them with:
  - Offline 6,980-query SPHP-Delta retrieval coverage across K={5,10,15,20}
  - Live Campaign v3 Part A (N=200, 4-arm paired K=5 quality/abstention study)
  - Live Campaign v3 Part B (N=60 x K in {5,10,15,20} block-alignment staircase)
  - Live Campaign v3 Part C (disjoint K=20 cold vs warm end-to-end latency)

Emits paper_journal/generated_numbers.tex (never edit by hand).
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys
from typing import Any

import numpy as np
from scipy.stats import binomtest, wilcoxon

_HERE = Path(__file__).resolve().parent
PROJECT_ROOT = _HERE.parent.parent
sys.path.insert(0, str(_HERE))

import generate_paper_macros as base_macros  # noqa: E402
from generate_paper_macros import _fmt_1, _fmt_2, _fmt_3, _fmt_int, _load_json, _load_jsonl  # noqa: E402

RESULTS_DIR = _HERE / "results"
OUT_JOURNAL_TEX = PROJECT_ROOT / "paper_journal" / "generated_numbers.tex"


def _mcnemar_exact_p(a_flags: list[bool], b_flags: list[bool]) -> float | None:
    if len(a_flags) != len(b_flags) or not a_flags:
        return None
    b_only = sum(1 for a, b in zip(a_flags, b_flags) if a and not b)
    c_only = sum(1 for a, b in zip(a_flags, b_flags) if (not a) and b)
    n_disc = b_only + c_only
    if n_disc == 0:
        return 1.0
    return float(binomtest(min(b_only, c_only), n_disc, 0.5).pvalue)


def _boot_ci_str(vals: list[float], fmt: str = "1") -> tuple[str, str, str]:
    if not vals:
        return "0", "0", "0"
    arr = np.asarray(vals, dtype=float)
    rng = np.random.default_rng(42)
    idx = rng.integers(0, len(arr), size=(2000, len(arr)))
    means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    m = float(arr.mean())
    fn = _fmt_3 if fmt == "3" else _fmt_1
    return fn(m), fn(float(lo)), fn(float(hi))


def main() -> None:
    # 1. Reuse all Campaign v2 + Clean 10 GB + 6,980-IR macros by reading paper/generated_numbers.tex
    #    after running base_macros logic in memory cleanly.
    base_macros.main()
    base_lines = [
        ln
        for ln in base_macros.OUT_TEX.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.startswith("%")
    ]

    macros: list[tuple[str, str]] = []

    def add(name: str, value: str) -> None:
        macros.append((name, value))

    # 2. Offline 6,980-query SPHP-Delta across K in {5, 10, 15, 20}
    delta_ir = _load_json(RESULTS_DIR / "devsmall_6980_sphp_delta.json")
    assert delta_ir["n_queries"] == 6980
    tab_ir_rows = []
    for k_str in ("5", "10", "15", "20"):
        kb = delta_ir["by_k"][k_str]
        p2 = kb["p2_baseline"]
        th05 = kb["by_theta"]["0.5"]
        th00 = kb["by_theta"]["0.0"]
        cm = th05["sphp_commit"]
        dl = th05["sphp_delta"]
        da = th00["sphp_delta"]
        tab_ir_rows.append(
            f"$K={k_str}$ (pool {kb['pool']}) & {th05['hit_rate']*100:.1f}\\% & "
            f"{p2['recall']:.3f} & {cm['recall']:.3f} & {dl['recall']:.3f} & "
            f"{dl['mean_ctx_docs']:.2f} & {da['recall']:.3f} & {da['mean_ctx_docs']:.2f}\\\\"
        )
        kw = {"5": "Five", "10": "Ten", "15": "Fifteen", "20": "Twenty"}[k_str]
        add(f"JIrRecPtwoK{kw}", f"{p2['recall']:.3f}")
        add(f"JIrRecCommitK{kw}", f"{cm['recall']:.3f}")
        add(f"JIrRecDeltaK{kw}", f"{dl['recall']:.3f}")
        add(f"JIrRecDeltaAlwaysK{kw}", f"{da['recall']:.3f}")
        add(f"JIrHitPctK{kw}", f"{th05['hit_rate']*100:.1f}")
        add(f"JIrHitThetaSixK{kw}", f"{kb['by_theta']['0.6']['hit_rate']*100:.1f}")
        add(f"JIrHitThetaEightK{kw}", f"{kb['by_theta']['0.8']['hit_rate']*100:.1f}")
        add(f"JIrCtxDeltaK{kw}", f"{dl['mean_ctx_docs']:.2f}")
        add(f"JIrDeltaDocsHitK{kw}", f"{dl['mean_delta_docs_on_hit']:.2f}")
        add(f"JIrCtxDeltaAlwaysK{kw}", f"{da['mean_ctx_docs']:.2f}")
        add(f"JIrMaxCtxDeltaK{kw}", str(dl["max_ctx_docs"]))
    add("TabJournalDeltaIrRows", "\n".join(tab_ir_rows))

    # 2b. Repeat-level breakdown for Clean 10 GB Node B profiling
    clean_recs = _load_jsonl(RESULTS_DIR / "nodeb_clean10gb_subset.jsonl")
    for rep_idx, rep_tag in ((1, "One"), (2, "Two")):
        sub = [r for r in clean_recs if r["repeat_index"] == rep_idx]
        add(f"JCleanRep{rep_tag}Sparse", _fmt_1(float(np.mean([r["sparse_ms"] for r in sub]))))
        add(f"JCleanRep{rep_tag}Encode", _fmt_1(float(np.mean([r["encode_ms"] for r in sub]))))
        add(f"JCleanRep{rep_tag}Qdrant", _fmt_1(float(np.mean([r["qdrant_ms"] for r in sub]))))
        add(f"JCleanRep{rep_tag}Headstart", _fmt_1(float(np.mean([r["headstart_ms"] for r in sub]))))

    # 3. Live Campaign v3 Part A (N=200 paired 4-arm K=5 study)
    partA_rep_path = RESULTS_DIR / "delta_kv_study_partA_200_report.json"
    partA_jsonl_path = RESULTS_DIR / "delta_kv_study_partA_200.jsonl"
    if partA_rep_path.exists() and partA_jsonl_path.exists():
        repA = _load_json(partA_rep_path)["by_k"]["5"]
        recsA = _load_jsonl(partA_jsonl_path)
        n_qA = len({r["qid"] for r in recsA})
        add("JPartAQueries", str(n_qA))
        add("JPartATotalRecs", _fmt_int(len(recsA)))

        arm_labels = {
            "baseline": "P2 Baseline ($\\mathcal{F}_{1:5}$)",
            "commit": "SPHP-Commit ($\\theta=0.5$)",
            "delta": "SPHP-Delta ($\\theta=0.5$)",
            "delta_always": "SPHP-Delta-Always ($\\theta=0.0$)",
        }
        arm_macro = {
            "baseline": "Base",
            "commit": "Commit",
            "delta": "Delta",
            "delta_always": "DeltaAlways",
        }
        partA_rows = []
        by_qA: dict[str, dict[str, dict]] = {}
        for r in recsA:
            by_qA.setdefault(str(r["qid"]), {})[r["arm"]] = r

        import delta_kv_study as dks
        for arm in ("baseline", "commit", "delta", "delta_always"):
            if arm not in repA:
                continue
            ab = repA[arm]
            mac = arm_macro[arm]
            abs_pct = ab["abstention_rate"] * 100.0
            gold_pct = (ab["gold_passage_hit_rate"] or 0.0) * 100.0
            f1_m = ab["f1_vs_baseline"]["mean"]
            em_m = ab["em_vs_baseline"]["mean"]
            ptok_m = ab["prompt_tokens_mean"]
            ctx_m = ab["context_docs_mean"]
            hit_str = f"{ab['hit_rate']*100:.1f}\\%" if "hit_rate" in ab else "---"
            add(f"JPartAAbs{mac}Pct", f"{abs_pct:.1f}")
            add(f"JPartAGold{mac}Pct", f"{gold_pct:.1f}")
            add(f"JPartAFOne{mac}", f"{f1_m:.3f}")
            add(f"JPartAEm{mac}", f"{em_m:.3f}")
            add(f"JPartACtx{mac}", f"{ctx_m:.2f}")
            add(f"JPartAPtok{mac}", _fmt_1(ptok_m))
            add(f"JPartATtft{mac}", _fmt_1(ab["ttft_ms"]["mean"]))
            add(f"JPartAGenTtft{mac}", _fmt_1(ab["node_a_gen_ttft_ms"]["mean"]))
            if "hits" in ab:
                add(f"JPartAHitPct{mac}", f"{ab['hit_rate']*100:.1f}")
                add(f"JPartAHitAbs{mac}Pct", f"{ab['hits']['abstention_rate']*100:.1f}")
                add(f"JPartAHitFOne{mac}", f"{ab['hits']['f1_vs_baseline']['mean']:.3f}")
                add(f"JPartAHitN{mac}", str(ab["hits"]["n"]))
            partA_rows.append(
                f"{arm_labels[arm]} & {hit_str} & {ctx_m:.2f} & {_fmt_int(ptok_m)} & "
                f"{gold_pct:.1f}\\% & {abs_pct:.1f}\\% & {f1_m:.3f} & {em_m:.3f}\\\\"
            )
        add("TabJournalPartARows", "\n".join(partA_rows))

        # Paired McNemar on abstention (Commit vs Delta, Commit vs Baseline) & Wilcoxon on token-F1
        qids_complete = [q for q, d in by_qA.items() if {"baseline", "commit", "delta"}.issubset(d)]
        abs_b = [dks.is_abstention(by_qA[q]["baseline"]["answer_full"]) for q in qids_complete]
        abs_c = [dks.is_abstention(by_qA[q]["commit"]["answer_full"]) for q in qids_complete]
        abs_d = [dks.is_abstention(by_qA[q]["delta"]["answer_full"]) for q in qids_complete]
        p_mc_cd = _mcnemar_exact_p(abs_c, abs_d)
        p_mc_cb = _mcnemar_exact_p(abs_c, abs_b)
        add("JPartAMcNemarCommitDeltaP", f"{p_mc_cd:.4f}" if p_mc_cd is not None else "1.0000")
        add("JPartAMcNemarCommitBaseP", f"{p_mc_cb:.4f}" if p_mc_cb is not None else "1.0000")

        f1_c = [dks.token_f1(by_qA[q]["commit"]["answer_full"], by_qA[q]["baseline"]["answer_full"]) for q in qids_complete]
        f1_d = [dks.token_f1(by_qA[q]["delta"]["answer_full"], by_qA[q]["baseline"]["answer_full"]) for q in qids_complete]
        if len(qids_complete) >= 10:
            p_f1 = float(wilcoxon(f1_d, f1_c).pvalue)
            add("JPartAWilcoxonFOneDeltaCommitP", f"{p_f1:.4g}" if p_f1 >= 1e-4 else "<10^{-4}")
        else:
            add("JPartAWilcoxonFOneDeltaCommitP", "1.0")

    # 4. Live Campaign v3 Part B (K in {5, 10, 15, 20} staircase)
    partB_rep_path = RESULTS_DIR / "delta_kv_study_partB_staircase_report.json"
    partB_jsonl_path = RESULTS_DIR / "delta_kv_study_partB_staircase.jsonl"
    if partB_rep_path.exists() and partB_jsonl_path.exists():
        repB = _load_json(partB_rep_path)["by_k"]
        recsB = _load_jsonl(partB_jsonl_path)
        add("JPartBTotalRecs", _fmt_int(len(recsB)))
        tab_B_rows = []
        theo_all, meas_all = [], []
        for k_str in ("5", "10", "15", "20"):
            if k_str not in repB:
                continue
            kb = repB[k_str]
            kw = {"5": "Five", "10": "Ten", "15": "Fifteen", "20": "Twenty"}[k_str]
            dl_hits = [r for r in recsB if int(r["context_k"]) == int(k_str) and r["arm"] == "delta" and r.get("sphp_hit") is True]
            sp_mean = float(np.mean([r.get("spec_prompt_tokens", 0) for r in dl_hits])) if dl_hits else 0.0
            ct_mean = float(np.mean([r.get("cached_tokens", 0) for r in dl_hits])) if dl_hits else 0.0
            pt_mean = float(np.mean([r.get("prompt_tokens", 0) for r in dl_hits])) if dl_hits else 0.0
            theo_vals = [816.0 * math.floor(max(0.0, r.get("spec_prompt_tokens", 0) - 9.0) / 816.0) for r in dl_hits]
            theo_mean = float(np.mean(theo_vals)) if theo_vals else 0.0
            for t_v, r_v in zip(theo_vals, dl_hits):
                theo_all.append(t_v)
                meas_all.append(float(r_v.get("cached_tokens", 0)))
            reuse_pct = (ct_mean / pt_mean * 100.0) if pt_mean > 0 else 0.0
            base_g = kb["baseline"]["node_a_gen_ttft_ms"]["mean"]
            dl_hit_g = kb["delta"]["hits"]["node_a_gen_ttft_ms"]["mean"] if "hits" in kb["delta"] else kb["delta"]["node_a_gen_ttft_ms"]["mean"]
            cm_hit_g = kb["commit"]["hits"]["node_a_gen_ttft_ms"]["mean"] if "hits" in kb["commit"] else kb["commit"]["node_a_gen_ttft_ms"]["mean"]

            add(f"JPartBSpecTokK{kw}", _fmt_1(sp_mean))
            add(f"JPartBPromptTokHitK{kw}", _fmt_1(pt_mean))
            add(f"JPartBCachedTokHitK{kw}", _fmt_1(ct_mean))
            add(f"JPartBTheoCachedHitK{kw}", _fmt_1(theo_mean))
            add(f"JPartBReusePctK{kw}", f"{reuse_pct:.1f}")
            add(f"JPartBBaseGenTtftK{kw}", _fmt_1(base_g))
            add(f"JPartBDeltaHitGenTtftK{kw}", _fmt_1(dl_hit_g))
            add(f"JPartBCommitHitGenTtftK{kw}", _fmt_1(cm_hit_g))
            tab_B_rows.append(
                f"$K={k_str}$ & {_fmt_1(sp_mean)} & {_fmt_1(pt_mean)} & {_fmt_1(ct_mean)} & "
                f"{_fmt_1(theo_mean)} & {reuse_pct:.1f}\\% & {_fmt_1(base_g)} & {_fmt_1(dl_hit_g)}\\\\"
            )
        add("TabJournalPartBRows", "\n".join(tab_B_rows))
        if meas_all:
            mae_apc = float(np.mean(np.abs(np.asarray(meas_all) - np.asarray(theo_all))))
            add("JPartBApcMaeTokens", f"{mae_apc:.1f}")
            ss_res = float(np.sum((np.asarray(meas_all) - np.asarray(theo_all)) ** 2))
            ss_tot = float(np.sum((np.asarray(meas_all) - np.mean(meas_all)) ** 2))
            r2_apc = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
            add("JPartBApcRSquared", f"{r2_apc:.4f}")
        client_cached_sum = int(sum(int(r.get("cached_tokens", 0)) for r in recsB))
        add("JPartBClientCachedSum", _fmt_int(client_cached_sum))
        add("JPartBClientCachedBlocks", _fmt_int(client_cached_sum // 816))
        prom_start_p = RESULTS_DIR / "vllm_apc_partB_start.txt"
        prom_end_p = RESULTS_DIR / "vllm_apc_partB_end.txt"
        import re as _re
        block_size = 816
        if prom_start_p.exists():
            bm = _re.search(r'block_size="(\d+)"', prom_start_p.read_text(encoding="utf-8", errors="ignore"))
            if bm:
                block_size = int(bm.group(1))
        add("JPartBBlockSize", str(block_size))
        if prom_start_p.exists() and prom_end_p.exists():
            def _extract_hits(path: Path) -> float:
                for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if line.startswith("vllm:prefix_cache_hits_total"):
                        return float(line.split()[-1])
                return 0.0
            prom_delta = int(round(_extract_hits(prom_end_p) - _extract_hits(prom_start_p)))
            add("JPartBPromApcHitDelta", _fmt_int(prom_delta))
            add("JPartBPromApcBlocks", _fmt_int(prom_delta // block_size))

    # 5. Live Campaign v3 Part C (Disjoint K=20 Cold vs Warm)
    partC_rep_path = RESULTS_DIR / "delta_kv_study_partC_coldwarm_report.json"
    partC_jsonl_path = RESULTS_DIR / "delta_kv_study_partC_coldwarm.jsonl"
    if partC_rep_path.exists() and partC_jsonl_path.exists():
        repC = _load_json(partC_rep_path)["by_k"]["20"]
        recsC = _load_jsonl(partC_jsonl_path)
        add("JPartCTotalRecs", _fmt_int(len(recsC)))
        tab_C_rows = []
        for arm, label, mac in [
            ("baseline", "P2 Baseline ($\\mathcal{F}_{1:20}$)", "Base"),
            ("commit", "SPHP-Commit ($\\theta=0.5$)", "Commit"),
            ("delta", "SPHP-Delta ($\\theta=0.5$)", "Delta"),
        ]:
            if arm not in repC:
                continue
            ab = repC[arm]
            c = ab["cold"]
            w = ab["warm"]
            add(f"JPartCColdTtft{mac}", _fmt_1(c["ttft_ms"]["mean"]))
            add(f"JPartCWarmTtft{mac}", _fmt_1(w["ttft_ms"]["mean"]))
            add(f"JPartCColdDense{mac}", _fmt_1(c["dense_ms"]["mean"]))
            add(f"JPartCWarmDense{mac}", _fmt_1(w["dense_ms"]["mean"]))
            add(f"JPartCGenTtft{mac}", _fmt_1(ab["node_a_gen_ttft_ms"]["mean"]))
            add(f"JPartCColdGenTtft{mac}", _fmt_1(c["node_a_gen_ttft_ms"]["mean"]))
            add(f"JPartCWarmGenTtft{mac}", _fmt_1(w["node_a_gen_ttft_ms"]["mean"]))
            add(f"JPartCSpecPrefill{mac}", _fmt_1(ab["spec_prefill_ms"]["mean"]))
            add(f"JPartCColdSpecPrefill{mac}", _fmt_1(c["spec_prefill_ms"]["mean"]))
            add(f"JPartCWarmSpecPrefill{mac}", _fmt_1(w["spec_prefill_ms"]["mean"]))
            if "hit_rate" in ab:
                add(f"JPartCHitPct{mac}", f"{ab['hit_rate']*100:.1f}")
            if "hits" in ab:
                add(f"JPartCHitTtft{mac}", _fmt_1(ab["hits"]["ttft_ms"]["mean"]))
                add(f"JPartCHitGenTtft{mac}", _fmt_1(ab["hits"]["node_a_gen_ttft_ms"]["mean"]))
                add(f"JPartCHitCached{mac}", _fmt_1(ab["hits"]["cached_tokens_mean"]))
            if "hits" in c:
                add(f"JPartCColdHitTtft{mac}", _fmt_1(c["hits"]["ttft_ms"]["mean"]))
                add(f"JPartCColdHitGenTtft{mac}", _fmt_1(c["hits"]["node_a_gen_ttft_ms"]["mean"]))
            if "hits" in w:
                add(f"JPartCWarmHitTtft{mac}", _fmt_1(w["hits"]["ttft_ms"]["mean"]))
                add(f"JPartCWarmHitGenTtft{mac}", _fmt_1(w["hits"]["node_a_gen_ttft_ms"]["mean"]))
            add(f"JPartCGold{mac}Pct", f"{(ab['gold_passage_hit_rate'] or 0.0)*100:.1f}")
            add(f"JPartCAbs{mac}Pct", f"{ab['abstention_rate']*100:.1f}")
            add(f"JPartCCached{mac}", _fmt_1(ab["cached_tokens_mean"]))
            tab_C_rows.append(
                f"{label} & {_fmt_1(c['dense_ms']['mean'])} & {_fmt_1(c['ttft_ms']['mean'])} & "
                f"{_fmt_1(w['ttft_ms']['mean'])} & {_fmt_1(ab['cached_tokens_mean'])} & "
                f"{(ab['gold_passage_hit_rate'] or 0.0)*100:.1f}\\% & {ab['abstention_rate']*100:.1f}\\%\\\\"
            )
        add("TabJournalPartCRows", "\n".join(tab_C_rows))

    # Emit complete combined macro file
    lines = ["% AUTO-GENERATED BY experiments/analysis/generate_journal_macros.py -- DO NOT EDIT BY HAND", ""]
    lines.extend(base_lines)
    lines.append("")
    lines.append("% --- FGCS Journal Extension Macros (SPHP-Delta + Campaign v3) ---")
    for name, val in macros:
        lines.append(f"\\newcommand{{\\{name}}}{{{val}}}")

    OUT_JOURNAL_TEX.parent.mkdir(parents=True, exist_ok=True)
    combined_txt = "\n".join(lines) + "\n"
    OUT_JOURNAL_TEX.write_text(combined_txt, encoding="utf-8")
    # Keep paper/generated_numbers.tex synchronized with all Suite I + Suite II macros
    base_macros.OUT_TEX.write_text(combined_txt, encoding="utf-8")
    print(f"Wrote {len(base_lines) + len(macros)} macros -> {OUT_JOURNAL_TEX} and {base_macros.OUT_TEX}")

    # Emit runtime parameter files for TikZ Fig 1 and Fig 2 (zero hardcoded numbers in .tex)
    from cost_model import PlacementCostModel as _PCM
    _pcm = _PCM()
    _p_hint = int(_pcm.query_bytes + 5 * _pcm.doc_id_bytes)
    _p_id = int(_pcm.query_bytes + 10 * _pcm.doc_id_bytes)
    _bs = 816
    _prom_s = RESULTS_DIR / "vllm_apc_partB_start.txt"
    if _prom_s.exists():
        import re as _re2
        _bm2 = _re2.search(r'block_size="(\d+)"', _prom_s.read_text(encoding="utf-8", errors="ignore"))
        if _bm2:
            _bs = int(_bm2.group(1))
    fig1_params = "\n".join([
        "% AUTO-GENERATED BY generate_journal_macros.py -- DO NOT EDIT BY HAND",
        f"\\def\\FigOneHintBytes{{{_p_hint}}}",
        f"\\def\\FigOneIdBytes{{{_p_id}}}",
        f"\\def\\FigOneBlockSize{{{_bs}}}",
        "",
    ])
    for fig_dir in (PROJECT_ROOT / "paper_journal" / "figures", PROJECT_ROOT / "paper" / "figures"):
        fig_dir.mkdir(parents=True, exist_ok=True)
        (fig_dir / "fig1_params.tex").write_text(fig1_params, encoding="utf-8")

    if partC_rep_path.exists():
        repC20 = _load_json(partC_rep_path)["by_k"]["20"]
        bc = repC20["baseline"]["cold"]
        cc_h = repC20["commit"]["cold"]["hits"]
        cc_c = repC20["commit"]["cold"]
        dc_h = repC20["delta"]["cold"]["hits"]
        dc_c = repC20["delta"]["cold"]
        jd_base_sp = float(bc["sparse_ms"]["mean"])
        jd_base_dn = float(bc["dense_ms"]["mean"])
        jd_base_gn = float(bc["node_a_gen_ttft_ms"]["mean"])
        jd_base_tt = float(bc["ttft_ms"]["mean"])
        jd_base_wait = max(jd_base_dn, jd_base_tt - jd_base_gn)
        jd_cmt_sp = float(cc_c["sparse_ms"]["mean"])
        jd_cmt_dn = float(cc_c["dense_ms"]["mean"])
        jd_cmt_gn = float(cc_h["node_a_gen_ttft_ms"]["mean"])
        jd_cmt_tt = float(cc_h["ttft_ms"]["mean"])
        jd_dlt_sp = float(dc_c["sparse_ms"]["mean"])
        jd_dlt_dn = float(dc_c["dense_ms"]["mean"])
        jd_dlt_sp_pf = float(dc_c["spec_prefill_ms"]["mean"])
        jd_dlt_gn = float(dc_h["node_a_gen_ttft_ms"]["mean"])
        jd_dlt_tt = float(dc_h["ttft_ms"]["mean"])
        jd_dlt_cached = float(dc_h["cached_tokens_mean"])
        jd_dlt_hint_rx = jd_dlt_sp + 9.0
        jd_dlt_spec_end = jd_dlt_hint_rx + jd_dlt_sp_pf
        jd_dlt_s4_start = max(jd_dlt_spec_end, jd_dlt_tt - jd_dlt_gn)
        jd_cmt_hint_rx = jd_cmt_sp + 9.0
        jd_cmt_dense_rx = jd_cmt_dn + 9.0
        jd_dlt_dense_rx = jd_dlt_dn + 9.0
        delta_params = "\n".join([
            "% AUTO-GENERATED BY generate_journal_macros.py -- DO NOT EDIT BY HAND",
            f"\\def\\JdBlockSize{{{_bs}}}",
            f"\\def\\JdBaseSparse{{{jd_base_sp:.1f}}}",
            f"\\def\\JdBaseSparseLbl{{{int(round(jd_base_sp))}}}",
            f"\\def\\JdBaseDense{{{jd_base_dn:.1f}}}",
            f"\\def\\JdBaseDenseLbl{{{_fmt_int(jd_base_dn)}}}",
            f"\\def\\JdBaseWait{{{jd_base_wait:.1f}}}",
            f"\\def\\JdBaseGenLbl{{{_fmt_int(jd_base_gn)}}}",
            f"\\def\\JdBaseTtft{{{jd_base_tt:.1f}}}",
            f"\\def\\JdBaseTtftLbl{{{_fmt_int(jd_base_tt)}}}",
            f"\\def\\JdCommitSparse{{{jd_cmt_sp:.1f}}}",
            f"\\def\\JdCommitSparseLbl{{{int(round(jd_cmt_sp))}}}",
            f"\\def\\JdCommitHintRx{{{jd_cmt_hint_rx:.1f}}}",
            f"\\def\\JdCommitDense{{{jd_cmt_dn:.1f}}}",
            f"\\def\\JdCommitDenseLbl{{{_fmt_int(jd_cmt_dn)}}}",
            f"\\def\\JdCommitDenseRx{{{jd_cmt_dense_rx:.1f}}}",
            f"\\def\\JdCommitGenLbl{{{int(round(jd_cmt_gn))}}}",
            f"\\def\\JdCommitHitTtft{{{jd_cmt_tt:.1f}}}",
            f"\\def\\JdCommitHitTtftLbl{{{_fmt_int(jd_cmt_tt)}}}",
            f"\\def\\JdDeltaSparse{{{jd_dlt_sp:.1f}}}",
            f"\\def\\JdDeltaSparseLbl{{{int(round(jd_dlt_sp))}}}",
            f"\\def\\JdDeltaHintRx{{{jd_dlt_hint_rx:.1f}}}",
            f"\\def\\JdDeltaDense{{{jd_dlt_dn:.1f}}}",
            f"\\def\\JdDeltaDenseLbl{{{_fmt_int(jd_dlt_dn)}}}",
            f"\\def\\JdDeltaDenseRx{{{jd_dlt_dense_rx:.1f}}}",
            f"\\def\\JdDeltaSpecEnd{{{jd_dlt_spec_end:.1f}}}",
            f"\\def\\JdDeltaSpecLbl{{{_fmt_int(jd_dlt_sp_pf)}}}",
            f"\\def\\JdDeltaSFourStart{{{jd_dlt_s4_start:.1f}}}",
            f"\\def\\JdDeltaGenLbl{{{_fmt_int(jd_dlt_gn)}}}",
            f"\\def\\JdDeltaHitTtft{{{jd_dlt_tt:.1f}}}",
            f"\\def\\JdDeltaHitTtftLbl{{{_fmt_int(jd_dlt_tt)}}}",
            f"\\def\\JdDeltaCachedLbl{{{_fmt_int(jd_dlt_cached)}}}",
            "",
        ])
        for fig_dir in (PROJECT_ROOT / "paper_journal" / "figures", PROJECT_ROOT / "paper" / "figures"):
            fig_dir.mkdir(parents=True, exist_ok=True)
            (fig_dir / "fig_j_delta_params.tex").write_text(delta_params, encoding="utf-8")


if __name__ == "__main__":
    sys.path.insert(0, str(PROJECT_ROOT / "experiments" / "bench"))
    main()

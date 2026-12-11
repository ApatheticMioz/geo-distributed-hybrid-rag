#!/usr/bin/env python3
"""Generate the new vector figures for the FGCS journal manuscript.

Reads:
  - experiments/analysis/results/devsmall_6980_sphp_delta.json
  - experiments/analysis/results/delta_kv_study_partA_200.jsonl (+ _report.json)
  - experiments/analysis/results/delta_kv_study_partB_staircase.jsonl (+ _report.json)
  - experiments/analysis/results/delta_kv_study_partC_coldwarm.jsonl (+ _report.json)

Emits into paper_journal/figures/:
  - fig_j_partA_quality.pdf     (4-arm K=5 Recall, Abstention Rate, F1 vs Baseline, Context Size)
  - fig_j_block_staircase.pdf   (K={5,10,15,20}: Measured vs Theoretical APC Cached Tokens & Node A Gen TTFT)
  - fig_j_partC_coldwarm.pdf    (Disjoint K=20 Cold vs Warm TTFT & Gold Recall across Baseline/Commit/Delta)
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import random
import sys
from typing import Any

import matplotlib.pyplot as plt
import numpy as np

_HERE = Path(__file__).resolve().parent
PROJECT_ROOT = _HERE.parent.parent
sys.path.insert(0, str(_HERE))
import figstyle  # noqa: E402

figstyle.setup()

OUT_DIR = PROJECT_ROOT / "paper_journal" / "figures"
CONF_OUT_DIR = PROJECT_ROOT / "paper" / "figures"
RESULTS_DIR = _HERE / "results"


def _save_both(fig: plt.Figure, name: str) -> Path:
    """Save vector PDF into both paper_journal/figures/ and paper/figures/."""
    import shutil
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CONF_OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / name
    fig.savefig(out, format="pdf", bbox_inches="tight")
    plt.close(fig)
    shutil.copy2(out, CONF_OUT_DIR / name)
    return out


def _save_journal(fig: plt.Figure, name: str) -> Path:
    """Save vector PDF into paper_journal/figures/ for FGCS-exclusive figures."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / name
    fig.savefig(out, format="pdf", bbox_inches="tight")
    plt.close(fig)
    return out


def _load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _boot_ci(vals: list[float], n_boot: int = 2000, seed: int = 42) -> tuple[float, float, float]:
    if not vals:
        return 0.0, 0.0, 0.0
    m = float(np.mean(vals))
    if len(vals) == 1:
        return m, m, m
    rng = np.random.default_rng(seed)
    arr = np.asarray(vals, dtype=float)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return m, float(lo), float(hi)


def plot_partA_quality() -> None:
    rep_path = RESULTS_DIR / "delta_kv_study_partA_200_report.json"
    delta_ir = _load_json(RESULTS_DIR / "devsmall_6980_sphp_delta.json")["by_k"]["5"]
    rep = _load_json(rep_path)["by_k"]["5"]

    arms = ["baseline", "commit", "delta", "delta_always"]
    labels = ["P2\nBaseline", "SPHP-\nCommit\n($\\theta{=}0.5$)", "SPHP-\nDelta\n($\\theta{=}0.5$)", "SPHP-\nDelta\n($\\theta{=}0.0$)"]
    colors = [figstyle.BLUE, figstyle.ORANGE, figstyle.AQUA, figstyle.TINTS["aqua"]]
    hatches = ["", "", "", "///"]

    # Panel (a): 6,980-query Recall vs Gold Hit on N=200
    ir_recalls = [
        delta_ir["p2_baseline"]["recall"],
        delta_ir["by_theta"]["0.5"]["sphp_commit"]["recall"],
        delta_ir["by_theta"]["0.5"]["sphp_delta"]["recall"],
        delta_ir["by_theta"]["0.0"]["sphp_delta"]["recall"],
    ]
    abs_rates = [rep[a]["abstention_rate"] * 100.0 for a in arms]
    f1_means = [rep[a]["f1_vs_baseline"]["mean"] for a in arms]
    f1_lo = [rep[a]["f1_vs_baseline"]["mean"] - rep[a]["f1_vs_baseline"]["ci95_lo"] for a in arms]
    f1_hi = [rep[a]["f1_vs_baseline"]["ci95_hi"] - rep[a]["f1_vs_baseline"]["mean"] for a in arms]
    ctx_means = [rep[a]["context_docs_mean"] for a in arms]

    fig, axes = plt.subplots(1, 3, figsize=(figstyle.FULL_W, 2.22))
    x = np.arange(len(arms))
    err_kw = figstyle.errorbar_style()

    # Panel (a): IR Recall@ctx across 6,980 queries
    ax = axes[0]
    bars = [
        ax.bar(xi, ir_recalls[i], width=0.56, **figstyle.bar_style(colors[i], hatches[i] or None))[0]
        for i, xi in enumerate(x)
    ]
    for b, v in zip(bars, ir_recalls):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.012, f"{v:.3f}", ha="center", va="bottom", fontsize=6.2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6.5)
    ax.set_ylabel("In-Context Recall ($N{=}6{,}980$)")
    ax.set_ylim(0, 0.56)
    figstyle.panel_title(ax, "(a) 6,980-Query Passage Recall")
    figstyle.despine(ax)
    figstyle.grid(ax)

    # Panel (b): Measured Context Abstention Rate (%) on N=200 paired queries
    ax = axes[1]
    bars = [
        ax.bar(xi, abs_rates[i], width=0.56, **figstyle.bar_style(colors[i], hatches[i] or None))[0]
        for i, xi in enumerate(x)
    ]
    for b, v in zip(bars, abs_rates):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.40, f"{v:.1f}%", ha="center", va="bottom", fontsize=6.2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6.5)
    ax.set_ylabel("Abstention Rate (%)")
    ax.set_ylim(0, max(abs_rates) * 1.32 + 2.0)
    figstyle.panel_title(ax, "(b) Abstention Rate ($N{=}200$)")
    figstyle.despine(ax)
    figstyle.grid(ax)

    # Panel (c): Token-F1 vs Baseline + mean context passage count annotation
    ax = axes[2]
    for i, xi in enumerate(x[1:], start=1):
        ax.bar(xi, f1_means[i], width=0.50, **figstyle.bar_style(colors[i], hatches[i] or None))
    ax.errorbar(x[1:], f1_means[1:], yerr=[f1_lo[1:], f1_hi[1:]], fmt="none", **err_kw)
    for xi, v, cx in zip(x[1:], f1_means[1:], ctx_means[1:]):
        ax.text(xi, v + 0.045, f"{v:.3f}\n({cx:.1f} docs)", ha="center", va="bottom", fontsize=6.0)
    ax.set_xticks(x[1:])
    ax.set_xticklabels(labels[1:], fontsize=6.5)
    ax.set_ylabel("Token-F1 vs. P2 Baseline")
    ax.set_ylim(0, 1.05)
    figstyle.panel_title(ax, "(c) Answer Fidelity ($T{=}0.0$)")
    figstyle.despine(ax)
    figstyle.grid(ax)

    fig.tight_layout(w_pad=1.0)
    _save_both(fig, "fig_j_partA_quality.pdf")


def _resolve_block_size() -> float:
    import re
    p = RESULTS_DIR / "vllm_apc_partB_start.txt"
    if p.exists():
        m = re.search(r'block_size="(\d+)"', p.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return float(int(m.group(1)))
    return 816.0


def plot_block_staircase() -> None:
    rows = _load_jsonl(RESULTS_DIR / "delta_kv_study_partB_staircase.jsonl")
    ks = [5, 10, 15, 20]
    B = _resolve_block_size()
    b_int = int(B)

    # Left panel: Delta hit prompt_tokens vs cached_tokens & theoretical staircase B * floor((ptok - 9)/B)
    # Right panel: Node A generation TTFT (ms) for Baseline vs SPHP-Commit (all) vs SPHP-Delta (hits & all)
    fig, axes = plt.subplots(1, 2, figsize=(figstyle.FULL_W, 2.38))
    err_kw = figstyle.errorbar_style()

    ax = axes[0]
    delta_hits_ptok, delta_hits_ctok, delta_hits_ctok_lo, delta_hits_ctok_hi = [], [], [], []
    spec_ptok_means = []
    theo_ctok_means = []
    for k in ks:
        sub = [r for r in rows if r["context_k"] == k and r["arm"] == "delta" and r.get("sphp_hit") is True]
        pt = [float(r["prompt_tokens"]) for r in sub]
        sp = [float(r.get("spec_prompt_tokens", 0)) for r in sub if r.get("spec_prompt_tokens", 0) > 0]
        ct = [float(r["cached_tokens"]) for r in sub]
        m_c, lo_c, hi_c = _boot_ci(ct)
        delta_hits_ptok.append(float(np.mean(pt)) if pt else 0.0)
        spec_ptok_means.append(float(np.mean(sp)) if sp else 0.0)
        delta_hits_ctok.append(m_c)
        delta_hits_ctok_lo.append(m_c - lo_c)
        delta_hits_ctok_hi.append(hi_c - m_c)
        # Theoretical B * floor((spec_prompt_tokens - 9) / B) per hit request
        theo = [B * math.floor(max(0.0, s - 9.0) / B) for s in sp]
        theo_ctok_means.append(float(np.mean(theo)) if theo else 0.0)

    x = np.arange(len(ks))
    w = 0.27
    ax.bar(x - w, spec_ptok_means, width=w, color=figstyle.TINTS["blue"], edgecolor=figstyle.INK, linewidth=0.55, label="Spec. prompt $L_{\\mathrm{spec}}$")
    ax.bar(x, delta_hits_ctok, width=w, **figstyle.bar_style(figstyle.AQUA), label="Measured cached tok.")
    ax.errorbar(x, delta_hits_ctok, yerr=[delta_hits_ctok_lo, delta_hits_ctok_hi], fmt="none", **err_kw)
    ax.bar(x + w, theo_ctok_means, width=w, color=figstyle.SURFACE, edgecolor=figstyle.ORANGE, hatch="///", linewidth=0.75, label="Model $B\\lfloor L_s/B\\rfloor$")
    ax.axhline(B, color=figstyle.INK_MUTED, linestyle="--", linewidth=0.75)
    ax.text(-0.02, B + 38, f"1st block ($B={b_int}$)", ha="center", va="bottom", fontsize=6.1, color=figstyle.INK_SECONDARY)
    ax.axhline(2 * B, color=figstyle.INK_MUTED, linestyle=":", linewidth=0.75)
    ax.text(1.75, 2 * B + 38, f"2nd block ($2B={2*b_int:,}$)", ha="center", va="bottom", fontsize=6.1, color=figstyle.INK_SECONDARY)
    ax.set_xticks(x)
    ax.set_xticklabels([f"$K={k}$" for k in ks])
    ax.set_ylim(0, 2380)
    ax.set_ylabel("Tokens on SPHP-Delta Hits")
    figstyle.panel_title(ax, "(a) Hybrid-SSM Block-Alignment Staircase")
    ax.legend(frameon=False, fontsize=6.4, loc="upper left")
    figstyle.despine(ax)
    figstyle.grid(ax)

    # Right panel: Node A Generation TTFT across K (Baseline vs Delta Hit vs Commit Hit)
    ax = axes[1]
    base_m, base_lo, base_hi = [], [], []
    del_m, del_lo, del_hi = [], [], []
    com_m, com_lo, com_hi = [], [], []
    for k in ks:
        mb, lb, hb = _boot_ci([float(r["node_a_gen_ttft_ms"]) for r in rows if r["context_k"] == k and r["arm"] == "baseline"])
        md, ld, hd = _boot_ci([float(r["node_a_gen_ttft_ms"]) for r in rows if r["context_k"] == k and r["arm"] == "delta" and r.get("sphp_hit") is True])
        mc, lc, hc = _boot_ci([float(r["node_a_gen_ttft_ms"]) for r in rows if r["context_k"] == k and r["arm"] == "commit" and r.get("sphp_hit") is True])
        base_m.append(mb); base_lo.append(mb - lb); base_hi.append(hb - mb)
        del_m.append(md); del_lo.append(md - ld); del_hi.append(hd - md)
        com_m.append(mc); com_lo.append(mc - lc); com_hi.append(hc - mc)

    c_base, ls_base, mk_base = figstyle.series_style(0)
    c_com, ls_com, mk_com = figstyle.series_style(1)
    c_del, ls_del, mk_del = figstyle.series_style(2)
    ax.errorbar(ks, base_m, yerr=[base_lo, base_hi], color=c_base, marker=mk_base, linestyle=ls_base, linewidth=1.4, markersize=4.6, capsize=2.5, label="P2 Baseline ($\\mathcal{F}_{1:K}$)")
    ax.errorbar(ks, del_m, yerr=[del_lo, del_hi], color=c_del, marker=mk_del, linestyle=ls_del, linewidth=1.5, markersize=4.6, capsize=2.5, label="SPHP-Delta Hit ($\\mathcal{H}_{1:K}\\Vert\\Delta$)")
    ax.errorbar(ks, com_m, yerr=[com_lo, com_hi], color=c_com, marker=mk_com, linestyle=ls_com, linewidth=1.4, markersize=4.6, capsize=2.5, label="SPHP-Commit Hit ($\\mathcal{H}_{1:K}$)")
    ax.set_xticks(ks)
    ax.set_xlabel("Retained Top-$K$ Context Passages")
    ax.set_ylabel("Node A Generation TTFT (ms)")
    figstyle.panel_title(ax, "(b) Node A Prefill Latency Across Context Size")
    ax.legend(frameon=False, fontsize=6.4, loc="upper left")
    figstyle.despine(ax)
    figstyle.grid(ax)

    fig.tight_layout(w_pad=1.2)
    _save_both(fig, "fig_j_block_staircase.pdf")


def plot_partC_coldwarm() -> None:
    rep = _load_json(RESULTS_DIR / "delta_kv_study_partC_coldwarm_report.json")["by_k"]["20"]
    arms = ["baseline", "commit", "delta"]
    labels = ["P2\nBaseline", "SPHP-\nCommit", "SPHP-\nDelta"]
    colors = [figstyle.BLUE, figstyle.ORANGE, figstyle.AQUA]

    fig, axes = plt.subplots(1, 3, figsize=(figstyle.FULL_W, 2.22))
    x = np.arange(len(arms))
    err_kw = figstyle.errorbar_style()

    for idx, (state, title) in enumerate([("cold", "(a) Cold Storage ($K{=}20$)"), ("warm", "(b) Warm Page Cache ($K{=}20$)")]):
        ax = axes[idx]
        means = [rep[a][state]["ttft_ms"]["mean"] for a in arms]
        lo = [rep[a][state]["ttft_ms"]["mean"] - rep[a][state]["ttft_ms"]["ci95_lo"] for a in arms]
        hi = [rep[a][state]["ttft_ms"]["ci95_hi"] - rep[a][state]["ttft_ms"]["mean"] for a in arms]
        bars = [ax.bar(xi, means[i], width=0.54, **figstyle.bar_style(colors[i]))[0] for i, xi in enumerate(x)]
        ax.errorbar(x, means, yerr=[lo, hi], fmt="none", **err_kw)
        for b, v, h in zip(bars, means, hi):
            ax.text(b.get_x() + b.get_width() / 2, v + h + 45, f"{v:,.0f}", ha="center", va="bottom", fontsize=6.2)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=6.6)
        ax.set_ylabel("End-to-End TTFT (ms)")
        ax.set_ylim(0, max(m + h for m, h in zip(means, hi)) * 1.22)
        figstyle.panel_title(ax, title)
        figstyle.despine(ax)
        figstyle.grid(ax)

    ax = axes[2]
    golds = [(rep[a]["gold_passage_hit_rate"] or 0.0) * 100.0 for a in arms]
    absts = [rep[a]["abstention_rate"] * 100.0 for a in arms]
    w = 0.37
    b1 = [ax.bar(xi - w / 2, golds[i], width=w, **figstyle.bar_style(colors[i]), label="Gold in Context (%)" if i == 0 else None)[0] for i, xi in enumerate(x)]
    b2 = ax.bar(x + w / 2, absts, width=w, **figstyle.bar_style(figstyle.SURFACE, "///"), label="Abstention (%)")
    for b, v in zip(b1, golds):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.1f}%", ha="center", va="bottom", fontsize=5.8)
    for b, v in zip(b2, absts):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.1f}%", ha="center", va="bottom", fontsize=5.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6.6)
    ax.set_ylabel("Share of Disjoint Queries (%)")
    ax.set_ylim(0, 114)
    figstyle.panel_title(ax, "(c) Gold Hit & Abstention ($K{=}20$)")
    ax.legend(frameon=False, fontsize=6.2, loc="upper right")
    figstyle.despine(ax)
    figstyle.grid(ax)

    fig.tight_layout(w_pad=1.0)
    _save_both(fig, "fig_j_partC_coldwarm.pdf")


def _compile_and_sync_tikz() -> None:
    """Compile canonical TikZ diagrams and sync .tex/.pdf to both figure dirs."""
    import shutil
    import subprocess
    pdflatex = shutil.which("pdflatex")
    if not pdflatex:
        win_tex = Path(r"C:\Users\Apath\AppData\Local\Programs\MiKTeX\miktex\bin\x64\pdflatex.exe")
        if win_tex.exists():
            pdflatex = str(win_tex)
    for stem in ("fig1_arch", "fig_j_delta_timeline"):
        src_tex = OUT_DIR / f"{stem}.tex"
        if not src_tex.exists():
            continue
        shutil.copy2(src_tex, CONF_OUT_DIR / f"{stem}.tex")
        if pdflatex:
            subprocess.run([pdflatex, "-interaction=nonstopmode", f"{stem}.tex"],
                           cwd=str(OUT_DIR), check=True, stdout=subprocess.DEVNULL)
            pdf_out = OUT_DIR / f"{stem}.pdf"
            if pdf_out.exists():
                shutil.copy2(pdf_out, CONF_OUT_DIR / f"{stem}.pdf")


def plot_nodeb_io_decomposition() -> None:
    """RQ1: Node B sub-stage storage vs. GPU compute under 10 GB WSL2 cap (N=180)."""
    rows = _load_jsonl(RESULTS_DIR / "nodeb_clean10gb_subset.jsonl")
    reps = [0, 1, 2]
    rep_labels = ["Repeat 0\n(Cold NVMe)", "Repeat 1\n(Warm 1st)", "Repeat 2\n(Warm 2nd)"]
    stages = [
        ("sparse_ms", "Tantivy BM25 (3.2 GB)", figstyle.BLUE, None),
        ("encode_ms", "BGE-M3 GPU Encode", figstyle.AQUA, "///"),
        ("qdrant_ms", "Qdrant InRamMmap (36.2 GB)", figstyle.ORANGE, "\\\\\\"),
    ]

    fig, (ax_a, ax_b) = plt.subplots(
        1, 2, figsize=(figstyle.FULL_W, 2.30),
        gridspec_kw={"width_ratios": [1.08, 1.0], "wspace": 0.28},
        constrained_layout=True,
    )
    err_kw = figstyle.errorbar_style()
    x = np.arange(len(reps))
    w = 0.25

    for idx, (key, label, color, hatch) in enumerate(stages):
        means, lo_e, hi_e = [], [], []
        for rep in reps:
            vals = [float(r[key]) for r in rows if r["repeat_index"] == rep]
            m, lo, hi = _boot_ci(vals)
            means.append(m)
            lo_e.append(m - lo)
            hi_e.append(hi - m)
        offset = (idx - 1) * w
        bars = ax_a.bar(x + offset, means, width=w, label=label, **figstyle.bar_style(color, hatch))
        ax_a.errorbar(x + offset, means, yerr=[lo_e, hi_e], fmt="none", **err_kw)
        for rep_i, (b, m, hi) in enumerate(zip(bars, means, hi_e)):
            if key == "qdrant_ms":
                lbl = f"{m:,.0f}" if m >= 100 else f"{m:.1f}"
                ax_a.text(b.get_x() + b.get_width() / 2, m + hi + 24, lbl,
                          ha="center", va="bottom", fontsize=5.9, color=figstyle.INK)

    ax_a.annotate(
        "65.7x cold/warm drop\n(1,156.8 vs. 17.6 ms warm)",
        xy=(1.5, 55.0), xytext=(1.10, 620.0),
        fontsize=6.2, color=figstyle.ORANGE_DARK, ha="center",
        arrowprops=dict(arrowstyle="->", color=figstyle.ORANGE_DARK, lw=0.8),
    )
    ax_a.set_xticks(x)
    ax_a.set_xticklabels(rep_labels, fontsize=6.6)
    ax_a.set_ylabel("Sub-Stage Latency (ms)")
    ax_a.set_ylim(0, 1460)
    figstyle.panel_title(ax_a, "(a) Node B Sub-Stage Latency Across Repeats")
    ax_a.legend(frameon=False, fontsize=6.1, loc="upper right")
    figstyle.despine(ax_a)
    figstyle.grid(ax_a)

    # Panel (b): Per-query scatter of Qdrant traversal vs GPU encoding
    scatter_cfg = [
        (0, "Repeat 0 (Cold NVMe)", figstyle.ORANGE, "s", 0.78),
        (1, "Repeat 1 (Warm 1st)", figstyle.BLUE, "o", 0.72),
        (2, "Repeat 2 (Warm 2nd)", figstyle.AQUA, "^", 0.75),
    ]
    for rep, lbl, col, mk, alp in scatter_cfg:
        sub = [r for r in rows if r["repeat_index"] == rep]
        ax_b.scatter(
            [float(r["encode_ms"]) for r in sub],
            [float(r["qdrant_ms"]) for r in sub],
            color=col, marker=mk, s=16, alpha=alp, edgecolors=figstyle.INK, linewidths=0.35,
            label=lbl, zorder=3,
        )
    bm25_mean = float(np.mean([r["sparse_ms"] for r in rows]))
    ax_b.axhline(bm25_mean, color=figstyle.INK_SECONDARY, linestyle="--", linewidth=0.9, zorder=2)
    ax_b.text(196, bm25_mean * 1.15, f"BM25 mean ({bm25_mean:.1f} ms)",
              ha="right", va="bottom", fontsize=5.9, color=figstyle.INK_SECONDARY)
    ax_b.text(
        196, 1380,
        "Cold head-start: 1,138.5 ms\nHost RAM steady: 78.0%",
        ha="right", va="center", fontsize=6.0, color=figstyle.INK_SECONDARY,
        bbox=dict(boxstyle="round,pad=0.25", fc=figstyle.SURFACE, ec=figstyle.BASELINE, lw=0.6),
    )
    ax_b.set_yscale("log")
    ax_b.set_xlim(35, 204)
    ax_b.set_ylim(6, 2600)
    ax_b.set_yticks([10, 25, 50, 100, 500, 1000, 2000])
    ax_b.set_yticklabels(["10", "25", "50", "100", "500", "1,000", "2,000"])
    ax_b.set_xlabel("BGE-M3 GPU Encoding Latency (ms)")
    ax_b.set_ylabel("Qdrant HNSW Traversal (ms, log)")
    figstyle.panel_title(ax_b, "(b) Storage I/O vs. Stationary GPU Compute")
    ax_b.legend(frameon=False, fontsize=6.0, loc="center right", bbox_to_anchor=(1.0, 0.65))
    figstyle.despine(ax_b)
    figstyle.grid(ax_b)

    _save_journal(fig, "fig_j_nodeb_io_decomposition.pdf")


def plot_fault_recovery() -> None:
    """RQ2: Continuous fault-injection recovery timelines (2N Node B vs 3N Node C)."""
    rq2_dir = PROJECT_ROOT / "experiments" / "bench" / "rq2_runs"
    runs = [
        ("rq2_20261014T193648Z.jsonl", "(a) Two-Node: 45 s Node B Termination",
         "2 timeouts (seq 66-67)\nTTR = 86.5 s\n295/295 recovered (p50 = 1.86 s)", 1.83, False),
        ("rq2_20261020T193630Z.jsonl", "(b) Three-Node: 45 s Node C Termination",
         "TTR = 64.3 s, 70 healthy\n(p50 = 2.05 s), then\n226 trailing edge stalls", 2.07, True),
    ]

    fig, axes = plt.subplots(1, 2, figsize=(figstyle.FULL_W, 2.38), sharey=True)
    for ax, (fname, title, note, pre_med_s, has_stall) in zip(axes, runs):
        rows = _load_jsonl(rq2_dir / fname)
        ok_x = [int(r["seq"]) for r in rows if r.get("ok")]
        ok_y = [float(r["latency_ms"]) / 1000.0 for r in rows if r.get("ok")]
        err_x = [int(r["seq"]) for r in rows if not r.get("ok")]
        err_y = [float(r["latency_ms"]) / 1000.0 for r in rows if not r.get("ok")]

        rec_seq = next((int(r["seq"]) for r in rows if r.get("segment") == "recovered"), 70)
        ax.axvspan(65, rec_seq, color=figstyle.DIVERGING_MID, alpha=0.95, zorder=0, label="Fault / recovery")
        if has_stall:
            stall_seq = next((int(r["seq"]) for r in rows if r.get("segment") == "recovered" and not r.get("ok")), 139)
            ax.axvspan(stall_seq, 365, color="#fdecec", alpha=0.85, zorder=0)

        ax.axhline(pre_med_s, color=figstyle.INK_MUTED, linestyle="--", linewidth=0.85, zorder=1)
        ax.axhline(30.0, color=figstyle.INK_MUTED, linestyle=":", linewidth=0.85, zorder=1)
        ax.axvline(65, color=figstyle.INK_SECONDARY, linestyle="--", linewidth=0.9, zorder=2)

        ax.scatter(ok_x, ok_y, color=figstyle.BLUE, marker="o", s=8, alpha=0.75, linewidths=0,
                   label="Healthy request", zorder=3)
        ax.scatter(err_x, err_y, color=figstyle.STATUS_CRITICAL, marker="x", s=22, linewidths=1.0,
                   label="Timeout / reset", zorder=4)

        ax.text(74, 0.90, "Kill @ seq 65", ha="left", va="bottom", fontsize=5.9, color=figstyle.INK_SECONDARY)
        ax.text(8, 32.5, "30 s client timeout", ha="left", va="bottom", fontsize=5.8, color=figstyle.INK_SECONDARY)
        ax.text(
            230 if not has_stall else 250, 11.5, note,
            ha="center", va="center", fontsize=6.0, color=figstyle.INK,
            bbox=dict(boxstyle="round,pad=0.25", fc=figstyle.SURFACE, ec=figstyle.BASELINE, lw=0.6),
            zorder=5,
        )

        ax.set_yscale("log")
        ax.set_xlim(-5, 370)
        ax.set_ylim(0.8, 48.0)
        ax.set_yticks([1, 2, 5, 10, 30])
        ax.set_yticklabels(["1", "2", "5", "10", "30"])
        ax.set_xlabel("Sequential Request Index (2.5 s pacing)")
        figstyle.panel_title(ax, title)
        figstyle.despine(ax)
        figstyle.grid(ax)

    axes[0].set_ylabel("End-to-End Latency (s, log)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.02),
               ncol=3, frameon=False, fontsize=6.4)
    fig.tight_layout(rect=[0, 0, 1, 0.92], w_pad=1.0)
    _save_journal(fig, "fig_j_fault_recovery.pdf")


def plot_delta_k_sweep() -> None:
    """RQ3: Full-split 6,980-query multi-K recall vs context growth and theta hit-rate sensitivity."""
    d = _load_json(RESULTS_DIR / "devsmall_6980_sphp_delta.json")["by_k"]
    ks = [5, 10, 15, 20]

    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(figstyle.FULL_W, 2.22))

    # Panel (a): In-Context Recall vs Mean Retained Context Passages
    p2_x = [float(k) for k in ks]
    p2_y = [float(d[str(k)]["p2_baseline"]["recall"]) for k in ks]
    cm_x = [float(k) for k in ks]
    cm_y = [float(d[str(k)]["by_theta"]["0.5"]["sphp_commit"]["recall"]) for k in ks]
    dl_x = [float(d[str(k)]["by_theta"]["0.5"]["sphp_delta"]["mean_ctx_docs"]) for k in ks]
    dl_y = [float(d[str(k)]["by_theta"]["0.5"]["sphp_delta"]["recall"]) for k in ks]
    da_x = [float(d[str(k)]["by_theta"]["0.0"]["sphp_delta"]["mean_ctx_docs"]) for k in ks]
    da_y = [float(d[str(k)]["by_theta"]["0.0"]["sphp_delta"]["recall"]) for k in ks]

    c0, ls0, mk0 = figstyle.series_style(0)
    c1, ls1, mk1 = figstyle.series_style(1)
    c2, ls2, mk2 = figstyle.series_style(2)

    ax_a.plot(p2_x, p2_y, color=c0, linestyle=ls0, marker=mk0, markersize=4.6, linewidth=1.4, label="P2 Baseline ($\\mathcal{F}_{1:K}$)")
    ax_a.plot(cm_x, cm_y, color=c1, linestyle=ls1, marker=mk1, markersize=4.6, linewidth=1.4, label="SPHP-Commit ($\\theta{=}0.5$)")
    ax_a.plot(dl_x, dl_y, color=c2, linestyle=ls2, marker=mk2, markersize=5.0, linewidth=1.5, label="SPHP-Delta ($\\theta{=}0.5$)")
    ax_a.scatter(da_x, da_y, facecolor="white", edgecolor=c2, marker=mk2, s=22, linewidths=1.0, zorder=4, label="SPHP-Delta ($\\theta{=}0.0$)")

    for k, px, py, dx, dy in zip(ks, p2_x, p2_y, dl_x, dl_y):
        ax_a.annotate(f"$K={k}$", (px, py), xytext=(-3, 5), textcoords="offset points", ha="center", va="bottom", fontsize=5.8, color=figstyle.BLUE_DARK)
        ax_a.annotate(f"{dx:.1f}", (dx, dy), xytext=(5, -7), textcoords="offset points", ha="left", va="top", fontsize=5.8, color=figstyle.AQUA_DARK)

    ax_a.set_xlim(2.5, 31.0)
    ax_a.set_ylim(0.28, 0.74)
    ax_a.set_xlabel("Mean Retained Passages in Context ($\\overline{K}_{\\mathrm{ctx}}$)")
    ax_a.set_ylabel("In-Context Recall ($N{=}6{,}980$)")
    figstyle.panel_title(ax_a, "(a) Recall vs. Context Depth Across $K$")
    ax_a.legend(frameon=False, fontsize=6.0, loc="lower right")
    figstyle.despine(ax_a)
    figstyle.grid(ax_a)

    # Panel (b): Verification hit rate across K and barrier threshold theta
    for idx, (th, lbl) in enumerate([("0.5", "$\\theta{=}0.5$ (default)"), ("0.6", "$\\theta{=}0.6$"), ("0.8", "$\\theta{=}0.8$")]):
        c, ls, mk = figstyle.series_style(idx)
        ys = [float(d[str(k)]["by_theta"][th]["hit_rate"]) * 100.0 for k in ks]
        ax_b.plot(ks, ys, color=c, linestyle=ls, marker=mk, markersize=4.6, linewidth=1.45, label=lbl)
        for kv, yv in zip(ks, ys):
            dy = 5 if idx == 0 else (-8 if idx == 1 and kv >= 10 else 5)
            va = "bottom" if dy > 0 else "top"
            ax_b.annotate(f"{yv:.1f}%", (kv, yv), xytext=(0, dy), textcoords="offset points",
                          ha="center", va=va, fontsize=5.8, color=figstyle.INK)

    ax_b.axhline(15.1, color=figstyle.INK_MUTED, linestyle=":", linewidth=0.95, zorder=1)
    ax_b.text(20.6, 22.0, "Cold break-even $h_{\\mathrm{be}} = 15.1\\%$", ha="right", va="bottom",
              fontsize=6.0, color=figstyle.INK_SECONDARY)
    ax_b.set_xticks(ks)
    ax_b.set_xlim(3.8, 21.5)
    ax_b.set_ylim(0, 112)
    ax_b.set_xlabel("Top-$K$ Depth (Pool $2K$)")
    ax_b.set_ylabel("Verification Hit Rate (%)")
    figstyle.panel_title(ax_b, "(b) Barrier Hit Rate & Parity Sawtooth")
    ax_b.legend(frameon=False, fontsize=6.1, loc="center left", bbox_to_anchor=(0.02, 0.56))
    figstyle.despine(ax_b)
    figstyle.grid(ax_b)

    fig.tight_layout(w_pad=1.1)
    _save_journal(fig, "fig_j_delta_k_sweep.pdf")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CONF_OUT_DIR.mkdir(parents=True, exist_ok=True)
    _compile_and_sync_tikz()
    plot_nodeb_io_decomposition()
    plot_fault_recovery()
    plot_delta_k_sweep()
    plot_partA_quality()
    plot_block_staircase()
    plot_partC_coldwarm()
    print("Generated and synced all journal figures in", OUT_DIR, "and", CONF_OUT_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Publication-grade vector figures for the ICDCS paper.

Generates IEEE-styled vector PDFs into ``paper/figures/``:

  * fig1_arch.pdf             -- System architecture diagram. Hand-tuned static
                                   design owned by paper/figures/generate_fig1.py
                                   (the canonical Figure 1 generator); this
                                   pipeline only regenerates it so a single
                                   entry point rebuilds every figure.
  * fig2_topologies.pdf       -- Placement topology taxonomy (P0, P1, P2,
                                  P2-SPHP, P3) as a component-placement matrix.
  * fig3_sphp_timeline.pdf    -- Measured-mechanism timeline: SPHP speculative
                                 prefill overlap vs. serialized P2, driven by
                                 the campaign-fitted WARM stage components, with
                                 the measured cold/warm TTFT deltas annotated.
  * fig4_stage_breakdown.pdf  -- TTFT composition (retrieval barrier + fusion +
                                 prefill residual) per RTT tier, cold vs. warm.
  * fig5_ttft_vs_rtt.pdf      -- MEASURED TTFT vs. WAN RTT, baseline vs. SPHP,
                                 cold and warm panels, bootstrap-95% CIs.
  * fig6_crossover_map.pdf    -- Placement scenario curves over (RTT, BW):
                                 TTFT vs RTT per topology (warm + cold SPHP
                                 pair) and TTFT vs BW showing the hydrated-text
                                 serialization crossover.
  * fig7_retrieval_quality.pdf-- MRR@10 / nDCG@10 / Recall@100 / Recall@1000:
                                 Sparse vs. Dense vs. Hybrid, seeded 500-query
                                 live evaluation on Node B.
  * fig8_cost_model_parity.pdf-- Regime-level parity: predicted vs. observed
                                 per-tier mean TTFT (cold/warm x P2/SPHP),
                                 +/-10% bands, LOTO MAPE annotations.

Data sources
------------
  * benchmarks/campaigns/campaign_v2_confirm_2node_20261013.jsonl  (2026-10-13
    confirmatory re-baseline; measured record, N=120/arm)
  * experiments/analysis/results/costmodel_refit_v2_20261013.json (refit parameters
    on the re-baseline + RP-2 adopted SPHP form; regime-level LOTO validation)
  * experiments/analysis/results/crossover_analysis.json (+ _cold.json; model sweeps)
  * experiments/analysis/results/live_retrieval_quality.json (seeded 500-query quality)

Styling
-------
Validated colorblind-safe palette (CVD dE >= 9.2 all-pairs on the first three
slots; the two sub-3:1 hues carry in-figure value labels as relief), one axis
per panel, vector PDF, clean sans-serif, no clipped labels. Single-column
figures are 3.5 in wide and full-width figures 7.16 in wide so 8 pt fonts
remain >= 8 pt at print size.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import rcParams
from matplotlib.ticker import NullFormatter
from matplotlib.patches import FancyBboxPatch

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
PROJECT_ROOT = _HERE.parent.parent          # repo root (script lives in experiments/analysis)
# Re-baselined 2026-10-13 confirmatory campaign (the paper's dataset of record;
# pinned explicitly rather than glob-newest so a later bench campaign landing in
# the same directory cannot silently re-point the paper figures).
CAMPAIGN_FILE = PROJECT_ROOT / "experiments" / "bench" / "campaigns" / "campaign_v2_confirm_2node_20261013.jsonl"
CROSSOVER_FILE = _HERE / "results" / "crossover_analysis.json"
CROSSOVER_COLD_FILE = _HERE / "results" / "crossover_analysis_cold.json"
# Refit + RP-2 adopted cost model on the re-baseline (supersedes
# cost_model_validation.json, which was fitted on the 2026-09-18 campaign).
REFIT_FILE = _HERE / "results" / "costmodel_refit_v2_20261013.json"
LIVE_QUALITY_FILE = _HERE / "results" / "live_retrieval_quality.json"
FIG_DIR = PROJECT_ROOT / "paper" / "figures"
JOURNAL_FIG_DIR = PROJECT_ROOT / "paper_journal" / "figures"

sys.path.insert(0, str(_HERE))
from cost_model import PlacementCostModel  # noqa: E402
import figstyle  # noqa: E402

figstyle.setup()

# Variant/topology entities (fixed across all figures via figstyle).
C_P2 = figstyle.BLUE
C_SPHP = figstyle.ORANGE
C_P3 = figstyle.AQUA
C_P0 = figstyle.YELLOW

# Pipeline-stage entities (fixed across all figures).
C_SPARSE = figstyle.BLUE
C_DENSE = figstyle.ORANGE
C_FUSION = figstyle.AQUA
C_PREFILL = figstyle.TINTS["blue"]
C_DECODE = figstyle.MAGENTA
C_WAN = figstyle.INK_MUTED        # transport is chrome, not a data series

# Retrieval-quality modes (fixed across all figures).
C_MODE_SPARSE, C_MODE_DENSE, C_MODE_HYBRID = C_SPARSE, C_DENSE, C_FUSION

# Print widths (inches): \columnwidth = 3.5, \textwidth = 7.16.
COL_W = figstyle.COL_W
FULL_W = figstyle.FULL_W


def _save(fig: plt.Figure, name: str) -> Path:
    """Save a vector PDF to both paper/figures/ and paper_journal/figures/."""
    import shutil
    out = FIG_DIR / name
    fig.savefig(out, format="pdf", bbox_inches="tight")
    plt.close(fig)
    JOURNAL_FIG_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out, JOURNAL_FIG_DIR / name)
    return out


# ---------------------------------------------------------------------------
# Data loading & statistics
# ---------------------------------------------------------------------------
def campaign_path() -> Path:
    if not CAMPAIGN_FILE.exists():
        raise FileNotFoundError(f"re-baseline campaign missing: {CAMPAIGN_FILE}")
    return CAMPAIGN_FILE


def load_campaign() -> list[dict]:
    records = []
    with open(campaign_path(), "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("error") or not isinstance(r.get("ttft_ms"), (int, float)):
                continue
            records.append(r)
    if not records:
        raise ValueError(f"no usable records in {newest_campaign()}")
    return records


def load_crossover() -> list[dict]:
    with open(CROSSOVER_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_refit() -> dict:
    with open(REFIT_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_live_quality() -> dict:
    with open(LIVE_QUALITY_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _rp2_hit_credit_ms(state: str) -> float:
    """RP-2 state-dependent SPHP KV-prefix hit credit C_s.

    Source: results/rp2_production_port_20261014.json (adopted RP-2 production
    port; like-for-like PASS 42/44 checks). Cold-only by construction -- the
    warm state carries C_w = 0.0 (the prefix is already resident).
    """
    with open(_HERE / "results" / "rp2_production_port_20261014.json",
              "r", encoding="utf-8") as f:
        rp2 = json.load(f)
    return float(
        rp2["new_20261013"]["states"][state]["full_fit_C_ms"]["production"]
    )


def model_from_refit(state: str) -> PlacementCostModel:
    """Rebuild the re-baselined (2026-10-13) PlacementCostModel for a cache state.

    Parameters come from costmodel_refit_v2_20261013.json (per-term refit on the
    confirmatory campaign). The RP-2 adopted SPHP form adds the cold-only hit
    credit (64 ms; 0.0 warm by construction). The hydration term keeps the
    model's 5.0 ms/doc class default: the refit's 5-doc hydration fit is
    degenerate on this data (top_k = 10 constant, per-doc fit negative -- see
    the refit MD's linearity note), so there is no sourced per-doc value to
    adopt.
    """
    p = load_refit()["per_term"]["params"]["new"][state]["fitted_params"]
    return PlacementCostModel(
        t_sparse_base_ms=p["t_sparse_base_ms"],
        t_dense_base_ms=p["t_dense_base_ms"],
        t_fusion_base_ms=p["t_fusion_base_ms"],
        t_hydrate_per_doc_ms=5.0,
        t_prefill_base_ms=p["t_prefill_base_ms"],
        decode_tok_per_sec=p["decode_tok_per_sec"],
        sphp_hit_rate=p["sphp_hit_rate"],
        t_sphp_miss_penalty_ms=p["t_sphp_miss_penalty_ms"],
        sphp_hit_credit_ms=_rp2_hit_credit_ms(state),
    )


def boot_ci(xs: list[float], iters: int = 2000, seed: int = 42) -> tuple[float, float]:
    """Percentile bootstrap 95% CI of the mean (seeded, deterministic)."""
    arr = np.asarray(xs, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(iters, len(arr)))
    means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def boot_ci_rel(a: list[float], b: list[float], iters: int = 2000, seed: int = 42):
    """Bootstrap 95% CI of the relative delta (mean(a)-mean(b))/mean(b), in %."""
    arr_a = np.asarray(a, dtype=float)
    arr_b = np.asarray(b, dtype=float)
    rng = np.random.default_rng(seed)
    ia = rng.integers(0, len(arr_a), size=(iters, len(arr_a)))
    ib = rng.integers(0, len(arr_b), size=(iters, len(arr_b)))
    rel = ((arr_a[ia].mean(axis=1) - arr_b[ib].mean(axis=1))
           / arr_b[ib].mean(axis=1) * 100.0)
    lo, hi = np.percentile(rel, [2.5, 97.5])
    return float(lo), float(hi), float(rel.mean())


def _tier_means(records: list[dict], value_key: str = "ttft_ms") -> tuple[list[float], list[list[float]]]:
    tiers = sorted({float(r["rtt_ms"]) for r in records})
    values = [[r[value_key] for r in records if float(r["rtt_ms"]) == t] for t in tiers]
    return tiers, values


# ---------------------------------------------------------------------------
# Fig 1 -- System architecture
# ---------------------------------------------------------------------------
def fig1_arch(model_warm: PlacementCostModel) -> Path:
    # Figure 1 is a hand-tuned static diagram owned by
    # paper/figures/generate_fig1.py (self-contained; it writes fig1_arch.pdf
    # next to itself).  This pipeline only delegates to the generator so a
    # single entry point rebuilds every figure; the fitted model is unused by
    # design (the diagram carries fixed design constants, not fitted data).
    del model_warm
    generator = FIG_DIR / "generate_fig1.py"
    if not generator.exists():
        raise FileNotFoundError(f"Figure 1 generator missing: {generator}")
    import subprocess
    subprocess.run([sys.executable, str(generator)], check=True)
    return FIG_DIR / "fig1_arch.pdf"


# ---------------------------------------------------------------------------
# Fig 2 -- Placement topology taxonomy
# ---------------------------------------------------------------------------
def fig2_topologies() -> Path:
    # figstyle applies rcParams globally; scope it to this figure and restore
    # the prior state afterwards so the other paper figures are unaffected.
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig2_topologies()
    finally:
        rcParams.update(saved_rc)


def _fig2_topologies() -> Path:
    topologies = [
        ("P0", "Colocated",
         [["Ingress"], [], ["All stages"]]),
        ("P1", "Cloud Baseline",
         [["Ingress proxy"], [], ["Sparse, Dense", "Fusion, Hydrate", "Generation"]]),
        ("P2", "3-Node Split",
         [["Ingress", "Sparse"], ["Dense", "Fusion"], ["Hydrate", "Prefill", "Decode"]]),
        ("P2-SPHP", "Spec. 3-Node",
         [["Ingress, Sparse", "Early Hint H"], ["Dense", "Fusion"], ["Hydrate", "Spec. Prefill", "Decode"]]),
        ("P2-Consol", "2-Node Control",
         [["Ingress"], ["Sparse, Dense", "Fusion"], ["Hydrate", "Prefill", "Decode"]]),
        ("P3", "Edge Hydrate",
         [["Ingress", "Sparse"], ["Dense, Fusion", "Hydrate"], ["Prefill", "Decode"]]),
    ]
    col_titles = ["", "Edge (Node C)", "Retrieval (Node B)", "Generation (Node A)"]
    col_x = [0, 1.4, 4.0, 6.8, 10.0]
    # Column fills are light tints of the categorical palette (figstyle.TINTS);
    # strokes are neutral ink so the tint carries the node role and grayscale
    # / CVD survival never rests on a saturated hue.  Role -> tint: Edge (Node C) ->
    # aqua (entry side), Retrieval (Node B) -> blue (retrieval), Generation (Node A)
    # -> orange (generation host).  The taxonomy-label column (j0) is white
    # with a muted stroke, like the diagram chrome in fig1_arch.
    col_fc = ["white",
              figstyle.TINTS["aqua"],   # Edge (Node C) -- entry side
              figstyle.TINTS["blue"],   # Retrieval (Node B) -- retrieval
              figstyle.TINTS["orange"]]  # Generation (Node A) -- generation
    col_ec = [figstyle.INK_MUTED,   # taxonomy-label column
              figstyle.INK_SECONDARY,  # Edge (Node C)
              figstyle.INK,   # Retrieval (Node B)
              figstyle.INK]  # Generation (Node A)

    n_rows = len(topologies)
    row_h = 1.2
    header_h = 0.55
    total_h = header_h + n_rows * row_h

    fig, ax = plt.subplots(figsize=(FULL_W, total_h * 0.92 + 0.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, total_h)
    ax.axis("off")

    def cell(x0, x1, y0, y1, title, items, fc, ec, title_fs=8, item_fs=7):
        p = FancyBboxPatch((x0, y0), x1 - x0, y1 - y0,
                           boxstyle="round,pad=0.0,rounding_size=0.06",
                           linewidth=0.9, edgecolor=ec, facecolor=fc, zorder=2)
        ax.add_patch(p)
        if title:
            ax.text((x0 + x1) / 2, y1 - 0.12, title, ha="center", va="top",
                    fontsize=title_fs, fontweight="bold", color=figstyle.INK,
                    zorder=3)
        if items:
            top = y1 - 0.32
            step = (y1 - y0 - 0.40) / max(len(items), 1)
            for i, it in enumerate(items):
                ax.text((x0 + x1) / 2, top - i * step, "• " + it, ha="center",
                        va="top", fontsize=item_fs, color=figstyle.INK, zorder=3)

    y_top = total_h
    for j, ct in enumerate(col_titles):
        cell(col_x[j], col_x[j + 1], y_top - header_h, y_top,
             ct, [], col_fc[j], col_ec[j], title_fs=8)

    for i, (name, desc, cells) in enumerate(topologies):
        y1 = y_top - header_h - i * row_h
        y0 = y1 - row_h
        cell(col_x[0], col_x[1], y0, y1, name, [desc], "white",
             figstyle.INK, title_fs=8, item_fs=6)
        for j, items in enumerate(cells):
            cell(col_x[j + 1], col_x[j + 2], y0, y1, "", items,
                 col_fc[j + 1], col_ec[j + 1], item_fs=7)

    ax.set_title("Placement Topology Taxonomy (P0–P3)",
                 loc="left", fontsize=8, color=figstyle.INK)
    return _save(fig, "fig2_topologies.pdf")


# ---------------------------------------------------------------------------
# Fig 3 -- SPHP speculative prefill timeline (measured-mechanism Gantt)
# ---------------------------------------------------------------------------
def _sphp_deltas(campaign: list[dict]) -> dict:
    """Measured per-state SPHP TTFT deltas (relative %) with CIs."""
    out = {}
    for state in ("cold", "warm"):
        recs = [r for r in campaign
                if (r.get("repeat_index", 0) == 0) == (state == "cold")]
        base = [r["ttft_ms"] for r in recs if r.get("variant") == "baseline"]
        sphp = [r["ttft_ms"] for r in recs if r.get("variant") == "sphp"]
        lo, hi, rel = boot_ci_rel(sphp, base)
        out[state] = {"rel_pct": rel, "ci": (lo, hi),
                      "base_mean": float(np.mean(base)),
                      "sphp_mean": float(np.mean(sphp))}
    return out


def fig3_sphp_timeline(model_warm: PlacementCostModel, campaign: list[dict]) -> Path:
    tex_path = FIG_DIR / "fig3_sphp_timeline.tex"
    if tex_path.exists():
        import subprocess
        subprocess.run(["pdflatex", "-interaction=batchmode", f"-output-directory={FIG_DIR}", str(tex_path)], check=True)
        return FIG_DIR / "fig3_sphp_timeline.pdf"
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig3_sphp_timeline(model_warm, campaign)
    finally:
        rcParams.update(saved_rc)


def _fig3_sphp_timeline(model_warm: PlacementCostModel, campaign: list[dict]) -> Path:
    rtt, bw, top_k = 40.0, 100.0, 10

    sparse = model_warm.t_sparse_base_ms
    dense = model_warm.t_dense_base_ms
    fusion = model_warm.t_fusion_base_ms
    prefill = model_warm.t_prefill_base_ms  # residual: includes hydration

    wan_hint = model_warm.wan_delay_ms(model_warm.query_bytes + 5 * model_warm.doc_id_bytes, rtt, bw)
    wan_fused = model_warm.wan_delay_ms(model_warm.query_bytes + top_k * model_warm.doc_id_bytes, rtt, bw)

    # Series encoding (figstyle). The three data-carrying stages -- sparse,
    # dense and generation (prefill) -- take the figstyle CATEGORICAL slots in
    # slot order (0=BLUE, 1=ORANGE, 2=AQUA). Each bar's FILL is the slot's
    # light tint (figstyle.TINTS), its STROKE is the full slot color, and its
    # HATCH is a per-slot secondary encoding so the stages stay separable when
    # printed in grayscale or viewed by a colorblind reader (hue alone never
    # carries the distinction).  WAN transport is chrome, not a data series:
    # it gets the muted ink for both fill and stroke, with no hatch and no
    # slot color.
    (c_sparse, _, _) = figstyle.series_style(0)   # BLUE   -> sparse
    (c_dense, _, _) = figstyle.series_style(1)    # ORANGE -> dense
    (c_prefill, _, _) = figstyle.series_style(2)  # AQUA   -> generation
    # Per-slot hatch (grayscale/CVD secondary encoding; fig4 uses the same
    # idiom of a distinct hatch per categorical slot).
    _HATCH = {"sparse": "", "dense": "\\", "prefill": "//"}
    # Slot -> figstyle.TINTS key for the bar fill (light tint of the slot).
    _TINT = {"sparse": "blue", "dense": "orange", "prefill": "aqua"}

    # ---- (a) Baseline P2: serialized ----
    base = [
        ("Dense leg (BGE-M3)", 0.0, dense, "dense"),
        ("Sparse leg (BM25)", 0.0, sparse, "sparse"),
        ("WAN: fused context", dense + fusion, wan_fused, "wan"),
        ("Prefill (incl. hydrate)", dense + fusion + wan_fused, prefill, "prefill"),
    ]
    base_ttft = dense + fusion + wan_fused + prefill

    # ---- (b) P2-SPHP: speculative prefill overlaps the dense leg ----
    spec_prefill_start = sparse + wan_hint
    spec_prefill_end = spec_prefill_start + prefill
    fused_arrival = dense + fusion + wan_fused
    sphp_ttft = max(fused_arrival, spec_prefill_end)

    sphp = [
        ("Dense leg (BGE-M3)", 0.0, dense, "dense"),
        ("Sparse leg (BM25)", 0.0, sparse, "sparse"),
        ("WAN: sparse hint", sparse, wan_hint, "wan"),
        ("Provisional prefill", spec_prefill_start, prefill, "prefill"),
    ]

    fig, (ax_base, ax_sphp) = plt.subplots(
        2, 1, figsize=(FULL_W, 2.7), sharex=True,
        gridspec_kw={"hspace": 0.35},
    )

    def draw_gantt(ax, bars, ttft, title, provisional_idx=None):
        n = len(bars)
        names = []
        for i, (label, start, dur, role) in enumerate(bars):
            y = n - 1 - i
            names.append(label)
            if role == "wan":
                fill, edge, hatch = figstyle.INK_MUTED, figstyle.INK_MUTED, None
            else:
                slot_color = {"sparse": c_sparse,
                              "dense": c_dense,
                              "prefill": c_prefill}[role]
                fill, edge, hatch = figstyle.TINTS[_TINT[role]], slot_color, _HATCH[role]
            alpha = 0.55 if i == provisional_idx else 1.0
            ax.barh(y, dur, left=start, height=0.6, color=fill,
                    alpha=alpha, hatch=hatch, edgecolor=edge,
                    linewidth=1.0, zorder=3)
            if dur >= 250.0:
                ax.text(start + dur / 2.0, y, f"{label}  ({dur:.0f} ms)",
                        va="center", ha="center", fontsize=8,
                        color=figstyle.INK,
                        bbox=dict(boxstyle="square,pad=0.15", fc="white", ec="none", alpha=0.85),
                        zorder=4)
            else:
                ax.annotate(f"{label} ({dur:.1f} ms)", xy=(start + dur, y),
                            xytext=(start + dur + 15.0, y),
                            va="center", ha="left", fontsize=8,
                            color=figstyle.INK_SECONDARY, zorder=4,
                            arrowprops=dict(arrowstyle="-",
                                            color=figstyle.INK_SECONDARY,
                                            lw=0.8, shrinkA=0, shrinkB=0))
        # TTFT completion marker
        ax.axvline(ttft, color=figstyle.INK_SECONDARY, linestyle="--",
                   linewidth=1.0, zorder=2)
        ax.text(ttft, n - 0.10, f"TTFT={ttft:.0f} ms ",
                va="bottom", ha="right", fontsize=8, color=figstyle.INK)
        ax.set_yticks(range(n))
        ax.set_yticklabels(list(reversed(names)), fontsize=8)
        ax.set_title(title, loc="left", fontsize=8, color=figstyle.INK)
        ax.set_xlim(0, max(b[1] + b[2] for b in bars) * 1.22)
        ax.set_ylim(-0.6, n + 0.75)
        figstyle.despine(ax)
        figstyle.grid(ax)

    draw_gantt(ax_base, base, base_ttft,
               f"(a) Baseline P2 — serialized (RTT={rtt:.0f} ms, BW={bw:.0f} Mbps, warm fit)")
    draw_gantt(ax_sphp, sphp, sphp_ttft,
               "(b) P2-SPHP — provisional prefill overlaps the dense leg (kept on hit)",
               provisional_idx=3)

    ax_sphp.set_xlabel("Time (ms)")

    return _save(fig, "fig3_sphp_timeline.pdf")


# ---------------------------------------------------------------------------
# Fig 4 -- TTFT composition per RTT tier (cold vs. warm)
# ---------------------------------------------------------------------------
def fig4_stage_breakdown(campaign: list[dict]) -> Path:
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig4_stage_breakdown(campaign)
    finally:
        rcParams.update(saved_rc)


def _fig4_stage_breakdown(campaign: list[dict]) -> Path:
    tiers_all = sorted({float(r["rtt_ms"]) for r in campaign})
    tier_labels = [f"{int(t)}" for t in tiers_all]

    fig, axes = plt.subplots(2, 1, figsize=(COL_W, 2.7), sharex=True)
    panels = [("cold", "(a) Cold prefix (repeat 0)"), ("warm", "(b) Warm (repeats 1+)")]

    for ax, (state, title) in zip(axes, panels):
        recs = [r for r in campaign
                if r.get("variant") == "baseline"
                and (r.get("repeat_index", 0) == 0) == (state == "cold")]
        stages = {"Retrieval": [],
                  "Hydrate + WAN + Prefill": []}
        for t in tiers_all:
            tr = [r for r in recs if float(r["rtt_ms"]) == t]
            sparse = float(np.mean([r["sparse_ms"] for r in tr]))
            dense = float(np.mean([r["dense_ms"] for r in tr]))
            fusion = float(np.mean([r["fusion_ms"] for r in tr]))
            ttft = float(np.mean([r["ttft_ms"] for r in tr]))
            stages["Retrieval"].append(max(sparse, dense))
            stages["Hydrate + WAN + Prefill"].append(max(ttft - max(sparse, dense) - fusion, 0.0))

        segments = [
            (figstyle.BLUE, None),
            (figstyle.TINTS["blue"], "///"),
        ]
        x = np.arange(len(tiers_all))
        width = 0.52
        bottom = np.zeros(len(tiers_all))
        for (label, vals), (color, hatch) in zip(stages.items(), segments):
            vals = np.array(vals)
            ax.bar(x, vals, width, bottom=bottom, label=label,
                   **figstyle.bar_style(color, hatch))
            bottom += vals

        ax.set_ylabel("TTFT (ms)")
        figstyle.panel_title(ax, title)
        ax.set_ylim(0, bottom.max() * 1.15)
        if state == "cold":
            ax.set_yticks([0, 500, 1000, 1500])
        figstyle.despine(ax)
        figstyle.grid(ax)

    axes[1].set_xticks(x)
    axes[1].set_xticklabels(tier_labels)
    axes[1].set_xlabel("WAN RTT (ms)")

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.02),
               ncol=2, frameon=False, fontsize=6.8)

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    return _save(fig, "fig4_stage_breakdown.pdf")


# ---------------------------------------------------------------------------
# Fig 5 -- MEASURED TTFT vs. WAN RTT (cold / warm; baseline vs. SPHP)
# ---------------------------------------------------------------------------
def fig5_ttft_vs_rtt(campaign: list[dict]) -> Path:
    # figstyle applies rcParams globally; scope it to this figure and restore
    # the prior state afterwards so the other paper figures are unaffected.
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig5_ttft_vs_rtt(campaign)
    finally:
        rcParams.update(saved_rc)


def _fig5_ttft_vs_rtt(campaign: list[dict]) -> Path:
    fig, axes = plt.subplots(2, 1, figsize=(COL_W, 2.55), sharex=True)

    for ax, (state, title) in zip(axes, [("cold", "(a) Cold-prefix stratum"),
                                         ("warm", "(b) Warm steady state")]):
        recs = [r for r in campaign
                if (r.get("repeat_index", 0) == 0) == (state == "cold")]
        tiers, base_vals = _tier_means([r for r in recs if r.get("variant") == "baseline"])
        _, sphp_vals = _tier_means([r for r in recs if r.get("variant") == "sphp"])

        base_mean = [float(np.mean(v)) for v in base_vals]
        base_ci = [boot_ci(v) for v in base_vals]
        sphp_mean = [float(np.mean(v)) for v in sphp_vals]
        sphp_ci = [boot_ci(v) for v in sphp_vals]

        (c_base, ls_base, mk_base) = figstyle.series_style(0)
        (c_sphp, ls_sphp, mk_sphp) = figstyle.series_style(1)
        ax.errorbar(tiers, base_mean,
                    yerr=[[m - c[0] for m, c in zip(base_mean, base_ci)],
                          [c[1] - m for m, c in zip(base_mean, base_ci)]],
                    marker=mk_base, markersize=4.8, linestyle=ls_base, linewidth=1.4,
                    color=c_base, capsize=2.8, capthick=0.9, label="P2 baseline")
        ax.errorbar(tiers, sphp_mean,
                    yerr=[[m - c[0] for m, c in zip(sphp_mean, sphp_ci)],
                          [c[1] - m for m, c in zip(sphp_mean, sphp_ci)]],
                    marker=mk_sphp, markersize=4.8, linestyle=ls_sphp, linewidth=1.4,
                    color=c_sphp, capsize=2.8, capthick=0.9, label="SPHP-Commit")

        ax.set_ylabel("TTFT (ms)")
        figstyle.panel_title(ax, title)
        figstyle.despine(ax)
        figstyle.grid(ax)

    axes[1].set_xticks(tiers)
    axes[1].set_xlabel("WAN RTT (ms)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.01),
               ncol=2, frameon=False, fontsize=6.8)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    return _save(fig, "fig5_ttft_vs_rtt.pdf")


# ---------------------------------------------------------------------------
# Fig 6 -- Placement scenario curves over (RTT, BW)
# ---------------------------------------------------------------------------
def fig6_crossover_map(model_warm: PlacementCostModel,
                       model_cold: PlacementCostModel) -> Path:
    # figstyle applies rcParams globally; scope it to this figure and restore
    # the prior state afterwards so the other paper figures are unaffected.
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig6_crossover_map(model_warm, model_cold)
    finally:
        rcParams.update(saved_rc)


def _fig6_crossover_map(model_warm: PlacementCostModel,
                        model_cold: PlacementCostModel) -> Path:
    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(FULL_W, 1.78))

    # Series slots (figstyle): P2 = slot 0 (BLUE solid o),
    # P2-SPHP = slot 1 (ORANGE dashed s), P3 = slot 2 (AQUA dotted ^).
    (c_p2, ls_p2, mk_p2) = figstyle.series_style(0)
    (c_sphp, ls_sphp, mk_sphp) = figstyle.series_style(1)
    (c_p3, ls_p3, mk_p3) = figstyle.series_style(2)

    # (a) TTFT vs RTT at 100 Mbps — log y so the warm cluster and cold
    # band both resolve.  Warm = full alpha; cold = reduced alpha.
    rtts = np.linspace(0, 200, 50)
    ax_a.plot(rtts, [model_warm.predict_ttft_p2(r, 100.0) for r in rtts],
              color=c_p2, linestyle=ls_p2, marker=mk_p2, markevery=10,
              label="P2 (warm)")
    ax_a.plot(rtts, [model_warm.predict_ttft_p2_sphp(r, 100.0) for r in rtts],
              color=c_sphp, linestyle=ls_sphp, marker=mk_sphp, markevery=10,
              label="SPHP-Commit (warm)")
    ax_a.plot(rtts, [model_warm.predict_ttft_p3(r, 100.0) for r in rtts],
              color=c_p3, linestyle=ls_p3, marker=mk_p3, markevery=10,
              label="P3 (warm)")
    ax_a.plot(rtts, [model_cold.predict_ttft_p2(r, 100.0) for r in rtts],
              color=c_p2, linestyle=ls_p2, marker=mk_p2, markevery=10,
              alpha=0.45, label="P2 (cold)")
    ax_a.plot(rtts, [model_cold.predict_ttft_p2_sphp(r, 100.0) for r in rtts],
              color=c_sphp, linestyle=ls_sphp, marker=mk_sphp, markevery=10,
              alpha=0.45, label="SPHP-Commit (cold)")
    ax_a.set_yscale("log")
    ax_a.set_yticks([500, 1000, 2000])
    ax_a.set_yticklabels(["500", "1000", "2000"])
    ax_a.yaxis.set_minor_formatter(NullFormatter())
    ax_a.set_ylim(450, 2000)
    ax_a.set_xlabel("WAN RTT (ms)")
    ax_a.set_ylabel("Modeled TTFT (ms)")
    ax_a.set_title("(a) TTFT vs. RTT (BW = 100 Mbps)", loc="left", fontsize=8,
                   color=figstyle.INK)
    ax_a.legend(loc="center right", bbox_to_anchor=(1.0, 0.54), ncol=2,
                frameon=False, fontsize=6.4, columnspacing=0.8, handletextpad=0.35)
    figstyle.despine(ax_a)
    figstyle.grid(ax_a)

    # (b) TTFT vs BW at 80 ms RTT — the only real crossover is serialization.
    bws = np.logspace(np.log10(0.5), np.log10(1000), 80)
    ax_b.plot(bws, [model_warm.predict_ttft_p2(80.0, b) for b in bws],
              color=c_p2, linestyle=ls_p2, marker=mk_p2, markevery=20,
              label="P2")
    ax_b.plot(bws, [model_warm.predict_ttft_p2_sphp(80.0, b) for b in bws],
              color=c_sphp, linestyle=ls_sphp, marker=mk_sphp, markevery=20,
              label="SPHP-Commit")
    ax_b.plot(bws, [model_warm.predict_ttft_p3(80.0, b) for b in bws],
              color=c_p3, linestyle=ls_p3, marker=mk_p3, markevery=20,
              label="P3 (hydrated text)")
    ax_b.set_xscale("log")
    ax_b.set_xlim(0.5, 1000)
    ax_b.set_xticks([0.5, 1, 2, 5, 10, 100, 1000])
    ax_b.set_xticklabels(["0.5", "1", "2", "5", "10", "100", "1000"])
    ax_b.set_xlabel("Bandwidth (Mbps)")
    ax_b.set_ylabel("Modeled TTFT (ms)")
    ax_b.set_title("(b) TTFT vs. bandwidth (RTT = 80 ms, warm)", loc="left",
                   fontsize=8, color=figstyle.INK)
    ax_b.legend(loc="center right", frameon=False, fontsize=7)
    ax_b.annotate("P3 serialization penalty\n(6 KB hydrated text)",
                  xy=(1.15, model_warm.predict_ttft_p3(80.0, 1.15)),
                  xytext=(6.0, 682.0), fontsize=7.0, color=figstyle.INK_SECONDARY,
                  arrowprops=dict(arrowstyle="->", color=figstyle.INK_SECONDARY,
                                  lw=0.8))
    figstyle.despine(ax_b)
    figstyle.grid(ax_b)
    plt.tight_layout()

    return _save(fig, "fig6_crossover_map.pdf")


# ---------------------------------------------------------------------------
# Fig 7 -- Retrieval quality (Sparse vs. Dense vs. Hybrid)
# ---------------------------------------------------------------------------
def fig7_retrieval_quality() -> Path:
    # figstyle applies rcParams globally; scope it to this figure and restore
    # the prior state afterwards so the other paper figures are unaffected.
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig7_retrieval_quality()
    finally:
        rcParams.update(saved_rc)


def _fig7_retrieval_quality() -> Path:
    live = load_live_quality()
    m = live["metrics"]

    metrics = [("mrr@10", "MRR@10"), ("ndcg@10", "nDCG@10"),
               ("recall@100", "Recall@100"), ("recall@1000", "Recall@1000")]
    modes = [
        ("sparse", "Sparse (BM25)", figstyle.CATEGORICAL[0], "o", "//"),
        ("dense",  "Dense (BGE-M3)",  figstyle.CATEGORICAL[1], "s", "\\\\"),
        ("hybrid", "Hybrid (RRF)",    figstyle.CATEGORICAL[2], "D", "x"),
    ]

    fig, ax = plt.subplots(figsize=(COL_W, 2.5))
    offsets = {"sparse": 0.22, "dense": 0.0, "hybrid": -0.22}
    for mode, label, color, marker, hatch in modes:
        for yi, (key, _) in enumerate(metrics):
            if key not in m[mode]:
                continue
            v = m[mode][key]
            y = yi + offsets[mode]
            sc = ax.scatter([v], [y], marker=marker, color=color, s=32,
                            zorder=3, label=label if yi == 0 else None)
            sc.set_hatch(hatch)
            ax.text(v + 0.022, y, f"{v:.2f}", va="center", ha="left",
                    fontsize=6.8, color=figstyle.INK)


    ax.set_yticks(range(len(metrics)))
    ax.set_yticklabels([lbl for _, lbl in metrics], fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.05)
    ax.set_xlabel("Metric Score", fontsize=8)
    ax.set_ylim(3.5, -0.5)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor="none",
              fontsize=6.8, handletextpad=0.3, borderaxespad=0.2)
    ax.grid(axis="y", visible=False)
    figstyle.despine(ax)
    figstyle.grid(ax, horizontal=False)

    return _save(fig, "fig7_retrieval_quality.pdf")


# ---------------------------------------------------------------------------
# Fig 8 -- Regime-level cost-model parity
# ---------------------------------------------------------------------------
def fig8_cost_model_parity(campaign: list[dict]) -> Path:
    # figstyle applies rcParams globally; scope it to this figure and restore
    # the prior state afterwards so the other paper figures are unaffected.
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig8_cost_model_parity(campaign)
    finally:
        rcParams.update(saved_rc)


def _fig8_cost_model_parity(campaign: list[dict]) -> Path:
    fig, ax = plt.subplots(figsize=(COL_W, 2.55))

    arm_colors = {"P2": figstyle.CATEGORICAL[0],
                  "SPHP-Commit": figstyle.CATEGORICAL[1]}

    for state, marker, fill in (("cold", "o", True), ("warm", "D", False)):
        recs = [r for r in campaign
                if (r.get("repeat_index", 0) == 0) == (state == "cold")]
        model = model_from_refit(state)
        for variant, pred_fn, arm, label in (
            ("baseline", lambda r: model.predict_ttft_p2(float(r["rtt_ms"])),
             "P2", f"P2 ({state})"),
            ("sphp", lambda r: model.predict_ttft_p2_sphp(float(r["rtt_ms"])),
             "SPHP-Commit", f"SPHP-Commit ({state})"),
        ):
            color = arm_colors[arm]
            vrecs = [r for r in recs if r.get("variant") == variant]
            tiers, vals = _tier_means(vrecs)
            pred = [pred_fn({"rtt_ms": t}) for t in tiers]
            obs = [float(np.mean(v)) for v in vals]
            ax.scatter(obs, pred, marker=marker,
                       facecolor=color if fill else "white",
                       edgecolor=color, linewidth=1.2, s=34,
                       zorder=3, label=label)

    lim_lo, lim_hi = 400.0, 1850.0
    xs = np.linspace(lim_lo, lim_hi, 2)
    ax.plot(xs, xs, color=figstyle.INK_MUTED, linestyle="--", linewidth=1.0,
            label="y = x")
    ax.plot(xs, 0.9 * xs, color=figstyle.BASELINE, linestyle="-", linewidth=0.8,
            label="±10%")
    ax.plot(xs, 1.1 * xs, color=figstyle.BASELINE, linestyle="-", linewidth=0.8)
    ax.set_xlim(lim_lo, lim_hi)
    ax.set_ylim(lim_lo, lim_hi)
    ax.set_aspect("equal", adjustable="box")

    ax.set_xlabel("Observed tier-mean TTFT (ms)")
    ax.set_ylabel("Predicted tier-mean TTFT (ms)")
    ax.legend(loc="upper left", frameon=False, fontsize=6.4)
    figstyle.despine(ax)
    figstyle.grid(ax)
    plt.tight_layout()

    return _save(fig, "fig8_cost_model_parity.pdf")


# ---------------------------------------------------------------------------
# Fig 8b -- Unified Cost-Model Parity (a) + Bandwidth Crossover (b)
# ---------------------------------------------------------------------------
def fig8_model_validation_bw(campaign: list[dict], model_warm: PlacementCostModel) -> Path:
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig8_model_validation_bw(campaign, model_warm)
    finally:
        rcParams.update(saved_rc)


def _fig8_model_validation_bw(campaign: list[dict], model_warm: PlacementCostModel) -> Path:
    fig, (ax_a, ax_b) = plt.subplots(
        1, 2, figsize=(FULL_W, 1.78),
        gridspec_kw={"width_ratios": [1.0, 1.32], "wspace": 0.28},
        constrained_layout=True,
    )

    # Panel (a): Tier-mean parity
    arm_colors = {"P2": figstyle.CATEGORICAL[0], "SPHP-Commit": figstyle.CATEGORICAL[1]}
    for state, marker, fill in (("cold", "o", True), ("warm", "D", False)):
        recs = [r for r in campaign if (r.get("repeat_index", 0) == 0) == (state == "cold")]
        model = model_from_refit(state)
        for variant, pred_fn, arm, label in (
            ("baseline", lambda r: model.predict_ttft_p2(float(r["rtt_ms"])), "P2", f"P2 ({state})"),
            ("sphp", lambda r: model.predict_ttft_p2_sphp(float(r["rtt_ms"])), "SPHP-Commit", f"SPHP-Commit ({state})"),
        ):
            color = arm_colors[arm]
            vrecs = [r for r in recs if r.get("variant") == variant]
            tiers, vals = _tier_means(vrecs)
            pred = [pred_fn({"rtt_ms": t}) for t in tiers]
            obs = [float(np.mean(v)) for v in vals]
            ax_a.scatter(obs, pred, marker=marker,
                         facecolor=color if fill else "white",
                         edgecolor=color, linewidth=1.2, s=30,
                         zorder=3, label=label)

    lim_lo, lim_hi = 400.0, 1850.0
    xs = np.linspace(lim_lo, lim_hi, 2)
    ax_a.plot(xs, xs, color=figstyle.INK_MUTED, linestyle="--", linewidth=1.0, label="y = x")
    ax_a.plot(xs, 0.9 * xs, color=figstyle.BASELINE, linestyle="-", linewidth=0.8, label="±10%")
    ax_a.plot(xs, 1.1 * xs, color=figstyle.BASELINE, linestyle="-", linewidth=0.8)
    ax_a.set_xlim(lim_lo, lim_hi)
    ax_a.set_ylim(lim_lo, lim_hi)
    ax_a.set_aspect("equal", adjustable="box")
    ax_a.set_xlabel("Observed tier-mean TTFT (ms)")
    ax_a.set_ylabel("Predicted tier-mean TTFT (ms)")
    figstyle.panel_title(ax_a, "(a) Leave-one-tier-out parity")
    ax_a.legend(loc="upper left", frameon=False, fontsize=6.2)
    with open(_HERE / "results" / "rp2_production_port_20261014.json", "r", encoding="utf-8") as f:
        _rp2_loto = json.load(f)["new_20261013"]["states"]
    _p2_c = _rp2_loto["cold"]["loto"]["production"]["P2_current_mape"]
    _p2_w = _rp2_loto["warm"]["loto"]["production"]["P2_current_mape"]
    _sp_c = _rp2_loto["cold"]["loto"]["production"]["SPHP_adopted_mape"]
    _sp_w = _rp2_loto["warm"]["loto"]["production"]["SPHP_adopted_mape"]
    ax_a.text(1810, 440,
              f"LOTO MAPE\nP2: {_p2_c:.1f}% / {_p2_w:.1f}%\nSPHP: {_sp_c:.1f}% / {_sp_w:.1f}%",
              ha="right", va="bottom", fontsize=5.8, color=figstyle.INK_SECONDARY,
              bbox=dict(boxstyle="round,pad=0.25", fc=figstyle.SURFACE, ec=figstyle.BASELINE, lw=0.6))
    figstyle.despine(ax_a)
    figstyle.grid(ax_a)

    # Panel (b): TTFT vs bandwidth at 80 ms RTT (warm)
    (c_p2, ls_p2, mk_p2) = figstyle.series_style(0)
    (c_sphp, ls_sphp, mk_sphp) = figstyle.series_style(1)
    (c_p3, ls_p3, mk_p3) = figstyle.series_style(2)
    bws = np.logspace(np.log10(0.5), np.log10(1000), 80)
    ax_b.plot(bws, [model_warm.predict_ttft_p2(80.0, b) for b in bws],
              color=c_p2, linestyle=ls_p2, marker=mk_p2, markevery=20, label="P2")
    ax_b.plot(bws, [model_warm.predict_ttft_p2_sphp(80.0, b) for b in bws],
              color=c_sphp, linestyle=ls_sphp, marker=mk_sphp, markevery=20, label="SPHP-Commit")
    ax_b.plot(bws, [model_warm.predict_ttft_p3(80.0, b) for b in bws],
              color=c_p3, linestyle=ls_p3, marker=mk_p3, markevery=20, label="P3 (hydrated text)")
    ax_b.set_xscale("log")
    ax_b.set_xlim(0.5, 1000)
    ax_b.set_xticks([0.5, 1, 2, 5, 10, 100, 1000])
    ax_b.set_xticklabels(["0.5", "1", "2", "5", "10", "100", "1000"])
    ax_b.set_xlabel("Bandwidth (Mbps)")
    ax_b.set_ylabel("Modeled TTFT (ms)")
    figstyle.panel_title(ax_b, "(b) Serialization sensitivity (RTT = 80 ms, warm)")
    ax_b.legend(loc="center right", frameon=False, fontsize=6.6)
    ax_b.annotate("P3 serialization penalty\n(6 KB hydrated text)",
                  xy=(1.15, model_warm.predict_ttft_p3(80.0, 1.15)),
                  xytext=(6.0, 680.0), fontsize=6.5, color=figstyle.INK_SECONDARY,
                  arrowprops=dict(arrowstyle="->", color=figstyle.INK_SECONDARY, lw=0.8))
    figstyle.despine(ax_b)
    figstyle.grid(ax_b)

    return _save(fig, "fig8_model_validation_bw.pdf")


# ---------------------------------------------------------------------------
# Fig 9 -- Three-node RTT tiering, public WAN, and 27-cell loss matrix
# ---------------------------------------------------------------------------
def fig9_three_node_eval() -> Path:
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig9_three_node_eval()
    finally:
        rcParams.update(saved_rc)


def _fig9_three_node_eval() -> Path:
    cdir = PROJECT_ROOT / "experiments" / "bench" / "campaigns"

    # (a) Cold TTFT: 3-Node Matrix + Unshaped Public WAN (with 95% bootstrap CIs)
    cm2_recs = []
    with open(cdir / "campaign_20261020T172432Z.jsonl", "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                cm2_recs.append(json.loads(line))
    pub_recs = []
    with open(cdir / "campaign_20261021T132549Z.jsonl", "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                pub_recs.append(json.loads(line))

    labels_a = ["3-node\nB=15", "3-node\nB=40", "3-node\nB=80", "2-node\nPublic", "3-node\nPublic"]
    p2_vals, sphp_vals = [], []
    p2_err_lo, p2_err_hi, sphp_err_lo, sphp_err_hi = [], [], [], []
    for b_rtt in (15, 40, 80):
        b_c = [r["ttft_ms"] for r in cm2_recs if r["rtt_ms"] == b_rtt and r["variant"] == "baseline" and r["repeat_index"] == 0]
        s_c = [r["ttft_ms"] for r in cm2_recs if r["rtt_ms"] == b_rtt and r["variant"] == "sphp" and r["repeat_index"] == 0]
        bm, sm = float(np.mean(b_c)), float(np.mean(s_c))
        blo, bhi = boot_ci(b_c)
        slo, shi = boot_ci(s_c)
        p2_vals.append(bm); p2_err_lo.append(bm - blo); p2_err_hi.append(bhi - bm)
        sphp_vals.append(sm); sphp_err_lo.append(sm - slo); sphp_err_hi.append(shi - sm)
    for cell_key in ("2-node", "3-node"):
        b_c = [r["ttft_ms"] for r in pub_recs if r.get("cell") == cell_key and r.get("variant") == "baseline" and not r.get("is_warmup") and r.get("repeat_index", 0) == 0]
        s_c = [r["ttft_ms"] for r in pub_recs if r.get("cell") == cell_key and r.get("variant") == "sphp" and not r.get("is_warmup") and r.get("repeat_index", 0) == 0]
        bm, sm = float(np.mean(b_c)), float(np.mean(s_c))
        blo, bhi = boot_ci(b_c)
        slo, shi = boot_ci(s_c)
        p2_vals.append(bm); p2_err_lo.append(bm - blo); p2_err_hi.append(bhi - bm)
        sphp_vals.append(sm); sphp_err_lo.append(sm - slo); sphp_err_hi.append(shi - sm)

    # (b) 27-cell 3-node loss matrix (% TTFT reduction)
    with open(cdir / "summary_20261021T135808Z.json", "r", encoding="utf-8") as f:
        stress = json.load(f)["summary"]
    by_cell: dict[tuple[int, float, float], dict[str, float]] = {}
    for r in stress:
        by_cell.setdefault((int(r["rtt_b"]), float(r["loss_b"]), float(r["loss_c"])), {})[r["variant"]] = float(r["ttft_mean"])

    rtts_b = [15, 40, 80]
    loss_pairs = [
        (0.5, 0.0), (0.0, 0.5), (0.5, 0.5),
        (1.0, 0.0), (0.0, 1.0), (1.0, 1.0),
        (2.0, 0.0), (0.0, 2.0), (2.0, 2.0),
    ]
    mat = np.zeros((len(rtts_b), len(loss_pairs)), dtype=float)
    for i, rb in enumerate(rtts_b):
        for j, (lb, lc) in enumerate(loss_pairs):
            cell = by_cell[(rb, lb, lc)]
            mat[i, j] = (cell["baseline"] - cell["sphp"]) / cell["baseline"] * 100.0

    fig, (ax_a, ax_b) = plt.subplots(
        1, 2, figsize=(FULL_W, 1.70),
        gridspec_kw={"width_ratios": [1.0, 1.42], "wspace": 0.25},
        constrained_layout=True,
    )

    x = np.arange(len(labels_a))
    w = 0.36
    c_p2 = figstyle.BLUE
    c_sphp = figstyle.ORANGE
    err_kw = figstyle.errorbar_style()
    ax_a.bar(x - w / 2, p2_vals, w, yerr=[p2_err_lo, p2_err_hi],
             error_kw=err_kw, **figstyle.bar_style(c_p2), label="P2 baseline")
    ax_a.bar(x + w / 2, sphp_vals, w, yerr=[sphp_err_lo, sphp_err_hi],
             error_kw=err_kw, **figstyle.bar_style(c_sphp), label="SPHP-Commit")
    ax_a.set_xticks(x)
    ax_a.set_xticklabels(labels_a, fontsize=6.8)
    ax_a.set_ylabel("Cold TTFT (ms)")
    ax_a.set_ylim(0, 3550)
    figstyle.panel_title(ax_a, "(a) Three-node tiers & public WAN")
    ax_a.legend(loc="upper right", frameon=False, fontsize=6.8, ncol=2)
    figstyle.despine(ax_a)
    figstyle.grid(ax_a)

    im = ax_b.imshow(mat, cmap=figstyle.seq_blues_cmap(), aspect="auto", vmin=0.0, vmax=38.0)
    for i in range(len(rtts_b)):
        for j in range(len(loss_pairs)):
            val = mat[i, j]
            txt_col = figstyle.SURFACE if val >= 22.0 else figstyle.INK
            ax_b.text(j, i, f"{val:.1f}%", ha="center", va="center",
                      fontsize=6.0, color=txt_col)

    def _fmt_loss(v: float) -> str:
        return f"{int(v)}" if v in (0.0, 1.0, 2.0) else f"{v:.1f}"

    col_labels = [f"{_fmt_loss(lb)}/{_fmt_loss(lc)}" for lb, lc in loss_pairs]
    ax_b.set_xticks(range(len(loss_pairs)))
    ax_b.set_xticklabels(col_labels, fontsize=6.5)
    ax_b.set_yticks(range(len(rtts_b)))
    ax_b.set_yticklabels([f"B={rb} ms" for rb in rtts_b], fontsize=6.8)
    ax_b.set_xlabel("Packet loss on Link B / Link C (%)")
    figstyle.panel_title(ax_b, "(b) 27-cell loss matrix (% cold TTFT reduction)")
    ax_b.grid(False)
    for spine in ax_b.spines.values():
        spine.set_visible(False)
    cbar = fig.colorbar(im, ax=ax_b, fraction=0.032, pad=0.02)
    cbar.ax.tick_params(labelsize=6.4, color=figstyle.INK_SECONDARY)
    cbar.outline.set_edgecolor(figstyle.INK_SECONDARY)
    cbar.outline.set_linewidth(0.6)
    cbar.set_label("Reduction (%)", fontsize=6.8)

    return _save(fig, "fig9_three_node_eval.pdf")


# ---------------------------------------------------------------------------
# Fig 10 -- SPHP Latency-Recall Pareto Frontier (6,980 MS MARCO dev.small)
# ---------------------------------------------------------------------------
def fig10_pareto_frontier(campaign: list[dict]) -> Path:
    saved_rc = dict(rcParams)
    figstyle.setup()
    try:
        return _fig10_pareto_frontier(campaign)
    finally:
        rcParams.update(saved_rc)


def _fig10_pareto_frontier(campaign: list[dict]) -> Path:
    ds_path = PROJECT_ROOT / "experiments" / "analysis" / "results" / "devsmall_6980_sphp_quality.json"
    with open(ds_path, "r", encoding="utf-8") as f:
        ds = json.load(f)

    cold_base = float(np.mean([r["ttft_ms"] for r in campaign if r.get("repeat_index", 0) == 0 and r.get("variant") == "baseline"]))
    cold_hit = float(np.mean([r["ttft_ms"] for r in campaign if r.get("repeat_index", 0) == 0 and r.get("variant") == "sphp" and r.get("sphp_hit") is True]))
    cold_miss = float(np.mean([r["ttft_ms"] for r in campaign if r.get("repeat_index", 0) == 0 and r.get("variant") == "sphp" and r.get("sphp_hit") is False]))

    pols = ds["sphp_policies_pool10"]["policies"]
    base = ds["base_retrievers"]

    def _xy(pkey: str) -> tuple[float, float]:
        pm = pols[pkey]
        h = float(pm["hit_rate"])
        return (h * cold_hit + (1.0 - h) * cold_miss, float(pm["recall@5"]))

    set_keys = ["theta_0.4", "theta_0.5", "theta_0.8", "theta_1.0"]
    guard_keys = ["rank1_guard", "rank1_and_theta_0.5", "top2_guard", "top2_and_theta_0.5"]

    frontier_keys = ["theta_0.4", "rank1_guard", "theta_0.5", "rank1_and_theta_0.5",
                     "top2_guard", "top2_and_theta_0.5", "theta_0.8"]
    fx = [_xy(k)[0] for k in frontier_keys] + [cold_base]
    fy = [_xy(k)[1] for k in frontier_keys] + [float(base["hybrid_pool10"]["recall@5"])]

    fig, ax = plt.subplots(figsize=(COL_W, 1.92))

    # Pareto curve
    ax.plot(fx, fy, color=figstyle.INK_MUTED, linestyle="-", linewidth=1.0, zorder=1)

    # Sparse reference line + Hybrid P2 baseline vertical break-even line
    bm25_r5 = float(base["sparse"]["recall@5"])
    ax.axhline(bm25_r5, color=figstyle.BASELINE, linestyle="--", linewidth=0.85, zorder=0)
    ax.text(1752, bm25_r5 + 0.004, "Sparse only", ha="right", va="bottom",
            fontsize=6.3, color=figstyle.INK_SECONDARY)

    ax.axvline(cold_base, color=figstyle.INK_MUTED, linestyle=":", linewidth=0.95, zorder=0)

    sx = [_xy(k)[0] for k in set_keys]
    sy = [_xy(k)[1] for k in set_keys]
    gx = [_xy(k)[0] for k in guard_keys]
    gy = [_xy(k)[1] for k in guard_keys]
    hy_r5 = float(base["hybrid_pool10"]["recall@5"])

    ax.scatter(sx, sy, color=figstyle.CATEGORICAL[1], marker="o", s=34, zorder=3,
               label=r"Overlap barrier ($\theta$)")
    ax.scatter(gx, gy, color=figstyle.CATEGORICAL[2], marker="s", s=32, zorder=3,
               label="Rank-aware guard")
    ax.scatter([cold_base], [hy_r5], color=figstyle.CATEGORICAL[0], marker="D", s=36, zorder=4,
               label="Hybrid P2 baseline")

    label_offsets = {
        "theta_0.4": (-7, -2, "right", "center", r"$\theta{=}0.4$"),
        "rank1_guard": (-7, 6, "right", "bottom", "r1"),
        "theta_0.5": (6, -7, "left", "top", r"$\theta{=}0.5$"),
        "rank1_and_theta_0.5": (-6, 7, "right", "bottom", r"r1+$\theta{=}0.5$"),
        "top2_guard": (-7, 5, "right", "bottom", "top2"),
        "top2_and_theta_0.5": (6, -6, "left", "top", r"top2+$\theta{=}0.5$"),
        "theta_0.8": (-7, 5, "right", "bottom", r"$\theta{=}0.8$"),
        "theta_1.0": (0, -9, "center", "top", r"$\theta{=}1.0$"),
    }
    for k, (dx, dy, ha, va, txt) in label_offsets.items():
        px, py = _xy(k)
        ax.annotate(txt, (px, py), xytext=(dx, dy), textcoords="offset points",
                    ha=ha, va=va, fontsize=6.2, color=figstyle.INK)

    ax.annotate("Hybrid P2", (cold_base, hy_r5), xytext=(-7, 5),
                textcoords="offset points", ha="right", va="bottom",
                fontsize=6.3, color=figstyle.BLUE_DARK)

    ax.set_xlim(1135, 1770)
    ax.set_ylim(0.270, 0.448)
    ax.set_xlabel("Expected cold TTFT (ms)")
    ax.set_ylabel("Recall@5")
    ax.legend(loc="upper left", frameon=False, fontsize=6.4, handletextpad=0.35)
    figstyle.despine(ax)
    figstyle.grid(ax)
    plt.tight_layout()
    return _save(fig, "fig10_pareto_frontier.pdf")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 64)
    print("ICDCS PAPER: GENERATING PUBLICATION FIGURES ->", FIG_DIR)
    print("=" * 64)

    campaign = load_campaign()
    model_warm = model_from_refit("warm")
    model_cold = model_from_refit("cold")

    outputs = [
        fig1_arch(model_warm),
        fig2_topologies(),
        fig3_sphp_timeline(model_warm, campaign),
        fig4_stage_breakdown(campaign),
        fig5_ttft_vs_rtt(campaign),
        fig6_crossover_map(model_warm, model_cold),
        fig7_retrieval_quality(),
        fig8_cost_model_parity(campaign),
        fig8_model_validation_bw(campaign, model_warm),
        fig9_three_node_eval(),
        fig10_pareto_frontier(campaign),
    ]

    print("\nGenerated figures:")
    for p in outputs:
        size = p.stat().st_size
        status = "OK" if size > 0 else "EMPTY!"
        print(f"  [{status}] {p}  ({size} bytes)")

    missing = [p for p in outputs if not p.exists() or p.stat().st_size == 0]
    if missing:
        print("\nERROR: some figures missing or empty:", missing)
        sys.exit(1)
    print(f"\nAll {len(outputs)} figures generated successfully.")


if __name__ == "__main__":
    main()

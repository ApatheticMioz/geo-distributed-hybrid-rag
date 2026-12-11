"""Single style module for the paper's matplotlib figures.

Every figure in ``experiments/analysis/figures.py`` (and any future figure
script) imports this module and calls :func:`figstyle.setup` once at import
time so all figures share one palette, one set of ink tokens, and one set of
matplotlib ``rcParams``.

Contents
--------
* Categorical slot colors (``BLUE``..``RED``) -- used AS-IS. The first three
  slots (``BLUE``, ``ORANGE``, ``AQUA``) form the all-pairs CVD-safe set
  (dE >= 9.2 on all three pairs); a figure must cap its series colors at
  three per axes so grayscale/CVD survival never depends on hue alone.
* ``SEQ_BLUES`` -- a light-to-dark sequential ramp for single-hue gradations.
* ``DIVERGING`` -- a blue<->red diverging ramp with a neutral gray midpoint,
  for signed quantities (delta, error, correlation).
* ``TINTS`` -- light tints of the categorical slots (blue / orange / aqua),
  for small chip fills only (e.g. the KV-cache chips in ``fig1_arch``).
  Diagram boxes themselves stay white with ink strokes.
* ``STATUS_GOOD``/``STATUS_WARNING``/``STATUS_SERIOUS``/``STATUS_CRITICAL``
  -- genuine status semantics only (health badges, error-rate callouts).
  NEVER as series colors; status hues live outside the categorical slots.
* Ink tokens (``INK``, ``INK_SECONDARY``, ``INK_MUTED``, ``GRID``,
  ``BASELINE``, ``SURFACE``) -- text, ticks, gridlines, and spine chrome.
* :func:`setup` -- apply the rcParams that all figures rely on.
* :func:`despine`, :func:`grid`, :func:`series_style` -- small helpers.

Diagram semantics (paper figures)
---------------------------------
The master scheme is ink-first: white ``SURFACE`` boxes, thin near-black
ink strokes and text; hue appears only on small semantic elements. This
matches the top-venue convention (verified against Mooncake FAST'25,
Splitwise ISCA'24, DistServe OSDI'24) and avoids the pale-pastel look
that reads as machine-generated.

* ``BLUE``  -- query / retrieval / context dataflows, and the baseline
  arm of any comparison.
* ``ORANGE`` -- the speculative (SPHP) fast path: hint arrows,
  speculative-prefill stages, delta / gain callouts.
* ``TINTS`` -- storage-state chips only (KV-cache chips), never whole
  boxes, never series fills.
* Everything else -- lanes, boxes, axes, labels -- is ink chrome
  (``INK`` / ``INK_MUTED`` / ``GRID``) on ``SURFACE``; idle and stall
  regions use the warm neutral ``#F0EFEC``.

TikZ diagrams cannot import this module, so ``paper/figures/*.tex`` and
``paper_journal/figures/*.tex`` hard-code the same hex values
(``2A78D6`` / ``EB6834`` / ``1BAF7A`` / ``0B0B0B`` / ``52514E`` / ``898781`` /
``F0EFEC`` plus high-contrast text accents ``BLUE_DARK`` / ``ORANGE_DARK`` /
``AQUA_DARK``). Keep the two in sync; this section is the contract.

Series encoding
---------------
:func:`series_style(i)` returns ``(color, linestyle, marker)`` for the i-th
categorical series. The first three slots are the CVD-safe set; linestyles
and markers are fixed per slot so that, when printed in grayscale or viewed
by a colorblind reader, the series are distinguishable without hue alone.
The module caps series at three per axes; callers that need more should
split the panel rather than extend the ramp.
"""

from __future__ import annotations

from typing import Tuple

# ---------------------------------------------------------------------------
# Categorical slots (used AS-IS, slot order; do not re-derive).
# The first three (BLUE, ORANGE, AQUA) form the all-pairs-safe set; cap
# series colors at 3 per axes so grayscale/CVD survival never depends on
# hue alone.
# ---------------------------------------------------------------------------
BLUE    = "#2a78d6"   # slot 1
ORANGE  = "#eb6834"   # slot 2
AQUA    = "#1baf7a"   # slot 3
YELLOW  = "#eda100"   # slot 4
MAGENTA = "#e87ba4"   # slot 5
GREEN   = "#008300"   # slot 6
VIOLET  = "#6250d6"   # slot 7
RED     = "#e34948"   # slot 8

# The categorical slots in slot order -- the single source of truth.
CATEGORICAL: Tuple[str, ...] = (
    BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED,
)

# All-pairs-safe prefix: first three slots.
SAFE_PREFIX: Tuple[str, ...] = (BLUE, ORANGE, AQUA)

# ---------------------------------------------------------------------------
# Sequential blue ramp, light -> dark (for single-hue magnitude encodings).
# ---------------------------------------------------------------------------
SEQ_BLUES: Tuple[str, ...] = (
    "#cde2fb",  # 0  lightest
    "#b7d3f6",  # 1
    "#9ec5f4",  # 2
    "#86b6ef",  # 3
    "#6da7ec",  # 4
    "#5598e7",  # 5
    "#3987e5",  # 6
    "#2a78d6",  # 7  (= BLUE, categorical slot 1)
    "#256abf",  # 8
    "#1c5cab",  # 9
    "#184f95",  # 10
    "#104281",  # 11
    "#0d366b",  # 12  darkest
)

# ---------------------------------------------------------------------------
# Diverging blue<->red with a neutral gray midpoint.
# ---------------------------------------------------------------------------
DIVERGING_MID = "#f0efec"
DIVERGING: Tuple[str, ...] = (
    "#2a78d6",   # blue extreme (most negative)
    "#f0efec",   # midpoint (neutral)
    "#e34948",   # red extreme (most positive)
)

# ---------------------------------------------------------------------------
# Light tints of the categorical slots -- for filled boxes / node fills in
# diagram figures (``fig1_arch``). These are deliberately NOT part of the
# ``SEQ_BLUES`` ramp (which is a single-hue magnitude ramp); they are the
# flat, low-saturation variants of the three categorical slots used for
# node-role backgrounds. Strokes / arrows on these tints use the ink tokens
# (``INK`` / ``INK_SECONDARY``), never a tinted color.
#
# WAN / geo-boundary shading (a background region enclosing the network)
# uses the diverging midpoint gray, not one of these tints -- route that
# fill to ``DIVERGING_MID`` ("#f0efec") so it reads as neutral transport
# chrome rather than as a categorical node.
# ---------------------------------------------------------------------------
TINTS: dict[str, str] = {
    "blue":   "#cde2fb",   # light BLUE   (categorical slot 1)
    "orange": "#fbddcb",   # light ORANGE (categorical slot 2)
    "aqua":   "#cdeee2",   # light AQUA   (categorical slot 3)
}

# Ultra-light card fills + high-contrast text accents derived from the same
# three categorical hues (shared with TikZ diagrams for small-text legibility).
BG_TINTS: dict[str, str] = {
    "blue":   "#eef5fd",
    "orange": "#fdf1ec",
    "aqua":   "#ecf9f4",
}
BLUE_DARK   = "#184f95"   # SEQ_BLUES[10], high-contrast text/stroke accent
ORANGE_DARK = "#b94418"   # darkened slot 2 for small text on white
AQUA_DARK   = "#117a54"   # darkened slot 3 for small text on white

# Standard print widths (inches) for IEEE two-column & Elsevier 5p formats.
COL_W  = 3.50
FULL_W = 7.16

# ---------------------------------------------------------------------------
# Status semantics ONLY (health badges / error callouts). Never as series
# colors -- status hues live outside the categorical slots.
# ---------------------------------------------------------------------------
STATUS_GOOD    = "#0ca30c"
STATUS_WARNING = "#fab219"
STATUS_SERIOUS = "#ec835a"
STATUS_CRITICAL = "#d03b3b"

# ---------------------------------------------------------------------------
# Ink tokens
# ---------------------------------------------------------------------------
INK          = "#0b0b0b"   # primary text
INK_SECONDARY = "#52514e"  # secondary text
INK_MUTED    = "#898781"   # axis labels / tick text
GRID         = "#e1e0d9"   # hairline gridlines
BASELINE     = "#c3c2b7"   # left + bottom spines
SURFACE      = "#ffffff"   # figure/axes background (white)

# ---------------------------------------------------------------------------
# Per-slot fixed linestyles and markers (grayscale/CVD survival):
# slot 0: BLUE solid  o
# slot 1: ORANGE dashed s
# slot 2: AQUA  dotted ^
# The first three slots are the all-pairs-safe set; cap at 3 per axes.
# ---------------------------------------------------------------------------
_LINESTYLES: Tuple[str, ...] = ("-", "--", ":")
_MARKERS:    Tuple[str, ...] = ("o", "s", "^")

_MAX_SERIES = 3


def setup() -> None:
    """Apply the paper-figure rcParams. Call once at module import."""
    from matplotlib import rcParams

    rcParams.update({
        # Font: Arial (metrically matched to TikZ's Helvetica) with DejaVu fallback.
        # Genuine .ttf candidates must precede "Nimbus Sans": on this host Nimbus
        # Sans resolves to the CFF/OTF URW build, and embedding CFF outlines in a
        # pdf.fonttype 42 (TrueType) PDF makes poppler emit
        # "Syntax Warning: Mismatch between font type and embedded font file".
        "font.family":       "sans-serif",
        "font.sans-serif":   ["Arial", "Helvetica", "Liberation Sans",
                              "DejaVu Sans", "Nimbus Sans"],
        "mathtext.fontset":  "stixsans",
        "text.color":        INK,

        # Sizes (harmonized across IEEE & FGCS two-column print widths).
        "font.size":         7.5,   # body / annotations
        "axes.labelsize":    7.8,   # axis labels
        "xtick.labelsize":   7.0,   # tick labels
        "ytick.labelsize":   7.0,
        "legend.fontsize":   6.8,
        "axes.titlesize":    8.0,
        "axes.titleweight":  "normal",

        # Subpanel titles sit flush-left above each axes.
        "axes.titlelocation": "left",
        "axes.titlepad":      5.0,

        # Spines: only left + bottom, crisp secondary ink so plots match TikZ.
        "axes.linewidth":     0.75,
        "axes.edgecolor":     INK_SECONDARY,
        "axes.labelcolor":    INK,
        "axes.spines.top":    False,
        "axes.spines.right":  False,
        "axes.spines.left":   True,
        "axes.spines.bottom": True,

        # Ticks: outward, secondary ink for crisp contrast on white.
        "xtick.direction":   "out",
        "ytick.direction":   "out",
        "xtick.major.size":  3.0,
        "ytick.major.size":  3.0,
        "xtick.major.width": 0.75,
        "ytick.major.width": 0.75,
        "xtick.color":       INK_SECONDARY,
        "ytick.color":       INK_SECONDARY,

        # Grid: hairline, horizontal only, behind data.
        "axes.grid":         True,
        "grid.linewidth":    0.5,
        "grid.color":        GRID,
        "grid.alpha":        1.0,
        "axes.axisbelow":    True,

        # Line / marker defaults (series_style overrides per series).
        "lines.linewidth":       1.5,
        "lines.markersize":      4.5,
        "lines.markeredgewidth": 0.8,

        # Legend: no frame.
        "legend.frameon":      False,
        "legend.handlelength": 1.6,

        # Output.
        "figure.dpi":       150,
        "savefig.dpi":      300,
        "figure.facecolor": SURFACE,
        "axes.facecolor":   SURFACE,
        "pdf.fonttype":     42,
        "ps.fonttype":      42,
    })


def panel_title(ax, title: str) -> None:
    """Apply a consistent flush-left subpanel title across all figures."""
    ax.set_title(title, loc="left", fontsize=8.0, fontweight="normal",
                 color=INK, pad=5.0)


def seq_blues_cmap():
    """Return a continuous colormap anchored on ``SURFACE -> SEQ_BLUES``."""
    from matplotlib.colors import LinearSegmentedColormap
    stops = [SURFACE, SEQ_BLUES[0], SEQ_BLUES[3], BLUE, SEQ_BLUES[10]]
    return LinearSegmentedColormap.from_list("figstyle_blues", stops)


def bar_style(color: str, hatch: str | None = None) -> dict:
    """Return standardized bar styling kwargs (crisp ink stroke on all bars)."""
    kw: dict = {"color": color, "edgecolor": INK, "linewidth": 0.55}
    if hatch:
        kw["hatch"] = hatch
    return kw


def errorbar_style() -> dict:
    """Return standardized errorbar kwargs for bar charts."""
    return {"ecolor": INK, "elinewidth": 0.8, "capsize": 2.5}


def despine(ax) -> None:
    """Remove top and right spines from ``ax``."""
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def grid(ax, horizontal: bool = True, vertical: bool = False) -> None:
    """Hairline grid behind data. Horizontal by default (matches ``setup()``)."""
    ax.grid(which="major", axis="y" if horizontal else "x",
            linestyle="-", linewidth=0.5, color=GRID, alpha=1.0)
    if horizontal and not vertical:
        # Explicitly disable vertical gridlines even if rcParams enables them.
        ax.grid(which="major", axis="x", visible=False)
    if vertical and not horizontal:
        ax.grid(which="major", axis="y", visible=False)
    ax.set_axisbelow(True)


def series_style(i: int) -> Tuple[str, str, str]:
    """Return ``(color, linestyle, marker)`` for the i-th categorical series.

    Slot order (0=BLUE, 1=ORANGE, 2=AQUA, ...). Linestyles and markers are
    fixed per slot so that, when printed in grayscale or viewed by a
    colorblind reader, the series are distinguishable without hue alone.

    Contract: defined for i in 0..2 only (the all-pairs-safe set -- BLUE /
    ORANGE / AQUA with linestyles ``-`` / ``--`` / `:` and markers
    ``o`` / ``s`` / ``^``). Raises ``IndexError`` for i < 0 or i >= 3:
    the module caps series colors at three per axes, so callers with more
    series must split the panel rather than extend the ramp.
    """
    if not (0 <= i < _MAX_SERIES):
        raise IndexError(
            f"series_style: i={i} out of range "
            f"[0, {_MAX_SERIES}) -- cap is 3 series per axes; "
            f"split the panel instead of extending the ramp."
        )
    return CATEGORICAL[i], _LINESTYLES[i], _MARKERS[i]


__all__ = [
    # categorical
    "BLUE", "ORANGE", "AQUA", "YELLOW",
    "MAGENTA", "GREEN", "VIOLET", "RED",
    "CATEGORICAL", "SAFE_PREFIX",
    # tints (for diagram node fills)
    "TINTS", "BG_TINTS", "BLUE_DARK", "ORANGE_DARK", "AQUA_DARK",
    "COL_W", "FULL_W",
    # sequential
    "SEQ_BLUES", "seq_blues_cmap",
    # diverging
    "DIVERGING", "DIVERGING_MID",
    # status
    "STATUS_GOOD", "STATUS_WARNING", "STATUS_SERIOUS", "STATUS_CRITICAL",
    # ink
    "INK", "INK_SECONDARY", "INK_MUTED", "GRID", "BASELINE", "SURFACE",
    # helpers
    "setup", "despine", "grid", "series_style",
    "panel_title", "bar_style", "errorbar_style",
]

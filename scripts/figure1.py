"""Figure 1 (draft): right answers running freely against forced to answer at 4,096 tokens, per compression method.

    python scripts/figure1.py     # writes paper/figures/figure1.{png,pdf}

Numbers come from share_compare.py (R1-1.5B, main 360 + 300 fresh problems). The AWQ row is one calibration draw of our
simpler AWQ. T23's library-exact runs agree with it on the main 360, but were not run on the fresh 300.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from share_compare import load_cols, resamples, share  # noqa: E402

ROWS = [("base", "Full size"), ("asvd-r95", "Low rank (95%)"), ("awq-w3-g128", "AWQ, 3-bit*"),
        ("wanda-50", "Pruning, 50%"), ("rtn-w3-g128", "Plain rounding, 3-bit")]
FREE, FORCED, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e4e4e4"


def main() -> None:
    cols = load_cols()
    n = len(cols["base"])
    w, one = resamples(n), np.full((1, n), 1 / n)
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 9, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(7.2, 3.1))
    ref = 100 * cols["base"][:, 1].mean()
    ax.axvline(ref, color=MUTED, lw=1.5, ls=(0, (4, 2.7)), zorder=1)
    ax.text(ref + 1, -0.72, f"Full size, forced: {ref:.0f}%", ha="right", va="bottom", color=MUTED, fontsize=8)
    for y, (m, _name) in enumerate(ROWS):
        free, forced = 100 * cols[m].mean(0)
        ax.plot([free, forced], [y, y], color="#b9b9b9", lw=2, solid_capstyle="round", zorder=2)
        for x, c in ((free, FREE), (forced, FORCED)):
            ax.scatter(x, y, s=72, color=c, edgecolor="white", linewidth=1.5, zorder=3)
        ax.text(free - 1.6, y, f"{free:.0f}", ha="right", va="center", color=INK)
        ax.text(forced + 1.6, y, f"{forced:.0f}", ha="left", va="center", color=INK,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.8}, zorder=2.5)
        if m != "base":
            lo, hi = np.percentile(share(cols, m, w), [2.5, 97.5])
            ax.text(93, y, f"{share(cols, m, one)[0]:.0f}%", ha="right", va="center", color=INK, fontweight="bold")
            ax.text(94, y, f"({lo:.0f} to {hi:.0f})".replace("-", "−"), ha="left", va="center", color=MUTED, fontsize=8)
    ax.text(94, -0.72, "Loss that is \"can't stop\"", ha="center", va="bottom", color=MUTED, fontsize=8)
    ax.set(xlim=(0, 104), ylim=(len(ROWS) - 0.5, -0.6), xticks=range(0, 81, 20), yticks=range(len(ROWS)), yticklabels=[r[1] for r in ROWS])
    ax.set_xlabel("Problems answered right (%)", color=MUTED, x=0.385)
    ax.tick_params(length=0, colors=MUTED)
    ax.tick_params(axis="y", labelcolor=INK)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)
    handles = [plt.Line2D([], [], marker="o", ls="", ms=8, color=c, markeredgecolor="white", label=lab)
               for c, lab in ((FREE, "Running freely (8,192 tokens)"), (FORCED, "Cut at 4,096 tokens and made to answer"))]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.01, 1.0), ncol=2, frameon=False, fontsize=8.5, labelcolor=INK)
    fig.text(0.012, 0.012, f"R1-Distill-Qwen-1.5B, {n} problems. Brackets: 95% intervals. *Our simpler AWQ, one draw; the official AWQ agrees (360 problems).", color=MUTED, fontsize=7)
    fig.subplots_adjust(left=0.2, right=0.985, top=0.8, bottom=0.21)
    out = Path("paper/figures")
    out.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(out / f"figure1.{ext}", dpi=200, facecolor="white")


if __name__ == "__main__":
    main()

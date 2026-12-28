"""Draw the paper's figures and write its tables and numbers. Nothing is typed in by hand: everything comes from saved runs.

    .venv/bin/python paper/build.py        # about a minute; then: cd paper && tectonic main.tex

Outputs: paper/figures/fig_*.pdf, paper/generated/*.tex (table bodies) and paper/generated/numbers.json (every plotted
number and the extra ones the text quotes).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
import os  # noqa: E402

os.chdir(ROOT)
from ledger_table import load  # noqa: E402
from share_compare import load_cols, resamples, share  # noqa: E402
from swap_test import POOLED, rows, saved, split  # noqa: E402

BLUE, ORANGE, GREY, LIGHT = "#4c72b0", "#dd8452", "#9a9a9a", "#d4d4d4"  # everywhere: light grey = left alone, blue = forced to answer
FIG, GEN = HERE / "figures", HERE / "generated"
R1 = "r1-1.5b"
NAME = {"base": "Full size", "awq-w3-g128": "AWQ, 3-bit", "asvd-r95": "Low rank, 95%", "wanda-50": "Pruning, 50%", "rtn-w3-g128": "Rounding, 3-bit"}
NUM: dict = {}

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "Times", "STIXGeneral"], "mathtext.fontset": "stix",
    "font.size": 8, "axes.labelsize": 8.5, "axes.titlesize": 9, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlepad": 5, "legend.frameon": False, "pdf.fonttype": 42,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.02, "axes.unicode_minus": True,
})


def ci(x, q=2.5) -> tuple[float, float]:  # noqa: ANN001
    lo, hi = np.percentile(x, [q, 100 - q])
    return float(lo), float(hi)


def num(x: float, d: int = 1, sign: bool = False) -> str:
    """A number for LaTeX, with a true minus sign and never "-0"."""
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    if float(s) == 0:
        s = f"{0:.{d}f}"
    return s.replace("-", "$-$").replace("+", "$+$")


def iv(v: tuple, d: int = 1, sign: bool = False) -> str:
    return f"{num(v[0], d, sign)} ({num(v[1], d, sign)} to {num(v[2], d, sign)})"


def tex(name: str, lines: list[str]) -> None:
    (GEN / f"{name}.tex").write_text("\n".join(lines) + "\n")


def dots(ax, y, v, color, **kw) -> None:  # noqa: ANN001, ANN003
    """Dot and 95% interval, horizontal."""
    ax.plot([v[1], v[2]], [y, y], color=color, lw=1.3, solid_capstyle="round", zorder=2)
    ax.plot(v[0], y, "o", ms=5, color=color, mec="white", mew=0.6, zorder=3, **kw)


def bars(ax, x, v, colour, width=0.36, err=None, label=None) -> None:  # noqa: ANN001
    """Bars with the value on top; err holds (low, high) 95% limits."""
    e = None if err is None else np.array([[a - lo for a, (lo, _) in zip(v, err)], [hi - a for a, (_, hi) in zip(v, err)]])
    ax.bar(x, v, width, color=colour, edgecolor="black", linewidth=0.5, yerr=e, error_kw={"lw": 0.7, "capsize": 1.5}, label=label)
    for i, (a, b) in enumerate(zip(x, v)):
        ax.text(a, (err[i][1] if err is not None else b) + 1.2, f"{b:.0f}", ha="center", va="bottom", fontsize=7)


# ------------------------------------------------------------------ the split: free, forced, and unfinished chains

def pooled(setting: str) -> list[tuple[dict, dict]]:
    out = []
    for root in ("results", "results-heldout"):
        d = Path(root) / R1 / setting / "none"
        a, b = load(d / "scored.jsonl"), load(d / "scored_budget_4096.jsonl")
        out += [(a[k], b[k]) for k in sorted(a)]
    return out


def fig_split() -> None:
    cols = load_cols()
    n = len(cols["base"])
    w, one = resamples(n), np.full((1, n), 1 / n)
    order = ["base", "awq-w3-g128", "asvd-r95", "wanda-50", "rtn-w3-g128"]
    d: dict = {"n": n}
    for m in order:
        e = {"free": 100 * cols[m][:, 0].mean(), "forced": 100 * cols[m][:, 1].mean()}
        if m != "base":
            e["share"] = (float(share(cols, m, one)[0]), *ci(share(cols, m, w)))
        r = pooled(m)
        un = np.array([a["truncated"] for a, _ in r], float)
        ok = np.array([b["correct"] for _, b in r], float)
        fin_ok = np.array([a["correct"] and not a["truncated"] for a, _ in r], float)
        e["unfinished"] = (100 * un.mean(), *ci(100 * w @ un))
        e["unfinished_right_when_forced"] = (100 * (un @ ok) / un.sum(), *ci(100 * (w @ (un * ok)) / (w @ un)))
        e["finished_right"] = 100 * fin_ok.sum() / (1 - un).sum()
        e["finished_wrong"] = 100 * ((1 - un) - fin_ok).sum() / n
        e["n_unfinished"] = int(un.sum())
        e["mean_tokens"] = float(np.mean([a["n_tokens"] for a, _ in r]))
        e["had_it"] = sum(bool(a["had_correct_scan"]) for a, _ in r if not a["correct"])
        e["wrong"] = sum(not a["correct"] for a, _ in r)
        d[m] = e
    # low rank against rounding: how often the forced answer is right, on each method's own unfinished chains
    def ufr(m: str) -> np.ndarray:
        r = pooled(m)
        un, ok = np.array([a["truncated"] for a, _ in r], float), np.array([b["correct"] for _, b in r], float)
        return np.append(100 * (un @ ok) / un.sum(), 100 * (w @ (un * ok)) / (w @ un))
    diff = ufr("asvd-r95") - ufr("rtn-w3-g128")
    d["lowrank_minus_rtn_unfinished_right"] = (diff[0], *ci(diff[1:]))
    NUM["split"] = d

    fig = plt.figure(figsize=(5.5, 1.75))
    ax = fig.add_axes([0.0, 0.0, 0.40, 0.84])
    for y, m in enumerate(order):
        a, b = d[m]["free"], d[m]["forced"]
        ax.plot([a, b], [y, y], color="#c4c4c4", lw=1.6, zorder=1)
        ax.plot(a, y, "o", ms=5.5, color=BLUE, mec="white", mew=0.6, zorder=3)
        ax.plot(b, y, "o", ms=5.5, color=ORANGE, mec="white", mew=0.6, zorder=3)
        ax.text(a - 3, y, f"{a:.1f}", ha="right", va="center")
        ax.text(b + 3, y, f"{b:.1f}", ha="left", va="center")
    ax.set(xlim=(0, 100), ylim=(4.6, -0.6), xlabel="Right answers (%)", title="(a) Same models, two tests")
    ax.set_yticks(range(5), [NAME[m] for m in order])
    ax.plot([], [], "o", ms=5, color=BLUE, label="free")
    ax.plot([], [], "o", ms=5, color=ORANGE, label="forced at 4,096")
    ax.legend(loc="upper left", bbox_to_anchor=(-0.02, 1.04), handletextpad=0.1, borderpad=0, labelspacing=0.25)
    for k, (left, key, title, xl) in enumerate([(0.475, "share", "(b) Recovered", "Share of the loss (%)"),
                                                (0.78, "unfinished_right_when_forced", "(c) Unfinished chains", "Right when forced (%)")]):
        ax = fig.add_axes([left, 0.0, 0.22, 0.84])
        for y, m in enumerate(order):
            if key in d[m]:
                v = d[m][key]
                dots(ax, y, v, BLUE if m != "base" else GREY)
                ax.text(v[0], y - 0.22, f"{v[0]:.0f}", ha="center", va="bottom")
        ax.set(xlim=(-8, 100) if k == 0 else (0, 70), ylim=(4.6, -0.6), xlabel=xl, title=title)
        ax.set_yticks(range(5), [])
        if k == 0:
            ax.axvline(0, color=GREY, lw=0.6)
    fig.savefig(FIG / "fig_split.pdf")
    plt.close(fig)

    pairs = [("awq-w3-g128", "asvd-r95"), ("awq-w3-g128", "wanda-50"), ("awq-w3-g128", "rtn-w3-g128"), ("asvd-r95", "wanda-50"),
             ("asvd-r95", "rtn-w3-g128"), ("wanda-50", "rtn-w3-g128")]
    lines, NUM["pairs"] = [], {}
    for a, b in pairs:
        s = share(cols, a, w) - share(cols, b, w)
        at = float(share(cols, a, one)[0] - share(cols, b, one)[0])
        c = [(100 * (cols[a][:, k] - cols[b][:, k]).mean(), *ci(100 * w @ (cols[a][:, k] - cols[b][:, k]))) for k in (0, 1)]
        corr = ci(s, 2.5 / 6)
        NUM["pairs"][f"{a} - {b}"] = {"share": (at, *ci(s)), "share_corrected": corr, "free": c[0], "forced": c[1]}
        lines.append(f"{NAME[a]} $-$ {NAME[b][0].lower() + NAME[b][1:] if not NAME[b].startswith('AWQ') else NAME[b]} & {iv((at, *ci(s)), 0, True)} & "
                     f"{num(corr[0], 0, True)} to {num(corr[1], 0, True)} & {iv(c[0], 1, True)} & {iv(c[1], 1, True)} \\\\".replace("%", "\\%"))
    tex("tab_pairs", lines)


def fig_rank() -> None:
    """Pairs of methods, free against forced."""
    p = NUM["pairs"]
    show = [("asvd-r95 - wanda-50", "Low rank − pruning"), ("asvd-r95 - rtn-w3-g128", "Low rank − rounding"),
            ("awq-w3-g128 - rtn-w3-g128", "AWQ − rounding"), ("wanda-50 - rtn-w3-g128", "Pruning − rounding")]
    fig = plt.figure(figsize=(3.4, 1.35))
    ax = fig.add_axes([0, 0, 1, 1])
    for y, (k, _) in enumerate(show):
        dots(ax, y - 0.16, p[k]["free"], BLUE)
        dots(ax, y + 0.16, p[k]["forced"], ORANGE)
    ax.axvline(0, color=GREY, lw=0.6, zorder=0)
    ax.set(xlim=(-40, 25), ylim=(3.6, -0.6), xlabel="Difference in right answers (points)")
    ax.set_yticks(range(4), [s for _, s in show])
    ax.plot([], [], "o", ms=5, color=BLUE, label="free")
    ax.plot([], [], "o", ms=5, color=ORANGE, label="forced at 4,096")
    ax.legend(loc="upper left", handletextpad=0.1, borderpad=0)
    fig.savefig(FIG / "fig_rank.pdf")
    plt.close(fig)


# ------------------------------------------------------------------ the swap

def swap_cells(comp: str, at: int) -> tuple[list[str], dict]:
    root = Path("results-swap") / R1
    fc, cf = rows(root / comp / f"from-base-{at}" / "scored.jsonl"), rows(root / "base" / f"from-{comp}-{at}" / "scored.jsonl")
    ff, cc = saved(R1, "base"), saved(R1, comp)
    want = {k for k in ff.keys() & cc.keys() if min(ff[k]["n_think_tokens"], cc[k]["n_think_tokens"]) > at}
    assert want <= fc.keys() & cf.keys(), f"{comp} at {at} is incomplete"
    ids = sorted(want)
    return ids, {key: [np.array([bool(x[i][key]) for i in ids]) for x in (ff, fc, cf, cc)] for key in ("think_closed", "correct")}


def fig_swap() -> None:
    d, lines = {}, []
    lib = [swap_cells(s, 2048) for s in POOLED]
    ids = [i for x, _ in lib for i in x]
    sets = {"asvd-r95": swap_cells("asvd-r95", 2048), "awq-lib": (ids, {k: [np.concatenate([c[k][j] for _, c in lib]) for j in range(4)] for k in ("think_closed", "correct")}),
            "rtn-w3-g128": swap_cells("rtn-w3-g128", 2048), "asvd-r95@1024": swap_cells("asvd-r95", 1024)}
    for s, x in zip(POOLED, lib):
        sets[s] = x
    label = {"asvd-r95": "Low rank", "asvd-r95@1024": "\\quad at 1,024 tokens", "asvd-r95@main": "\\quad main set only", "rtn-w3-g128@main": "\\quad main set only", "awq-lib": "AWQ (library)", "rtn-w3-g128": "Rounding",
             **{s: f"\\quad draw {k}" for k, s in enumerate(POOLED)}}
    main_ids = set(rows(Path("results") / R1 / "base/none/scored.jsonl"))
    for s in ("asvd-r95", "rtn-w3-g128"):  # the main problems alone, on which AWQ was swapped
        i, c = sets[s]
        keep = np.array([k in main_ids for k in i])
        sets[s + "@main"] = ([k for k, q in zip(i, keep) if q], {key: [x[keep] for x in v] for key, v in c.items()})
    for s, (i, c) in sets.items():
        d[s] = {"n": len(i)}
        for key in ("think_closed", "correct"):
            r = split(*c[key], problem=i if s == "awq-lib" else None)
            d[s][key] = {"cells": [100 * float(x.mean()) for x in c[key]], **{k: tuple(map(float, v)) for k, v in r.items()}}
    NUM["swap"] = d
    for key, name in (("think_closed", "tab_swap_finish"), ("correct", "tab_swap_right")):
        lines = []
        for s in ("asvd-r95", "asvd-r95@main", "asvd-r95@1024", "awq-lib", *POOLED, "rtn-w3-g128", "rtn-w3-g128@main"):
            e = d[s][key]
            lines.append(f"{label[s]} & {d[s]['n']} & " + " & ".join(num(x) for x in e["cells"]) + f" & {iv(e['model'])} & {iv(e['text'])} & {iv(e['share'], 0)} \\\\")
        tex(name, lines)

    fig, axs = plt.subplots(1, 3, figsize=(5.5, 1.75), sharey=True)
    for ax, (s, name) in zip(axs, (("asvd-r95", "Low rank"), ("awq-lib", "AWQ, 3-bit"), ("rtn-w3-g128", "Rounding, 3-bit"))):
        ff, fc, cf, cc = d[s]["think_closed"]["cells"]  # first letter wrote the beginning, second continued
        pid = np.unique(sets[s][0], return_inverse=True)[1]  # chains of one problem are resampled together
        g = resamples(pid.max() + 1)
        E = [ci(100 * (g @ np.bincount(pid, np.asarray(q, float))) / (g @ np.bincount(pid))) for q in sets[s][1]["think_closed"]]
        d[s]["cell intervals"] = E
        x = np.arange(2)
        bars(ax, x - 0.18, [ff, fc], "white", err=[E[0], E[1]], label="full size wrote the first part")
        bars(ax, x + 0.18, [cf, cc], "#e3c9a6", err=[E[2], E[3]], label="compressed model wrote the first part")
        ax.set_xticks(x, ["full size\ncontinues", "compressed\ncontinues"])
        ax.set(title=name, ylim=(0, 82), xlim=(-0.55, 1.55))
        ax.tick_params(axis="x", length=0)
    axs[0].set_ylabel("Chains that finish (%)")
    axs[1].legend(loc="upper center", ncol=2, bbox_to_anchor=(0.5, -0.26), columnspacing=1.5, handlelength=1.3)
    fig.subplots_adjust(wspace=0.1)
    fig.savefig(FIG / "fig_swap.pdf")
    plt.close(fig)


# ------------------------------------------------------------------ calibration text

GROUPS = [("Pile, 61 blocks", ["awq-w3-g128", "awq-w3-pile-d1", "awq-w3-pile-d2"]), ("Pile, 128 blocks", ["awq-w3-pile-128", "awq-w3-pile-128-d1", "awq-w3-pile-128-d2"]),
          ("Pile, library's AWQ", list(POOLED)), ("Own reasoning, 61 blocks", ["awq-w3-own61-d0", "awq-w3-own61-d1", "awq-w3-own61-d2"]), ("Own reasoning, 128 blocks", ["awq-w3-g128-ind"])]


def main_cols(names: list[str]) -> dict[str, np.ndarray]:
    out, ids = {}, None
    for s in names:
        d = Path("results") / R1 / s / "none"
        a, b = load(d / "scored.jsonl"), load(d / "scored_budget_4096.jsonl")
        assert ids in (None, sorted(a)) and sorted(a) == sorted(b), s
        ids = sorted(a)
        out[s] = np.array([(a[i]["correct"], b[i]["correct"]) for i in ids], float)
    return out


def group_gap(c: dict, a: list[str], b: list[str], k: int, iters: int = 10000) -> tuple[float, float, float]:
    """Mean of runs a minus mean of runs b; the interval resamples problems and draws."""
    rng = np.random.default_rng(0)
    A, B = np.stack([c[s][:, k] for s in a]), np.stack([c[s][:, k] for s in b])
    n, out = A.shape[1], []
    for _ in range(iters):
        i = rng.integers(0, n, n)
        out.append(A[rng.integers(0, len(a), len(a))][:, i].mean() - B[rng.integers(0, len(b), len(b))][:, i].mean())
    return (100 * (A.mean() - B.mean()), *ci(100 * np.array(out)))


def fig_calib() -> None:
    names = ["base", "rtn-w3-g128", *[s for _, g in GROUPS for s in g]]
    c = main_cols(names)
    n = len(c["base"])
    w, one = resamples(n), np.full((1, n), 1 / n)
    raw = {s: load(Path("results") / R1 / s / "none" / "scored.jsonl") for s in names}
    d, lines = {}, []
    for g, runs in GROUPS:
        for k, s in enumerate(runs):
            sh = (float(share(c, s, one)[0]), *ci(share(c, s, w)))
            bad = [r for r in raw[s].values() if not r["correct"]]
            d[s] = {"free": 100 * c[s][:, 0].mean(), "forced": 100 * c[s][:, 1].mean(), "share": sh, "unfinished": 100 * np.mean([r["truncated"] for r in raw[s].values()]),
                    "had_it": 100 * np.mean([bool(r["had_correct_scan"]) for r in bad])}
            lines.append(f"{g if k == 0 else ''} & {k} & {num(d[s]['free'])} & {num(d[s]['unfinished'])} & {num(d[s]['forced'])} & {iv(sh, 0)} & {num(d[s]['had_it'], 0)} \\\\")
        lines.append("\\addlinespace")
    tex("tab_calib", lines[:-1])
    G = dict(GROUPS)
    gaps = [("Own reasoning − Pile,\n61 blocks", G["Own reasoning, 61 blocks"], G["Pile, 61 blocks"]),
            ("Pile, 128 − 61 blocks", G["Pile, 128 blocks"], G["Pile, 61 blocks"]), ("Library − ours, Pile", G["Pile, library's AWQ"], G["Pile, 61 blocks"])]
    NUM["calib"] = {"runs": d, "gaps": {t.replace("\n", " "): [group_gap(c, a, b, k) for k in (0, 1)] for t, a, b in gaps}}
    lib_rtn = [group_gap(c, list(POOLED), ["rtn-w3-g128"], k) for k in (0, 1)]
    NUM["calib"]["gaps"]["library - rounding"] = lib_rtn

    other = {f"awq-w3-{k}-d{i}": None for k in ("mid", "stop") for i in range(3)}
    o = main_cols(["base", *other])
    kinds = [("General text\n(Pile)", [100 * c[s].mean(0) for s in G["Pile, 61 blocks"]]), ("Own reasoning,\nsame problems", [100 * c[s].mean(0) for s in G["Own reasoning, 61 blocks"]]),
             ("Other problems,\nmiddle of chain", [100 * o[f"awq-w3-mid-d{i}"].mean(0) for i in range(3)]), ("Other problems,\nend of chain", [100 * o[f"awq-w3-stop-d{i}"].mean(0) for i in range(3)])]
    NUM["calib"]["kinds"] = {k.replace("\n", " "): {"mean": np.mean(v, 0).tolist(), "draws": np.array(v).tolist()} for k, v in kinds}
    fig, ax = plt.subplots(figsize=(4.3, 1.75))
    x = np.arange(4)
    for j, (colour, lab) in enumerate(((LIGHT, "left alone"), (BLUE, "forced to answer"))):
        m = [np.mean(v, 0)[j] for _, v in kinds]
        ax.bar(x + (j - 0.5) * 0.36, m, 0.36, color=colour, edgecolor="black", linewidth=0.5, label=lab)
        for i, (_, v) in enumerate(kinds):
            ax.plot(np.full(3, i + (j - 0.5) * 0.36), [q[j] for q in v], "o", ms=2.3, color="black", zorder=3)
            ax.text(i + (j - 0.5) * 0.36, max(q[j] for q in v) + 1.8, f"{m[i]:.0f}", ha="center", va="bottom", fontsize=7)
    ax.set_xticks(x, [k for k, _ in kinds])
    ax.set(ylim=(0, 84), ylabel="Right answers (%)")
    ax.tick_params(axis="x", length=0)
    ax.legend(loc="upper right", ncol=2, columnspacing=1.2, handlelength=1.3, borderpad=0)
    fig.savefig(FIG / "fig_calib.pdf")
    plt.close(fig)


# ------------------------------------------------------------------ fixes

def fig_fixes() -> None:
    order = ["base", "awq-w3-g128", "asvd-r95", "wanda-50", "rtn-w3-g128"]
    fixes = [("none", ""), ("pen-lotfi", ""), ("pen-lotfi-all", ""), ("pen-rand-a", ""), ("pen-rand-b", ""), ("none", "_budget_4096")]
    val, tok = {}, {}
    for m in order:
        for f, b in fixes:
            r = load(Path("results") / R1 / m / f / f"scored{b}.jsonl")
            assert len(r) == 360
            ids = sorted(r)
            val[m, f + b] = np.array([r[i]["correct"] for i in ids], float)
            tok[m, f + b] = float(np.mean([r[i]["n_tokens"] for i in ids]))
    keys = ["none", "pen-lotfi", "pen-lotfi-all", "pen-rand-a", "pen-rand-b", "none_budget_4096"]
    w = resamples(360)
    lines, NUM["fixes"] = [], {}
    for m in order:
        best = max(val[m, k].mean() for k in keys)
        cells = [(f"\\textbf{{{num(100 * val[m, k].mean())}}}" if val[m, k].mean() == best else num(100 * val[m, k].mean())) for k in keys]
        lines.append(f"{NAME[m]} & ".replace("%", "\\%") + " & ".join(cells) + " \\\\")
        NUM["fixes"][m] = {k: {"right": 100 * val[m, k].mean(), "tokens": tok[m, k]} for k in keys}
        for a, b in (("pen-lotfi", "none"), ("pen-lotfi", "none_budget_4096"), ("pen-lotfi-all", "none_budget_4096"), ("pen-lotfi-all", "pen-lotfi")):
            x = val[m, a] - val[m, b]
            NUM["fixes"][m][f"{a} - {b}"] = (100 * x.mean(), *ci(100 * w @ x))
    tex("tab_fixes", lines)
    lines = []
    for m in order:
        lines.append(f"{NAME[m]} & ".replace("%", "\\%") + " & ".join(f"{tok[m, k] / 1000:.1f}" for k in keys) + " \\\\")
    tex("tab_fix_tokens", lines)
    dam = order[1:]
    for a, b in (("pen-lotfi", "none_budget_4096"), ("pen-lotfi-all", "none_budget_4096"), ("pen-rand-a", "none"), ("pen-rand-b", "none"), ("pen-lotfi-all", "none")):
        x = np.mean([val[m, a] - val[m, b] for m in dam], axis=0)
        NUM["fixes"][f"mean of four: {a} - {b}"] = (100 * x.mean(), *ci(100 * w @ x))


# ------------------------------------------------------------------ appendix tables

def split_tables() -> None:
    from recovery import recovery, right
    sets = [("results", False, "Main set"), ("results", True, "Main, MATH-500"), ("results-heldout", False, "Fresh set")]
    lines = []
    for root, m5, name in sets:
        for k, m in enumerate(["awq-w3-g128", "asvd-r95", "wanda-50", "rtn-w3-g128"]):
            g = lambda s, f: right(Path(root) / R1 / s / "none" / f, m5)  # noqa: B023, E731
            a, b, c, d = g("base", "scored.jsonl"), g("base", "scored_budget_4096.jsonl"), g(m, "scored.jsonl"), g(m, "scored_budget_4096.jsonl")
            ids = sorted(a.keys() & b.keys() & c.keys() & d.keys())
            r = recovery([(a[i], b[i], c[i], d[i]) for i in ids])
            lines.append(f"{name + f' ({len(ids)})' if k == 0 else ''} & {NAME[m]} & ".replace("%", "\\%") + f"{iv([100 * x for x in r['free']])} & {iv([100 * x for x in r['forced']])} & {iv([100 * x for x in r['share']], 0)} \\\\")
            NUM.setdefault("split_by_set", {})[f"{name} {m}"] = {k2: [100 * x for x in r[k2]] for k2 in ("free", "forced", "share")}
        lines.append("\\addlinespace")
    tex("tab_split_sets", lines[:-1])


FULL = [("base", "Full size"), ("rtn-w4-g128", "Rounding, 4-bit"), ("rtn-w3-g128", "Rounding, 3-bit"), ("awq-w4-g128", "AWQ, 4-bit"), ("awq-w3-g128", "AWQ, 3-bit (Pile)"),
        ("awq-w3-g128-ind", "AWQ, 3-bit (own text)"), ("wanda-30", "Pruning, 30%"), ("wanda-50", "Pruning, 50%"), ("asvd-r95", "Low rank, 95%"), ("kv-int4", "KV cache, 4-bit")]


def felicio_table() -> None:
    """Counted as Felicio does: (forced - free) / (full size free - free), MATH-500 only."""
    def m5(p: str) -> dict[str, float]:
        return {k: float(x["correct"]) for k, x in load(Path(p)).items() if x["source"] == "math500"}

    def rec(free: list[dict], forced: list[dict], base: dict) -> dict:
        ids = sorted(base)
        assert all(sorted(x) == ids for x in (*free, *forced))
        b, f, c = np.array([base[i] for i in ids]), np.mean([[x[i] for i in ids] for x in free], axis=0), np.mean([[x[i] for i in ids] for x in forced], axis=0)
        w = resamples(len(ids))
        return {"n": len(ids), "base": 100 * b.mean(), "free": 100 * f.mean(), "forced": 100 * c.mean(),
                "recovered": (100 * (c - f).mean() / (b - f).mean(), *ci(100 * (w @ (c - f)) / (w @ (b - f))))}

    L, S = f"results-32k-ext/{R1}", f"results/{R1}"
    base = m5(f"{L}/base/none/scored.jsonl")
    out, lines = {}, []
    for name, runs, theirs in (("AWQ, 3-bit (library, three draws)", list(POOLED), "--"), ("AWQ, 3-bit (ours)", ["awq-w3-g128"], "--"), ("AWQ, 3-bit (ours, own reasoning)", ["awq-w3-g128-ind"], "--"),
                               ("Pruning, 50\\%", ["wanda-50"], "22, 34, 22"), ("Rounding, 3-bit", ["rtn-w3-g128"], "15, 18, 1")):
        out[name] = rec([m5(f"{L}/{s}/none/scored.jsonl") for s in runs], [m5(f"{S}/{s}/none/scored_budget_4096.jsonl") for s in runs], base)
        out[name]["theirs"] = theirs
    H = f"results-heldout/{R1}"
    both = lambda s, f: {**m5(f"{S}/{s}/none/{f}"), **m5(f"{H}/{s}/none/{f}")}  # noqa: E731
    for t, s in (("Low rank, 95\\%", "asvd-r95"), ("Pruning, 50\\%", "wanda-50"), ("Rounding, 3-bit", "rtn-w3-g128")):
        out[f"{t} (8,192, all 500)"] = {**rec([both(s, "scored.jsonl")], [both(s, "scored_budget_4096.jsonl")], both("base", "scored.jsonl")), "theirs": "--"}
    for name, e in out.items():
        lines.append(f"{name} & {num(e['base'])} & {num(e['free'])} & {num(e['forced'])} & {iv(e['recovered'], 0)} & {e['theirs']} \\\\")
    NUM["felicio"] = out
    tex("tab_felicio", lines)


def library_share() -> None:
    """The library's three AWQ draws pooled, against the other methods on the same 360 problems (problems and draws resampled)."""
    c = main_cols(["base", *POOLED, "asvd-r95", "wanda-50", "rtn-w3-g128"])
    rng, n = np.random.default_rng(0), 360
    L = np.stack([c[s] for s in POOLED])

    def one(i: np.ndarray, d: np.ndarray) -> list[float]:
        b = c["base"][i].mean(0)
        sh = lambda x: 100 * (1 - (b - x)[1] / (b - x)[0])  # noqa: E731
        a = sh(L[d][:, i].mean((0, 1)))
        return [a, *(a - sh(c[m][i].mean(0)) for m in ("asvd-r95", "wanda-50", "rtn-w3-g128"))]
    at = one(np.arange(n), np.arange(3))
    boot = np.array([one(rng.integers(0, n, n), rng.integers(0, 3, 3)) for _ in range(10000)])
    NUM["library_share"] = {k: (float(at[j]), *ci(boot[:, j])) for j, k in enumerate(("share", "minus low rank", "minus pruning", "minus rounding"))}


def full_tables() -> None:
    lines = []
    for model, mname in ((R1, "R1-1.5B"), ("qwen3-1.7b", "Qwen3-1.7B")):
        base = load(Path("results") / model / "base" / "none" / "scored.jsonl")
        first = True
        for s, t in FULL:
            p = Path("results") / model / s / "none"
            if not (p / "scored.jsonl").exists():
                continue
            r = load(p / "scored.jsonl")
            fp = p / "scored_budget_4096.jsonl"
            f = load(fp) if fp.exists() else None
            ids = sorted(r.keys() & base.keys())
            wrong = [x for x in r.values() if not x["correct"]]
            x = np.array([r[i]["correct"] - base[i]["correct"] for i in ids], float)
            v = (100 * x.mean(), *ci(100 * resamples(len(ids)) @ x))
            fo = "--" if f is None else num(100 * np.mean([y["correct"] for y in f.values()])) + ("" if len(f) == len(r) else f"$^{{{len(f)}}}$")
            lines.append(f"{mname if first else ''} & {t} & ".replace("%", "\\%") + f"{len(r)} & {num(100 * np.mean([y['correct'] for y in r.values()]))} & {num(100 * np.mean([y['truncated'] for y in r.values()]))} & "
                         f"{num(100 * np.mean([bool(y['had_correct_scan']) for y in wrong]), 0)} & {fo} & {'' if s == 'base' else iv(v, 1, True)} \\\\")
            first = False
        lines.append("\\addlinespace")
    tex("tab_full", lines[:-1])

    lines, NUM["hadit"] = [], {}
    show = [("base", "Full size"), ("rtn-w3-g128", "Rounding, 3-bit"), ("wanda-50", "Pruning, 50%"), ("awq-w4-g128", "AWQ, 4-bit"), ("awq-w3-g128-ind", "AWQ, 3-bit (own reasoning)"),
            ("awq-w3-g128", "AWQ, 3-bit (Pile)"), *[(s, f"AWQ, 3-bit (library, draw {k})") for k, s in enumerate(POOLED)]]
    for s, t in show:
        r = list(load(Path("results-32k-ext") / R1 / s / "none" / "scored.jsonl").values())
        wr = [x for x in r if not x["correct"]]
        had = [x for x in wr if x["had_correct_scan"]]
        NUM["hadit"][s] = {"n": len(r), "right": 100 - 100 * len(wr) / len(r), "wrong": len(wr), "unfinished": sum(x["truncated"] for x in wr), "had": len(had), "had_unfinished": sum(x["truncated"] for x in had)}
        e = NUM["hadit"][s]
        lines.append(f"{t} & ".replace("%", "\\%") + f"{num(e['right'])} & {e['wrong']} & {e['unfinished']} & {e['had']} & {num(100 * e['had'] / e['wrong'], 0)} & {e['had_unfinished']} \\\\")
    tex("tab_hadit32", lines)

    # Our own runs (results/r1-7b, with forced answers) where they are complete; otherwise the independent repeat, marked with a dagger.
    lines, NUM["r1-7b"] = [], {}
    small = load(Path("results") / R1 / "base" / "none" / "scored.jsonl")
    for s, t in (("base", "Full size"), ("rtn-w4-g128", "Rounding, 4-bit"), ("asvd-r95", "Low rank, 95%"), ("awq-w3-g128", "AWQ, 3-bit"), ("wanda-50", "Pruning, 50%"), ("rtn-w3-g128", "Rounding, 3-bit")):
        own = (Path("results/r1-7b") / s / "none" / "scored_budget_4096.jsonl").exists()
        root = Path("results/r1-7b" if own else "results-7b-a/r1-7b")
        base, r, q = load(root / "base/none/scored.jsonl"), load(root / s / "none" / "scored.jsonl"), load(Path("results") / R1 / s / "none" / "scored.jsonl")
        ids = sorted(base)
        assert sorted(r) == ids and len(ids) == 360

        def lost(a: dict, b: dict) -> tuple:
            x = np.array([a[i]["correct"] - b[i]["correct"] for i in ids], float)
            w = np.random.default_rng(0).multinomial(len(ids), np.ones(len(ids)) / len(ids), 10000) / len(ids)  # as in tab_size
            return (100 * x.mean(), *ci(100 * w @ x))

        v, v15 = lost(base, r), 100 * np.mean([small[i]["correct"] - q[i]["correct"] for i in ids])
        e = {"own_run": own, "right": 100 * np.mean([r[i]["correct"] for i in ids]), "unfinished": 100 * np.mean([r[i]["truncated"] for i in ids]), "lost": v, "lost_1.5b": v15}
        forced = "-- & --"
        if own:
            fb, fr = load(root / "base/none/scored_budget_4096.jsonl"), load(root / s / "none" / "scored_budget_4096.jsonl")
            assert sorted(fr) == ids
            e["forced"], e["lost_forced"] = 100 * np.mean([fr[i]["correct"] for i in ids]), lost(fb, fr)
            forced = f"{num(e['forced'])} & " + ("" if s == "base" else iv(e["lost_forced"]))
        NUM["r1-7b"][s] = e
        name = t.replace("%", "\\%") + ("" if own else "$^\\dagger$")
        lines.append(f"{name} & {num(e['right'])} & {num(e['unfinished'])} & " + ("" if s == "base" else iv(v)) + f" & {forced} & " + ("" if s == "base" else num(v15)) + " \\\\")
    tex("tab_7b", lines)

    # The same setting (3-bit rounding) at two sizes, on the same problems, resampled together.
    lines, NUM["size"] = [], {}
    for root, title in (("results", "Main set, 360 problems"), ("results-heldout", "Fresh set, 300 problems")):
        lines += ([] if root == "results" else ["\\addlinespace"]) + [f"\\multicolumn{{4}}{{@{{}}l}}{{\\textbf{{{title}}}}} \\\\"]
        size_block(Path(root), NUM["size"].setdefault(root, {}), lines)
    tex("tab_size", lines)


def size_block(root: Path, num: dict, lines: list) -> None:
    ids, col = None, {}
    for m in (R1, "r1-7b"):
        for s in ("base", "rtn-w3-g128"):
            for f in ("scored", "scored_budget_4096"):
                rows = load(root / m / s / "none" / f"{f}.jsonl")
                ids = ids or sorted(rows)
                assert sorted(rows) == ids
                col[m, s, f] = np.array([rows[i]["correct"] for i in ids], float)
    W, one = np.random.default_rng(0).multinomial(len(ids), np.ones(len(ids)) / len(ids), 10000) / len(ids), np.ones(len(ids)) / len(ids)  # as scripts/size_compare.py

    def gaps(w) -> dict:
        out = {}
        for m in (R1, "r1-7b"):
            fr, fo = (100 * (w @ (col[m, "base", f] - col[m, "rtn-w3-g128", f])) for f in ("scored", "scored_budget_4096"))
            out[m] = (fr, fo, 100 * (1 - fo / fr))
        return out

    pt, bt = gaps(one), gaps(W)
    for k, name in enumerate(("Points lost, left alone", "Points lost, both forced", "Recovered (\\%)")):
        cells = [(pt[m][k], *ci(bt[m][k])) for m in (R1, "r1-7b")] + [(pt["r1-7b"][k] - pt[R1][k], *ci(bt["r1-7b"][k] - bt[R1][k]))]
        num[name] = cells
        lines.append(f"{name} & " + " & ".join(iv(c, 0) if k == 2 else iv(c) for c in cells) + " \\\\")


def larger_model() -> None:
    """The 7B runs with stronger low rank (results-7b-lowrank, all 660 problems), the longer limit and the KV cache."""
    def get(s: str, f: str, roots=("main", "fresh")) -> dict:  # noqa: ANN001
        out: dict = {}
        for r in roots:
            out.update(load(Path("results-7b-lowrank") / r / "r1-7b" / s / "none" / f"{f}.jsonl"))
        return out

    def col(rows: dict, ids: list, key: str = "correct") -> np.ndarray:
        return 100 * np.array([bool(rows[i][key]) for i in ids], float)

    def boot(n: int) -> np.ndarray:
        return np.vstack([np.ones(n) / n, np.random.default_rng(0).multinomial(n, np.ones(n) / n, 10000) / n])  # row 0 = the data

    def est(v: np.ndarray) -> tuple:
        return (float(v[0]), *ci(v[1:]))

    def division(s: str, roots=("main", "fresh"), budget: int = 4096) -> dict:  # noqa: ANN001
        base, bf, r, rf = (get(m, f, roots) for m in ("base", s) for f in ("scored", f"scored_budget_{budget}"))
        ids = sorted(r)
        assert sorted(rf) == ids and set(ids) <= base.keys() and set(ids) <= bf.keys()
        w = boot(len(ids))
        free, forced = w @ (col(base, ids) - col(r, ids)), w @ (col(bf, ids) - col(rf, ids))
        with np.errstate(divide="ignore", invalid="ignore"):  # tiny losses: the share is not shown there
            share_draws = 100 * (1 - forced / free)
        return {"n": len(ids), "right": col(r, ids).mean(), "unfinished": col(r, ids, "truncated").mean(), "forced": col(rf, ids).mean(),
                "lost": est(free), "lost_forced": est(forced), "share": est(share_draws)}

    b, bf = get("base", "scored"), get("base", "scored_budget_4096")
    ids = sorted(b)
    assert len(ids) == 660
    NUM["lowrank-7b"] = {"base": {"right": col(b, ids).mean(), "unfinished": col(b, ids, "truncated").mean(), "forced": col(bf, ids).mean()}}
    e = NUM["lowrank-7b"]["base"]
    lines = [f"Full size & 660 & {num(e['right'])} & {num(e['unfinished'])} & & {num(e['forced'])} & & \\\\"]
    for k in (95, 90, 85, 80):
        e = NUM["lowrank-7b"][str(k)] = division(f"asvd-r{k}", ("main",) if k == 95 else ("main", "fresh"))
        sh = iv(e["share"], 0) if e["lost"][1] > 2 else "--"
        lines.append(f"{k}\\% & {e['n']} & {num(e['right'])} & {num(e['unfinished'])} & {iv(e['lost'])} & {num(e['forced'])} & {iv(e['lost_forced'])} & {sh} \\\\")
    tex("tab_lowrank7b", lines)
    N = NUM["lowrank-7b"]
    N["80 main"], N["80 fresh"], N["80 cut 8192"] = division("asvd-r80", ("main",)), division("asvd-r80", ("fresh",)), division("asvd-r80", budget=8192)
    c, cf = get("asvd-r80", "scored"), get("asvd-r80", "scored_budget_4096")
    un, nw = [i for i in ids if c[i]["truncated"]], [i for i in ids if b[i]["correct"] and not c[i]["correct"]]
    N["80 chains"] = {"unfinished": len(un), "right when forced": sum(cf[i]["correct"] for i in un), "newly wrong": len(nw), "of these unfinished": sum(c[i]["truncated"] for i in nw)}

    # low rank against rounding at 7B on the main set, each against the full-size run of its own set, resampled together
    ids = sorted(get("base", "scored", ("main",)))
    w = boot(len(ids))

    def share_of(root: Path, s: str, budget: int) -> np.ndarray:
        g = [w @ (col(load(root / "base/none" / f), ids) - col(load(root / s / "none" / f), ids)) for f in ("scored.jsonl", f"scored_budget_{budget}.jsonl")]
        return 100 * (1 - g[1] / g[0])

    N["share against rounding, main"] = est(share_of(Path("results-7b-lowrank/main/r1-7b"), "asvd-r80", 4096) - share_of(Path("results/r1-7b"), "rtn-w3-g128", 4096))
    N["rounding cut 8192"] = {m: est(share_of(Path("results") / m, "rtn-w3-g128", 8192)) for m in (R1, "r1-7b")}
    N["both finished"] = {}
    for name, root, s in (("rounding 1.5B", Path("results") / R1, "rtn-w3-g128"), ("rounding 7B", Path("results/r1-7b"), "rtn-w3-g128"), ("low rank 80 7B, main", Path("results-7b-lowrank/main/r1-7b"), "asvd-r80")):
        x, y = load(root / "base/none/scored.jsonl"), load(root / s / "none/scored.jsonl")
        k = [i for i in x if not x[i]["truncated"] and not y[i]["truncated"]]
        N["both finished"][name] = {"n": len(k), "full size": col(x, k).mean(), "compressed": col(y, k).mean()}

    # the longer limit: free runs of the second set, continued on the 200 MATH-500 problems of the main set
    lines, NUM["7b-32k"] = [], {}
    long = Path("results-32k-ext/r1-7b")
    base = load(long / "base/none/scored.jsonl")
    ids = sorted(base)
    assert len(ids) == 200
    w = boot(200)
    for s, t in (("base", "Full size"), ("rtn-w4-g128", "Rounding, 4-bit"), ("awq-w3-g128", "AWQ, 3-bit"), ("wanda-50", "Pruning, 50%"), ("rtn-w3-g128", "Rounding, 3-bit")):
        r, r8 = load(long / s / "none/scored.jsonl"), load(Path("results-7b-a/r1-7b") / s / "none/scored.jsonl")
        assert sorted(r) == ids
        wrong = [i for i in ids if not r[i]["correct"]]
        e = NUM["7b-32k"][s] = {"right 8k": col(r8, ids).mean(), "right 32k": col(r, ids).mean(), "lost": est(w @ (col(base, ids) - col(r, ids))), "wrong": len(wrong),
                                "unfinished": sum(r[i]["truncated"] for i in ids), "looping": sum(r[i]["finish_reason"] == "loop" for i in ids), "seen": sum(bool(r[i]["had_correct_scan"]) for i in wrong)}
        lines.append(f"{t} & ".replace("%", "\\%") + f"{num(e['right 8k'])} & {num(e['right 32k'])} & " + ("" if s == "base" else iv(e["lost"])) + f" & {e['unfinished']} & {e['looping']} & {e['wrong']} & {e['seen']} \\\\")
    tex("tab_7b32", lines)
    x, y = (load(Path("results-7b-a/r1-7b") / s / "none/scored.jsonl") for s in ("base-hf", "kv-int4"))
    ids = sorted(x)
    NUM["7b-kv"] = {"control": col(x, ids).mean(), "kv-int4": col(y, ids).mean(), "lost": est(boot(len(ids)) @ (col(x, ids) - col(y, ids)))}


# ------------------------------------------------------------------ what a chain could answer against what it has answered

CUTS = [512, 1024, 2048, 4096, 8192]


def two_curves(dirs: list[Path], cuts: list[int]) -> tuple[np.ndarray, np.ndarray]:
    """Per problem and cut: has the free chain finished with the right answer by then, and is the forced answer right?"""
    free, forced = [], []
    for d in dirs:
        a = load(d / "none" / "scored.jsonl")
        ids = sorted(a)
        free.append([[a[i]["correct"] and a[i]["n_tokens"] <= t for t in cuts] for i in ids])
        by_cut = [load(d / "none" / f"scored_budget_{t}.jsonl") for t in cuts]
        assert all(sorted(b) == ids for b in by_cut), d
        forced.append([[bool(b[i]["correct"]) for b in by_cut] for i in ids])
    return 100 * np.concatenate(free).astype(float), 100 * np.concatenate(forced).astype(float)


def fig_curves() -> None:
    """Small multiples: the two curves for every 1.5B model; the space between them is answered only on demand."""
    order = ["base", "asvd-r95", "awq-w3-g128", "wanda-50", "rtn-w3-g128"]
    c = {m: two_curves([Path(r) / R1 / m for r in ("results", "results-heldout")], CUTS) for m in order}
    w = np.vstack([np.ones(660) / 660, resamples(660)])
    e: dict = {}
    for m in order:
        fr, fo = c[m]
        assert len(fr) == 660
        e[m] = {"finished right": fr.mean(0).tolist(), "forced right": fo.mean(0).tolist()}
        g = w @ (fo - fr)
        e[m]["withheld"] = [(g[0, k], *ci(g[1:, k])) for k in range(5)]
        if m != "base":
            x, y = w @ (c["base"][1] - fo), w @ (c["base"][0][:, 4] - fr[:, 4])
            e[m]["forced loss"] = [(x[0, k], *ci(x[1:, k])) for k in range(5)]
            e[m]["share by cut"] = [(100 * (1 - x[0, k] / y[0]), *ci(100 * (1 - x[1:, k] / y[1:]))) for k in range(5)]
            q = g[:, 4] - w @ (c["base"][1] - c["base"][0])[:, 4]
            e[m]["withheld at the limit, against full size"] = (q[0], *ci(q[1:]))
    for name, dirs in (("7b base", ["results-7b-lowrank/main/r1-7b/base", "results-7b-lowrank/fresh/r1-7b/base"]), ("7b low rank 80", ["results-7b-lowrank/main/r1-7b/asvd-r80", "results-7b-lowrank/fresh/r1-7b/asvd-r80"]),
                       ("7b base, main", ["results/r1-7b/base"]), ("7b rounding, main", ["results/r1-7b/rtn-w3-g128"])):
        fr, fo = two_curves([Path(d) for d in dirs], [4096, 8192])
        v = np.vstack([np.ones(len(fr)) / len(fr), resamples(len(fr))]) @ (fo - fr)[:, 1]
        e[name] = {"finished right": fr.mean(0).tolist(), "forced right": fo.mean(0).tolist(), "withheld at the limit": (v[0], *ci(v[1:]))}
    NUM["curves"] = e
    tex("tab_cuts_gap", [f"{NAME[m]} & ".replace("%", "\\%") + " & ".join(iv(v) for v in e[m]["withheld"]) + " \\\\" for m in order])
    tex("tab_cuts_share", [f"{NAME[m]} & ".replace("%", "\\%") + " & ".join(iv(v, 0) for v in e[m]["share by cut"]) + " \\\\" for m in order[1:]])

    fig = plt.figure(figsize=(5.5, 1.5))
    x = range(5)
    for j, m in enumerate(order):
        ax = fig.add_axes([j * 0.207, 0, 0.187, 0.86])
        ax.patch.set_alpha(0)
        fr, fo = e[m]["finished right"], e[m]["forced right"]
        ax.fill_between(x, fr, fo, color="#e3e9f3", lw=0, zorder=0)
        if m != "base":
            ax.plot(x, e["base"]["forced right"], color=GREY, lw=0.9, ls=(0, (3, 2)), zorder=1)
        ax.plot(x, fo, color=BLUE, lw=1.5, marker="o", ms=3.4, mec="white", mew=0.5, zorder=3)
        ax.plot(x, fr, color="#6e6e6e", lw=1.5, marker="o", ms=3.4, mec="white", mew=0.5, zorder=3)
        ax.text(4.25, (fr[4] + fo[4]) / 2, f"{e[m]['withheld'][4][0]:.1f}", ha="left", va="center", fontsize=8, clip_on=False)
        ax.set(xlim=(-0.25, 5.45), ylim=(0, 85), title=NAME[m])
        ax.set_xticks([0, 1, 2, 3, 4], ["512", "", "2,048", "", "8,192"])
        ax.set_yticks([0, 20, 40, 60, 80], ["0", "20", "40", "60", "80"] if j == 0 else [])
        if j == 0:
            ax.set_ylabel("Right answers (%)")
            ax.text(0.75, 69, "forced", color="#555555", ha="center", fontsize=8)
            ax.text(2.95, 29, "finished", color="#555555", ha="left", fontsize=8)
        if j == 2:
            ax.text(-0.15, 73, "full size,\nforced", color="#555555", ha="left", va="center", fontsize=7.5, linespacing=1.0)
        if j == 2:
            ax.set_xlabel("Tokens of thinking (each mark doubles the length)")
    fig.savefig(FIG / "fig_curves.pdf")
    plt.close(fig)


def fig_main() -> None:
    """Right answers left alone and forced, for every model that loses enough to be divided, and the main table."""
    both = ("results", "results-heldout")
    low = [Path("results-7b-lowrank") / r / "r1-7b" for r in ("main", "fresh")]
    small, big = [Path(r) / R1 for r in both], [Path(r) / "r1-7b" for r in both]
    sets = [("1.5B", "Low rank, 95%", small, "asvd-r95"), ("1.5B", "AWQ, 3-bit", small, "awq-w3-g128"), ("1.5B", "Pruning, 50%", small, "wanda-50"), ("1.5B", "Rounding, 3-bit", small, "rtn-w3-g128"),
            ("7B", "Low rank, 80%", low, "asvd-r80"), ("7B", "Rounding, 3-bit", big, "rtn-w3-g128")]

    def cols(roots: list[Path], s: str) -> np.ndarray:
        out = []
        for d in roots:
            a, b = load(d / s / "none/scored.jsonl"), load(d / s / "none/scored_budget_4096.jsonl")
            assert sorted(a) == sorted(b)
            out += [(a[i]["correct"], b[i]["correct"], a[i]["truncated"]) for i in sorted(a)]
        assert len(out) == 660, (s, len(out))
        return 100 * np.array(out, float)

    w = np.vstack([np.ones(660) / 660, resamples(660)])
    NUM["main table"], NUM["six pairs"], plot, lines = {}, {}, {"1.5B": [], "7B": []}, {"1.5B": [], "7B": []}
    for size, name, roots, s in sets:
        f, c = w @ cols(roots, "base"), w @ cols(roots, s)
        est = lambda z: (float(z[0]), *ci(z[1:]))  # noqa: E731
        if not plot[size] or s == "rtn-w3-g128" and size == "7B":  # at 7B the bars show the full-size run that goes with rounding
            full = ("Full size", est(f[:, 0]), est(f[:, 1]))
            plot[size] = [full, *plot[size][1:]]
        free, forced = f[:, 0] - c[:, 0], f[:, 1] - c[:, 1]
        e = {"full size": f[0].tolist(), "alone": est(c[:, 0]), "forced": est(c[:, 1]), "unfinished": float(c[0, 2]), "lost": est(free), "lost forced": est(forced), "recovered": est(100 * (1 - forced / free))}
        NUM["main table"][f"{size} {name}"] = e
        NUM["six pairs"][f"{size} {name}"] = {"n": 660, "free": e["lost"], "forced": e["lost forced"], "share": e["recovered"]}
        plot[size].append((name, e["alone"], e["forced"]))
        if size == "1.5B" and not lines[size]:
            lines[size].append(f"Full size & {num(f[0, 2])} & {num(f[0, 0])} & {num(f[0, 1])} & & & \\\\")
        lines[size].append(f"{name} & ".replace("%", "\\%") + f"{num(c[0, 2])} & {num(c[0, 0])} & {num(c[0, 1])} & {num(free[0])} & {iv(e['lost forced'])} & {iv(e['recovered'], 0)} \\\\")
    fb = NUM["main table"]["7B Rounding, 3-bit"]["full size"]
    lines["7B"].insert(0, f"Full size & {num(fb[2])} & {num(fb[0])} & {num(fb[1])} & & & \\\\")
    tex("tab_main_15", lines["1.5B"])
    tex("tab_main_7", lines["7B"])

    fig, axs = plt.subplots(1, 2, figsize=(5.5, 1.85), width_ratios=[5, 3], sharey=True)
    for ax, size, title in zip(axs, ("1.5B", "7B"), ("R1-Distill-Qwen-1.5B", "R1-Distill-Qwen-7B")):
        x = np.arange(len(plot[size]))
        for j, (colour, lab) in enumerate(((LIGHT, "left alone"), (BLUE, "forced to answer"))):
            bars(ax, x + (j - 0.5) * 0.36, [r[1 + j][0] for r in plot[size]], colour, err=[r[1 + j][1:] for r in plot[size]], label=lab)
        ax.set_xticks(x, [r[0].replace(", ", "\n").replace("Full size", "Full\nsize") for r in plot[size]])
        ax.set(title=title, ylim=(0, 100))
        ax.tick_params(axis="x", length=0)
    axs[0].set_ylabel("Right answers (%)")
    axs[0].legend(loc="upper right", ncol=2, bbox_to_anchor=(1.0, 1.04), columnspacing=1.2, handlelength=1.3, borderpad=0)
    fig.subplots_adjust(wspace=0.06)
    fig.savefig(FIG / "fig_main.pdf")
    plt.close(fig)


def unfinished_table() -> None:
    """What is behind the unfinished chains, and how the finished ones compare. 660 problems per model."""
    both = ("results", "results-heldout")
    small, big = [Path(r) / R1 for r in both], [Path(r) / "r1-7b" for r in both]
    low = [Path("results-7b-lowrank") / r / "r1-7b" for r in ("main", "fresh")]
    sets = [("1.5B, full size", small, "base"), ("1.5B, low rank, 95%", small, "asvd-r95"), ("1.5B, AWQ, 3-bit", small, "awq-w3-g128"), ("1.5B, pruning, 50%", small, "wanda-50"), ("1.5B, rounding, 3-bit", small, "rtn-w3-g128"),
            ("7B, low rank, 80%", low, "asvd-r80"), ("7B, rounding, 3-bit", big, "rtn-w3-g128")]

    def get(roots: list[Path], s: str, f: str) -> dict:
        out = {}
        for d in roots:
            out |= load(d / s / "none" / f)
        assert len(out) == 660
        return out

    NUM["unfinished"], lines, w = {}, [], resamples(660)
    for name, roots, s in sets:
        a, b, f = get(roots, s, "scored.jsonl"), get(roots, s, "scored_budget_4096.jsonl"), get(roots, "base", "scored.jsonl")
        ids = sorted(a)
        un, ok = np.array([a[i]["truncated"] for i in ids], float), np.array([b[i]["correct"] for i in ids], float)
        right = [i for i in ids if a[i]["truncated"] and b[i]["correct"]]
        seen = sum(a[i]["first_correct_token"] is not None and a[i]["first_correct_token"] < 4096 for i in right)
        k = [i for i in ids if not a[i]["truncated"] and not f[i]["truncated"]]
        e = NUM["unfinished"][name] = {"n": int(un.sum()), "right when forced": (100 * (un @ ok) / un.sum(), *ci(100 * (w @ (un * ok)) / (w @ un))), "already stated": 100 * seen / len(right),
                                       "both finished": len(k), "full size right": 100 * np.mean([f[i]["correct"] for i in k]), "compressed right": 100 * np.mean([a[i]["correct"] for i in k])}
        tail = "& & " if s == "base" else f"{e['both finished']} & {num(e['full size right'])} & {num(e['compressed right'])}"
        lines.append(f"{name} & ".replace("%", "\\%") + f"{e['n']} & {iv(e['right when forced'], 0)} & {num(e['already stated'], 0)} & {tail} \\\\")
    tex("tab_unfinished", lines)
    x, y = load(Path("results-32k-ext") / R1 / "awq-w4-g128/none/scored.jsonl"), load(Path("results") / R1 / "awq-w4-g128/none/scored_budget_4096.jsonl")
    ids = sorted(x)
    v = np.array([float(x[i]["correct"]) - float(y[i]["correct"]) for i in ids])
    NUM["4-bit AWQ, 32k against forced"] = {"long": 100 * np.mean([x[i]["correct"] for i in ids]), "forced": 100 * np.mean([y[i]["correct"] for i in ids]), "lost": (100 * v.mean(), *ci(100 * resamples(len(ids)) @ v))}


def tried_table() -> None:
    """Every technique with an accuracy of its own on the main set. The repeated-answer rule comes from scripts/stop_rule_offline.py (saved, since it takes a minute)."""
    order = ["base", "asvd-r95", "awq-w3-g128", "wanda-50", "rtn-w3-g128"]
    f = GEN / "stop_rule.json"
    if not f.exists():
        import subprocess
        run = {m: subprocess.Popen([sys.executable, "scripts/stop_rule_offline.py", "--k", "2", "--strong-only", "--roots", "results", "--runs", f"{R1}/{m}/none"], stdout=subprocess.PIPE, text=True) for m in order}
        rows = {m: next(x for x in q.communicate()[0].splitlines() if x.startswith("| 8k")).split("|") for m, q in run.items()}
        f.write_text(json.dumps({m: {"free": float(r[5]), "right": float(r[7]), "forced": float(r[10])} for m, r in rows.items()}))
    stop = json.loads(f.read_text())
    x = NUM["fixes"]
    for m in order:  # the two sources must describe the same runs
        assert abs(stop[m]["free"] - x[m]["none"]["right"]) < 0.06 and abs(stop[m]["forced"] - x[m]["none_budget_4096"]["right"]) < 0.06, m
    rnd = {m: np.mean([x[m][k]["right"] for k in ("pen-rand-a", "pen-rand-b")]) for m in order}
    rows = [("Left alone", {m: x[m]["none"]["right"] for m in order}), ("Stop when an answer is stated twice", {m: stop[m]["right"] for m in order}), ("Penalty on random words (mean of two lists)", rnd),
            ("Penalty on hesitation words, as published", {m: x[m]["pen-lotfi"]["right"] for m in order}), ("Penalty on hesitation words, every form", {m: x[m]["pen-lotfi-all"]["right"] for m in order}),
            ("Cut at 4,096 tokens and force an answer", {m: x[m]["none_budget_4096"]["right"] for m in order})]
    best = {m: max(r[m] for _, r in rows) for m in order}
    NUM["tried"] = {t: r for t, r in rows}
    tex("tab_tried", [f"{t} & " + " & ".join(f"\\textbf{{{num(r[m])}}}" if r[m] == best[m] else num(r[m]) for m in order) + " \\\\" for t, r in rows])


def qwen_table() -> None:
    """The same test on Qwen3-1.7B (main set), with the cut at 4,096 and at 8,192 tokens."""
    root, lines, NUM["qwen"] = Path("results/qwen3-1.7b"), [], {}
    cols = lambda s: [load(root / s / "none" / f"{f}.jsonl") for f in ("scored", "scored_budget_4096", "scored_budget_8192")]  # noqa: E731
    base = cols("base")
    ids = sorted(base[0])
    right = lambda c: np.array([[x[i]["correct"] for x in c] for i in ids], float) * 100  # noqa: E731
    B, w = right(base), np.vstack([np.ones(len(ids)) / len(ids), resamples(len(ids))])
    lines.append(f"Full size & {num(B[:, 0].mean())} & {num(100 * np.mean([x['truncated'] for x in base[0].values()]))} & & {num(B[:, 1].mean())} & & \\\\")
    for s, t in (("wanda-50", "Pruning, 50\\%"), ("rtn-w4-g128", "Rounding, 4-bit"), ("asvd-r95", "Low rank, 95\\%"), ("wanda-30", "Pruning, 30\\%")):
        c = cols(s)
        assert all(sorted(x) == ids for x in c), s
        C = right(c)
        lost = w @ (B - C)
        v = [(lost[0, k], *ci(lost[1:, k])) for k in range(3)]
        sh = [(100 * (1 - lost[0, k] / lost[0, 0]), *ci(100 * (1 - lost[1:, k] / lost[1:, 0]))) if v[0][1] > 2 else None for k in (1, 2)]  # the rule used throughout
        both = [i for i in ids if not base[0][i]["truncated"] and not c[0][i]["truncated"]]
        un = [i for i in ids if c[0][i]["truncated"]]
        NUM["qwen"][s] = {"right": C[:, 0].mean(), "forced": C[:, 1].mean(), "lost free": v[0], "lost forced": v[1], "lost forced 8192": v[2], "share": sh, "unfinished": len(un),
                          "looping": sum(c[0][i]["finish_reason"] == "loop" for i in un), "unfinished, right when forced": sum(c[1][i]["correct"] for i in un),
                          "both finished": [len(both), *(100 * np.mean([x[i]["correct"] for i in both]) for x in (base[0], c[0]))]}
        lines.append(f"{t} & {num(C[:, 0].mean())} & {num(100 * len(un) / len(ids))} & {iv(v[0])} & {num(C[:, 1].mean())} & {iv(v[1])} & " + ("--" if sh[0] is None else iv(sh[0], 0)) + " \\\\")
    tex("tab_qwen", lines)


def attempts_table() -> None:
    """Four attempts per problem by the full-size 1.5B model: how far do its accuracy and the shares computed from it move?"""
    root = Path("results") / R1
    comp = ("asvd-r95", "awq-w3-g128", "wanda-50", "rtn-w3-g128")
    by_id = lambda p: {r["problem_id"]: r for r in load(p).values()}  # noqa: E731
    single = {s: [by_id(root / s / "none" / f"{f}.jsonl") for f in ("scored", "scored_budget_4096")] for s in ("base", *comp)}
    ids = sorted(single["base"][0])
    runs = {"Used in the paper": single["base"]}
    four = [load(root / "base/none-vote4" / f"{f}.jsonl") for f in ("scored", "scored_budget_4096")]
    for k in range(4):
        runs[f"Attempt {k + 1}"] = [{r["problem_id"]: r for r in x.values() if r["sample_idx"] == k} for x in four]
    mean = lambda x: 100 * np.mean([x[i]["correct"] for i in ids])  # noqa: E731
    lines, NUM["attempts"] = [], {}
    for name, (fr, fo) in runs.items():
        assert sorted(fr) == ids == sorted(fo)
        sh = [100 * (1 - (mean(fo) - mean(single[s][1])) / (mean(fr) - mean(single[s][0]))) for s in comp]
        wrong = [r for r in fr.values() if not r["correct"]]
        NUM["attempts"][name] = {"right": mean(fr), "forced": mean(fo), "share": sh, "answer seen": 100 * np.mean([bool(r["had_correct_scan"]) for r in wrong])}
        lines.append(f"{name} & {num(mean(fr))} & {num(mean(fo))} & " + " & ".join(num(x, 0) for x in sh) + " \\\\")
    n = [sum(runs[f"Attempt {k + 1}"][0][i]["correct"] for k in range(4)) for i in ids]
    NUM["attempts"]["right in some attempts and wrong in others"] = 100 * np.mean([0 < x < 4 for x in n])
    a, b = by_id(root / "base-hf/none/scored.jsonl"), single["base"][0]
    assert sorted(a) == ids
    d = np.vstack([np.ones(360) / 360, resamples(360)]) @ (100 * np.array([a[i]["correct"] - b[i]["correct"] for i in ids], float))
    NUM["engines"] = (d[0], *ci(d[1:]))
    tex("tab_attempts", lines)


MODELS = [R1, "r1-7b", "qwen3-1.7b"]
COPIES = {f"results-7b-a/r1-7b/{s}/none": o for s, o in (("base", "results-7b-lowrank/main/r1-7b/base/none"), ("asvd-r95", "results-7b-lowrank/main/r1-7b/asvd-r95/none"), ("awq-w3-g128", "results/r1-7b/awq-w3-g128/none"))}


def run_matrix() -> None:
    """Every saved run, by type, by data and by method. A run is one model with one setting on one set of problems; a run saved twice counts once."""
    fresh = {json.loads(x)["id"] for x in open("data/problems_math500_heldout.jsonl")}
    runs, skipped = [], 0
    for f in sorted(Path(".").glob("results*/**/scored.jsonl")):
        d = f.parent
        r = [json.loads(x) for x in open(f)]
        if str(d) in COPIES:  # must really be a copy
            o = load(Path(COPIES[str(d)]) / "scored.jsonl")
            assert len(o) == len(r) and all(o[x["rid"]]["n_tokens"] == x["n_tokens"] and o[x["rid"]]["pred"] == x["pred"] for x in r), d
            assert not list(d.glob("scored_budget_*.jsonl"))
            skipped += 1
            continue
        root, (model, setting, fix) = d.parts[0], d.parts[-3:]
        kind = ("swap" if root == "results-swap" else "long" if "32k" in root else "four" if fix == "none-vote4" else "penalty" if fix.startswith("pen") else
                "fresh" if root == "results-heldout" or "fresh" in d.parts else "main")
        data = [("MATH-500, fresh problems" if x["problem_id"] in fresh else "MATH-500, main problems") if x["source"] == "math500" else {"gsm8k": "GSM8K", "aime24": "AIME 2024", "aime25": "AIME 2025"}[x["source"]] for x in r]
        cuts = [sum(1 for _ in open(b)) for b in d.glob("scored_budget_*.jsonl")]
        runs.append({"model": model, "setting": setting, "kind": kind, "data": data, "n": len(r), "forced": sum(cuts), "passes": len(cuts), "tokens": sum(x["n_tokens"] for x in r)})
    assert skipped == len(COPIES)
    big = lambda v: f"{v:,}" if v else "--"  # noqa: E731

    def row(name: str, f) -> str:  # noqa: ANN001
        v = [f(m) for m in MODELS]
        return f"{name} & " + " & ".join(big(x) for x in v) + f" & {big(sum(v))} \\\\"

    kinds = [("Left alone, main set (360 problems)", "main"), ("Left alone, fresh set (300 problems)", "fresh"), ("Limit of 32,768 tokens (200 problems)", "long"), ("Word penalties", "penalty"), ("Swap", "swap"), ("Four attempts per problem", "four")]
    lines = [row(t, lambda m, k=k: sum(r["model"] == m and r["kind"] == k for r in runs)) for t, k in kinds]
    lines += ["\\midrule", row("All runs", lambda m: sum(r["model"] == m for r in runs)), row("Chains written", lambda m: sum(r["n"] for r in runs if r["model"] == m)), row("Forced answers", lambda m: sum(r["forced"] for r in runs if r["model"] == m))]
    tex("tab_runs_type", lines)
    sets = ["MATH-500, main problems", "MATH-500, fresh problems", "GSM8K", "AIME 2024", "AIME 2025"]
    size = {"MATH-500, main problems": 200, "MATH-500, fresh problems": 300, "GSM8K": 100, "AIME 2024": 30, "AIME 2025": 30}
    lines = [row(f"{s} & {size[s]}", lambda m, s=s: sum(r["data"].count(s) for r in runs if r["model"] == m)) for s in sets]
    tex("tab_runs_data", [*lines, "\\midrule", row("All chains & 660", lambda m: sum(r["n"] for r in runs if r["model"] == m))])
    groups = [("Full size", ("base", "base-hf")), ("Rounding, 4-bit", ("rtn-w4",)), ("Rounding, 3-bit", ("rtn-w3",)), ("AWQ, 4-bit", ("awq-w4",)), ("AWQ, 3-bit", ("awq-w3",)), ("Pruning, 30\\%", ("wanda-30",)), ("Pruning, 50\\%", ("wanda-50",)),
              ("Low rank, 80\\% to 95\\%", ("asvd",)), ("Plain low rank (SVD)", ("svd",)), ("KV cache, 4-bit", ("kv",))]
    cols = [(m, k) for m in MODELS[:2] for k in ("main", "fresh", "long")] + [(MODELS[2], "main")]
    lines, tot = [], np.zeros(len(cols), int)
    for name, pre in groups:
        v = [sum(r["model"] == m and r["kind"] == k and r["setting"].startswith(pre) for r in runs) for m, k in cols]
        tot += v
        lines.append(f"{name} & " + " & ".join(big(x) for x in v) + f" & {sum(v)} \\\\")
    assert tot.sum() == sum(r["kind"] in ("main", "fresh", "long") for r in runs)
    tex("tab_runs_method", [*lines, "\\midrule", "All methods & " + " & ".join(big(int(x)) for x in tot) + f" & {tot.sum()} \\\\"])
    NUM["runs"] = {"runs": len(runs), "chains": sum(r["n"] for r in runs), "forced answers": sum(r["forced"] for r in runs), "forced passes": sum(r["passes"] for r in runs), "tokens": sum(r["tokens"] for r in runs)}


def main() -> None:
    FIG.mkdir(exist_ok=True)
    GEN.mkdir(exist_ok=True)
    for f in (fig_split, fig_rank, fig_swap, fig_calib, fig_fixes, split_tables, felicio_table, library_share, full_tables, larger_model, fig_curves, fig_main, unfinished_table, tried_table, qwen_table, attempts_table, run_matrix):
        f()
        print("done", f.__name__, flush=True)
    for f in ("split", "rank", "pairs"):  # their numbers are still computed; the figures are no longer in the paper
        (FIG / f"fig_{f}.pdf").unlink(missing_ok=True)
    (GEN / "numbers.json").write_text(json.dumps(NUM, indent=1))


if __name__ == "__main__":
    main()

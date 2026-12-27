"""Does the can't-stop share of one compression setting differ between R1-1.5B and R1-7B?

    python scripts/size_compare.py [--setting rtn-w3-g128] [--budget 4096] [--root results]

Same problems, both models, each free and forced. Paired bootstrap over problems, so every resample uses the same problems
for both models. Thought of on 27 December after seeing the 7B result, so it is exploratory on the main 360.
On the fresh problems its rule was fixed before the run (docs/briefs/r1-7b-fresh.md).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from ledger_table import load


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--setting", default="rtn-w3-g128")
    ap.add_argument("--budget", type=int, default=4096)
    ap.add_argument("--root", default="results", help="results-heldout for the 300 fresh problems (T29)")
    a = ap.parse_args()
    cols, ids = {}, None
    for m in ("r1-1.5b", "r1-7b"):
        for s in ("base", a.setting):
            for f in ("scored", f"scored_budget_{a.budget}"):
                rows = load(Path(a.root) / m / s / "none" / f"{f}.jsonl")
                ids = ids or sorted(rows)
                assert sorted(rows) == ids, (m, s, f)
                cols[m, s, f != "scored"] = np.array([rows[i]["correct"] for i in ids], float)
    w = np.random.default_rng(0).multinomial(len(ids), np.ones(len(ids)) / len(ids), 10000) / len(ids)
    w = np.vstack([np.ones(len(ids)) / len(ids), w])  # row 0 = the data
    out = {}
    for m in ("r1-1.5b", "r1-7b"):
        free, forced = (w @ (cols[m, "base", k] - cols[m, a.setting, k]) for k in (False, True))
        out[m] = {"lost free": 100 * free, "lost forced": 100 * forced, "gone when forced": 100 * (free - forced), "share %": 100 * (1 - forced / free)}
    show = lambda v: f"{v[0]:.1f} ({np.percentile(v[1:], 2.5):.1f} to {np.percentile(v[1:], 97.5):.1f})"  # noqa: E731
    print(f"{a.setting}, forced at {a.budget}, n={len(ids)}\n| | r1-1.5b | r1-7b | 7B minus 1.5B |\n|---|---|---|---|")
    for k in out["r1-7b"]:
        print(f"| {k} | {show(out['r1-1.5b'][k])} | {show(out['r1-7b'][k])} | {show(out['r1-7b'][k] - out['r1-1.5b'][k])} |")


if __name__ == "__main__":
    main()

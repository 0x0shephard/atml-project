"""Does the "can't stop" share really differ between compression methods? (T16)

Pools the main 360 and the 300 fresh problems (660, R1-1.5B) and gives the share of each method's lost accuracy
that goes away when full-size and compressed model are both forced to answer at 4,096 tokens (as recovery.py), and
the paired difference in that share between every two methods. All methods answered the same problems, so each resample
uses the same problems for all of them. awq-w3-g128 is one calibration draw of our simpler AWQ (see T23).

    python scripts/share_compare.py
"""
from __future__ import annotations

import itertools
from pathlib import Path

import numpy as np
from recovery import right

METHODS = ["awq-w3-g128", "asvd-r95", "wanda-50", "rtn-w3-g128"]


def load_cols() -> dict[str, np.ndarray]:
    """Per method, one row per problem: (right free, right forced@4k). Same problem order for all."""
    cols, order = {}, None
    for m in ["base", *METHODS]:
        rows, ids = [], []
        for root in ("results", "results-heldout"):
            d = Path(root) / "r1-1.5b" / m / "none"
            free, forced = right(d / "scored.jsonl"), right(d / "scored_budget_4096.jsonl")
            assert free.keys() == forced.keys()
            rows += [(free[i], forced[i]) for i in sorted(free)]
            ids += [(root, i) for i in sorted(free)]
        assert order in (None, ids), f"{m} answered other problems than base"
        cols[m], order = np.array(rows, float), ids
    return cols


def share(cols: dict[str, np.ndarray], m: str, w: np.ndarray) -> np.ndarray:
    lost = w @ (cols["base"] - cols[m])
    return 100 * (1 - lost[:, 1] / lost[:, 0])


def resamples(n: int, iters: int = 10000) -> np.ndarray:
    rng = np.random.default_rng(0)
    return np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(iters)]) / n


def main() -> None:
    cols = load_cols()
    n = len(cols["base"])
    w = resamples(n)
    one = np.full((1, n), 1 / n)
    ci = lambda x: "({:.0f} to {:.0f})".format(*np.percentile(x, [2.5, 97.5]))  # noqa: E731
    print(f"{n} problems\n\n| Method | Right, free | Right, forced@4k | Can't-stop share of the loss (95% CI) |\n|---|---|---|---|")
    print("| base | {:.1f} | {:.1f} | |".format(*(100 * cols["base"].mean(0))))
    for m in METHODS:
        f, b = 100 * cols[m].mean(0)
        print(f"| {m} | {f:.1f} | {b:.1f} | {share(cols, m, one)[0]:.0f}% {ci(share(cols, m, w))} |")
    pairs = list(itertools.combinations(METHODS, 2))
    print("\n| Pair | Difference in share, points (95% CI) | Interval corrected for six pairs |\n|---|---|---|")
    for a, b in pairs:
        d = share(cols, a, w) - share(cols, b, w)
        q = 2.5 / len(pairs)
        lo, hi = np.percentile(d, [q, 100 - q])
        print(f"| {a} minus {b} | {share(cols, a, one)[0] - share(cols, b, one)[0]:+.0f} {ci(d)} | {lo:.0f} to {hi:.0f} |")

    print("\n| Pair | Right, free: difference (95% CI) | Right, forced@4k: difference (95% CI) |\n|---|---|---|")
    for a, b in pairs:
        cells = []
        for k in (0, 1):
            d = cols[a][:, k] - cols[b][:, k]
            lo, hi = 100 * np.percentile(w @ d, [2.5, 97.5])
            cells.append(f"{100 * d.mean():+.1f} ({lo:+.1f} to {hi:+.1f})")
        print(f"| {a} minus {b} | {cells[0]} | {cells[1]} |")


if __name__ == "__main__":
    main()

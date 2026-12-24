"""How much of a compressed model's lost accuracy is "can't stop", and how much is real damage?

    python scripts/recovery.py [--root results] [--budget 4096] [--math500]

On the problems that all four runs share (full size and compressed, each free and forced):
  lost free     full size minus compressed, both running freely
  lost forced   the same gap when both are cut at the budget and made to answer
  can't stop    1 - lost forced / lost free: the part of the loss that goes away once stopping is taken
                out of the model's hands. Full size is forced too, because forcing helps it a little as well.
95% intervals are a paired bootstrap over problems. The share is printed only if the free loss is clearly
above zero (its interval stays above 2 points), since a ratio over a tiny loss means nothing.
"""
from __future__ import annotations

import argparse
import random
from pathlib import Path

from ledger_table import load


def right(path: Path, math500: bool = False) -> dict[str, int]:
    rows = load(path) if path.exists() else {}
    return {k: int(r["correct"]) for k, r in rows.items() if not math500 or r["source"] == "math500"}


def recovery(rows: list[tuple[int, int, int, int]], iters: int = 4000, seed: int = 0) -> dict:
    """``rows``: per problem (base free, base forced, compressed free, compressed forced), each 0 or 1."""
    rng, n = random.Random(seed), len(rows)

    def stats(rs: list) -> tuple[float, float, float]:
        bf, bb, cf, cb = (sum(c) / n for c in zip(*rs))
        free, forced = bf - cf, bb - cb
        return free, forced, 1 - forced / free if free > 0 else float("nan")

    boot = [stats(rng.choices(rows, k=n)) for _ in range(iters)]

    def ci(i: int) -> tuple[float, float]:
        xs = sorted(b[i] for b in boot if b[i] == b[i])
        return (xs[int(0.025 * len(xs))], xs[int(0.975 * len(xs)) - 1]) if xs else (float("nan"),) * 2

    m = stats(rows)
    return {"n": n, "free": (m[0], *ci(0)), "forced": (m[1], *ci(1)), "share": (m[2], *ci(2))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="results")
    ap.add_argument("--budget", type=int, default=4096)
    ap.add_argument("--math500", action="store_true", help="MATH-500 problems only (to compare with results-heldout)")
    a = ap.parse_args()
    print("| model | setting | n | lost free, pts | lost forced, pts | can't-stop share of the loss |\n|---|---|---|---|---|---|")
    for mdir in sorted(p for p in Path(a.root).glob("*") if (p / "base" / "none" / "scored.jsonl").exists()):
        def runs(setting: str) -> tuple[dict, dict]:
            d = mdir / setting / "none"  # noqa: B023
            return right(d / "scored.jsonl", a.math500), right(d / f"scored_budget_{a.budget}.jsonl", a.math500)

        base = runs("base")
        for s in sorted(p.name for p in mdir.iterdir() if p.is_dir() and p.name != "base"):
            comp = runs(s)
            ids = sorted(base[0].keys() & base[1].keys() & comp[0].keys() & comp[1].keys())
            if not ids:
                continue
            r = recovery([(base[0][i], base[1][i], comp[0][i], comp[1][i]) for i in ids])
            pts = ["{:.1f} ({:.1f} to {:.1f})".format(*(100 * x for x in r[k])) for k in ("free", "forced")]
            share = "{:.0f}% ({:.0f} to {:.0f})".format(*(100 * x for x in r["share"])) if r["free"][1] > 0.02 else "loss too small"
            print(f"| {mdir.name} | {s} | {r['n']} | {pts[0]} | {pts[1]} | {share} |")


if __name__ == "__main__":
    main()

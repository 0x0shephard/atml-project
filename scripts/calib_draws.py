"""T19: does the AWQ W3 result hold when the calibration text is drawn again?

    python scripts/calib_draws.py [--root results] [--budget 4096] [--math500]

Written 2026-12-24, before any of the new runs, so the questions and rules below were fixed first.
On the problems every finished run shares with full size (free and forced at the budget):

1. Each run: accuracy running freely, share cut off, accuracy when forced, and the can't-stop share of the loss
   (1 - forced gap / free gap, both against full size; see recovery.py).
2. Same text, other draws (61 blocks each): does "AWQ W3 with general text mostly can't stop" depend on the draw?
   HOLDS if the can't-stop share is above 50% in all three Pile draws; MIXED if in one or two; FAILS if in none.
3. Which text: mean of the own-reasoning draws minus mean of the Pile draws, free and forced. The claim "the text
   changes stopping much more than knowledge" HOLDS if the free difference is above zero (its interval excludes 0)
   and the forced difference is less than half of it.
4. How much text: 128 against 61 blocks, for each text. Our first comparison mixed text and amount.

Intervals in 3 resample problems AND draws (three draws are few, so read them as rough); in 4, problems only.
"""
from __future__ import annotations

import argparse
import random
from pathlib import Path

from ledger_table import load
from recovery import recovery

PILE = ["awq-w3-g128", "awq-w3-pile-d1", "awq-w3-pile-d2"]
OWN = ["awq-w3-own61-d0", "awq-w3-own61-d1", "awq-w3-own61-d2"]
AMOUNT = [("general text", "awq-w3-pile-128", "awq-w3-g128"), ("own reasoning", "awq-w3-g128-ind", "awq-w3-own61-d0")]

Runs = dict[str, dict[str, tuple[int, int]]]  # setting -> problem -> (right free, right forced)


def text_gap(runs: Runs, ids: list[str], pile: list[str], own: list[str], iters: int = 4000, seed: int = 0) -> list[tuple]:
    """[(own - pile, low, high)] for free and for forced answers, resampling problems and draws."""
    rng = random.Random(seed)

    def gap(ps: list[str], os_: list[str], xs: list[str], k: int) -> float:
        m = [sum(runs[s][i][k] for s in ss for i in xs) / (len(ss) * len(xs)) for ss in (os_, ps)]
        return m[0] - m[1]

    draws = [(rng.choices(pile, k=len(pile)), rng.choices(own, k=len(own)), rng.choices(ids, k=len(ids))) for _ in range(iters)]
    out = []
    for k in (0, 1):
        b = sorted(gap(p, o, x, k) for p, o, x in draws)
        out.append((gap(pile, own, ids, k), b[int(0.025 * iters)], b[int(0.975 * iters) - 1]))
    return out


def verdict_draws(shares: list[float]) -> str:
    k = sum(s > 0.5 for s in shares)
    return "HOLDS" if k == len(shares) else "FAILS" if k == 0 else "MIXED"


def verdict_text(free: tuple, forced: tuple) -> str:
    return "HOLDS" if free[1] > 0 and forced[0] < free[0] / 2 else "DOES NOT HOLD"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="results")
    ap.add_argument("--budget", type=int, default=4096)
    ap.add_argument("--math500", action="store_true")
    a = ap.parse_args()
    d = Path(a.root) / "r1-1.5b"
    runs: Runs = {}
    cut: dict[str, dict[str, int]] = {}
    for s in ["base", *PILE, *OWN, "awq-w3-pile-128", "awq-w3-g128-ind"]:
        ps = [d / s / "none" / f for f in ("scored.jsonl", f"scored_budget_{a.budget}.jsonl")]
        free, forced = (load(p) if p.exists() else {} for p in ps)
        ids = [i for i in free.keys() & forced.keys() if not a.math500 or free[i]["source"] == "math500"]
        if ids:
            runs[s] = {i: (int(free[i]["correct"]), int(forced[i]["correct"])) for i in ids}
            cut[s] = {i: int(free[i].get("no_answer") or free[i].get("cat") == "no_answer") for i in ids}
        else:
            print(f"(not finished: {s})")
    ids = sorted(set.intersection(*(set(r) for r in runs.values())))
    print(f"\n{len(ids)} shared problems\n\n| run | right, free | right, forced | can't-stop share of the loss |\n|---|---|---|---|")
    share = {}
    for s, r in runs.items():
        acc = [100 * sum(r[i][k] for i in ids) / len(ids) for k in (0, 1)]
        txt = "–"
        if s != "base":
            q = recovery([(*runs["base"][i], *r[i]) for i in ids])
            share[s] = q["share"][0]
            txt = "{:.0f}% ({:.0f} to {:.0f})".format(*(100 * x for x in q["share"]))
        print(f"| {s} | {acc[0]:.1f} | {acc[1]:.1f} | {txt} |")
    pile, own = [s for s in PILE if s in runs], [s for s in OWN if s in runs]
    if len(pile) > 1:
        print(f"\n2. General text, {len(pile)} draws: {verdict_draws([share[s] for s in pile])}")
    if len(pile) > 1 and len(own) > 1:
        free, forced = text_gap(runs, ids, pile, own)
        print("3. Own reasoning minus general text: free {:+.1f} ({:+.1f} to {:+.1f}), ".format(*(100 * x for x in free))
              + "forced {:+.1f} ({:+.1f} to {:+.1f}): ".format(*(100 * x for x in forced)) + verdict_text(free, forced))
    for label, big, small in AMOUNT:
        if big in runs and small in runs:
            free, forced = text_gap(runs, ids, [small], [big])
            print(f"4. {label}, 128 minus 61 blocks: " + "free {:+.1f} ({:+.1f} to {:+.1f}), ".format(*(100 * x for x in free))
                  + "forced {:+.1f} ({:+.1f} to {:+.1f})".format(*(100 * x for x in forced)))


if __name__ == "__main__":
    main()

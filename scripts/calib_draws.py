"""T19 and T21: does the AWQ W3 result hold when the calibration text is drawn again, and with Lotfi's amount of it?

    python scripts/calib_draws.py [--root results] [--budget 4096] [--math500] [--long results-32k-ext]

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

T21, written 2026-12-25 before its runs (one draw at 128 blocks, awq-w3-pile-128, was already known from T19):

5. General text at 128 blocks, the amount Lotfi et al. report, three draws. The same rule as in 2.
6. 128 against 61 blocks of general text, three draws of each. "More text breaks the model less" HOLDS if the free
   difference is above zero (its interval excludes 0).
7. At the 32k limit on MATH-500, against Lotfi's 47.0% right (235 of 500) and 52% had-it share (139 of 265 errors):
   our mean over the 128-block draws minus theirs, with the sampling error of both. MATCHES if the interval
   includes 0, otherwise DIFFERS. A match with few draws means "not told apart", not "equal".

T23, written 2026-12-26 before its runs. Everything above used our own, simpler AWQ; the awq-w3-lib-* runs use the
AutoAWQ library's exact recipe (compress/awq_ref.py), on 128 documents of general text per draw:

8. Does "AWQ W3 with general text mostly can't stop" hold for the library's AWQ? The same rule as in 2.
9. Library's version minus ours (61 blocks), free and forced, three draws of each. LESS DAMAGED if the free interval
   is above zero, MORE DAMAGED if below, otherwise NO CLEAR DIFFERENCE.
10. The library's version at 32k against Lotfi et al.: the same rule as in 7.
"""
from __future__ import annotations

import argparse
import random
from pathlib import Path

from ledger_table import load
from recovery import recovery

PILE = ["awq-w3-g128", "awq-w3-pile-d1", "awq-w3-pile-d2"]
OWN = ["awq-w3-own61-d0", "awq-w3-own61-d1", "awq-w3-own61-d2"]
PILE128 = ["awq-w3-pile-128", "awq-w3-pile-128-d1", "awq-w3-pile-128-d2"]
LIB = ["awq-w3-lib-d0", "awq-w3-lib-d1", "awq-w3-lib-d2"]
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


def against_lotfi(runs: dict[str, dict[str, tuple[int, int]]], iters: int = 4000, seed: int = 0) -> dict[str, tuple]:
    """Ours (setting -> problem -> (right, had-it)) minus Lotfi's 235/500 right and 139/265 had-it errors:
    {"right": (diff, low, high), "had-it": ...}, resampling draws and problems and their problems too."""
    rng = random.Random(seed)
    ids = sorted(set.intersection(*(set(r) for r in runs.values())))

    def stats(ss: list[str], xs: list[str]) -> tuple[float, float]:
        rows = [runs[s][i] for s in ss for i in xs]
        wrong = [h for ok, h in rows if not ok]
        return 1 - len(wrong) / len(rows), sum(wrong) / max(1, len(wrong))

    def share(p: float, n: int) -> float:
        return sum(rng.random() < p for _ in range(n)) / n

    ours, theirs = stats(list(runs), ids), (235 / 500, 139 / 265)
    boot = []
    for _ in range(iters):
        x = stats(rng.choices(list(runs), k=len(runs)), rng.choices(ids, k=len(ids)))
        boot.append((x[0] - share(theirs[0], 500), x[1] - share(theirs[1], 265)))
    out = {}
    for k, name in enumerate(("right", "had-it")):
        b = sorted(x[k] for x in boot)
        out[name] = (ours[k] - theirs[k], b[int(0.025 * iters)], b[int(0.975 * iters) - 1])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="results")
    ap.add_argument("--budget", type=int, default=4096)
    ap.add_argument("--math500", action="store_true")
    ap.add_argument("--long", default="results-32k-ext", help="results folder of the 32k runs, for question 7")
    a = ap.parse_args()
    d = Path(a.root) / "r1-1.5b"
    runs: Runs = {}
    cut: dict[str, dict[str, int]] = {}
    for s in ["base", *PILE, *OWN, *PILE128, "awq-w3-g128-ind", *LIB]:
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
    big = [s for s in PILE128 if s in runs]
    if len(big) > 1:
        print(f"5. General text, 128 blocks, {len(big)} draws: {verdict_draws([share[s] for s in big])}")
        if len(pile) > 1:
            free, forced = text_gap(runs, ids, pile, big)
            print("6. General text, 128 minus 61 blocks, all draws: free {:+.1f} ({:+.1f} to {:+.1f}), ".format(*(100 * x for x in free))
                  + "forced {:+.1f} ({:+.1f} to {:+.1f}): ".format(*(100 * x for x in forced))
                  + ("HOLDS" if free[1] > 0 else "DOES NOT HOLD"))
    lib = [s for s in LIB if s in runs]
    if len(lib) > 1:
        print(f"8. Library's AWQ, general text, {len(lib)} draws: {verdict_draws([share[s] for s in lib])}")
        free, forced = text_gap(runs, ids, pile, lib)
        print("9. Library's AWQ minus ours: free {:+.1f} ({:+.1f} to {:+.1f}), ".format(*(100 * x for x in free))
              + "forced {:+.1f} ({:+.1f} to {:+.1f}): ".format(*(100 * x for x in forced))
              + ("LESS DAMAGED" if free[1] > 0 else "MORE DAMAGED" if free[2] < 0 else "NO CLEAR DIFFERENCE"))
    for q, label, names in ((7, "at 128 blocks", PILE128), (10, "of the library's AWQ", LIB)):
        against(a.long, q, label, names)


def against(root: str, q: int, label: str, names: list[str]) -> None:
    long = {}
    for s in names:
        p = Path(root) / "r1-1.5b" / s / "none" / "scored.jsonl"
        if p.exists():
            long[s] = {i: (int(r["correct"]), int(bool(r.get("had_correct_scan")))) for i, r in load(p).items()
                       if r["source"] == "math500"}
    if long:
        print(f"{q}. 32k limit, MATH-500, {len(long)} draw(s) {label}, against Lotfi et al.:")
        for name, (d, lo, hi) in against_lotfi(long).items():
            print(f"   {name}: {100 * d:+.1f} points ({100 * lo:+.1f} to {100 * hi:+.1f}): "
                  + ("MATCHES" if lo <= 0 <= hi else "DIFFERS"))


if __name__ == "__main__":
    main()

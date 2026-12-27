"""T28: is low rank's loss on R1-7B "can't stop" once low rank is strong enough to hurt? Reads the finished runs.

    python scripts/lowrank_7b.py --roots results-7b-lowrank/main results-7b-lowrank/fresh

Both problem sets (360 main, 300 fresh) are pooled, because 360 alone are too few: on R1-1.5B they leave asvd-r95 UNCLEAR.

The rules were fixed on 27 December 2026, before any run (docs/briefs/r1-7b-lowrank.md):
  1. A level can be tested if it has run on both problem sets, its free loss is clearly above 10 points (whole 95% interval) and it still gets at least 10% right.
  2. The main level is the MILDEST one that can be tested. It is picked on the free runs only, never on the forced answers.
  3. The can't-stop share of the main level (scripts/recovery.py, cut at 4,096): CAN'T STOP if its whole interval is above 50%,
     REAL DAMAGE if it is all below, else UNCLEAR. The other levels are reported, but don't decide.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from recovery import recovery, right

LEVELS = (95, 90, 85, 80)
MIN_LOSS, MIN_RIGHT = 0.10, 0.10


def state(r: dict, right_free: float, complete: bool = True) -> str:
    """What a level's free run allows: TESTABLE, TOO MILD or DESTROYED. A level without all problems never decides."""
    if not complete:
        return "FOR CONTEXT"
    if right_free < MIN_RIGHT:
        return "DESTROYED"
    return "TESTABLE" if r["free"][1] > MIN_LOSS else "TOO MILD"


def share_verdict(share: tuple[float, float, float]) -> str:
    return "CAN'T STOP" if share[1] > 0.5 else "REAL DAMAGE" if share[2] < 0.5 else "UNCLEAR"


def main_level(states: dict[int, str]) -> int | None:
    """The mildest testable level (the highest share of the rank kept)."""
    return max((k for k, s in states.items() if s == "TESTABLE"), default=None)


def next_step(states: dict[int, str]) -> str:
    """What to do when no level can be tested."""
    if "DESTROYED" in states.values():
        return "BREAKS IN ONE STEP: no level hurts clearly and still works. Stop and tell the lead."
    if 80 not in states:
        return "ALL TOO MILD: run again with --levels 90 85 80 (finished levels are kept)."
    return "ALL TOO MILD, even at 80%: stop and tell the lead."


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--roots", type=Path, nargs="+", default=[Path("results-7b-lowrank/main"), Path("results-7b-lowrank/fresh")])
    ap.add_argument("--model", default="r1-7b")
    ap.add_argument("--budget", type=int, default=4096)
    a = ap.parse_args()

    def runs(setting: str) -> tuple[dict, dict]:
        free, forced = {}, {}
        for root in a.roots:
            d = root / a.model / setting / "none"
            f, b = right(d / "scored.jsonl"), right(d / f"scored_budget_{a.budget}.jsonl")
            if free.keys() & f.keys():
                raise SystemExit("the problem sets overlap")
            free.update(f)
            forced.update(b)
        return free, forced

    base, states, shares = runs("base"), {}, {}
    if not base[0] or not base[1]:
        raise SystemExit(f"no scored free and forced runs of the full-size model under {a.roots}")
    print("| rank kept | n | right, free | right, forced | lost free, pts | lost forced, pts | can't-stop share | level is |\n" + "|---" * 8 + "|")
    for k in LEVELS:
        comp = runs(f"asvd-r{k}")
        ids = sorted(base[0].keys() & base[1].keys() & comp[0].keys() & comp[1].keys())
        if not ids:
            continue
        r = recovery([(base[0][i], base[1][i], comp[0][i], comp[1][i]) for i in ids])
        free, forced = (sum(c[i] for i in ids) / len(ids) for c in comp)
        states[k], shares[k] = state(r, free, len(ids) == len(base[0])), r["share"]
        pts = ["{:.1f} ({:.1f} to {:.1f})".format(*(100 * x for x in r[x])) for x in ("free", "forced")]
        share = "{:.0f}% ({:.0f} to {:.0f})".format(*(100 * x for x in r["share"])) if r["free"][1] > MIN_LOSS and free >= MIN_RIGHT else "–"
        print(f"| {k}% | {len(ids)} | {100 * free:.1f} | {100 * forced:.1f} | {pts[0]} | {pts[1]} | {share} | {states[k]} |")
    m = main_level(states)
    print("\n" + (f"Main level: {m}%. VERDICT: {share_verdict(shares[m])}" if m else next_step(states)))


if __name__ == "__main__":
    main()

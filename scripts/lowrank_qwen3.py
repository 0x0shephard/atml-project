"""T30: is low rank's loss recoverable in a second model family? Picks the level (step 1) and reads the verdict (step 2) for Qwen3-1.7B.

    python scripts/lowrank_qwen3.py pick       # after step 1: free runs on the first 120 problems, never the forced answers
    python scripts/lowrank_qwen3.py verdict    # after step 2: all 660 problems, free and forced

The rules were fixed on 28 December 2026, before any run (docs/briefs/qwen3-lowrank.md):
  1. Pick: the MILDEST level that loses at least 15 points against full size on the 120 problems and gets at least 10% right.
     Only levels with all 120 problems count: chains are saved as they end, so an unfinished run holds mostly the short ones.
  2. Verdict: as in T28 (scripts/lowrank_7b.py). The level must lose clearly more than 10 points on all 660 problems (whole 95% interval) and get at
     least 10% right. Then CAN'T STOP if the whole interval of the can't-stop share (cut at 4,096) is above 50%, REAL DAMAGE if it is all below, else UNCLEAR.
  3. If the picked level is too mild on 660 problems, the next stronger one that is not destroyed runs in full. No other levels.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from lowrank_7b import MIN_LOSS, MIN_RIGHT, main_level, share_verdict, state
from recovery import recovery, right

from crs import data

LEVELS = (90, 85, 80)
N_SCREEN, PICK_LOSS = 120, 0.15


def pick(seen: dict[int, tuple[float, float] | None]) -> str:
    """``seen``: level -> (points lost, share right) on the screen's problems, None if the level is not complete."""
    for k in LEVELS:  # mildest first
        if seen.get(k) is None:
            return f"WAIT: {k}% is not complete, and a milder level decides first."
        lost, ok = seen[k]
        if ok < MIN_RIGHT:
            return "BREAKS IN ONE STEP: no level hurts clearly and still works. Stop and ask."
        if lost >= PICK_LOSS:
            return f"PICKED: {k}%. Step 2: groups base-fresh r{k}-main r{k}-fresh"
    return "ALL TOO MILD, even at 80%: stop and ask."


def marks(roots: list[Path], setting: str, name: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for root in roots:  # saved under "<problem>__s0"; the screen looks problems up by id
        out.update({i.removesuffix("__s0"): v for i, v in right(root / "qwen3-1.7b" / setting / "none" / f"{name}.jsonl").items()})
    return out


def screen(main_root: Path) -> None:
    ids = {p["id"] for p in data.load(limit=N_SCREEN)}
    base, seen = marks([main_root], "base", "scored"), {}
    print(f"| rank kept | done of {N_SCREEN} | right | full size, same problems | lost, pts |\n" + "|---" * 5 + "|")
    for k in LEVELS:
        have = {i: v for i, v in marks([main_root], f"asvd-r{k}", "scored").items() if i in ids}
        seen[k] = None
        if len(have) < N_SCREEN:
            print(f"| {k}% | {len(have)} | – | – | – |")
            continue
        ok, full = sum(have.values()) / N_SCREEN, sum(base[i] for i in ids) / N_SCREEN
        seen[k] = (full - ok, ok)
        print(f"| {k}% | {N_SCREEN} | {100 * ok:.1f} | {100 * full:.1f} | {100 * (full - ok):.1f} |")
    print("\n" + pick(seen))


def verdict(roots: list[Path], budget: int) -> None:
    n = sum(len(data.load(p)) for p in (data.PROBLEMS_FILE, data.PROBLEMS_FILE.with_name("problems_math500_heldout.jsonl")))
    base = [marks(roots, "base", f) for f in ("scored", f"scored_budget_{budget}")]
    if any(len(b) != n for b in base):
        raise SystemExit(f"full size is not complete: {[len(b) for b in base]} of {n}")
    states, shares = {}, {}
    print("| rank kept | n | right, free | right, forced | lost free, pts | lost forced, pts | can't-stop share | level is |\n" + "|---" * 8 + "|")
    for k in LEVELS:
        comp = [marks(roots, f"asvd-r{k}", f) for f in ("scored", f"scored_budget_{budget}")]
        if any(len(c) != n for c in comp):  # screened only, or unfinished
            continue
        r = recovery([(base[0][i], base[1][i], comp[0][i], comp[1][i]) for i in sorted(base[0])])
        free, forced = (sum(c.values()) / n for c in comp)
        states[k], shares[k] = state(r, free), r["share"]
        pts = ["{:.1f} ({:.1f} to {:.1f})".format(*(100 * x for x in r[x])) for x in ("free", "forced")]
        share = "{:.0f}% ({:.0f} to {:.0f})".format(*(100 * x for x in r["share"])) if r["free"][1] > MIN_LOSS and free >= MIN_RIGHT else "–"
        print(f"| {k}% | {n} | {100 * free:.1f} | {100 * forced:.1f} | {pts[0]} | {pts[1]} | {share} | {states[k]} |")
    m = main_level(states)
    if m is None:
        print("\nNo level can be read yet." if not states else "\nTOO MILD OR DESTROYED: run the next stronger level that step 1 did not show as destroyed; if there is none, stop and ask.")
    else:
        print(f"\nMain level: {m}%. VERDICT: {share_verdict(shares[m])}" + ("" if budget == 4096 else f"  (cut at {budget}: reported, does not decide)"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["pick", "verdict"])
    ap.add_argument("--main", type=Path, default=Path("results"))
    ap.add_argument("--fresh", type=Path, default=Path("results-heldout"))
    ap.add_argument("--budget", type=int, default=4096)
    a = ap.parse_args()
    screen(a.main) if a.step == "pick" else verdict([a.main, a.fresh], a.budget)


if __name__ == "__main__":
    main()

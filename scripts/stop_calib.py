"""T22: does calibrating AWQ W3 on the moments where the model stops thinking make it stop better?

    python scripts/stop_calib.py [--root results] [--budget 4096] [--math500]

Written 2026-12-26, before any of its runs, so these questions and rules were fixed first. "Stop" and "mid" models
are calibrated on the same finished chains and the same amount of text; only the place in the chain differs.

1. Does it help? Free accuracy, mean of the stop draws minus mean of the mid draws. HELPS if the interval is above 0,
   HURTS if below, otherwise NO CLEAR DIFFERENCE.
2. Is the gain in stopping? Yes if 1 is HELPS and the forced difference is less than half the free one.
3. How much of what can be won is won: (stop free - mid free) / (mid forced - mid free). Forcing an answer is the
   simple fix that already exists, so the method is only worth proposing if this is large: at least half = STRONG.
4. Side check: mid minus own61 (T19), free. Those were calibrated on chains of the evaluation problems themselves; a
   clear difference would mean that this overlap mattered.

If 1 is NO CLEAR DIFFERENCE but its middle value is above +3 points, run the third draw (-d2) of both and use all three
draws, once. Any other extra run is exploratory. Intervals resample problems and draws; with two draws, read as rough.
The search for this idea in earlier work is in docs/RELATED_WORK.md.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from calib_draws import OWN, Runs, text_gap
from ledger_table import load

STOP = ["awq-w3-stop-d0", "awq-w3-stop-d1", "awq-w3-stop-d2"]
MID = ["awq-w3-mid-d0", "awq-w3-mid-d1", "awq-w3-mid-d2"]


def verdict(free: tuple, forced: tuple) -> tuple[str, bool]:
    """(answer to 1, answer to 2) from the (difference, low, high) of free and forced accuracy."""
    word = "HELPS" if free[1] > 0 else "HURTS" if free[2] < 0 else "NO CLEAR DIFFERENCE"
    return word, word == "HELPS" and forced[0] < free[0] / 2


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="results")
    ap.add_argument("--budget", type=int, default=4096)
    ap.add_argument("--math500", action="store_true")
    a = ap.parse_args()
    runs: Runs = {}
    cut: dict[str, dict[str, int]] = {}
    for s in ["base", "awq-w3-g128", *OWN, *MID, *STOP]:
        d = Path(a.root) / "r1-1.5b" / s / "none"
        ps = [d / "scored.jsonl", d / f"scored_budget_{a.budget}.jsonl"]
        if not all(p.exists() for p in ps):
            print(f"(not finished: {s})")
            continue
        free, forced = (load(p) for p in ps)
        ids = [i for i in free.keys() & forced.keys() if not a.math500 or free[i]["source"] == "math500"]
        runs[s] = {i: (int(free[i]["correct"]), int(forced[i]["correct"])) for i in ids}
        cut[s] = {i: int(bool(free[i]["truncated"])) for i in ids}
    ids = sorted(set.intersection(*(set(r) for r in runs.values())))
    print(f"\n{len(ids)} shared problems\n\n| run | right, free | cut off | right, forced |\n|---|---|---|---|")
    for s, r in runs.items():
        v = [100 * sum(x) / len(ids) for x in ((r[i][0] for i in ids), (cut[s][i] for i in ids), (r[i][1] for i in ids))]
        print(f"| {s} | {v[0]:.1f} | {v[1]:.1f} | {v[2]:.1f} |")
    # only draws that both have, so the two sides always use the same chains
    pairs = [(m, s) for m, s in zip(MID, STOP) if m in runs and s in runs]
    if not pairs:
        return
    mid, stop = [m for m, _ in pairs], [s for _, s in pairs]
    pts = lambda t: "{:+.1f} ({:+.1f} to {:+.1f})".format(*(100 * x for x in t))  # noqa: E731
    free, forced = text_gap(runs, ids, mid, stop)
    word, stopping = verdict(free, forced)
    print(f"\n1. Stop minus mid, {len(pairs)} draw(s), free: {pts(free)}: {word}")
    print(f"2. Stop minus mid, forced: {pts(forced)}: gain is in stopping: {'yes' if stopping else 'no'}")
    m = [sum(runs[s][i][k] for s in mid for i in ids) / (len(mid) * len(ids)) for k in (0, 1)]
    if m[1] > m[0]:
        won = free[0] / (m[1] - m[0])
        print(f"3. Share of the possible gain: {100 * won:.0f}%{' (STRONG)' if word == 'HELPS' and won >= 0.5 else ''}")
    own = [s for s in OWN if s in runs]
    if own:
        print(f"4. Mid minus own61 (overlapping problems), free: {pts(text_gap(runs, ids, own, mid)[0])}")


if __name__ == "__main__":
    main()

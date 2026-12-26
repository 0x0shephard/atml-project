"""T27, the swap test: is it the shrunk model, or the thinking it has already written, that keeps it from stopping?

Fixed on 26 Dec 2026, before any swapped chain existed. Job file: configs/r1-swap.yaml.

After 2,048 thinking tokens the full-size model (F) and a shrunk one (C) swap their half-finished thinking. Four cells on the
same problems (both models still thinking at the swap), written as writer -> model that continues:
    F->F and C->C   the saved runs          F->C and C->F   the new runs
Main measure: the chain finishes its thinking within 8,192 tokens in total. The gap F->F minus C->C splits exactly into
    model part = half of [(F->F - F->C) + (C->F - C->C)]     same text, other model continues
    text part  = half of [(F->F - C->F) + (F->C - C->C)]     same model continues, other text
Verdict per pair, from the 95% interval of the model part's share of the gap (paired bootstrap over problems):
    THE MODEL   the whole interval is above 50%: the shrunk model itself no longer stops, whoever wrote the text
    THE TEXT    the whole interval is below 50%: its thinking has gone wrong, and even the full-size model can't finish it
    BOTH        otherwise
No verdict if the gap itself isn't clearly above 5 points. The main pair is base and asvd-r95 at 2,048 tokens. rtn-w3 is the
contrast, the swap at 1,024 checks whether the moment matters, and AWQ waits for T23. Right answers get the same split, for information.

Added 27 Dec 2026, before T23's results were seen and before any AWQ swap existed: the library's AWQ W3 has three calibration draws
(awq-w3-lib-d0, -d1, -d2). Its verdict comes from the three draws pooled, by the same rule; the interval resamples problems, keeping
a problem's draws together. The verdicts per draw are only for information. All three must be complete.

    python scripts/swap_test.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

SOURCES = ("results", "results-heldout")
POOLED = ("awq-w3-lib-d0", "awq-w3-lib-d1", "awq-w3-lib-d2")


def split(ff: np.ndarray, fc: np.ndarray, cf: np.ndarray, cc: np.ndarray, iters: int = 10000, seed: int = 0,
          problem: list[str] | None = None) -> dict:
    """Per-problem outcomes (0/1) of the four cells -> gap, model part, text part and model share, each (value, low, high).
    With ``problem`` (the problem of each row), rows of the same problem are resampled together."""
    cells = np.stack([ff, fc, cf, cc], axis=1).astype(float)
    groups = np.unique(problem, return_inverse=True)[1] if problem is not None else np.arange(len(ff))
    n = groups.max() + 1
    size = np.bincount(groups, minlength=n).astype(float)
    total = np.stack([np.bincount(groups, weights=c, minlength=n) for c in cells.T], axis=1)
    rng = np.random.default_rng(seed)

    def parts(m: np.ndarray) -> np.ndarray:
        a, b, c, d = m.T
        gap, model = a - d, ((a - b) + (c - d)) / 2
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.stack([gap, model, gap - model, model / gap], axis=1)

    def draw() -> np.ndarray:
        i = rng.integers(0, n, n)
        return total[i].sum(0) / size[i].sum()

    boot = parts(np.stack([draw() for _ in range(iters)]))
    lo, hi = np.nanpercentile(boot, [2.5, 97.5], axis=0)
    at = parts(cells.mean(0)[None])[0]
    return {k: (100 * at[i], 100 * lo[i], 100 * hi[i]) for i, k in enumerate(("gap", "model", "text", "share"))}


def verdict(s: dict) -> str:
    if s["gap"][1] <= 5:
        return "NO VERDICT (gap too small)"
    return "THE MODEL" if s["share"][1] > 50 else "THE TEXT" if s["share"][2] < 50 else "BOTH"


def rows(path: Path) -> dict[str, dict]:
    return {r["problem_id"]: r for r in map(json.loads, open(path))} if path.exists() else {}


def saved(model: str, setting: str) -> dict[str, dict]:
    return {k: v for root in SOURCES for k, v in rows(Path(root) / model / setting / "none" / "scored.jsonl").items()}


def main() -> None:
    fmt = lambda x: "{:.1f} ({:.1f} to {:.1f})".format(*x)  # noqa: E731
    root, pool = Path("results-swap"), {}
    for d in sorted(root.glob("*/*/from-base-*")):
        model, comp, at = d.parts[-3], d.parts[-2], d.name.split("-")[-1]
        fc, cf = rows(d / "scored.jsonl"), rows(root / model / "base" / f"from-{comp}-{at}" / "scored.jsonl")
        ff, cc = saved(model, "base"), saved(model, comp)
        want = {k for k in ff.keys() & cc.keys() if min(ff[k]["n_think_tokens"], cc[k]["n_think_tokens"]) > int(at)}
        ids = sorted(want & fc.keys() & cf.keys())
        print(f"\n## {model}, base and {comp}, swap at {at} tokens: {len(ids)} of {len(want)} problems"
              + ("" if len(ids) == len(want) else " (INCOMPLETE, no verdict)"))
        if not ids:
            continue
        print("\n| Measure | F->F | F->C | C->F | C->C | Gap | Model part | Text part | Model share, % |\n|---|---|---|---|---|---|---|---|---|")
        for name, key in (("finishes thinking", "think_closed"), ("right answer", "correct")):
            c = [np.array([bool(x[i][key]) for i in ids]) for x in (ff, fc, cf, cc)]
            s = split(*c)
            print(f"| {name} | " + " | ".join(f"{100 * x.mean():.1f}" for x in c) + " | " + " | ".join(fmt(s[k]) for k in ("gap", "model", "text", "share")) + " |")
            if key == "think_closed":
                v = verdict(s)
        if len(ids) == len(want):
            print(f"\nVerdict: {v}")
            if comp in POOLED:
                pool[comp] = (ids, [np.array([bool(x[i]["think_closed"]) for i in ids]) for x in (ff, fc, cf, cc)])
    if set(pool) == set(POOLED):
        c = [np.concatenate([pool[s][1][j] for s in POOLED]) for j in range(4)]
        s = split(*c, problem=[i for x in POOLED for i in pool[x][0]])
        print(f"\n## The library's AWQ W3, three draws pooled: {len(c[0])} chains\n\nfinishes thinking: " + ", ".join(f"{100 * x.mean():.1f}" for x in c)
              + "; " + ", ".join(f"{k} {fmt(s[k])}" for k in ("gap", "model", "text", "share")) + f"\n\nVerdict: {verdict(s)}")


if __name__ == "__main__":
    main()

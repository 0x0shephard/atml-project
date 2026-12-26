"""Two offline checks on saved forced answers (part of T15). Fixed on 26 Dec 2026 before the results were seen.

1. Headroom: how much could ANY rule that picks the stopping point gain? For each chain, take the best of the five saved
   limits, knowing the right answer. No real rule can do that, and lucky guesses count too, so it is an upper bound.
2. "Ask twice": force an answer at each limit in turn and stop as soon as two in a row agree. A chain that
   finishes by itself first keeps its own answer; without agreement it is forced at 8,192. Every question costs 30
   tokens. Two versions (first question at 512 or at 1,024): the better one is chosen on the 300 fresh problems by
   the mean gap over four models, and tested once on the main 360.
   Gap = accuracy minus that of a fixed limit of the same average length (a line through the five limits).
   - BEATS A FIXED LIMIT: the pooled gap's 95% interval is above 0. Otherwise NO BETTER THAN A FIXED LIMIT.
   awq-w3-g128 is shown too but does not count for the verdict: it is our simpler AWQ (see T23).

    python scripts/ask_twice_offline.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from crs.extract.answers import is_equiv  # noqa: E402

MODELS = ["base", "asvd-r95", "wanda-50", "rtn-w3-g128"]
EXTRA = ["awq-w3-g128"]
LIMITS = [512, 1024, 2048, 4096, 8192]
ASK = 30


def ask_twice(recs: list[dict], first: int) -> tuple[bool, int, int]:
    """(right, tokens, index of the limit used) for one chain; recs are its results at LIMITS."""
    asked, before = 0, None
    for k in range(first, len(LIMITS)):
        r = recs[k]
        if not r["forced"]:  # finished by itself
            return bool(r["correct"]), r["n_tokens"] + ASK * asked, k
        asked += 1
        same = before is not None and bool(r["pred"]) and bool(before) and is_equiv(r["pred"], before)
        if same or k == len(LIMITS) - 1:
            return bool(r["correct"]), r["n_think_tokens"] + ASK * asked, k
        before = r["pred"]
    raise AssertionError


def load(run: Path) -> dict:
    lim = [{r["rid"]: r for r in map(json.loads, open(run / f"scored_budget_{b}.jsonl"))} for b in LIMITS]
    rids = sorted(lim[0])
    recs = [[d[i] for d in lim] for i in rids]
    free = {r["rid"]: r for r in map(json.loads, open(run / "scored.jsonl"))}
    return {"rids": rids, "recs": recs, "free": np.array([free[i]["correct"] for i in rids], float),
            "ok": np.array([[r["correct"] for r in c] for c in recs], float),
            "tok": np.array([[r["n_tokens"] + ASK * r["forced"] for r in c] for c in recs], float)}


def gaps(d: dict, ok: np.ndarray, tok: np.ndarray, w: np.ndarray) -> np.ndarray:
    x, y, a, t = w @ d["tok"], w @ d["ok"], w @ ok, w @ tok
    return 100 * np.array([a[i] - np.interp(t[i], x[i], y[i]) for i in range(len(a))])


def main() -> None:
    sets = {name: {m: load(Path(root) / "r1-1.5b" / m / "none") for m in MODELS + EXTRA}
            for name, root in (("fresh", "results-heldout"), ("main", "results"))}
    for s in sets.values():
        assert all(d["rids"] == s["base"]["rids"] for d in s.values())

    def boot(n: int) -> np.ndarray:
        rng = np.random.default_rng(0)
        return np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(4000)]) / n

    print("## 1. Headroom: the best stopping point per chain, knowing the answer (upper bound)\n")
    print("| Problems | Model | Free | Forced@4k | Best single limit | Perfect stop | Room above forced@4k | Right earlier, wrong at 8k |")
    print("|---|---|---|---|---|---|---|---|")
    for name, s in sets.items():
        for m, d in s.items():
            ok, best = d["ok"], d["ok"].max(1)
            lost = (ok[:, :-1].max(1) > ok[:, -1]).mean()
            diff = boot(len(best)) @ (best - ok[:, 3])
            lo, hi = 100 * np.percentile(diff, [2.5, 97.5])
            print(f"| {name} | {m} | {100 * d['free'].mean():.1f} | {100 * ok[:, 3].mean():.1f} | {100 * ok.mean(0).max():.1f} | {100 * best.mean():.1f} "
                  f"| {100 * (best - ok[:, 3]).mean():+.1f} ({lo:+.1f} to {hi:+.1f}) | {100 * lost:.1f}% |")

    print("\n## 2. Ask twice\n")
    run = {(name, m, f): [np.array(c, float) for c in zip(*(ask_twice(r, f) for r in d["recs"]))]
           for name, s in sets.items() for m, d in s.items() for f in (0, 1)}
    one = {n: np.full((1, len(s["base"]["rids"])), 1 / len(s["base"]["rids"])) for n, s in sets.items()}
    fresh = {f: float(np.mean([gaps(sets["fresh"][m], *run["fresh", m, f][:2], one["fresh"])[0] for m in MODELS])) for f in (0, 1)}
    f = max(fresh, key=fresh.get)
    print("Fresh problems, mean gap: " + ", ".join(f"first question at {LIMITS[k]}: {v:+.1f}" for k, v in fresh.items()) + f". Chosen: {LIMITS[f]}.\n")
    print("| Model | Right | Mean tokens | Fixed limit, same length | Gap (95% CI) | Forced@4k (tokens) | Minus forced@4k (95% CI) |\n|---|---|---|---|---|---|---|")
    pooled, point, w = [], [], boot(len(sets["main"]["base"]["rids"]))
    for m, d in sets["main"].items():
        ok, tok, _ = run["main", m, f]
        g, b = gaps(d, ok, tok, one["main"])[0], gaps(d, ok, tok, w)
        if m in MODELS:
            pooled.append(b)
            point.append(g)
        lo, hi = np.percentile(b, [2.5, 97.5])
        diff = 100 * np.percentile(w @ (ok - d["ok"][:, 3]), [2.5, 97.5])
        print(f"| {m} | {100 * ok.mean():.1f} | {tok.mean():.0f} | {100 * ok.mean() - g:.1f} | {g:+.1f} ({lo:+.1f} to {hi:+.1f}) "
              f"| {100 * d['ok'][:, 3].mean():.1f} ({d['tok'][:, 3].mean():.0f}) | {100 * (ok - d['ok'][:, 3]).mean():+.1f} ({diff[0]:+.1f} to {diff[1]:+.1f}) |")
    lo, hi = np.percentile(np.mean(pooled, axis=0), [2.5, 97.5])
    print(f"\nPooled gap (four models) {np.mean(point):+.1f} ({lo:+.1f} to {hi:+.1f}): "
          + ("BEATS A FIXED LIMIT" if lo > 0 else "NO BETTER THAN A FIXED LIMIT"))


if __name__ == "__main__":
    main()

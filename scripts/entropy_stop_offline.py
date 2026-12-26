"""T26: does the model's own certainty tell us when to stop, better than a fixed limit? Offline, on saved chains.

Rule: from 1,024 thinking tokens on, every 256 tokens, take the mean of the saved entropy over the last W
tokens, and stop when it is below (or, for the opposite rule, above) a threshold h. Then force an answer.
The grid, the choice and the test were fixed in docs/briefs/new-ideas.md before this script was written:

- h is a percentile of that windowed mean over base's 300 fresh chains; W, h and the direction are chosen
  on the 300 fresh problems by the mean gap over four models, and tested once on the main 360.
- Gap = accuracy minus that of a fixed limit of the same average length (a line through the forced answers
  at 1,024, 2,048, 4,096 and 8,192 tokens). BEATS A FIXED LIMIT if the pooled gap's 95% interval is above 0.
- A stop at t is scored with the forced answer at the largest saved limit not above t and costs t + 30
  tokens. A chain that finishes first keeps its own answer; one that never fires is forced at 8,192.

That scoring is hard on any rule: a stop at 4,000 pays for 4,000 tokens but gets the answer forced at 2,048.
"interpolated" is a side check without that handicap (the two neighbouring forced answers, weighted by
where t lies between them). It doesn't decide the verdict.

    python scripts/entropy_stop_offline.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from crs.record import load_arrays  # noqa: E402

MODELS = ["base", "asvd-r95", "wanda-50", "rtn-w3-g128"]
LIMITS = [1024, 2048, 4096, 8192]
WINDOWS = [256, 512, 1024]
BELOW, ABOVE = [5, 10, 20, 30, 50], [50, 70, 80, 90, 95]
START, EVERY, FORCE_TOKENS = 1024, 256, 30


def windowed(ent: np.ndarray, w: int) -> tuple[np.ndarray, np.ndarray]:
    """(check points, mean entropy over the last w tokens at each), for one chain's thinking tokens."""
    t = np.arange(START, len(ent), EVERY)  # t < length: a chain that has finished is never stopped
    c = np.concatenate([[0.0], np.cumsum(ent, dtype=np.float64)])
    return t, (c[t] - c[t - w]) / w


def stop_point(t: np.ndarray, m: np.ndarray, h: float, below: bool) -> int | None:
    hit = np.flatnonzero(m < h if below else m > h)
    return int(t[hit[0]]) if len(hit) else None


def score_stop(t: int | None, ok: np.ndarray, tok: np.ndarray, interpolated: bool = False) -> tuple[float, float]:
    """(right, tokens) of a chain stopped at t; ok and tok are its forced results at LIMITS."""
    if t is None:
        return float(ok[-1]), float(tok[-1])
    if interpolated:
        return float(np.interp(t, LIMITS, ok)), t + FORCE_TOKENS
    return float(ok[np.searchsorted(LIMITS, t, side="right") - 1]), t + FORCE_TOKENS


def load(run: Path) -> dict:
    recs = [json.loads(x) for x in open(run / "records.jsonl")]
    arr = load_arrays(run, recs, ("ent",))
    lim = [{r["rid"]: r for r in map(json.loads, open(run / f"scored_budget_{b}.jsonl"))} for b in LIMITS]
    rids = sorted(r["rid"] for r in recs)
    nt = {r["rid"]: r["n_think_tokens"] for r in recs}
    ok = np.array([[bool(d[i]["correct"]) for d in lim] for i in rids], float)
    tok = np.array([[d[i]["n_tokens"] + FORCE_TOKENS * (d[i]["finish_reason"] == "forced") for d in lim] for i in rids], float)
    win = {w: [windowed(np.nan_to_num(arr[i]["ent"][: nt[i]].astype(np.float64)), w) for i in rids] for w in WINDOWS}
    return {"rids": rids, "ok": ok, "tok": tok, "win": win}


def apply_rule(d: dict, rule: tuple, interpolated: bool = False) -> tuple[np.ndarray, np.ndarray, float]:
    w, h, below = rule
    stops = [stop_point(t, m, h, below) for t, m in d["win"][w]]
    s = np.array([score_stop(t, d["ok"][i], d["tok"][i], interpolated) for i, t in enumerate(stops)])
    return s[:, 0], s[:, 1], float(np.mean([t is not None for t in stops]))


def gap(d: dict, ok: np.ndarray, tok: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Rule minus fixed limit of the same average length, in points, for each row of problem weights."""
    x, y, a, t = weights @ d["tok"], weights @ d["ok"], weights @ ok, weights @ tok
    return 100 * np.array([a[i] - np.interp(t[i], x[i], y[i]) for i in range(len(a))])


def main() -> None:
    fresh = {m: load(Path("results-heldout/r1-1.5b") / m / "none") for m in MODELS}
    test = {m: load(Path("results/r1-1.5b") / m / "none") for m in MODELS}
    for part in (fresh, test):
        assert all(part[m]["rids"] == part["base"]["rids"] for m in MODELS), "problems differ between models"

    rules = {}
    for w in WINDOWS:
        allm = np.concatenate([m for _t, m in fresh["base"]["win"][w]])
        for below, ps in ((True, BELOW), (False, ABOVE)):
            for p in ps:
                rules[f"W={w}, {'below' if below else 'above'} p{p}"] = (w, float(np.percentile(allm, p)), below)

    n = len(test["base"]["rids"])
    rng = np.random.default_rng(0)
    boot = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(4000)]) / n
    one = np.full((1, n), 1 / n)
    for interp in (False, True):
        print(f"\n## {'Side check: interpolated scoring' if interp else 'Fixed scoring (decides the verdict)'}\n")
        choice = {}
        for name, rule in rules.items():
            g = []
            for d in fresh.values():
                ok, tok, _ = apply_rule(d, rule, interp)
                g.append(gap(d, ok, tok, np.full((1, len(ok)), 1 / len(ok)))[0])
            choice[name] = float(np.mean(g))
        order = sorted(choice, key=choice.get, reverse=True)
        print("Fresh problems, best 3 and worst of 30 rules (mean gap): "
              + "; ".join(f"{k} {choice[k]:+.1f}" for k in order[:3] + order[-1:]))
        best = order[0]
        print(f"Chosen: {best} (h = {rules[best][1]:.3f})\n")
        print("| Model | Stopped by the rule | Right | Mean tokens | Fixed limit, same length | Gap (95% CI) |\n|---|---|---|---|---|---|")
        pooled, point = [], []
        for m, d in test.items():
            ok, tok, fired = apply_rule(d, rules[best], interp)
            g, b = gap(d, ok, tok, one)[0], gap(d, ok, tok, boot)
            pooled.append(b)
            point.append(g)
            lo, hi = np.percentile(b, [2.5, 97.5])
            print(f"| {m} | {100 * fired:.0f}% | {100 * ok.mean():.1f} | {tok.mean():.0f} | {100 * ok.mean() - g:.1f} | {g:+.1f} ({lo:+.1f} to {hi:+.1f}) |")
        lo, hi = np.percentile(np.mean(pooled, axis=0), [2.5, 97.5])
        verdict = "BEATS A FIXED LIMIT" if lo > 0 else "NO BETTER THAN A FIXED LIMIT"
        print(f"\nPooled gap {np.mean(point):+.1f} ({lo:+.1f} to {hi:+.1f})" + ("" if interp else f": {verdict}"))


if __name__ == "__main__":
    main()

"""Score the AWQ detector check. Rules in README.md, fixed before any label existed.

    python3 data/validation/awq/score.py
"""
import json
import random
from collections import Counter
from pathlib import Path

D = Path(__file__).resolve().parent
B = 10000


def kappa(pairs):
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    pa, pb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(pa[k] * pb[k] for k in set(pa) | set(pb)) / n / n
    return po, (po - pe) / (1 - pe) if pe < 1 else 1.0


def wilson(k, n, z=1.96):
    p, d = k / n, 1 + z * z / n
    m, h = (p + z * z / 2 / n) / d, z * ((p * (1 - p) + z * z / 4 / n) / n) ** 0.5 / d
    return m - h, m + h


def corrected(c, flagged, near):
    """Had-it share of all wrong chains after removing false flags and adding missed ones."""
    f = c["flagged"] / c["wrong"] * sum(flagged) / len(flagged)
    return f + c["unflagged_with_gold"] / c["wrong"] * (sum(near) / len(near) if near else 0)


def pct(x):
    return f"{100 * x:.0f}%"


def main(d=D):
    items = {x["item"]: x for x in map(json.loads, open(d / "sample.jsonl"))}
    counts = json.load(open(d / "counts.json"))
    want = {(i, s) for i, x in items.items() for s in range(len(x["spans"]))}
    lab = {}
    for n in "AB":
        rows = json.load(open(d / f"labels_{n}.json"))
        lab[n] = {(x["item"], x["span"]): x["label"] for x in rows}
        if set(lab[n]) != want or len(rows) != len(want) or set(lab[n].values()) - {"YES", "NO"}:
            raise SystemExit(f"labels_{n}.json does not cover every span exactly once with YES or NO")
    po, k = kappa([(lab["A"][x], lab["B"][x]) for x in sorted(want)])
    print(f"the two labellers agree on {pct(po)} of {len(want)} spans, kappa {k:.2f}")
    yes = lambda i, first3: any(lab["A"][i, s] == lab["B"][i, s] == "YES"
                                for s, x in enumerate(items[i]["spans"]) if x["first3"] or not first3)
    got = {}
    for g, c in counts.items():
        if g == "base-32k":  # full size at 32k has 9 flagged chains, so it borrows the rates measured at 8k
            got[g] = got["base"]
            print(f"{g}: had-it share {pct(c['flagged'] / c['wrong'])} raw, {pct(corrected(c, *got[g]))} corrected")
            continue
        hit = [i for i, x in items.items() if x["group"] == g and x["set"] == "hit"]
        near = [i for i, x in items.items() if x["group"] == g and x["set"] == "recall"]
        old, new, miss = [yes(i, True) for i in hit], [yes(i, False) for i in hit], [yes(i, False) for i in near]
        got[g] = (new, miss)
        lo, hi = wilson(sum(new), len(new))
        print(f"{g}: flags that are real {sum(new)}/{len(new)} = {pct(sum(new) / len(new))} ({pct(lo)} to {pct(hi)}); "
              f"first three hits only {sum(old)}/{len(old)}; missed {sum(miss)}/{len(miss)} of unflagged chains with the value; "
              f"had-it share {pct(c['flagged'] / c['wrong'])} raw, {pct(corrected(c, new, miss))} corrected")
    both = got["awq"][0] + got["awq-lib-32k"][0]
    lo, hi = wilson(sum(both), len(both))
    print(f"AWQ together: {sum(both)}/{len(both)} = {pct(sum(both) / len(both))} ({pct(lo)} to {pct(hi)}) -> "
          + ("CLEARLY LOWER than 80%" if hi < 0.8 else "NOT CLEARLY LOWER than 80%"))
    rng = random.Random(0)
    re = lambda v: rng.choices(v, k=len(v))
    for g, ref in (("awq", "base"), ("awq-lib-32k", "base-32k")):
        diff = []
        for _ in range(B):
            s = []
            for h in (g, ref):  # resample the labelled chains and the counts they stand for
                c = counts[h]
                n = c["wrong"]
                kinds = Counter(rng.choices(("flagged", "unflagged_with_gold", "rest"), k=n, weights=(
                    c["flagged"], c["unflagged_with_gold"], n - c["flagged"] - c["unflagged_with_gold"])))
                s.append(corrected({"wrong": n, "flagged": kinds["flagged"], "unflagged_with_gold": kinds["unflagged_with_gold"]},
                                   re(got[h][0]), re(got[h][1])))
            diff.append(s[0] - s[1])
        diff.sort()
        d0 = corrected(counts[g], *got[g]) - corrected(counts[ref], *got[ref])
        lo, hi = diff[B // 40], diff[-B // 40]
        print(f"{g} minus {ref}, corrected: {100 * d0:+.0f} points ({100 * lo:+.0f} to {100 * hi:+.0f}) -> "
              + ("RISE HOLDS" if lo > 0 else "RISE NOT SHOWN"))


if __name__ == "__main__":
    main()

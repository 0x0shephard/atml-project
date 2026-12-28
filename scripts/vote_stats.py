"""How much do the numbers move between samples, and does a majority vote help? (T10)

    python scripts/vote_stats.py [--root results] [--model r1-1.5b] [--samples 4] [--budget 4096]

Reads <root>/<model>/<setting>/none-vote4. Only problems with every sample are used, so it also works on an
unfinished run. Intervals resample problems and, inside each problem, its samples. An unfinished run covers the first
problems of the file only, so compare it with the second table (base on the same problems), never with the full 360.
The last table swaps each of base's samples into recovery.py's share, against the saved one-sample compressed runs: how
much of the share is luck in the one full-size run.
"""
from __future__ import annotations

import argparse
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ledger_table import load  # noqa: E402

from crs.analysis.trends import majority_vote  # noqa: E402
from crs.extract.answers import is_equiv  # noqa: E402


def by_problem(path: Path, k: int) -> dict[str, list[dict]]:
    out: dict[str, dict[int, dict]] = defaultdict(dict)
    if path.exists():
        for r in load(path).values():
            out[r["problem_id"]][r["sample_idx"]] = r
    return {p: [s[i] for i in range(k)] for p, s in out.items() if all(i in s for i in range(k))}


def interval(xs: list[float]) -> tuple[float, float]:
    xs = sorted(x for x in xs if x == x)
    return (xs[int(0.025 * len(xs))], xs[max(0, int(0.975 * len(xs)) - 1)]) if xs else (float("nan"),) * 2


def share(rows: list[tuple[float, float, float, float]]) -> float:
    """rows: base free, base forced, compressed free, compressed forced"""
    bf, bb, cf, cb = (sum(c) / len(rows) for c in zip(*rows))
    return 1 - (bb - cb) / (bf - cf) if bf > cf else float("nan")


def boot_share(base: tuple[dict, dict], comp: tuple[dict, dict], ids: list[str], k: int,
               iters: int = 2000, seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    # free and forced of one sample come from the same chain, so they are drawn together
    b = {p: [(int(f["correct"]), int(g["correct"])) for f, g in zip(base[0][p], base[1][p])] for p in ids}
    c = {p: [(int(f["correct"]), int(g["correct"])) for f, g in zip(comp[0][p], comp[1][p])] for p in ids}
    out = []
    for _ in range(iters):
        rows = []
        for p in rng.choices(ids, k=len(ids)):
            bs, cs = rng.choices(b[p], k=k), rng.choices(c[p], k=k)
            rows.append(tuple(sum(x[j] for x in xs) / k for xs in (bs, cs) for j in (0, 1)))
        out.append(share(rows))
    return interval(out)


def boot_acc(runs: dict[str, list[dict]], k: int, iters: int = 2000, seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    ps = [[int(r["correct"]) for r in rs] for rs in runs.values()]
    return interval([sum(sum(rng.choices(p, k=k)) for p in rng.choices(ps, k=len(ps))) / (k * len(ps))
                     for _ in range(iters)])


def boot_mean(xs: list[float], iters: int = 4000, seed: int = 0) -> str:
    if not xs:
        return "–"
    rng = random.Random(seed)
    lo, hi = interval([sum(rng.choices(xs, k=len(xs))) / len(xs) for _ in range(iters)])
    return f"{100 * sum(xs) / len(xs):+.1f} ({100 * lo:.1f} to {100 * hi:.1f})"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="results")
    ap.add_argument("--model", default="r1-1.5b")
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--budget", type=int, default=4096)
    a = ap.parse_args()
    k = a.samples
    runs = {}
    for d in sorted(Path(a.root, a.model).glob(f"*/none-vote{k}")):
        free = by_problem(d / "scored.jsonl", k)
        if free:
            runs[d.parent.name] = (free, by_problem(d / f"scored_budget_{a.budget}.jsonl", k))
    if not runs:
        sys.exit("no scored vote runs found: pull and score them first")

    def pct(x: float) -> str:
        return "–" if x != x else f"{100 * x:.1f}"

    print("| setting | n | right %, each sample | spread, pts | mean % (95% CI) | majority vote % | "
          "had-it % of errors, each sample | mixed problems % |\n|---|---|---|---|---|---|---|---|")
    for s, (free, _) in runs.items():
        acc = [sum(rs[i]["correct"] for rs in free.values()) / len(free) for i in range(k)]
        had = []
        for i in range(k):
            wrong = [rs[i] for rs in free.values() if not rs[i]["correct"]]
            had.append(sum(bool(r["had_correct_scan"]) for r in wrong) / len(wrong) if wrong else float("nan"))
        vote = 0
        for rs in free.values():
            v = majority_vote([r["pred"] for r in rs])
            vote += v is not None and is_equiv(v, rs[0]["gold"])
        mixed = sum(0 < sum(r["correct"] for r in rs) < k for rs in free.values()) / len(free)
        lo, hi = boot_acc(free, k)
        print(f"| {s} | {len(free)} | {' / '.join(map(pct, acc))} | {100 * (max(acc) - min(acc)):.1f} | "
              f"{pct(sum(acc) / k)} ({pct(lo)} to {pct(hi)}) | {pct(vote / len(free))} | "
              f"{' / '.join(map(pct, had))} | {pct(mixed)} |")

    if "base" not in runs:
        print("\nno base run yet, so no can't-stop shares")
        return
    base = runs["base"]
    print("\n| setting | n | base on the same problems, mean % | lost, pts (95% CI) | vote minus mean, pts (95% CI) | "
          "vote minus one forced@4k, pts (95% CI) |\n|---|---|---|---|---|---|")
    for s, (free, forced) in runs.items():
        ids = sorted(free.keys() & base[0].keys())
        mean = {p: sum(int(r["correct"]) for r in free[p]) / k for p in ids}
        full = {p: sum(int(r["correct"]) for r in base[0][p]) / k for p in ids}
        voted = {}
        for p in ids:
            v = majority_vote([r["pred"] for r in free[p]])
            voted[p] = int(v is not None and is_equiv(v, free[p][0]["gold"]))
        one = {r["problem_id"]: int(r["correct"]) for r in
               load(Path(a.root, a.model, s, "none", f"scored_budget_{a.budget}.jsonl")).values()} \
            if Path(a.root, a.model, s, "none", f"scored_budget_{a.budget}.jsonl").exists() else {}
        cells = [boot_mean([full[p] - mean[p] for p in ids]), boot_mean([voted[p] - mean[p] for p in ids]),
                 boot_mean([voted[p] - one[p] for p in ids if p in one])]
        if s == "base":
            cells[0] = "–"
        print(f"| {s} | {len(ids)} | {pct(sum(full.values()) / len(ids))} | {' | '.join(cells)} |")
    print(f"\n| compressed run (one sample) | share with the saved base run | share with each of base's {k} samples | spread, pts |"
          "\n|---|---|---|---|")
    for d in sorted(Path(a.root, a.model).glob("*/none")):
        f, g = d / "scored.jsonl", d / f"scored_budget_{a.budget}.jsonl"
        if d.parent.name == "base" or not (f.exists() and g.exists()):
            continue
        cf, cg = ({r["problem_id"]: int(r["correct"]) for r in load(x).values()} for x in (f, g))
        old = [{r["problem_id"]: int(r["correct"]) for r in load(d.parents[1] / "base" / "none" / x.name).values()} for x in (f, g)]
        ids = sorted(cf.keys() & cg.keys() & base[0].keys() & base[1].keys() & old[0].keys() & old[1].keys())
        if len(ids) < 360 or sum(old[0][p] - cf[p] for p in ids) / len(ids) < 0.10:  # a ratio over a small loss means nothing
            continue
        each = [share([(int(base[0][p][i]["correct"]), int(base[1][p][i]["correct"]), cf[p], cg[p]) for p in ids]) for i in range(k)]
        print(f"| {d.parent.name} | {pct(share([(old[0][p], old[1][p], cf[p], cg[p]) for p in ids]))} | "
              f"{' / '.join(map(pct, each))} | {100 * (max(each) - min(each)):.1f} |")
    if not any(comp[1] for s, comp in runs.items() if s != "base"):
        print("\nno compressed run has forced answers for its samples yet, so no share from four samples on both sides")
        return
    print(f"\n| setting | n | can't-stop share %, each sample (forced at {a.budget}) | spread, pts | "
          "all samples % (95% CI) |\n|---|---|---|---|---|")
    for s, comp in runs.items():
        ids = sorted(base[0].keys() & base[1].keys() & comp[0].keys() & comp[1].keys())
        if s == "base" or not ids:
            continue
        rows = [[tuple(int(r[p][i]["correct"]) for r in (*base, *comp)) for p in ids] for i in range(k)]
        each = [share(r) for r in rows]
        lo, hi = boot_share(base, comp, ids, k)
        ok = [x for x in each if x == x]
        spread = 100 * (max(ok) - min(ok)) if ok else float("nan")
        note = "  <- over 15 points: tell the lead" if spread > 15 else ""
        print(f"| {s} | {len(ids)} | {' / '.join(map(pct, each))} | {spread:.1f}{note} | "
              f"{pct(share([x for r in rows for x in r]))} ({pct(lo)} to {pct(hi)}) |")


if __name__ == "__main__":
    main()

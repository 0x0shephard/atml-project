"""Lotfi et al.'s word penalty against "limit the thinking, then force an answer" (T13).

    python scripts/penalty_compare.py [--model r1-1.5b] [--math500]

For each setting: accuracy, mean output tokens, cut-off share and had-it share of each strategy, then
paired differences on shared problems (bootstrap 95% CI). "forced@4k" = the free chain cut at 4,096
tokens and made to answer (at most 512 more tokens, not counted here).
"""
from __future__ import annotations

import argparse
from pathlib import Path

from ledger_table import load, paired_ci

SETTINGS = ["base", "awq-w3-g128", "rtn-w3-g128", "wanda-50", "asvd-r95"]
FIXES = ["none", "pen-lotfi-l1", "pen-lotfi", "pen-lotfi-all", "pen-rand-a", "pen-rand-b"]


def by_problem(path: Path, keep) -> dict[str, dict]:  # noqa: ANN001
    return {r["problem_id"]: r for r in load(path).values() if keep(r)} if path.exists() else {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="r1-1.5b")
    ap.add_argument("--math500", action="store_true", help="MATH-500 problems only, as in Lotfi's error analysis")
    a = ap.parse_args()
    keep = (lambda r: "math" in r["source"].lower()) if a.math500 else (lambda r: True)
    print("| setting | strategy | n | right % | mean tokens | cut % | had-it % of errors |\n|---|---|---|---|---|---|---|")
    diffs = []
    for s in SETTINGS:
        runs, toks = {}, {}
        for f in FIXES:
            d = Path("results") / a.model / s / f
            free = by_problem(d / "scored.jsonl", keep)
            if not free:
                continue
            runs[f], toks[f] = free, {p: r["n_tokens"] for p, r in free.items()}
            for b in (4096, 8192):
                forced = by_problem(d / f"scored_budget_{b}.jsonl", keep)
                if forced:
                    k = f"{f} + forced@{b // 1024}k"
                    runs[k] = forced
                    toks[k] = {p: min(free[p]["n_tokens"], b) if r["forced"] else free[p]["n_tokens"] for p, r in forced.items()}
        for k, rs in runs.items():
            n = len(rs)
            wrong = [r for r in rs.values() if not r["correct"]]
            had = 100 * sum(bool(r.get("had_correct_scan")) for r in wrong) / max(len(wrong), 1)
            print(f"| {s} | {k} | {n} | {100 * (n - len(wrong)) / n:.1f} | {sum(toks[k].values()) / n:,.0f} | "
                  f"{100 * sum(r['outcome'] == 'truncated' for r in rs.values()) / n:.1f} | {had:.0f} ({len(wrong)}) |")
        ref = "none + forced@4k"
        pairs = [(f, "none") for f in FIXES[1:]] + [(f, ref) for f in FIXES[1:]] + \
                [(f"{f} + forced@4k", ref) for f in FIXES[1:]] + [("pen-lotfi-all", "pen-lotfi"), ("pen-lotfi-l1", "pen-lotfi"),
                 ("pen-lotfi-all", "pen-rand-a"), ("pen-lotfi-all", "pen-rand-b")]
        for x, y in pairs:
            if x in runs and y in runs:
                ps = sorted(runs[x].keys() & runs[y].keys())
                m, lo, hi = paired_ci([int(runs[x][p]["correct"]) - int(runs[y][p]["correct"]) for p in ps])
                tx, ty = (sum(toks[k][p] for p in ps) / len(ps) for k in (x, y))
                diffs.append(f"| {s} | {x} | {y} | {len(ps)} | {100 * m:+.1f} ({100 * lo:+.1f} to {100 * hi:+.1f}) | {tx:,.0f} vs {ty:,.0f} |")
    print("\n| setting | A | B | n | A − B, pts (95% CI) | mean tokens |\n|---|---|---|---|---|---|\n" + "\n".join(diffs))


if __name__ == "__main__":
    main()

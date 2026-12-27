"""Draw the AWQ detector check (27 Dec 2026). Rules: README.md in this folder, written before any label.

Groups: AWQ W3 (ours, 8k), the AutoAWQ library's W3 (three draws, 32k, MATH-500) and full size (8k).
Same span windows and first-three-hits rule as ../make_sample.py. Up to two boxed / "answer is" hits
beyond the first three are added, because a chain counts as real if any of its hits is.
"""
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
GROUPS = {"awq": (["results/r1-1.5b/awq-w3-g128"], 20, 10),
          "awq-lib-32k": ([f"results-32k-ext/r1-1.5b/awq-w3-lib-d{d}" for d in range(3)], 20, 10),
          "base": (["results/r1-1.5b/base"], 30, 10)}
BEFORE, AFTER = 500, 250


def win(t, a, b):
    return t[max(0, a - BEFORE):a].replace("\n", " "), t[a:b], t[b:b + AFTER].replace("\n", " ")


def rows(run):
    p = ROOT / run / "none"
    texts = {r["rid"]: r["think_text"] for r in map(json.loads, open(p / "records.jsonl"))}
    for r in map(json.loads, open(p / "scored.jsonl")):
        if not r["correct"]:
            yield run, r, texts[r["rid"]]


def gold_spots(r, t):
    return list(re.finditer(rf"(?<![\d.]){re.escape(r['gold'].strip())}(?![\d])", t))


def split(runs):
    """Wrong chains: flagged, unflagged with the gold value somewhere in the text, and the rest."""
    err = [x for run in runs for x in rows(run)]
    hit = [x for x in err if x[1]["had_correct_scan"]]
    near = [x for x in err if not x[1]["had_correct_scan"] and gold_spots(x[1], x[2])]
    return err, hit, near


def main():
    rng = random.Random(27)
    problems = {r["id"]: r["problem"] for r in map(json.loads, open(ROOT / "data/problems.jsonl"))}
    items, counts = [], {}
    for g, (runs, n_hit, n_near) in GROUPS.items():
        err, hit, near = split(runs)
        counts[g] = dict(wrong=len(err), flagged=len(hit), unflagged_with_gold=len(near))
        for run, r, t in rng.sample(hit, min(n_hit, len(hit))):
            h = r["correct_hits"]
            pick = h[:3] + [x for x in h[3:] if x["kind"] != "conclusion"][:2]
            items.append(dict(set="hit", group=g, run=run, rid=r["rid"], gold=r["gold"], spans=[
                dict(kind=x["kind"], first3=k < 3, ctx=win(t, x["char"], x["char"] + len(x["text"]))) for k, x in enumerate(pick)]))
        for run, r, t in rng.sample(near, min(n_near, len(near))):
            items.append(dict(set="recall", group=g, run=run, rid=r["rid"], gold=r["gold"], spans=[
                dict(kind="raw", first3=True, ctx=win(t, m.start(), m.end())) for m in gold_spots(r, t)[-3:]]))
    err, hit, near = split(["results-32k-ext/r1-1.5b/base"])  # counts only: too few wrong chains to sample
    counts["base-32k"] = dict(wrong=len(err), flagged=len(hit), unflagged_with_gold=len(near))
    rng.shuffle(items)
    for i, it in enumerate(items):
        it["item"], it["problem"] = i, problems[it["rid"].split("__")[0]]
    (OUT / "sample.jsonl").write_text("".join(json.dumps(x) + "\n" for x in items))
    (OUT / "counts.json").write_text(json.dumps(counts, indent=1) + "\n")
    half = len(items) // 2
    for part, grp in ((1, items[:half]), (2, items[half:])):
        (OUT / f"labeller_part{part}.md").write_text("\n\n---\n\n".join(
            f"## Item {it['item']}\n**Problem:** {it['problem'].strip()}\n**Reference answer:** {it['gold']}\n\n" + "\n\n".join(
                "**Span {}:** …{}<<<{}>>>{}…".format(j, *s["ctx"]) for j, s in enumerate(it["spans"])) for it in grp))
    print(counts, len(items), "chains", sum(len(x["spans"]) for x in items), "spans")


if __name__ == "__main__":
    main()

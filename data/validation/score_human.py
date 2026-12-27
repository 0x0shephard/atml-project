"""Score human labels (T11) against the Claude labellers and the detector.

    python3 data/validation/score_human.py human_check_lead.csv [second_person.csv]
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

D = Path(__file__).resolve().parent
LABEL = "your_label (YES/NO)"


def kappa(pairs):  # same formula as agreement.py, which runs its whole report on import
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    pa, pb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(pa[k] * pb[k] for k in set(pa) | set(pb)) / n / n
    return po, (po - pe) / (1 - pe) if pe < 1 else 1.0


def human(path):
    with open(path, newline="") as f:
        rows = {int(r["check_id"]): r[LABEL].strip().upper() for r in csv.DictReader(f)}
    bad = sorted(i for i, y in rows.items() if y not in ("YES", "NO"))
    if bad:
        raise SystemExit(f"{path}: {len(bad)} rows have no YES or NO yet: {bad}")
    return rows


def claude():
    lab = {}
    for name in "AB":
        for x in json.load(open(D / f"labels_{name}.json")):
            lab.setdefault((x["item"], x["span"]), set()).add(x["label"])
    return {k: (v.pop() if len(v) == 1 else "NO") for k, v in lab.items()}


def precision(h, ref, key, hits):
    """Human-based share of the detector's flagged spans that are real answers.

    The check has equal numbers of Claude-YES and Claude-NO rows, so a plain average would be wrong.
    Weight the human YES rate in each group by how common the group is among all flagged spans.
    """
    share = sum(ref[k] == "YES" for k in hits) / len(hits)
    rate = {}
    for y in ("YES", "NO"):
        g = [h[i] == "YES" for i, k in key.items() if ref[k] == y and k in hits]
        if not g:
            return share, None
        rate[y] = sum(g) / len(g)
    return share, share * rate["YES"] + (1 - share) * rate["NO"]


def main(paths):
    key = {x["check_id"]: (x["item"], x["span"]) for x in json.load(open(D / "human_check_key.json"))}
    ref = claude()
    items = [json.loads(l) for l in open(D / "sample.jsonl")]
    hits = {(it["item"], s) for it in items if it["set"] == "hit" for s in range(len(it["spans"]))}
    people = [human(p) for p in paths]
    for p, h in zip(paths, people):
        if set(h) != set(key):
            raise SystemExit(f"{p}: rows don't match the key")
        pairs = [(h[i], ref[key[i]]) for i in sorted(key)]
        po, k = kappa(pairs)
        c = Counter(pairs)
        print(f"{Path(p).name}: agrees with the Claude labellers on {sum(a == b for a, b in pairs)}/{len(pairs)}"
              f" = {po:.0%}, Cohen kappa {k:.2f}")
        print(f"  human YES, Claude NO: {c['YES', 'NO']}; human NO, Claude YES: {c['NO', 'YES']}")
        print("  rows that differ:", [i for i in sorted(key) if h[i] != ref[key[i]]])
        a, b = precision(h, ref, key, hits)
        print(f"  flagged spans that are real answers: {a:.0%} by Claude's labels"
              + (f", {b:.0%} by this person's (reweighted)" if b is not None else ""))
        print("  " + ("MORE THAN 15% DIFFER: the had-it numbers may need re-estimating" if po < 0.85
                      else "within the 15% limit set in the brief"))
    if len(people) == 2:
        po, k = kappa([(people[0][i], people[1][i]) for i in sorted(key)])
        print(f"the two people agree on {po:.0%}, Cohen kappa {k:.2f}")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    main(sys.argv[1:])

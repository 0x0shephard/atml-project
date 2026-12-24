"""Build the two placebo token lists for Lotfi et al.'s word penalty (T14).

    .venv/bin/python scripts/random_penalty_lists.py [--model r1-1.5b] [--seed 0]

For every token `pen-lotfi-all` penalises that occurs in the full-size model's chains, draw two
random word tokens from the 4 unused ones nearest in frequency, one for each list. They have the same
form (leading space or not, capital or not) when at least two such tokens are within 1.5x of its
frequency; the commonest line-start words ("Wait", "But") have no such partners, so theirs can be of
any form. So a placebo removes about as many tokens, but not hesitation words. Never drawn: any form of a word on Lotfi's list or on our
own hesitation list, and the words the answer is written with (they would block finishing).
"""
from __future__ import annotations

import argparse
import json
import math
import random
from collections import Counter
from pathlib import Path

from crs import config
from crs.decoding.penalties import expand_wordlist, read_wordlist
from crs.run import load_tokenizer
from crs.wordlists.mine import _chains

ANSWER_WORDS = {"final", "answer", "answers", "boxed", "box", "think", "conclusion"}
NEAREST = 4
MAX_RATIO = 1.5


def form(s: str) -> tuple[bool, bool]:
    return s.startswith(" "), s.strip()[0].isupper()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="r1-1.5b")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    tok = load_tokenizer(config.models()[a.model].tokenizer_path)
    freq: Counter = Counter()
    for ids, _ in _chains([Path("results") / a.model / "base" / "none"]):
        freq.update(ids.tolist())
    total = sum(freq.values())
    lotfi = read_wordlist("lotfi")
    target = expand_wordlist(lotfi, tok).token_ids
    banned = {w.lower() for w in lotfi + read_wordlist("handwritten")} | ANSWER_WORDS
    text = {t: tok.decode([t]) for t in freq}
    pool = [t for t, s in text.items() if len(s.strip()) >= 2 and s.strip().isalpha() and s.strip().isascii()
            and s in (s.strip(), " " + s.strip()) and s.strip().lower() not in banned
            and tok.encode(s, add_special_tokens=False) == [t]]
    rng = random.Random(a.seed)
    lists: dict[str, list[int]] = {"a": [], "b": []}
    used: set[int] = set()
    for t in sorted((t for t in target if freq[t]), key=lambda t: (-freq[t], t)):
        gap = lambda p: (abs(math.log(freq[p] / freq[t])), p)  # noqa: B023, E731
        near = sorted((p for p in pool if p not in used), key=gap)
        same = [p for p in near if form(text[p]) == form(text[t]) and gap(p)[0] <= math.log(MAX_RATIO)]
        near = (same if len(same) >= 2 else near)[:NEAREST]
        for k, p in zip(lists, rng.sample(near, 2)):
            lists[k].append(p)
            used.add(p)
    per_1k = lambda ids: 1000 * sum(freq[t] for t in ids) / total  # noqa: E731
    print(f"Lotfi, every form: {sum(freq[t] > 0 for t in target)} tokens seen, {per_1k(target):.1f} per 1,000")
    for s in ("awq-w3-g128", "rtn-w3-g128", "wanda-50", "asvd-r95"):
        c: Counter = Counter()
        for ids, _ in _chains([Path("results") / a.model / s / "none"]):
            c.update(ids.tolist())
        rate = lambda ids: 1000 * sum(c[t] for t in ids) / sum(c.values())  # noqa: B023, E731
        print(f"  in {s} chains: Lotfi {rate(target):.1f}, a {rate(lists['a']):.1f}, b {rate(lists['b']):.1f}")
    for k, ids in lists.items():
        out = config.WORDLIST_DIR / f"random_{k}_{a.model}.txt"
        out.write_text(f"# placebo {k} for pen-lotfi-all: exact tokens, by scripts/random_penalty_lists.py --seed {a.seed}\n"
                       + "".join(json.dumps(text[t]) + "\n" for t in ids))
        print(f"{out.name}: {len(ids)} tokens, {per_1k(ids):.1f} per 1,000:", [(text[t], freq[t]) for t in ids])


if __name__ == "__main__":
    main()

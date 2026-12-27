# Team plan: from workshop results to a NeurIPS-level paper

Rewritten 2026-12-24. Task IDs (T03…) match the task board in [LEDGER.md](../LEDGER.md), and the ledger is
where status lives. This file says **who does what, in what order, and why**. The full instructions are in
the briefs: [Member A](briefs/member-a.md), [Member B](briefs/member-b.md).

## The question everyone is working on

Compression makes reasoning models worse. How much of that is because they **can't stop**, and how much is
**real damage**? `scripts/recovery.py` measures it: make both the full-size and the compressed model answer
after 4,096 tokens, and see how much of the gap goes away. On R1-1.5B today:

| Compressed model | Accuracy lost | Part that is "can't stop" (95% CI) |
|---|---|---|
| Low rank (asvd-r95) | 18 points | **63%** (44 to 84) |
| 3-bit AWQ, Pile (as Lotfi) | 52 points | **65%** (56 to 72) |
| 3-bit plain rounding (RTN) | 24 points | 12% (−4 to 26) |
| 50% pruned (Wanda) | 15 points | 9% (−12 to 29) |

On 300 fresh problems (T18, 26 Dec) the shares are: AWQ W3 79% (71 to 87), low rank 83% (65 to 102), RTN W3 4% (−18 to 23),
pruning 45% (20 to 71). So the main claim holds, and pruning is in between rather than mostly real damage.

So the methods seem to break models in different ways. That is the paper's most interesting claim, and it
rests on **one small model, one set of problems and one sample per problem**. Each member removes part of that
weakness.

| A reviewer will ask | Answer | Owner |
|---|---|---|
| "Is this just a small model?" Lotfi go up to 32B | The same table at 7–8B | **Member A** |
| "Did you tune the 4k limit on these problems?" | The same table on 300 fresh problems (T18, **done**: the claim holds) | **Lead** (from B, 25 Dec) |
| "One sample per problem: is it noise?" | 4 samples on the key models (T10) | **Member B** |
| "Is your answer detector right?" | Human check (T11), then an LLM judge (T12) | **Member B** |
| "Your quantizer differs from Lotfi's" / "Do their words matter?" | AWQ and penalty runs (done or running) | Lead |

## Who does what

**Member A: does it hold on bigger models?** Mostly engineering, then a few long runs. Suits whoever is more
comfortable with code.
1. **T03:** make the pipeline run one model across both GPUs, and prove it with a 10-problem test.
2. **T04, first three:** R1-7B at full size, 3-bit AWQ and 3-bit RTN. **This decides the paper's scope.**
3. **T04, the rest:** low rank, 50% pruned, 4-bit AWQ.
4. **T05:** a second 8B model, three versions only.
5. **T06:** longer limit for two 7B versions.
6. **T28 (new, 27 December, do it first):** stronger low rank on R1-7B, because `asvd-r95` hardly hurts it. See `docs/briefs/r1-7b-lowrank.md`.
7. **T25 (do it early):** an idea for our own fix: shrink the layers that control stopping less. See `docs/briefs/new-ideas.md`.
   (T26 gave no gain and T24 is dropped.)

**Member B (nobody at the moment, so these tasks are open): can the numbers be trusted?** Careful checking and ready-made launches, almost no code.
1. **T11:** label 40 examples by hand, about 2 hours. No GPU, so it can start today.
2. **T07 + T08:** one launch that finishes the leftovers. Ready today.
3. **T18:** the main comparison on 300 fresh problems. **Done by the lead, 26 Dec: the main claim holds.**
4. **T10:** four samples per problem on three models. Ready.
5. **T09, T14, T12:** Qwen3 low rank and AWQ, two more penalty controls, then the judge.

**Lead:** why our AWQ W3 is worse than Lotfi's (T19 and T21 are done: not the amount of text; nor the AWQ code: T23 reran the library's exact recipe with the same outcome), our own method (T22: calibrate on the stopping moments; done, no clear gain in three draws), the choice of our fix (T15),
statistics (T16), and the paper: outline, figures and writing (T17).

**New, 26 December (lead): T27, the swap test.** It asks *why* a shrunk model can't stop: the model itself, or the thinking it has written.
**Done 27 December for low rank, RTN W3 and the library's AWQ W3: it is the model itself** (LEDGER.md, finding 2).

A and B never write the same folders, and neither waits for the other.

## Calendar

Kaggle gives each account 30 GPU-hours a week, resetting Saturday 05:00 PKT. Unused hours are lost.

| Week from | Member A | Member B | Lead |
|---|---|---|---|
| Now to Fri 25 Dec | T03 code | T11 labels; launch T07 + T08 (~8 h) | T14a, T09a (done); T19 and the rest of T14a (done); T18 (done) |
| Sat 26 Dec | T03 test, T04 first three | T10 (~18 h); T18 moved to the lead | T15, T17 outline |
| Sat 2 Jan | T04 rest | T09 (~5 h), T14 (~5 h), gaps | T16, figure 1 |
| Sat 9 Jan | T05 | T12 judge, appendix tables | Draft |
| Sat 16 Jan | T06, gaps | Reruns, gaps | Draft; settle the venue |

**Checkpoint after T04's first three** (target: Sat 2 Jan). Run `scripts/recovery.py`, then:
- **Same pattern at 7B** (AWQ mostly can't stop, RTN mostly real damage): the main claim stands. Go on.
- **Can't stop everywhere, or nowhere:** the split depends on model size, not only on the method. Still a
  paper, but the claim changes, so the lead decides before more 7B hours are spent.
- **3-bit barely hurts 7B:** there is no loss to explain. Move to a harsher version before the other settings.

## Working rules

- Own Kaggle account, own folders (listed in each brief), one session per notebook name.
- After every session: pull, score, update the ledger, commit results and ledger together.
- Update your ledger rows by Friday evening, so Saturday's launches can be planned from the ledger alone.
- Stuck for more than a day: write "blocked: …" in the ledger's Decisions and tell the lead.

## Setup (once)

```bash
git clone https://github.com/0x0shephard/atml-project && cd atml-project
uv venv --python 3.11 .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pytest -q
uv tool install kaggle --with six
```

Then sign in with `kaggle auth login`. The Kaggle account must be phone-verified, or it gets no GPU.
Using Claude Code or another agent? Open it in the repo and say: *"Read docs/briefs/member-a.md and start"*
(or `member-b.md`).

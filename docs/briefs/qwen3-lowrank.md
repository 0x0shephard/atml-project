# T30: is low rank's loss recoverable in a second model family? (Qwen3-1.7B)

Written 28 December 2026 by the lead, before any of these runs. **The rules below are fixed.**

## In plain words

In both R1 models, low rank mostly breaks one thing: the model can't stop thinking. If we cut its thinking and make it answer, about 70% of the
lost points come back. Both models are from one family, so a reviewer can say this is a quirk of R1. Qwen3-1.7B is another family. At the strength
we use at 1.5B (95% of the rank kept) it loses only 3.1 points (T09), so there is nothing to test. Here we shrink it harder until it really loses
points, then make it answer.

| What we may see | What it would mean |
|---|---|
| **Most of the loss comes back** | The paper's main claim about low rank holds in a second family. The biggest gain left for the paper |
| **Most of the loss stays** | In Qwen3 low rank does real damage. The claim is limited to the R1 models, and the paper must say so |
| **In between** | Unclear. We report it as unclear |
| It goes from fine to destroyed in one step | Nothing to test. The paper keeps saying "untested outside this family" |

## What runs (`configs/qwen3-lowrank.yaml`)

| Step | Runs | Estimate |
|---|---|---|
| 1. Find the level | 90%, 85% and 80% of the rank kept, the first 120 problems (balanced over the three sources, as for R1-1.5B), free runs only. Full size on the 300 fresh problems fills the free GPU | ~4.5 h |
| 2. Test it | The picked level on all 660 problems and full size on the fresh ones, free (8,192 tokens) and forced (4,096 and 8,192). Step 1's chains are kept | ~8 h, cap 10.5 |

One step for every level at once would take about 15 h, most of it on levels that don't decide. Everything is calibrated on Qwen3's own full-size
chains on the main problems, like its 95% run.

## Rules (`scripts/lowrank_qwen3.py` applies them)

1. **Pick** (after step 1, `pick`): the mildest level that loses at least 15 points against full size on the 120 problems and gets at least 10% right.
   Only the free runs exist at that point, so the pick can't be steered by the forced answers. Only a level with all 120 problems counts: chains are
   saved as they end, so an unfinished run holds mostly the short ones. If a milder level is unfinished, finish it first.
2. **Verdict** (after step 2, `verdict`), as in T28: the level must lose clearly more than 10 points on all 660 problems (whole 95% interval) and get at
   least 10% right. Then **CAN'T STOP** if the whole interval of the share at the 4,096 cut is above 50%, **REAL DAMAGE** if it is all below, else **UNCLEAR**.
3. If the picked level turns out too mild on 660 problems, the next stronger level that is not destroyed runs in full, once. No other levels, problems
   or attempts without asking the project lead.
4. Reported whatever they show, but not deciding: the 8,192 cut, the main and the fresh problems apart, and accuracy on problems both versions finished.

**Chance of a clear answer:** if Qwen3 behaves like R1-1.5B at 95% or R1-7B at 80%, 660 problems give CAN'T STOP in 93% and 95% of simulated repeats,
and step 1 keeps such a level in 93% and over 99%.

**Check before reading:** all runs complete, no non-finite values, and in the logs `calibration for asvd-...: baseline_chains` and no "falling back to
wikitext".

**What it can't show:** one more family is not all families; one attempt per problem; maths only; our simplified low rank (one rank for every layer);
nothing about AWQ. The level is picked on 120 of the 660 problems, which flatters its free loss a little, not the share.

**One setting changed for this:** at most 128 chains at once for Qwen3 instead of 256 (`configs/models.yaml`), because its low-rank run ran out of T4
memory at 256 (T09). Seeds are fixed per problem, so this changes speed and not sampling.

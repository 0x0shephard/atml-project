# Member B's results: T07, T08, T09 and T10 (28 December 2026)

What we ran, what came out, what it means for the paper, and what is still open. The short version is in
[LEDGER.md](../LEDGER.md), findings 2, 5, 8 and 9. Intervals are 95%, by resampling problems.

## In short

1. **Qwen3-1.7B breaks differently from R1-1.5B.** Pruning (50%) costs it 41 points, and most of that is real damage: only 30% (20 to 40) comes
   back when both models are forced to answer. This supports the claim that the method **and** the model decide what is lost.
2. **Low rank barely hurts Qwen3** at the strength we use (3.1 points, against 17.5 on R1-1.5B). So this run can't test whether low rank takes
   away stopping there.
3. **One attempt per problem is enough for average scores** (they move by about 3 points), but the can't-stop share moves more: up to 17 points
   for low rank. The verdicts for the four main methods don't change.
4. **The Hugging Face engine scores the same as vLLM** on R1-1.5B, so the KV-cache comparison is fair.

## What was run

| Task | Run folder | Problems | Forced answers | Status |
|---|---|---|---|---|
| T07 | `results/r1-1.5b/base-hf/none` | 360 (189 before) | all 5 limits | complete |
| T08 | `results/qwen3-1.7b/wanda-30/none` | 360 (273 before) | all 5 limits | complete |
| T08 | `results/qwen3-1.7b/wanda-50/none` | 360 | all 5 limits (new) | complete |
| T08 | `results/qwen3-1.7b/rtn-w4-g128/none` | 360 | all 5 limits (338 before) | complete |
| T09 | `results/qwen3-1.7b/asvd-r95/none` | 360 | all 5 limits | complete |
| T09 | `results/qwen3-1.7b/awq-*` | – | – | not run |
| T10 | `results/r1-1.5b/base/none-vote4` | 360 × 4 attempts | 4k and 8k | complete |
| T10 | `results/r1-1.5b/rtn-w3-g128/none-vote4` | 235 × 4 attempts | – | **unfinished** |
| T10 | `results/r1-1.5b/awq-w3-g128/none-vote4` | 295 × 4 attempts | – | **unfinished**, our simpler AWQ |

## T07: is the slower engine fair?

KV-cache runs need the Hugging Face engine, while everything else uses vLLM. `base-hf` is the full-size model on that engine.

| R1-1.5B, 360 problems | Right | Difference |
|---|---|---|
| Hugging Face against vLLM | 67.8% against 68.1% | −0.3 points (−4.2 to +3.9) |
| KV int4 against full size, both on Hugging Face | 67.2% against 67.8% | −0.6 points (−4.4 to +3.3) |

No engine gap, and no clear effect of KV int4.

## T08 and T09: Qwen3-1.7B

"Lost, forced" is the gap when both models are cut at 4,096 tokens and made to answer. The share is the part of the loss that goes away
(`scripts/recovery.py`).

| Setting | Right, free | Right, forced | Never finished | Lost, free | Lost, forced | Can't-stop share |
|---|---|---|---|---|---|---|
| full size | 67.8 | 73.3 | 27.5 | | | |
| low rank, 95% | 64.7 | 71.7 | 29.2 | 3.1 (0.0 to 6.4) | 1.7 (−1.4 to 4.7) | too small to split |
| pruned, 30% | 65.0 | 68.6 | 28.3 | 2.8 (−0.6 to 6.1) | 4.7 (1.7 to 8.1) | too small to split |
| 4-bit rounding | 52.5 | 63.6 | 45.0 | 15.3 (11.1 to 19.7) | 9.7 (6.1 to 13.6) | 36% (11 to 57) |
| pruned, 50% | 26.7 | 44.7 | 64.2 | 41.1 (35.6 to 46.4) | 28.6 (23.9 to 33.6) | **30%** (20 to 40) |

- **Pruning at 50% mostly does real damage.** The whole interval is below half, also at the 8k cut (24%, 14 to 34). On the 125 problems both
  versions finished, it gets 76.8% right against 95.2%.
- **"Never finished" would mislead here.** 64% of the pruned model's chains never finish, which looks like a stopping problem, yet forcing an answer
  recovers less than a third of the loss.
- **4-bit rounding** leans the same way, but its interval still includes half.
- **Low rank** at 95% is far milder here than on R1-1.5B. A fair test would need a stronger level, chosen the way T28 did at 7B.

## T10: how much does one attempt matter?

Every other number in the project uses one attempt per problem. Here each problem gets four.

| Setting | Problems | Right, each attempt | Mean | Full size, same problems | Had-it share of errors, each attempt |
|---|---|---|---|---|---|
| full size | 360 | 68.6 / 66.9 / 70.0 / 66.9 | 68.1 (63.8 to 72.3) | | 25 / 24 / 29 / 19 |
| 3-bit rounding | 235 | 51.5 / 51.9 / 52.3 / 49.4 | 51.3 (45.5 to 56.8) | 76.7 | 30 / 35 / 30 / 36 |
| 3-bit AWQ (simpler) | 295 | 20.7 / 18.0 / 20.3 / 18.6 | 19.4 (16.1 to 22.8) | 77.4 | 61 / 63 / 63 / 61 |

- **Averages are stable:** 3 points between the best and worst attempt.
- **The had-it share of the full-size model moves by 9 points,** so a single value like 26% carries real noise. AWQ's 61 to 63% is far outside it.

**The can't-stop share, with each of the four full-size attempts swapped in** (the compressed runs stay the same):

| Compressed run | With the saved full-size run | With each of the four attempts | Spread |
|---|---|---|---|
| low rank, 95% | 63% | 60 / 75 / 57 / 63 | **17 points** |
| 3-bit AWQ | 65% | 63 / 68 / 62 / 65 | 6 |
| 3-bit rounding | 12% | 10 / 17 / 11 / 9 | 9 |
| pruned, 50% | 9% | 7 / 18 / 8 / 4 | 14 |

The brief asked us to raise a flag above 15 points, and low rank is above it. AWQ and low rank stay above half in every column, and rounding and
pruning stay far below. **Suggestion:** quote low rank from all 660 problems, where it is much steadier.

**A majority vote of the four attempts** (chains without an answer don't vote):

| Setting | Gain over one attempt | Against one chain cut at 4k and forced |
|---|---|---|
| full size | +8.8 (6.7 to 11.0) | +6.7 (3.3 to 10.3) |
| 3-bit rounding | +11.3 (8.5 to 14.1) | +3.8 (−0.4 to 8.1) |
| 3-bit AWQ (simpler) | +22.6 (19.0 to 26.4) | **−19.7** (−25.4 to −14.2) |

Voting costs four times the tokens. For AWQ, forcing one chain to answer is far better and far cheaper, which fits "can't stop".

## Limits

- **T10 is unfinished.** RTN W3 covers all 200 MATH-500 and 35 GSM8K problems, AWQ W3 all MATH-500 and 95 GSM8K. Neither has AIME, the hardest part.
  Never compare them with 360-problem numbers.
- **The compressed attempts have no forced answers,** so the share is tested for luck on the full-size side only. Its real spread is larger.
- **Qwen3 low rank:** the log that would show which calibration text was used was not kept. The full-size chains it needs were in place.
- Forced answers at 4k use a limit first picked on these problems. T18 checked that choice for R1-1.5B, not for Qwen3.

## How it was run

- Kaggle, two T4 GPUs, code at commit `112cf43`, `vllm==0.11.0`, `float16`. T10 came from `configs/member-b-sprint.yaml`; T07 to T09 ran the same
  `crs.run gen` and `crs.run budget` commands from a notebook.
- T09 ran half the problems on each GPU (`--shard 0/2` and `1/2`) and at most 128 chains at once instead of 256, because 256 ran out of memory. Seeds
  are fixed per problem, so neither changes which random numbers a problem gets.
- **Checks:** every run has the right number of answers and no duplicates; every chain that was already in `main` is unchanged; no bad values were
  logged in the finished runs; the redone forced answers give the same marks as before on all 338 (Qwen3 W4) and 189 (`base-hf`) old problems.
- **Scoring:** the project's own scorer. As a test it reproduced six scored files already in `main` byte for byte.

## Still open

| What | Cost (guess) |
|---|---|
| T10: the other 125 problems of RTN W3, then its forced answers | 3 h on two T4s |
| T10: AWQ W3 with the library's recipe, if we want four attempts for it | about 7 h |
| T09: AWQ on Qwen3, with the library's recipe | about 4 h |
| Stronger low rank on Qwen3 (r90, r85), rules fixed first | about 7 h |
| T12 (judge) and T14 (penalty controls) | not started |

To redo the tables: `python scripts/recovery.py`, `python scripts/ledger_table.py --vs-base` and `python scripts/vote_stats.py`.

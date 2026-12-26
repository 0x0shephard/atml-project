# Three ideas for our own fix (T24, T25, T26)

Written 26 December 2026 by the lead, before any of the runs. **The pass/fail rules below are fixed.** If a rule turns out
to be unclear or impossible, ask the lead before looking at results.

| Task | Idea in one line | Who | GPU-h |
|---|---|---|---|
| **T25** | Shrink the layers that control stopping less than the others | **Member A** | ~8 |
| **T26** | Notice from the model's certainty that more thinking is not helping, and stop | **Done** by the lead, 26 Dec: no better than a fixed limit | 0 |
| **T24** | Make "I'm done thinking" slowly more likely the longer the model thinks | **Dropped**, 26 Dec, never run | – |

**Only T25 is left to do.** T26 is done and T24 is dropped.

Read `CLAUDE.md`, `LEDGER.md` and your own brief first; its hard rules (own folders, no credentials, explain each launch,
run the tests, commit with explicit paths) apply here too.

## What every idea has to beat

Some shrunk models mostly fail because they can't stop thinking. The simplest fix is known and strong: **cut the thinking at
4,096 tokens and force an answer** ("forced@4k"). On R1-1.5B, 360 problems:

| Model | Right, free | Right, forced@4k | Role in these tests |
|---|---|---|---|
| base (full size) | 68.1 | 70.3 | must not get worse |
| **asvd-r95** (low rank) | 50.6 | 63.9 | **main test model:** its loss is mostly "can't stop" (83% on fresh problems) |
| wanda-50 (pruned) | 53.1 | 56.7 | in between |
| rtn-w3-g128 (plain rounding) | 44.4 | 49.4 | real damage: a stopping fix should help little here |

**Don't use any `awq-*` setting** until the lead reports T23. Our AWQ code differed from the official library (LEDGER.md,
finding 3).

**Two sets of problems, two roles:**
- **Choosing** (strengths, thresholds, layers): only the 300 fresh problems, `data/problems_math500_heldout.jsonl`, results in
  `results-heldout/`.
- **Testing:** the main 360 problems, `results/`. Run the chosen version once. Never choose anything on these.

Intervals: 95%, paired by problem, 4,000 resamples (see `scripts/ledger_table.py`). "Free" is without a forced answer.

---

## T25: shrink the stopping layers less (Member A)

**Question.** Is the ability to stop stored in some layers more than in others? If so, leaving those layers alone would fix
the problem during shrinking, with nothing extra needed when the model runs. This fits our finding best.

**What exists.** RTAQ (arXiv 2611.37751) keeps the parts of mixture-of-experts models that are active near the end of thinking
at higher precision. We found no one doing it by layer in an ordinary model, or for low rank. Cite RTAQ, and search again
before claiming it is new.

**Code** (small, in `src/crs/compress/apply.py`): add `keep_layers: [..]` to a setting's `weight` block. Linears in those
decoder layers stay at full size and everything else is compressed as before. Calibration still uses the untouched full model.
Without `keep_layers` nothing may change. Add a test for both.

**Step 1: find the layers** (300 fresh problems, `results-heldout/`, with forced answers; ~5 h). R1-1.5B has 28 layers. Five
versions of asvd-r95, each leaving 7 layers at full size, so all are compressed equally much:

| Setting | Layers left at full size |
|---|---|
| `asvd-r95-keep-a` | 0–6 |
| `asvd-r95-keep-b` | 7–13 |
| `asvd-r95-keep-c` | 14–20 |
| `asvd-r95-keep-d` | 21–27 |
| `asvd-r95-keep-spread` | 1, 5, 9, 13, 17, 21, 25 (**the control**) |

The control matters: leaving any 7 layers alone helps a bit. A block only counts if it beats 7 layers spread evenly.
Copy `configs/heldout.yaml` for the job file; it already has the right problems, results folder and `forced: true`.

**Pick** the block with the highest free accuracy. If its lead over the control is not above 0 (interval), stop there: stopping
is **spread over the whole model**, which is also a result for the paper.

**Step 2: test it** (main 360, `results/`, with forced answers; ~2.5 h). The picked block and the control, once each.
- **HELPS:** block minus control, free, has an interval above 0.
- **IT IS ABOUT STOPPING:** it helps, and the forced@4k difference is less than half the free one.
- **STRONG:** it also reaches at least the 63.9% that plain asvd-r95 gets with forced@4k, without forcing.

If it helps, tell the lead. The next step would be the same block for the official AWQ, after T23.

**Your folders:** `results-heldout/r1-1.5b/asvd-r95-keep-*`, `results/r1-1.5b/asvd-r95-keep-*`.

---

## T26: notice when more thinking is not helping (done by the lead, 26 December)

**Result: NO BETTER THAN A FIXED LIMIT.** Pooled gap −0.7 points (−1.8 to +0.3), the same on base and the shrunk models. Table in
LEDGER.md, finding 6. The plan below is kept as it was fixed.

**Question.** Can the model's own certainty tell us when to stop, better than a fixed limit does?

**What exists.** Entropy-based early stopping is published for full-size models: EAT (2509.26522), EntroCut (2601.22617),
RPDI-EE (2603.14251). We found no one testing it on shrunk models. So the new part would be **whether these signals still work
after shrinking**, not the rule itself. A clear "no" is worth a paragraph too.

**Data.** Every run already saves the certainty at each token: `ent` (entropy; low = certain) and `lp` in `arrays/part-*.npz`,
keyed `<record_id>/ent`. Load them with `crs.record.load_arrays`. Forced answers exist at 512, 1,024, 2,048, 4,096 and 8,192 tokens
(`scored_budget_*.jsonl`).

**Rule to test.** From token 1,024 on, every 256 tokens, take the mean of `ent` over the last W tokens. Stop when it is below h.
W is 256, 512 or 1,024. h is one of the 5th, 10th, 20th, 30th or 50th percentiles of that mean over **base's** fresh chains.
Also try the opposite rule (stop when it is *above* the 50th, 70th, 80th, 90th or 95th percentile), because a confused model
may be uncertain rather than certain.

**Scoring a stop at token t.** We have no answer forced exactly at t, so use the forced answer at the largest budget that is
not above t, and count t + 30 tokens. `scripts/loop_stop_offline.py` already does this; copy its approach. A chain that ends
before the rule fires keeps its own answer. A chain that never fires is forced at 8,192.

**Fair comparison.** Stopping earlier always saves tokens, so compare at **equal length**: draw a line through the fixed limits
(average tokens against accuracy, 1,024 to 8,192) and compare the rule with the line at its own average length.

1. **Choose** one W, h and direction on the 300 fresh problems: the best mean gap to that line over base, asvd-r95, wanda-50 and
   rtn-w3-g128 together.
2. **Test** it once on the main 360, the same four models pooled.
   - **BEATS A FIXED LIMIT:** the gap has an interval above 0.
   - Otherwise: **NO BETTER THAN A FIXED LIMIT.** Our two earlier rules ended there (LEDGER.md, finding 6).
3. Also report the gap for each model. Does the signal work on base but fail on the shrunk ones?

**Deliver:** `scripts/entropy_stop_offline.py` with a test, and the table in the ledger. No new result folders.

---

## T24: push the model to finish (dropped, 26 December: don't run it)

**Note, 26 December:** even a perfect choice of stopping point adds only 4–5 points to forced@4k on the main 360 (LEDGER.md, finding 6).
So T24 could be "as good, cheaper" at best, and the lead dropped it. The plan is kept for the record.

**Question.** Instead of cutting the model off, can we make it want to finish? A cut can land in the middle of a step; a push lets
the model choose a good moment.

**What exists.** ThinkBrake (2510.00546) adds a **constant** bonus to `</think>` at sentence ends, on full-size models only.
A pruning paper (2610.19934) steers the model's inner state instead. We found no bonus that **grows** with length, and none
tested on shrunk models. So the constant bonus is the comparison to beat.

**Code.** A new fix type `end_bonus` in `configs/fixes.yaml`. The nearest example is `entropy_adaptive`: follow it from
`decode_spec` in `src/crs/run.py` to `src/crs/decoding/penalties.py`, `vllm_lp.py` and `backends/vllm_backend.py`.
- Growing: bonus = min(15, rate × (n − 1,024) / 1,024) for n > 1,024 thinking tokens, else 0.
- Constant: the same bonus at every token.
- It applies only to the `</think>` token, and only until the model has written it once. Get the id from the tokenizer.
- Add tests: no bonus before 1,024 tokens or after `</think>`, the cap, and that `none` is unchanged.

**Step 1: choose the strength** (300 fresh problems, asvd-r95 and base; ~5.5 h). `end-ramp-1` and `end-ramp-2` (rate 1 and 2),
`end-const-4` and `end-const-8`. For each kind take the strength with the highest mean accuracy over the two models.
First run 10 problems and read the answers. If the bonus is so weak or so strong that every version is useless, tell the lead.

**Step 2: test** (main 360; asvd-r95, wanda-50, rtn-w3-g128 and base; ~5.5 h). The chosen growing and the chosen constant one,
once each. Main comparison: growing against forced@4k on **asvd-r95 and wanda-50 pooled**.
- **BETTER:** the interval is above 0.
- **AS GOOD, CHEAPER:** the interval includes 0, its lower end is above −3 points, and it uses at least 10% fewer tokens.
- **NOT USEFUL:** anything else, or base loses accuracy (interval below 0 against base with no fix).
- **GROWING MATTERS:** growing minus constant is above 0 on the same pooled models. If not, it is ThinkBrake on shrunk models, and
  we say so.

**Your folders:** `results-heldout/r1-1.5b/{asvd-r95,base}/end-*`, `results/r1-1.5b/*/end-*`.

---

## Reporting back

After each step: score, add your lines to LEDGER.md (task row, run log, finding), push, and send the lead three sentences:
what you ran, which rule it met, and the main number with its interval. Report results that fail the same way.
The hour estimates come from T18 (five runs of 300 problems with forced answers took 5.1 h on two GPUs).

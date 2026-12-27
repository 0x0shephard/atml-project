# Does the answer detector work on AWQ chains? (27 December 2026)

**Written before any of these spans was labelled.** Part of T11. Project lead: "Yes, check AWQ".

**In plain words:** a program decides whether a model had the right answer in its reasoning and then lost it. It was right about 80% of
the time on the first sample, which had no AWQ chains. Our comparison with Lotfi's 26% to 52% rests on AWQ, so we test it there.

**Sample** (`make_sample.py`, seed 27): wrong R1-1.5B chains from AWQ W3 (ours, 8k limit: 20 flagged, 10 unflagged), the AutoAWQ
library's W3 (three draws, 32k, MATH-500: 20 and 10) and full size (8k: all 30 flagged, 10 unflagged). Unflagged chains are drawn from
those where the right value appears in the text. All are mixed, and the labellers don't see the model, the group or whether the program flagged them.

**Labellers:** two fresh Claude Opus 5.6 agents, working separately, each on all spans. Not people. The question is the same as before:
*does the solver state the reference answer as its answer to the whole problem here, even tentatively?* A span counts as real only if both say YES.
Their starting context includes project notes that mention "about 80%".

**Rules** (`score.py`)
1. A flagged chain is **real** if any of its shown spans is real (the first three hits, plus up to two boxed or "the answer is" hits).
2. **CLEARLY LOWER** if the 95% interval of the real share, both AWQ groups together, is all below 80%. Then every AWQ had-it number in the
   paper is replaced by its corrected value. Otherwise the detector counts as working on AWQ as before.
3. In both cases we report the corrected had-it share: false flags taken out, missed ones added.
4. **RISE HOLDS** if the corrected share of AWQ minus full size is above 0 over its whole 95% interval, for each AWQ group on its own.
   Library AWQ is compared with full size at 32k, which has only 9 flagged chains and borrows the rates measured at 8k.

**Limits:** small groups; hits past the ones shown aren't judged, so the real share can only be too low, not too high; the three library
draws share problems, which makes that interval somewhat too narrow. "Can't stop" doesn't use the detector and can't change.

## Result (27 December 2026, after both labellers finished; `score.py`, output in `result.txt`)

The labellers agree on 283 of 290 spans (98%, kappa 0.95).

| Group | Flags that are real | Had-it share, raw | Had-it share, corrected |
|---|---|---|---|
| AWQ W3, ours, 8k | 18 of 20 (90%) | 53% | 49% |
| Full size, 8k | 23 of 30 (77%) | 26% | 22% |
| AWQ W3, library, 32k | 16 of 20 (80%) | 57% | 46% |
| Full size, 32k | rates borrowed from 8k | 26% | 23% |

- **Rule 2: NOT CLEARLY LOWER.** AWQ together 34 of 40, 85% (71 to 93). The detector works on AWQ about as well as elsewhere.
- **Rule 4: RISE HOLDS** for both. Corrected AWQ minus full size: +27 points (15 to 38) and +23 (6 to 39).
- Done afterwards, not in the rules: resampling whole problems, because the library draws share them, gives 16 to 38 and 6 to 39.
- The raw shares run about 3 to 11 points too high, in both groups. Quote raw and corrected together.
- Not a human check: both labellers are Claude, and both saw project notes naming the earlier "about 80%".

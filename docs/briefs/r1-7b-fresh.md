# T29: does the 7B rounding result repeat on fresh problems?

Written 27 December 2026, before any of these runs. **The rules below are fixed.**

**In plain words:** on 360 problems, 3-bit rounding (RTN W3) cost the 7B model 25.8 points, and 67% (55 to 79) of that came back when the model
was made to answer. At 1.5B only 12% came back. The paper's main claim now leans on that one 7B run. Here we run the full-size and the rounded
7B model on 300 problems that neither 7B result has touched.

| What we may see | What it would mean |
|---|---|
| Most of the loss comes back again | The 7B result is real for this model. The claim stands |
| Most of the loss stays | The first result was luck or depended on the problems. The claim goes |
| In between | The two sizes may still differ, but we can't say "mostly can't stop" at 7B |

**Runs** (`configs/r1-7b-fresh.yaml`): `base` and `rtn-w3-g128`, free (8,192 tokens), then cut at 4,096 and 8,192 and forced. New chains, one per
problem. Results go to `results-heldout/r1-7b/`.

**Rules**, read once, on the 300 fresh problems alone:
1. `scripts/recovery.py --root results-heldout`, at 4,096. TOO SMALL TO SPLIT if the free loss is not clearly above 2 points. Otherwise CAN'T STOP
   if the whole interval of the share is above 50%, REAL DAMAGE if it is all below, else UNCLEAR.
2. `scripts/size_compare.py --root results-heldout`: the sizes DIFFER if the whole interval of the share at 7B minus the share at 1.5B is above 0.
3. What the paper then says: rules 1 and 2 both pass: "at 7B mostly stopping, at 1.5B mostly solving" stays. Only rule 2 passes: "more of the
   loss is stopping at 7B than at 1.5B", without "mostly" or "opposite". Rule 2 fails: the size claim is removed.
4. Reported whatever they show, but they don't decide: the 8,192 cut, all 660 problems pooled, and accuracy on the problems both versions finished.
5. No further problems or attempts are added to change the verdict.

**Chance of a clear answer:** if the first result is right, 300 problems like its MATH-500 part give CAN'T STOP in about 89% of simulated repeats.

**What it can't show:** one model family, one rounding method, maths only. Two sizes can't prove that size is the cause.

## The first result was checked for mistakes before this was written (27 December)

- The forced step used the same rounded model as the free run (rounding error 0.2261 in both logs), and the rounding is as strong as at 1.5B (0.2277).
- Without any forcing: on the 201 problems both 7B versions finished, both get 95.0%. At 1.5B it is 93.0% against 78.5% (200 problems; on
  the fresh problems 94.9% against 89.9%). These are picked problems, so this supports the result but doesn't prove it.
- The 7B run stopped 57 looping chains early, the 1.5B main run stopped none. In the worst case, if every one had ended with its forced answer, the
  share would be 54% (38 to 71). But of 149 chains at 1.5B (five settings) that looped and ran on, 3 finished and none was right.
- At the 8,192 cut the share is 51% (38 to 63) at 7B and 4% (−10 to 15) at 1.5B: the sizes still differ, but "mostly" is not clear there.
- Member A's separate RTN W3 run agrees on what was tested without forcing: 162 of 360 unfinished, 94.9% right on problems both finished.

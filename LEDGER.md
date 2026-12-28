# Project ledger

The single place for **what we know, what ran, who owns what, and what we decided**. Update it in
the same commit as the results it describes. Rules are at the bottom.

- **Goal:** a NeurIPS-level paper on why compressed reasoning models fail. The working claim (changed
  27 Dec, after our 7B runs): an unfinished chain can mean "can't **stop**" or "can't **solve**", the usual test can't tell which, and
  the answer depends on the method **and the model**. On R1-1.5B, AWQ and low rank mostly lose stopping, plain rounding mostly
  solving, and pruning sits in between (holds on 300 fresh problems, T18). On R1-7B, strong low rank mostly loses **stopping** (T28, 70%).
  Plain rounding loses more of its stopping there than at 1.5B, which repeated on fresh problems (T04 67%, T29 53%), but "mostly" is not
  shown. AWQ and pruning do too little damage at 7B to tell.
- **Paper we answer:** Lotfi, Kirichenko, Li, Liu, *Quantized Reasoning Models Think They Need to
  Think Longer, but They Do Not*, arXiv [2606.00206](https://arxiv.org/abs/2606.00206), NeurIPS
  2026 oral. They report that the share of failures where the model "had the right answer, then
  lost it" rises from 26% to 52% under AWQ W3, and they fix it with a penalty on words like
  "wait" and "but" (5 models, 1.5B–32B, 3 quantization methods).
- **Related work and novelty:** [docs/RELATED_WORK.md](docs/RELATED_WORK.md) (searched 24 Dec). The closest paper is
  Felicio, arXiv 2612.11997 (7 Dec 2026): the same forced-answer test on GPTQ, RTN and Wanda, not on 3-bit AWQ or low rank.
- **Target venue:** NeurIPS 2027 (the deadline is usually mid-May; check the call). ICML 2027
  (late January) is possible only if the scale-up in W2 finishes by early January.
- **Team plan and briefs for each member:** [docs/TEAM_PLAN.md](docs/TEAM_PLAN.md).

_Last updated: 2026-12-29 (Lead): **T30 step 1 is in.** Low rank at 85% costs Qwen3-1.7B 34.2 points on 120 problems (free runs only), so step 2 will test that level.
Whether the loss comes back when the model is made to answer is not known yet.
Earlier, 28 Dec: **T29 is in: the size difference repeats, "mostly" does not.** On 300 fresh problems RTN W3 costs R1-7B 24.7 points and
forcing brings back 53% (37 to 68) of it: UNCLEAR by the fixed rule. At 1.5B it is 4%, and the two sizes DIFFER (48 points, 25 to 75). So the paper now says "more of
the loss is stopping at 7B than at 1.5B", without "mostly" or "opposite" (finding 3).
Same day: **Member B's T07, T08, T09 (low rank) and part of T10 are in and checked** (findings 5 and 9, [docs/member-b-results.md](docs/member-b-results.md)):
all 17,242 marks agree when marked again, and the recovery and four-attempt tables recompute the same.
Earlier, 27 Dec, 23:45: **T28 is in: strong low rank on R1-7B CAN'T STOP** (asvd-r80, 70%, 59 to 80, 660 problems; Member A's run, marked again here).
So low rank mostly loses stopping at both sizes. Member A also sent 32k continuations of five 7B runs and a KV int4 run (no loss).
Earlier: **At 7B, RTN W3 mostly CAN'T STOP** (67%, 55 to 79; at 1.5B it was 12%, −4 to 26, on the same problems). So which ability a
method damages depends on the model too, not on the method alone (finding 3). Our own 7B runs are complete.
Earlier the same day: **Member A's 7B files are in and checked** (`results-7b-a/`, finding 3). At the same compression strength
R1-7B loses little: low rank 2.8 points, AWQ W3 4.4, pruning 5.3, RTN W4 0.8. Only RTN W3 breaks it (28.1 points, nearly all of it chains that
never finish). So low rank and AWQ W3 are probably too mild at 7B to test "can't stop"; stronger low rank (T28, Member A) is ready to run.
With forced answers, low rank, pruning and AWQ W3 are all TOO SMALL TO SPLIT at 7B. The swap test is complete (finding 2). The paper draft is in `paper/` ([PDF](paper/main.pdf), pushed 28 Dec)._

## Status at a glance

| Workstream | Owner | Done | Next step |
|---|---|---|---|
| W0 Code and pipeline | Lead | ~95% | Tensor-parallel for 7–8B models (part of W2) |
| W1 Core results, 1.5B/1.7B | Lead / B | ~80% | Qwen3 leftovers and base-hf done (T07, T08). Open: AWQ on Qwen3 (rest of T09) |
| W2 Scale-up to 7–8B | **A** | ~70% | A's 7B free runs are in (`results-7b-a/`: base, rtn-w4, rtn-w3, awq-w3, wanda-50, asvd-r95, base-hf, four penalties on base). 27 Dec: the Lead runs base, asvd-r95, wanda-50, rtn-w3 and awq-w3 from scratch, free and forced (`r1-7b-main.yaml`). A's files serve as a repeat. T28 (stronger low rank) and T06 (32k) done. T29 done 28 Dec. Next: a second model family (T05) |
| W3 Like-for-like with Lotfi (AWQ) | Lead | ~90% | T01, T02, T19 and T21 done. T23 done: AutoAWQ's recipe fails the same way. The original llm-awq recipe, which Lotfi probably used, is untested (28 Dec). Open: why our AWQ W3 gets fewer right than theirs (22% against 47%) although the had-it share matches |
| W4 Fixes: word penalty (theirs), stopping rule (ours) | Lead / A | ~50% | T13, T14a and T09a done. Next: T25, our last open idea for our own fix (T26 gave no gain, T24 dropped), then choose (T15) |
| W5 Variance and fresh problems | **B** | ~45% | T18 (300 fresh problems) done by the Lead: the claim holds. B: T10 partly done (finding 9). Open: rest of rtn-w3, forced answers for its attempts |
| W6 Measurement validity (human labels, judge) | **B** | ~40% | 40-row human check, judge run |
| W7 Writing and figures | Lead | ~80% | Full draft with three authors in `paper/` (28 Dec), references checked. Next: comments from the members, T30, and before submission remove names and the repository link |
| **Overall** | | **~55%** | |

## Headline findings so far

Each finding cites the run folders it comes from.

1. **Wrong answers are mostly cut-off chains.**
   - R1 full size: 24% of all chains hit the 8k limit; 3-bit: 41%.
   - Classic "wrote the right answer, then a different final answer" cases are rare: 4–12 per
     run. (`results/r1-1.5b/*/none`)
2. **On R1-1.5B, forcing an answer recovers most of the loss for AWQ W3 and low rank, but little for RTN W3 and pruning.** (At 7B, RTN W3
   differs: finding 3.)
   - Low-rank (asvd-r95): 50.6% → 63.9% at 4k on all 360 problems (T09a); full size gets 70.3% forced.
   - 3-bit: 44.4% → 49.4%.
   - 50% pruned: 53.1% → 56.7%.
   - Qwen3 4-bit: 52.5% → 63.6% on all 360 problems (T08). (`scored_budget_*.jsonl`)
   - **How much of the loss is "can't stop"** (24 Dec, `scripts/recovery.py`): force both full size and the
     compressed model at 4k, and see how much of the gap between them goes away.

     | Model | Setting | n | Lost, free | Lost, both forced | "Can't stop" share (95% CI) |
     |---|---|---|---|---|---|
     | R1-1.5B | asvd-r95 | 360 | 17.5 | 6.4 | **63%** (44 to 84) |
     | R1-1.5B | awq-w3 (Pile) | 360 | 51.9 | 18.3 | **65%** (56 to 72) |
     | R1-1.5B | awq-w3-ind (own chains) | 360 | 26.4 | 15.6 | 41% (27 to 55) |
     | Qwen3-1.7B | rtn-w4 | 360 | 15.3 | 9.7 | 36% (11 to 57) |
     | Qwen3-1.7B | wanda-50 | 360 | 41.1 | 28.6 | 30% (20 to 40) |
     | R1-1.5B | rtn-w3 | 360 | 23.6 | 20.8 | 12% (−4 to 26) |
     | R1-1.5B | wanda-50 | 360 | 15.0 | 13.6 | 9% (−12 to 29) |

     For RTN W3 and wanda-50 the share isn't clearly above zero: forcing helps them about as much as it helps
     full size. **So "compressed models mostly fail because they can't stop" is not true in general.**
   - **It holds on 300 fresh problems** (T18, 26 Dec; `results-heldout/r1-1.5b/*/none`): the MATH-500 problems outside our
     360, never used for tuning, same models and same 4k limit.

     | Setting | Right, free | Forced@4k | Share, fresh 300 | Share, our 200 MATH-500 | Share, all 500 |
     |---|---|---|---|---|---|
     | base | 77.7 | 79.0 | | | |
     | asvd-r95 | 54.7 | 75.0 | **83%** (65 to 102) | 46% (16 to 71) | 70% (55 to 84) |
     | awq-w3 (Pile) | 16.7 | 66.3 | **79%** (71 to 87) | 62% (53 to 72) | 72% (66 to 78) |
     | wanda-50 | 60.7 | 69.7 | 45% (20 to 71) | 11% (−19 to 37) | 31% (12 to 49) |
     | rtn-w3 | 54.7 | 57.0 | 4% (−18 to 23) | 14% (−9 to 33) | 8% (−7 to 22) |

     - **"AWQ W3 and low rank mostly can't stop": HOLDS**, for low rank more clearly than before.
     - **"Plain rounding is real damage": HOLDS.**
     - **Pruning changes.** On fresh problems part of its loss is also "can't stop", so don't say pruning is nearly all real
       damage. It depends on the limit: forced at 8k the share is 8% (−19 to 30).
     - AWQ W3 and low rank stay above both others on the fresh problems: by 75 and 78 points over RTN W3, 34 (11 to 59) and
       38 (15 to 62) over wanda-50. These differences were worked out after seeing the results.
     - Forced at 8k instead of 4k: low rank 70% (51 to 89), AWQ W3 67% (58 to 76), RTN W3 0%.
     - AWQ W3's had-it share is 63% on fresh problems, against 31% at full size: Lotfi's rise again.
   - Limits: one model for most rows, one sample per problem. asvd-r95 read 82% (55 to 109) on its first 120 problems; all 360 give 63%, and MATH-500 alone
     46% (16 to 71), so "mostly" is less certain for low rank than for AWQ W3 (62% on MATH-500, 53 to 72).
   - **The difference between methods is clear (T16, 26 Dec, `scripts/share_compare.py`).** Main and fresh problems pooled
     (660, R1-1.5B), the same problems for every method:

     | Method | Right, free | Right, forced@4k | Can't-stop share (95% CI) |
     |---|---|---|---|
     | base | 72.4 | 74.2 | |
     | awq-w3-g128 (one draw, our simpler AWQ) | 16.4 | 58.5 | 72% (66 to 78) |
     | asvd-r95 | 52.4 | 68.9 | 73% (61 to 87) |
     | wanda-50 | 56.5 | 62.6 | 27% (10 to 42) |
     | rtn-w3-g128 | 49.1 | 52.9 | 8% (−4 to 20) |

     Low rank minus RTN: +65 points (52 to 80; 48 to 85 corrected for six pairs). AWQ minus RTN: +63 (52 to 76). Low rank
     minus pruning: +47 (31 to 64). AWQ and low rank don't differ (−2, −14 to 10). Pruning minus RTN is weaker: +18 (4 to 33), and
     the corrected interval touches 0 (−1 to 38). Figure: `paper/figures/figure1.png` (draft, `scripts/figure1.py`).
   - **Exploratory: the usual test ranks the methods in another order than the forced one** (26 Dec, same script and problems; noticed
     after the runs, so it must be confirmed on other models before it is claimed):

     | Pair | Running freely, points | Forced@4k, points |
     |---|---|---|
     | asvd-r95 minus wanda-50 | **−4.1** (−7.9 to −0.5) | **+6.4** (+3.0 to +9.5) |
     | awq-w3-g128 minus rtn-w3-g128 | **−32.7** (−36.7 to −28.6) | **+5.6** (+2.1 to +9.1) |

     The low-rank pair doesn't depend on our AWQ code. For AWQ, all six Pile draws on the main 360 are 16–33 points behind RTN
     W3 when free and 1–7 ahead when forced, but only one of the six leads is clear by itself. With the library's
     AWQ (T23, main 360): −23.6 free (−33.1 to −13.3), +4.5 forced (0.0 to 9.3), so the reversal is not clear for AWQ.
   - **The shrunk model itself no longer stops; for low rank, its half-written thinking is mostly fine** (T27, the swap test, 27 Dec;
     `results-swap/`, `scripts/swap_test.py`, rules fixed before the runs). After 2,048 thinking tokens the full-size model (F) and the
     shrunk one (C) continue each other's thinking. Share of chains that finish thinking within 8,192 tokens, written "writer→continuer":

     | Pair, swap at | n | F→F | F→C | C→F | C→C | Model's share of the gap (95% CI) | Verdict |
     |---|---|---|---|---|---|---|---|
     | Low rank (asvd-r95), 2,048: main pair | 298 | 59.1 | 37.9 | 56.4 | 30.9 | **83%** (70 to 99) | THE MODEL |
     | Low rank, 1,024 | 526 | 76.4 | 56.8 | 73.4 | 50.8 | 82% (73 to 93) | THE MODEL |
     | RTN W3, 2,048: contrast | 323 | 61.6 | 42.4 | 52.0 | 33.1 | 67% (57 to 78) | THE MODEL |
     | **Library's AWQ W3, 2,048, three draws pooled** | 560 | 57.3 | 20.9 | 48.2 | 6.2 | **77%** (72 to 83) | THE MODEL |
     | – draw 0 / 1 / 2 | 183 / 189 / 188 | 57 / 58 / 57 | 29 / 16 / 18 | 49 / 49 / 46 | 11 / 5 / 3 | 72% / 81% / 77% | THE MODEL, each |

     - The full-size model finishes low rank's thinking almost as often as its own (56.4 against 59.1).
     - Right answers split the same way for low rank (84%, 69 to 105). For RTN W3 the text matters more: 58% (50 to 68), and its text
       costs 12.2 points (8.2 to 16.3) against 3.5 (−1.0 to 8.1) for low rank. But AWQ W3's text
       costs 10.1, 10.3 and 11.7 points, about as much as RTN W3's, so this does **not** set RTN W3 apart (corrected 27 Dec). Exploratory.
     - So not stopping is a fault of the model under **all three** methods. What separates them is whether a forced answer is right (above),
       not where the stopping failure comes from.
     - Exploratory: low rank gets stuck by repeating itself (loop stop in 83 of 298 chains that continue full-size text), RTN W3 by running on (9 of 323),
       AWQ W3 mostly by running on too (58 of 560).
     - Checks: every swapped chain starts with exactly the writer's tokens (3,414 of 3,414). Low rank is THE MODEL on the main and the
       fresh problems alone. RTN W3 is on the main ones (77%, 61 to 100) but BOTH on the fresh ones (58%, 45 to 72). No wrong mark on recomparing.
     - Limits: one model, one sample per problem, only problems where both models were still thinking at the swap. AWQ covers the main 360 only.
     - **The swap is not a new procedure** (corrected 27 Dec): Felicio (2612.11997, Sec. 5) already continues prefixes in both directions and measures looping.
       New here: finishing as the outcome, the exact split into model and text, AWQ W3 and low rank. Credit it wherever the swap is described.

3. **Lotfi's rise reproduces under their method (AWQ W3 on Pile), but not under plain rounding
   (RTN), and it is a failure to stop.** (T01, 22 Dec, 8k limit; `results/r1-1.5b/awq-*/none`)
   - **⚠ Found 26 Dec: our AWQ is a simpler version, not what the AutoAWQ library does by default.** This touches every `awq-*`
     run so far (T01, T02, T13, T14a, T18, T19, T21, T22 and Member A's 7B run). Checked against library version 0.2.9:
     - **Scales:** the library uses activations and weights ("duo scaling", on by default). Ours uses activations only, which is
       the formula of the AWQ paper and the library's `duo_scaling=False`.
     - **Calibration text:** the library puts a begin-of-text token before each document. Ours doesn't.
     - **Search:** the library scores whole attention/MLP blocks on all tokens. Ours scores single layers on a sample.
     - **Size of the difference:** on real layers, our weights differ from the library's by about as much as the library's differ
       from full size (0.6 to 1.5 times).
     - **What it means:** the results stay valid for *our* AWQ, but don't write "as Lotfi" or "AutoAWQ" about them. The
       can't-stop finding also holds for the library's AWQ (T23, next point). We assume, but don't know, that Lotfi used it.
     - **Correction, 28 Dec: Lotfi probably did not use the library.** Their appendix cites Liu et al. (2504.04823) for the AWQ calibration
       recipe and decoding settings. Liu's public code (ruikangliu/Quantized-Reasoning-Models) makes 3-bit AWQ with the original MIT code (llm-awq), not the library:
       scales from activations only, whole-block scoring, begin-of-text tokens. That mix is in neither of our versions. Liu get
       48.1 ± 0.3% on MATH-500 with this model, Lotfi 47.0%, ours 22%. In Liu's Table 2 the calibration text moves AWQ W3 by only
       1.8 points on average. So the implementation is **not** ruled out as the cause of the gap, as T23 was read before. Untested.
     - The exact version is `src/crs/compress/awq_ref.py` (`impl: autoawq`), with settings `awq-w3-lib-d0..d2`.
   - **The official AutoAWQ recipe fails the same way** (T23, 27 Dec; `results*/r1-1.5b/awq-w3-lib-*`, `scripts/calib_draws.py` 8–10,
     rules fixed before the runs). Three draws of 128 Pile documents, 360 problems:

     | Run | Right, free | Cut off | Forced@4k | Can't-stop share of the loss | 32k: right | 32k: had-it share |
     |---|---|---|---|---|---|---|
     | Library, draw 0 | 31.4 | 65.0 | 55.6 | 60% (49 to 70) | 33.5 | 51.9 |
     | Library, draw 1 | 12.2 | 86.1 | 51.4 | 66% (59 to 74) | 15.5 | 57.4 |
     | Library, draw 2 | 18.9 | 79.2 | 55.0 | 69% (60 to 77) | 18.0 | 59.8 |

     - **Can't stop: HOLDS** in all three draws. Pooled 65% (56 to 73), clearly more than RTN W3 (+54, 40 to 68) and pruning (+56, 38 to 78)
       on the same 360 problems, and no different from low rank (+2, −17 to 19).
     - **Against our simpler AWQ: NO CLEAR DIFFERENCE** (free +1.8, −7.5 to +11.9; forced +2.0, −1.9 to +6.0). So the earlier `awq-*` results stand.
     - **Against Lotfi at 32k:** the had-it share MATCHES (+4.2 points, −5.8 to +13.6), but the accuracy still DIFFERS: ours is 24.7 points
       lower (−34.5 to −13.7). So the recipe is not the reason for that gap; it stays unexplained.
     - **Ranking against RTN W3:** 23.6 points behind when free (−33.1 to −13.3), 4.5 ahead when forced (0.0 to 9.3). The big gap goes away,
       but the lead is only just at the edge, so don't write that the order is clearly reversed. (Worked out after the runs.)
     - No wrong mark on recomparing the scores.
   - **AWQ W3 on Pile (as Lotfi):** had-it share **53%** (161 of 302 errors, 95% CI 48–59%), against
     26% (18–34%) at full size. On MATH-500 alone, 64% (110 of 173) against 36% (16 of 45).
   - **It gets only 16.1% right, because 80% of its chains never finish.** 159 of the 161 had-it
     errors are cut-off chains, not chains that settled on a different answer. Typical ending:
     "Wait, so I think the answer is 50 minutes. Wait, but perhaps the answer is 50 minutes."
   - **The answer is still there.** Forcing an answer at 4k gives 51.9% (+35.8 points, CI +30.8 to
     +40.8). Of the 159 cut-off had-it chains, 129 (81%) answer correctly when forced at 8k.
   - **Calibration text decides whether the model stops, not what it knows.** AWQ W3 on R1's own
     chains gets 41.7% free, 25.6 points more than on Pile (CI 20.3 to 30.8; T19: 22.5 at equal amounts of text). Forced at 4k the two
     are level: 54.7% against 51.9% (gap −2.8, CI −7.5 to +1.9). Its had-it share is 36% (29–42%).
   - **AWQ W4 behaves like full size:** 65.8% right, had-it 26%.
   - **It holds at 32k** (T02, 23 Dec, 200 MATH-500 problems; `results-32k-ext/r1-1.5b/awq-*/none`):
     - AWQ W3 on Pile: had-it **65%** (108 of 167 errors, CI 57–72%) against base's 26% (11–41%).
     - 106 of those 108 are chains that never finished. All of its unfinished chains were stopped
       for looping; none reached 32k. Forced at 8k, 85 of the 106 (80%) answer correctly.
     - **Four times more room barely helps:** 13.5% right at 8k, 16.5% at 32k. Forcing an answer at
       4k gives 57.0% on the same problems (+40.5 points over the 32k free run, CI +33.5 to +47.5).
     - AWQ W3 on R1's own chains: 50.5% right, had-it 44% (35–55%), 33 of 44 unfinished; forcing at
       4k gives 62.0% (+11.5, CI +6.5 to +17.0).
     - AWQ W4: 85.5% right, had-it 17% (5 of 29): no damage. Here thinking longer **helps**: forcing
       at 4k costs 6.5 points (CI 2.5 to 11.0). A short budget suits models that loop, not healthy ones.
   - **Our Pile model is more broken than theirs:** 16.5% right against their 47.0%. The rise
     reproduces, their accuracy doesn't. Our own-chains version is nearer to theirs on both (50.5%
     right, 44%; theirs 47.0%, 52%). **The amount of text does not explain it** (T21, 26 Dec, below): with 128 blocks of
     Pile, the amount they report, three draws get 39.0, 12.5 and 9.0% at 32k.
   - **It holds in other calibration draws** (T19, 25 Dec; `results/r1-1.5b/awq-w3-pile-*`, `awq-w3-own61-*`,
     `scripts/calib_draws.py`, rules fixed before the runs). 360 problems, 8k limit:

     | Calibration text | Blocks | Right, free | Forced@4k | "Can't stop" share | Had-it, MATH-500 |
     |---|---|---|---|---|---|
     | Pile, main run | 61 | 16.1 | 51.9 | 65% (56 to 72) | 64% |
     | Pile, draw 1 | 61 | 20.0 | 53.1 | 64% (56 to 73) | 59% |
     | Pile, draw 2 | 61 | 21.1 | 50.8 | 59% (50 to 67) | 59% |
     | Pile, more text | 128 | 28.6 | 56.7 | 65% (56 to 75) | 63% |
     | Pile, more text, draw 1 (T21) | 128 | 11.1 | 50.8 | 66% (58 to 74) | 60% |
     | Pile, more text, draw 2 (T21) | 128 | 12.5 | 52.8 | 68% (61 to 76) | 62% |
     | Own chains, draw 0 | 61 | 42.2 | 56.4 | 46% (31 to 61) | 49% |
     | Own chains, draw 1 | 61 | 39.4 | 54.7 | 46% (31 to 60) | 55% |
     | Own chains, draw 2 | 61 | 43.1 | 54.7 | 38% (22 to 52) | 53% |
     | Own chains, earlier run | 128 | 41.7 | 54.7 | 41% (27 to 55) | 47% |

     - **"With general text, AWQ W3 mostly can't stop": HOLDS.** The share is above 50% in all three draws at 61 blocks
       and in all three at 128 (T21).
     - **"The text changes stopping more than knowledge": HOLDS.** At 61 blocks, own chains beat Pile by 22.5 points free
       (17.5 to 27.7) but 3.3 forced (−0.2 to 6.8). At 128 blocks (one own-chains draw, three of Pile):
       24.3 free (14.0 to 33.3), 1.3 forced (−3.6 to 6.1).
     - **The amount makes no clear difference (corrected 26 Dec, T21).** 128 against 61 blocks of Pile, three draws of each: −1.7 free
       (−10.3 to +8.9), +1.5 forced (−3.0 to +5.8). The +12.5 we reported from T19 was one lucky draw (28.6, against 11.1 and
       12.5 for the next two). For own chains, one draw at 128: −0.6 free (−5.6 to 4.2).
     - **Which text is drawn matters a lot:** Pile draws run from 11.1 to 28.6% right when free, but only 50.8 to 56.7% when
       forced. So the draw mostly moves stopping, and a single AWQ W3 draw, ours or anyone's, is not a safe number.
     - **Against Lotfi at 32k on MATH-500** (T21; 128 blocks, three draws; `results-32k-ext/r1-1.5b/awq-w3-pile-128*`):

       | Draw | Right | Errors (cut off) | Had-it |
       |---|---|---|---|
       | main | 39.0 | 122 (111) | 61% |
       | 1 | 12.5 | 175 (174) | 61% |
       | 2 | 9.0 | 182 (179) | 63% |
       | Lotfi et al. | 47.0 | 265 of 500 problems | 52% |

       Right: −26.8 points (−40.5 to −10.4): **DIFFERS**. Had-it: +9.3 (+0.5 to +18.1): **DIFFERS**, ours is higher. The rise
       itself is there in every draw (26% at full size). Our AWQ differs from the AutoAWQ
       library (see the warning at the top of this finding), but T23 shows that AutoAWQ's defaults are not the reason (llm-awq, untested, may be).
     - **Two weak spots of the own-chains text** (found 26 Dec): it never contains the end-of-thinking marker, because the saved
       thinking and answer are joined without it, and its chains come from the evaluation problems. T22 fixes both.
     - **The own-chains gain is not only a leak from the evaluation problems** (T22, worked out after the runs, now with three draws).
       Middle windows of chains from problems outside our 360 still beat Pile by 15.0 points free (8.4 to 21.9), and stopping windows by 22.0
       (15.8 to 28.6). But the middle windows are 7.5 points behind T19's chains from the evaluation problems (−14.0 to −1.1), so either
       that overlap or seeing the whole chain gives T19 part of its gain. The clean number to quote is 15 to 22 points, not 22.5 alone.
   - **Our method, calibrating on the stopping moments: NO CLEAR DIFFERENCE, final** (T22, 26 Dec;
     `results/r1-1.5b/awq-w3-{stop,mid}-*`, `scripts/stop_calib.py`, rules fixed before the runs). 360 problems, 61 blocks:

     | Part of the chain AWQ sees | Draw | Right, free | Cut off | Forced@4k |
     |---|---|---|---|---|
     | Around the end of thinking (ours) | 0, 1, 2 | 36.1, 45.3, 41.9 | 58.3, 45.0, 48.3 | 57.2, 55.0, 56.4 |
     | Middle of the same chains | 0, 1, 2 | 39.2, 34.7, 28.3 | 54.2, 60.3, 67.2 | 51.4, 54.4, 55.6 |

     - Ours minus middle, all three draws: **+7.0 points free (−0.5 to +14.6)**, +2.4 forced (−1.4 to +6.5). The interval just touches 0, so by
       the rule it is not shown to help. It wins 36% of what forcing an answer wins, against the 50% we asked for to call it strong.
     - By pair: −3.1, +10.6, +13.6. It looks promising more than it is proven, and the rule allows no fourth draw.
     - No better than T19's ordinary own chains: −0.5 (−6.2 to +5.5). Those come from the evaluation problems, so this isn't fully clean.
     - After scoring on a busy Mac, all 368 answered-but-wrong results of the third draw were compared again: none changed.
     - Limits: three draws are few when draws differ this much, and own chains have one draw at 128 blocks.
   - **Caveats:** one sample per problem; loop-stopped chains are
     assumed never to recover (1 false stop in 3,988 when tested on earlier models); the had-it rule is about 85% precise on AWQ chains (34 of 40, 71–93%; finding 8). The AWQ
     runs used the live loop stop and base and RTN W3 did not; both count such chains as cut off.

   With the other methods:
   - R1 full size had-it share: 26%, matching their 26%. At 32k it is 26–30%.
   - RTN W3: 18% at 8k and 24% at 32k, against their 52%.
   - It does rise for pruning and low rank: wanda-50 is 38% at 32k, asvd-r95 38% at 8k.
   - **Their own paper agrees with us outside AWQ.** Under GPTQ 3-bit the share is about 27%
     (39 of about 142 errors), the same as full size. Their 52% is AWQ 3-bit alone: their most
     damaged model, at 47.0% right with 23.4K-token answers. See "How Lotfi et al. count the
     52%" below.
   - **At 7B the collapse is nearly gone, except for RTN W3** (Member A's runs, pushed 27 Dec, all 360/360 and rescored by us with the same
     marks; `results-7b-a/`; free runs only, 8k limit, one sample per problem; paired 95% CI). Full size: 79.7% right, 15.8% unfinished.

     | R1-7B | right | lost, pts | extra unfinished, pts | newly wrong (of these unfinished) | lost at 1.5B |
     |---|---|---|---|---|---|
     | RTN W4 | 78.9 | 0.8 (−1.9 to 3.6) | +1.4 | 15 (9) | 2.5 |
     | Low rank (asvd-r95) | 76.9 | 2.8 (−0.6 to 6.4) | +3.1 | 26 (20) | 17.5 |
     | AWQ W3 (our simpler AWQ, one draw) | 75.3 | 4.4 (0.8 to 8.1) | +1.9 | 30 (21) | 51.9 |
     | wanda-50 | 74.4 | 5.3 (1.7 to 8.9) | +3.1 | 32 (26) | 15.0 |
     | **RTN W3** | 51.7 | **28.1** (23.3 to 33.1) | **+29.2** (24.2 to 33.9) | 103 (98) | 23.6 |

     - Under rule 1 of `docs/briefs/r1-7b-forced.md` only RTN W3 loses enough to split. Low rank, AWQ W3 and pruning would be TOO SMALL TO
       SPLIT on these runs. Ours decide.
     - **Exploratory: RTN W3 at 7B fails by not finishing** (98 of 103 newly wrong answers; 59 of 91 at 1.5B), with no more finished-but-wrong
       answers than full size (−1.1, −3.6 to 1.4). Unfinished is not the same as "can't stop": at 1.5B forcing recovered only 8%. Forcing
       has now been run at 7B, see below.
     - **Our own runs (27 Dec, `results/r1-7b/`, the ones the paper uses; all 360/360):**

       | R1-7B | right, free | unfinished | right, forced@4k | lost free, pts | lost forced, pts | Verdict (rules fixed before) |
       |---|---|---|---|---|---|---|
       | Full size | 79.7 | 16.4 | 77.8 | | | |
       | Low rank (asvd-r95) | 78.3 | 16.4 | 78.6 | 1.4 (−1.9 to 4.7) | −0.8 (−3.6 to 1.9) | TOO SMALL TO SPLIT |
       | wanda-50 | 74.7 | 18.9 | 76.1 | 5.0 (1.9 to 8.3) | 1.7 (−0.8 to 4.2) | TOO SMALL TO SPLIT (just: the interval starts at 1.9, the rule needs 2) |
       | AWQ W3 (ours, one draw) | 75.3 | 17.8 | 75.0 | 4.4 (0.8 to 8.1) | 2.8 (−0.3 to 5.8) | TOO SMALL TO SPLIT |
       | **RTN W3** | 53.9 | 43.1 | 69.2 | **25.8** (20.8 to 30.8) | **8.6** (5.3 to 12.2) | **CAN'T STOP: 67%** (55 to 79) |

     - **RTN W3 at 7B goes against what we expected from 1.5B.** Same method, same 360 problems, about the same loss when running freely, opposite
       kind of loss (`scripts/size_compare.py`; the comparison is exploratory, the 7B verdict is not):

       | RTN W3 | R1-1.5B | R1-7B | 7B minus 1.5B |
       |---|---|---|---|
       | Lost free, pts | 23.6 (18.9 to 28.3) | 25.8 (20.8 to 30.8) | +2.2 (−4.2 to 8.6) |
       | Lost forced, pts | 20.8 (16.1 to 25.3) | 8.6 (5.3 to 11.9) | **−12.2** (−17.5 to −6.7) |
       | Can't-stop share | 12% (−4 to 26) | 67% (55 to 79) | **+55** (38 to 74) |

       Of its 155 unfinished chains, 58 (37%) are right when forced, and 47 of those 58 had already stated the right answer (detector). 96 of its 99
       newly wrong answers are unfinished chains.
     - **What this changes.** "Plain rounding does real damage" holds for R1-1.5B only. The method alone doesn't decide which ability is lost. What stands:
       the free test can't tell the two failures apart, and here it gives the same loss for opposite failures.
     - Weak spots: one sample per problem; cut at 8k instead of 4k the share is 51% (38 to 63), which the rule would call UNCLEAR; two model sizes can't
       show that size is the cause.
     - **Checked for mistakes, 27 Dec, after the lead doubted it: none found** (details in `docs/briefs/r1-7b-fresh.md`). Same rounded model in both steps, and rounding
       as strong as at 1.5B (error 0.226 and 0.228). Without forcing: on problems both versions finished, RTN W3 gets 95.0% at 7B (full size 95.0%), but 78.5% at 1.5B
       (93.0%). Stopping loops early doesn't cause it: of 149 looping chains left running at 1.5B, none ended right. Weak point: at the 8k cut the share is only 51%
       (38 to 63) at 7B, against 4% (−10 to 15) at 1.5B.
     - **Repeated on the 300 fresh problems (T29, 28 Dec, `results-heldout/r1-7b/`, rules fixed before in `docs/briefs/r1-7b-fresh.md`): the size difference holds,
       "mostly" is not shown.**

       | RTN W3, fresh problems, forced@4k | R1-1.5B | R1-7B | 7B minus 1.5B |
       |---|---|---|---|
       | Lost free, pts | 23.0 (17.3 to 28.7) | 24.7 (19.7 to 30.0) | +1.7 (−5.3 to 8.7) |
       | Lost forced, pts | 22.0 (16.7 to 27.3) | 11.7 (7.7 to 16.0) | **−10.3** (−16.3 to −4.7) |
       | Can't-stop share | 4% (−18 to 23) | **53%** (36 to 68) | **+48** (25 to 75) |

       Rule 1 (share clearly above 50%): **UNCLEAR**. Rule 2 (the sizes differ): **DIFFER**. So by rule 3: "more of the loss is stopping at 7B than at 1.5B".
       Reported, not deciding: forced at 8k the share is 68% (54 to 81) at 7B and 0% (−19 to 16) at 1.5B. All 660 problems: 60% (51 to 70) at 4k and 58% (49 to 67)
       at 8k, against 8% and 2% at 1.5B. On the 186 problems both 7B versions finished: 98.4% right against 99.5%. Full size leaves 31 of 300 unfinished, RTN W3 110.
     - **It does not match Felicio at this size.** In their measure our RTN W3 at 7B recovers 59% ((69.2 − 53.9) / (79.7 − 53.9)); theirs is 15%, 18% and 1% on
       Qwen3-4B, Qwen3-8B and R1-Llama-8B (MATH, 16k limit). Different models and limits; unexplained. At 1.5B we agreed (15%).
     - Member A's AWQ W3 run is the same run as ours, not a repeat: all 360 chains are identical (same seed and hardware). Their RTN W3 run is separate
       (no chain alike) and loses 28.1 free.

       The claim about low rank is neither shown nor refuted by this mild setting (asvd-r95), which barely hurts the model; T28 below settles it. Same marks when all 3,600 answers
       were compared again. Member A's separate runs agree (losses 2.8 and 5.3). Forcing costs the healthy 7B model 1.9 points at 4k.
     - **Stronger low rank settles it: CAN'T STOP at 7B** (T28, 27 Dec, Member A's A100 run, `results-7b-lowrank/`, rules fixed before in `docs/briefs/r1-7b-lowrank.md`,
       `scripts/lowrank_7b.py`). All 660 problems:

       | Rank kept | right, free | right, forced | lost free, pts | lost forced, pts | can't-stop share | level |
       |---|---|---|---|---|---|---|
       | 95% (360 problems) | 76.9 | 79.2 | 2.8 (−0.6 to 6.1) | −2.5 (−5.6 to 0.6) | – | for context |
       | 90% | 80.9 | 81.7 | 2.3 (0.0 to 4.7) | −0.5 (−2.6 to 1.7) | – | too mild |
       | 85% | 73.0 | 77.6 | 10.2 (7.1 to 13.2) | 3.6 (1.2 to 6.1) | – | too mild (needs the whole interval above 10) |
       | **80%** | 59.2 | 73.9 | **23.9** (20.5 to 27.4) | **7.3** (4.5 to 10.0) | **70%** (59 to 80) | **main level: CAN'T STOP** |

       It holds in each half (main 360: 69%, 55 to 84; fresh 300: 70%, 55 to 86) and at the 8k cut (61%, 52 to 71). 151 of the 166 newly wrong answers never finished.
       On the 405 problems both versions finished: 95.1% right against 98.3%. The 80% level was allowed because 90% and 85% were too mild (rule 4).
       Checked: complete, tokens match, all 10,360 marks of the new files agree when marked again. Limits: one sample, one model family, low rank is stronger here (80%) than at 1.5B (95%).
     - **At 7B the methods no longer look clearly different:** RTN W3 67% (60% on all 660 problems after T29), low rank 70%. That methods differ is shown at 1.5B only.
     - **More length doesn't rescue the 7B models either** (Member A's 32k continuations, MATH-500, `results-32k-ext/r1-7b/`): RTN W3 loses 27.0 (21.0 to 34.0) at 32k, with 59 of 200 chains
       stuck in loops; AWQ W3 7.0 (3.0 to 11.5), wanda-50 9.5 (5.0 to 14.5), RTN W4 0.0. Had-it share for RTN W3 is 44% of 66 errors; full size has only 12 errors, too few to compare.
     - Lotfi et al. also see little loss for AWQ W3 on R1-7B: about 3.9 points in our mix of problems (their Table 1).
     - Mixed hardware: base, RTN W4 and AWQ W3 ran on two T4s, the others on one large Colab GPU. Same code path, `float16`, seed and vLLM version.
       The logs of low rank, pruning and RTN W3 don't show how the shrunk models were built (no calibration hash or error figures).
   - **Word penalties do nothing for the full-size 7B** (`results-7b-a/r1-7b/base/pen-*`, λ=3): as published −1.7 points (−5.0 to 1.7), every form
     0.0 (−3.3 to 3.3) with 21% fewer tokens, random lists −1.4 and 0.0. Same picture as at 1.5B. Not run on any shrunk 7B model.
   - The Hugging Face engine without KV compression (`base-hf`) gives 78.3%, 1.4 below vLLM (−1.7 to 4.4). **KV int4** (Member A, 27 Dec): 79.4% against 78.3% on
     the same engine, a loss of −1.1 (−4.2 to 1.7), so no clear effect, as at 1.5B.
4. **Longer limits help but don't cure it.**
   - At 32k, R1 3-bit reaches 55%, yet 22.5% are still cut off and many loop verbatim.
   - At 32k, 4-bit reaches 80%, close to base's 82.5%. (`results-32k-ext/`)
5. **Qwen3-1.7B is far more fragile than R1-1.5B to rounding and pruning, but not to low rank** (T08, T09, 28 Dec).
   - 4-bit: −15 points, against R1's −2.5.
   - 3-bit: broken, 0.8% right.
   - 50% pruned: −41 points. **Mostly real damage:** only 30% (20 to 40) of the loss goes away when both are forced at 4k (24%, 14 to 34, at 8k). On the
     125 problems both finished, it gets 76.8% right against 95.2%.
   - 4-bit: 36% (11 to 57) of its loss is "can't stop", so probably less than half, but the interval doesn't rule that out.
   - **Low rank at the same 95% strength costs only 3.1 points (0.0 to 6.4)**, against 17.5 on R1-1.5B: TOO SMALL TO SPLIT. So the low-rank claim can't
     be tested on Qwen3 at this strength; it would need a stronger level, as in T28.
   - 30% pruned: 2.8 points (−0.3 to 6.1), also too small to split. (`results/qwen3-1.7b/*/none`)
   - The RTN code has no bug. Qwen3's activation outliers are 5–10× larger, so the same weight
     error moves it about 5× further (KL 0.13 against 0.03 at W4).
6. **A fixed thinking budget beats our first stopping rule** (offline, 26 Nov;
   `scripts/stop_rule_offline.py`).
   - **The rule:** stop when the same answer has been boxed or stated ("the answer is") twice,
     and take that value.
   - **Result:** it keeps free-run accuracy with 5–30% fewer tokens, but it beats the free run
     only where looping is heavy: Qwen3 wanda-50 +13 points, Qwen3 W4 +2.5, R1 asvd-r95 +2.5.
     Counting So/Therefore conclusions too fires far too early (R1 base 68% → 37% at k=2).
   - **Cutting the thinking at 4,096 tokens and forcing an answer does better on almost every
     model** (R1: +2 to +5 points; Qwen3 W4: +11) and uses fewer tokens.
   - The 4k budget was picked after seeing the 5 budgets, so it needs a held-out check.
   - **A loop-triggered stop adds nothing on top of a budget** (offline, 27 Nov;
     `scripts/loop_stop_offline.py`). The rule: when the thinking repeats itself (a 32-token
     stretch written 3 times, or the live 64x8 rule), cut it there and force an answer.
     - **On its own it beats the free run where loops are common:** R1 asvd-r95 33% → 48%, R1 W3
       44% → 47%, Qwen3 W4 56% → 59%, R1 wanda-50 53% → 56%, with 5–25% fewer tokens.
     - **Added to a 4k or 8k cap it changes accuracy by −0.1 points** pooled over 2,618 chains
       (95% CI −0.3 to +0.1), and saves only 0.1–0.5K tokens per chain.
     - **Why: loops start late.** The median onset is about 4–5K tokens, and half to three
       quarters start after 4K, so the 4k cap cuts them before they are detected.
     - The answer at the loop point is estimated by the forced answer at the last budget before
       it, which lags the loop by up to one budget step.
   - **Forcing the answer matters more than cutting early.** A cap at the 8k limit with a forced
     answer is as accurate as one at 4k: R1 base 71.9 vs 70.3; R1 W3 49.2 vs 49.4; Qwen3 W4 68.9
     vs 67.5. The 4k cap uses about 30% fewer tokens, so the 4k result is not a lucky pick.
   - **Stopping on the model's certainty (T26, 26 Dec, `scripts/entropy_stop_offline.py`): no better than a fixed limit.** The rule
     watches the mean entropy of the last W tokens. The best of 30 versions on the 300 fresh problems stops when the model is
     *uncertain* (W = 512, above base's median). Tested once on the main 360, against a fixed limit of the same average length:

     | Model | Stopped by the rule | Right | Fixed limit, same length | Gap (95% CI) |
     |---|---|---|---|---|
     | base | 67% | 61.1 | 61.7 | −0.6 (−2.9 to +1.5) |
     | asvd-r95 | 79% | 56.1 | 56.1 | +0.0 (−2.0 to +1.9) |
     | wanda-50 | 67% | 52.8 | 54.6 | −1.8 (−4.0 to +0.1) |
     | rtn-w3-g128 | 90% | 36.7 | 37.0 | −0.4 (−0.8 to +0.3) |
     | pooled | | | | **−0.7 (−1.8 to +0.3)** |

     The fixed scoring is hard on any rule (it pays for tokens up to the stop but gets the answer of an earlier limit). A side
     check without that handicap gives +0.7 (−0.0 to +1.5) for its own best version: at most a small gain. All offline.
   - **There is little left for any stopping rule (T15, 26 Dec, `scripts/ask_twice_offline.py`).** Even a perfect choice among the
     five saved limits, made knowing the right answer, adds only 4–5 points to forced@4k on the main 360 (4–9 on the fresh
     ones; AWQ W3 7–8), and part of that is lucky guessing. So a fix that must beat forced@4k by a clear margin has to change the model, as T25 does.
   - **"Ask twice" is no better than a fixed limit** (same script). Force an answer at 1,024, 2,048, ... and stop when two in a row agree:
     pooled gap to a fixed limit of the same length +0.3 (−0.6 to +1.2). Against forced@4k: base −0.3, asvd-r95 0.0, wanda-50 +1.1,
     rtn-w3 +0.3, at about the same number of tokens.
   - **Practical point:** when the live loop stop (64x8) fires, it should force an answer instead
     of scoring the chain as cut off. Forcing every cut-off chain
     (looping or at the limit) lifts R1 asvd-r95 from 50.6% to 64.4%.
7. **Lotfi's word penalty against a forced answer** (T13, 23–24 Dec, 360 problems, 8k limit, λ=3;
   `results/r1-1.5b/*/pen-lotfi*`, `scripts/penalty_compare.py`). "Forced" = no penalty, thinking
   cut at 4k and an answer forced. Paired differences, 95% CI.

   | R1 version | no fix | their penalty as published | same words, every form | forced@4k |
   |---|---|---|---|---|
   | AWQ W3 (Pile) | 16.1 | 42.5 | **53.9** | 51.9 |
   | base | 68.1 | 68.1 | 69.2 | 70.3 |
   | RTN W3 | 44.4 | 44.7 | 49.2 | 49.4 |
   | wanda-50 | 53.1 | 53.3 | 55.3 | 56.7 |
   | asvd-r95 | 50.6 | 56.4 | 61.4 | **63.9** |

   - **As published, it helps the most broken model a lot but loses to forcing an answer:** AWQ W3
     +26.4 points over no fix (+20.8 to +31.9), but −9.4 against forced (−14.7 to −4.2), with 38%
     more tokens (5.3K against 3.8K). It also loses on asvd-r95 (−7.5, −12.2 to −3.1) and RTN W3 (−4.7, −8.6 to −0.8).
   - **It does nothing for accuracy on base, RTN W3 or wanda-50** (0.0 to +0.3 points), though it
     saves 7–18% of tokens. asvd-r95 gains +5.8 (+0.6 to +10.8).
   - **Why it falls short: the list has only leading-space tokens.** On AWQ W3 it cuts those from
     23.3 to 1.5 per 1,000 tokens, but the line-start forms ("Wait", "But") stay at 14.2 (15.1
     before), and 41% of chains still never finish.
     The same holds on the others: line-start forms stay at 11–13 per 1,000 as published, and fall to
     1.1–1.3 with every form.
   - **With every form, the penalty ties with forcing on all four damaged models**, with 9–21% fewer tokens:
     - AWQ W3 +1.9 points (−2.5 to +6.1), 3.0K tokens against 3.8K.
     - RTN W3 −0.3 (−4.4 to +3.6), 2.9K against 3.2K.
     - wanda-50 −1.4 (−5.3 to +2.8), 2.4K against 2.7K.
     - asvd-r95 −2.5 (−6.7 to +1.7), 2.7K against 3.0K.
     - All four averaged: −0.6 (−2.6 to +1.5). As published: −6.2 (−8.5 to −4.0).
     - Base: −1.1 (−4.7 to +2.5) at about equal tokens.

     So we can't claim that forcing beats a well-built penalty.
   - **Covering every form beats the published list** on AWQ W3 (+11.4, +6.7 to +16.1), asvd-r95 (+5.0,
     +0.6 to +9.4) and RTN W3 (+4.4, +0.6 to +8.6); on wanda-50 +1.9 is within noise (−1.9 to +5.8).
   - **Doing both adds no accuracy over forcing alone** (all four averaged: 0.0, −2.1 to +2.1) but is
     the cheapest: 1.9–2.4K tokens.
   - **Random words don't help** (T14a, 24–25 Dec; `results/r1-1.5b/*/pen-rand-a` and `-b`). Same strength, same
     number of tokens, words about as common in full-size chains. All runs 360/360:

     | R1 version | no fix | hesitation words, every form | random list a | random list b |
     |---|---|---|---|---|
     | AWQ W3 (Pile) | 16.1 | 53.9 | 8.9 | 10.0 |
     | RTN W3 | 44.4 | 49.2 | 41.1 | 42.2 |
     | wanda-50 | 53.1 | 55.3 | 47.8 | 53.3 |
     | asvd-r95 | 50.6 | 61.4 | 41.9 | 50.8 |
     | base | 68.1 | 69.2 | 64.2 | 66.7 |

     - **The gain comes from the hesitation words, not from penalising any 54 common tokens.** Averaged over the four
       damaged models, hesitation words beat list a by 20.0 points (17.4 to 22.7) and list b by 15.8 (13.3 to 18.5). On
       wanda-50 alone the gap to list b is within noise (+1.9, −2.2 to 6.1). Lotfi's control agrees, with rare words.
     - **How much random words hurt depends on the list.** Against no fix, list a loses 6.1 points (3.9 to 8.4) and list b
       1.9 (−0.3 to 4.2). Both hurt AWQ W3 clearly (−7.2 and −6.1); list b does nothing to wanda-50 or asvd-r95 (+0.3 each).
     - The harm is in stopping: made to answer at 4k, both lists score as without a penalty (−0.2 and −0.8 on average, both
       intervals include 0). A likely reason, not tested: the lists contain wrap-up words ("Therefore", "The", " so", " then").
     - So the placebo isn't fully neutral. Quote the penalty's gain against no fix, not the larger gap to the placebo.
   - **Every good fix on AWQ W3 lands at 52–55%, far below base's ~70%.** Not stopping explains the drop
     from there to 16%; the remaining gap is real damage that neither fix repairs.
   - **The had-it share falls as chains finish:** AWQ W3 53% → 37% (published) → 16% (every form),
     as expected if it measures not stopping.
   - **Limits:** one strength for most runs, λ=1 also on AWQ W3 (39.2%); they report the best of 8.
     One sample per problem. A tie here means within about 4–6 points per model, not proven equal. Some
     chains still loop without these words ("60 is 2/3 of 90? No, 60 is 2/3 of 90?").
8. **The method checks hold up.**
   - The answer detector is about 80% precise after its fix; two blind labellers agreed 42/42.
     A third blind labeller agreed with them on 38 of 40 (27 Dec). All three are Claude models; no person has checked it.
   - **It works on AWQ too, and Lotfi's rise survives the correction** (27 Dec, `data/validation/awq/`, rules fixed first, two blind Claude
     labellers, 98% agreement). 34 of 40 AWQ flags are real (85%, 71–93%). With false flags out and missed ones in, the had-it share is
     49% for AWQ W3 against 22% at full size (+27 points, 15 to 38), and 46% against 23% for the library's AWQ at 32k (+23, 6 to 39).
     The raw shares are 3 to 11 points too high. Quote raw and corrected together.
   - Continuing cut-off chains to 32k matches fresh 32k runs.
   - KV-int4 is within 1 point of base.
   - AWQ halves R1's 3-bit drift from full size compared with RTN (KL 0.113 against 0.226).
   - **The drift check misses the stopping failure.** AWQ W3 on Pile (as Lotfi) gives KL 0.121 and 88.0%
     top-1 agreement, against 0.113 and 87.9% on R1's own chains (26 Nov, CPU,
     `scripts/rtn_drift_check.py`).
   - We read that as "calibration text barely matters". **T01 shows that was wrong:** the two
     differ by 25.6 points in the free run. An average over 4 chains' first 768 tokens doesn't
     test the moment the model should stop, so don't use KL alone to judge a compressed model.
   - **The Hugging Face engine shows no gap to vLLM on R1-1.5B** (T07, now all 360): `base-hf` 67.8% against 68.1%, −0.3 points (−4.2 to +3.9). The −3.7 at
     189 problems was within noise. On the same engine KV int4 costs 0.6 points (−3.3 to +4.4): no clear effect.
9. **One attempt per problem is good enough for the averages, less so for the can't-stop share** (T10, 28 Dec, partly done;
   `results/r1-1.5b/*/none-vote4`, `scripts/vote_stats.py`).
   - **Averages move by about 3 points between attempts:** full size 66.9 to 70.0% over four attempts at all 360 problems. The saved single run (68.1%) equals their mean.
   - **The share moves more.** Swapping in each of the four full-size attempts (compressed runs unchanged) gives low rank 57 to 75%, AWQ W3 62 to 68%,
     RTN W3 9 to 17%, wanda-50 4 to 18%. Low rank's spread of 17 points is over the 15 we set as a warning, but **none of these four crosses 50%**. Quote the
     660-problem figures for low rank. Attempt 1 has the same seed as our saved full-size run (105 of 360 chains identical), so it is not a fresh repeat. Only the full-size side is tested: the compressed attempts have no forced answers yet.
   - **The had-it share is noisy too:** 19 to 29% for full size over four attempts. AWQ W3 stays at 61 to 63%, so the rise is far outside that noise.
   - **A majority vote of four helps but costs four times the tokens:** full size +8.8 points (6.7 to 11.0), RTN W3 +11.3 (8.5 to 14.1), AWQ W3 +22.6 (19.0 to 26.4).
     For AWQ W3 it is still 19.7 points (14.2 to 25.4) below one chain cut at 4k and forced.
   - **Not finished:** RTN W3 has 235 problems (all MATH-500, 35 GSM8K, no AIME) and AWQ W3, our simpler version, 295 (no AIME). Compare them only with full size on the same problems.

## How Lotfi et al. count the 52%

Checked on 2026-11-26 against arXiv 2606.00206v1, Sections 3, 4.2, 5.3 and A.1–A.3.

**Their definition**
- **What counts:** "Overthinking" is when the model "reaches the correct solution at some
  point in its chain of thought but does not commit to it as the final answer".
- **Denominator:** **all wrong answers** on MATH-500 (500 problems). Every error gets exactly
  one category: overthinking, logical, arithmetic, or formatting/other.
- **The two numbers:**
  - Full size (BF16): 19 of 72 errors = 26%.
  - AWQ 3-bit: 139 of 265 errors = **52%**.
  - Model: R1-Distill-Qwen-1.5B.
- **Detection:** a GPT-5 judge, with its prompt tuned to over 95% agreement with human labels
  on a hand-annotated subset. Prompt in Appendix D.
- **Not stated:**
  - the length limit (their AWQ W3 answers average 23.4K tokens, so it is at least 32K);
  - how cut-off chains are handled;
  - samples per problem;
  - whether quantization runs on real low-bit kernels.
- **Settings:**
  - temperature 0.6, top-p 0.95, the same boxed-answer prompt as ours;
  - weight-only, group size 128;
  - **AWQ calibrated on Pile (general text), 128 × 512 tokens**;
  - GPTQ on NuminaMath reasoning traces.

**Their other configurations** (R1-1.5B, MATH-500)

| Version | Right | Overthinking / errors | Share | Mean length |
|---|---|---|---|---|
| BF16 | 85.6% | 19 / 72 | 26% | 5.2K |
| GPTQ W3 | 71.6% | 39 / ~142 | **~27%** | 6.8K |
| FlatQuant W4A4KV4 | 66.4% | 64 / 168 | 38% | 8.0K |
| AWQ W3 | 47.0% | 139 / 265 | **52%** | 23.4K |

**Ours, counted the same way** (R1-1.5B; MATH-500 is 200 of their 500; denominator = all wrong
answers, cut-off chains included; `scripts/lotfi_definition.py`)

| Limit | Version | Right | Errors (cut off) | Strict | Loose (ours) | Any mention* |
|---|---|---|---|---|---|---|
| 32k | base | 82.5% | 35 (3) | 0% | **26%** | 49% |
| 32k | rtn-w4 | 80.0% | 40 (12) | 10% | 32% | 45% |
| 32k | rtn-w3 | 55.0% | 90 (45) | 9% | **24%** | 34% |
| 32k | wanda-50 | 61.5% | 77 (42) | 10% | 38% | 40% |
| 32k | awq-w4 (Pile) | 85.5% | 29 (10) | 7% | 17% | 41% |
| 32k | awq-w3-ind (own chains) | 50.5% | 99 (74) | 18% | 44% | 53% |
| 32k | **awq-w3 (Pile, as Lotfi)** | 16.5% | 167 (159) | 40% | **65%** | 60% |
| 8k | asvd-r95 | 59.0% | 82 (77) | 10% | 48% | 45% |
| 8k | base | 77.5% | 45 (37) | 7% | 36% | 47% |
| 8k | rtn-w3 | 52.0% | 96 (76) | 10% | 24% | 33% |
| 8k | awq-w4 (Pile) | 74.5% | 51 (45) | 18% | 41% | 47% |
| 8k | awq-w3-ind (own chains) | 45.5% | 109 (96) | 17% | 47% | 54% |
| 8k | **awq-w3 (Pile, as Lotfi)** | 13.5% | 173 (170) | 36% | **64%** | 60% |

\*"Any mention" = the gold answer string appears anywhere in the reasoning. This is crude and
inflated for short answers like "2"; it is an upper bound on a lenient judge.

**What this means**
1. **Same definition, same baseline.** At 32k our full-size share is 26%, exactly theirs. The
   gap under RTN W3 is not a counting difference: W3 is at or below base under all three
   detector strictnesses.
2. **The 52% is specific to AWQ W3.** In their own data GPTQ W3 stays at about 27%. AWQ W3 is
   also their most damaged model: 47.0% right against our RTN W3's 55%, and answers 4.5×
   longer than base.
3. **Working hypothesis:** the overthinking share tracks how far a model runs on or loops, not
   quantization as such. Our pruning and low-rank runs, which run long, also show 38–48%.
   **T01 supports this:** AWQ W3 on Pile runs on the most and has the highest share (64% at 8k).
   RTN W3 doesn't fit: 38% of its MATH-500 chains are cut off at 8k, yet its share is only 24%.
4. **Remaining differences from their setup** (T02 rules out the length limit as the reason for our
   lower accuracy: 16.5% against their 47.0% at 32k):
   - AWQ calibration: theirs is Pile general text. **Done 26 Nov:** our main AWQ settings now use
     Pile too, and `awq-w3-g128-ind` keeps in-domain chains for comparison. The amount doesn't close the gap either (T21).
   - **Our own AWQ code: it differs from the AutoAWQ library** (26 Dec, finding 3). T23 shows that AutoAWQ's defaults are not the reason; the original llm-awq recipe is untested (28 Dec).
   - The luck of the calibration draw: ours range from 9 to 39% at 32k.
   - The GPT-5 judge against our rule.
   - 200 against 500 MATH-500 problems.
   - BF16 against our fp16.

## Results snapshot

Generated by `python scripts/ledger_table.py --vs-base` on 2026-12-29.
- **n:** problems scored.
- **CI:** Wilson 95% interval.
- **cut:** no answer because the chain hit the limit, including loop stops.
- **had-it:** the share of wrong answers whose reasoning contained the right answer (loose rule,
  about 80% precise).
- **forced@4k:** accuracy when the thinking is cut at 4,096 tokens and an answer is forced. An
  (n=…) note means it covers fewer problems than the free run.
- **vs base:** a paired bootstrap on the problems both runs share.

All runs use one sample per problem and the 8k limit (`results`, and `results-heldout` for the 300 fresh problems), or the 32k continuation on
MATH-500 (`results-32k-ext`).

| root | model | setting | n | right % (95% CI) | cut % | had-it % of errors | forced@4k % | vs base, pts (95% CI) |
|---|---|---|---|---|---|---|---|---|
| results | qwen3-1.7b | asvd-r80 | 120 | 0.0 (0.0–3.1) | 100.0 | 10.0 | – | -51.7 (-60.8 to -42.5), n=120 |
| results | qwen3-1.7b | asvd-r85 | 120 | 17.5 (11.7–25.3) | 80.8 | 17.2 | – | -34.2 (-42.5 to -25.8), n=120 |
| results | qwen3-1.7b | asvd-r90 | 120 | 40.0 (31.7–48.9) | 60.0 | 11.1 | – | -11.7 (-17.5 to -6.7), n=120 |
| results | qwen3-1.7b | asvd-r95 | 360 | 64.7 (59.7–69.5) | 29.2 | 31.5 | 71.7 | -3.1 (-6.4 to +0.0), n=360 |
| results | qwen3-1.7b | base | 360 | 67.8 (62.8–72.4) | 27.5 | 33.6 | 73.3 | |
| results | qwen3-1.7b | rtn-w3-g128 | 360 | 0.8 (0.3–2.4) | 89.2 | 2.2 | – | -66.9 (-71.7 to -61.9), n=360 |
| results | qwen3-1.7b | rtn-w4-g128 | 360 | 52.5 (47.3–57.6) | 45.0 | 39.8 | 63.6 | -15.3 (-19.7 to -10.8), n=360 |
| results | qwen3-1.7b | wanda-30 | 360 | 65.0 (59.9–69.7) | 28.3 | 33.3 | 68.6 | -2.8 (-6.1 to +0.3), n=360 |
| results | qwen3-1.7b | wanda-50 | 360 | 26.7 (22.4–31.5) | 64.2 | 29.2 | 44.7 | -41.1 (-46.4 to -35.8), n=360 |
| results | r1-1.5b | asvd-r80 | 120 | 0.0 (0.0–3.1) | 96.7 | 3.3 | 4.2 | -51.7 (-60.8 to -42.5), n=120 |
| results | r1-1.5b | asvd-r85 | 120 | 1.7 (0.5–5.9) | 96.7 | 18.6 | – | -50.0 (-59.2 to -40.8), n=120 |
| results | r1-1.5b | asvd-r90 | 120 | 23.3 (16.7–31.7) | 70.8 | 20.7 | 38.3 | -28.3 (-36.7 to -19.2), n=120 |
| results | r1-1.5b | asvd-r95 | 360 | 50.6 (45.4–55.7) | 44.7 | 37.6 | 63.9 | -17.5 (-22.5 to -12.8), n=360 |
| results | r1-1.5b | awq-w3-g128 | 360 | 16.1 (12.7–20.3) | 80.3 | 53.3 | 51.9 | -51.9 (-57.2 to -46.7), n=360 |
| results | r1-1.5b | awq-w3-g128-ind | 360 | 41.7 (36.7–46.8) | 48.6 | 35.7 | 54.7 | -26.4 (-31.4 to -21.7), n=360 |
| results | r1-1.5b | awq-w3-lib-d0 | 360 | 31.4 (26.8–36.4) | 65.0 | 40.1 | 55.6 | -36.7 (-41.7 to -31.4), n=360 |
| results | r1-1.5b | awq-w3-lib-d1 | 360 | 12.2 (9.2–16.0) | 86.1 | 48.7 | 51.4 | -55.8 (-61.1 to -50.8), n=360 |
| results | r1-1.5b | awq-w3-lib-d2 | 360 | 18.9 (15.2–23.3) | 79.2 | 49.3 | 55.0 | -49.2 (-54.4 to -43.9), n=360 |
| results | r1-1.5b | awq-w3-mid-d0 | 360 | 39.2 (34.3–44.3) | 54.2 | 35.6 | 51.4 | -28.9 (-33.9 to -23.9), n=360 |
| results | r1-1.5b | awq-w3-mid-d1 | 360 | 34.7 (30.0–39.8) | 60.3 | 43.4 | 54.4 | -33.3 (-38.6 to -28.1), n=360 |
| results | r1-1.5b | awq-w3-mid-d2 | 360 | 28.3 (23.9–33.2) | 67.2 | 43.0 | 55.6 | -39.7 (-45.0 to -34.4), n=360 |
| results | r1-1.5b | awq-w3-own61-d0 | 360 | 42.2 (37.2–47.4) | 50.8 | 38.0 | 56.4 | -25.8 (-31.1 to -20.8), n=360 |
| results | r1-1.5b | awq-w3-own61-d1 | 360 | 39.4 (34.5–44.6) | 54.7 | 41.3 | 54.7 | -28.6 (-33.6 to -23.3), n=360 |
| results | r1-1.5b | awq-w3-own61-d2 | 360 | 43.1 (38.0–48.2) | 48.9 | 35.6 | 54.7 | -25.0 (-30.0 to -20.0), n=360 |
| results | r1-1.5b | awq-w3-pile-128 | 360 | 28.6 (24.2–33.5) | 66.7 | 46.7 | 56.7 | -39.4 (-44.4 to -34.2), n=360 |
| results | r1-1.5b | awq-w3-pile-128-d1 | 360 | 11.1 (8.3–14.8) | 88.3 | 52.5 | 50.8 | -56.9 (-62.2 to -51.9), n=360 |
| results | r1-1.5b | awq-w3-pile-128-d2 | 360 | 12.5 (9.5–16.3) | 86.9 | 53.0 | 52.8 | -55.6 (-60.8 to -50.6), n=360 |
| results | r1-1.5b | awq-w3-pile-d1 | 360 | 20.0 (16.2–24.4) | 78.3 | 47.9 | 53.1 | -48.1 (-53.6 to -42.8), n=360 |
| results | r1-1.5b | awq-w3-pile-d2 | 360 | 21.1 (17.2–25.6) | 76.1 | 46.1 | 50.8 | -46.9 (-52.2 to -41.7), n=360 |
| results | r1-1.5b | awq-w3-stop-d0 | 360 | 36.1 (31.3–41.2) | 58.3 | 42.2 | 57.2 | -31.9 (-36.9 to -26.9), n=360 |
| results | r1-1.5b | awq-w3-stop-d1 | 360 | 45.3 (40.2–50.4) | 45.0 | 29.4 | 55.0 | -22.8 (-27.5 to -18.1), n=360 |
| results | r1-1.5b | awq-w3-stop-d2 | 360 | 41.9 (37.0–47.1) | 48.3 | 31.1 | 56.4 | -26.1 (-31.1 to -21.1), n=360 |
| results | r1-1.5b | awq-w4-g128 | 360 | 65.8 (60.8–70.5) | 28.1 | 26.0 | 69.2 | -2.2 (-6.1 to +1.7), n=360 |
| results | r1-1.5b | base | 360 | 68.1 (63.1–72.7) | 24.2 | 26.1 | 70.3 | |
| results | r1-1.5b | base-hf | 360 | 67.8 (62.8–72.4) | 25.3 | 24.1 | 70.8 | -0.3 (-4.2 to +3.9), n=360 |
| results | r1-1.5b | kv-int4 | 360 | 67.2 (62.2–71.9) | 25.6 | 26.3 | 71.4 | -0.8 (-4.7 to +3.1), n=360 |
| results | r1-1.5b | rtn-w3-g128 | 360 | 44.4 (39.4–49.6) | 41.1 | 17.5 | 49.4 | -23.6 (-28.6 to -18.9), n=360 |
| results | r1-1.5b | rtn-w4-g128 | 360 | 65.6 (60.5–70.3) | 26.7 | 20.2 | 69.7 | -2.5 (-6.4 to +1.4), n=360 |
| results | r1-1.5b | svd-r80 | 360 | 0.0 (0.0–1.1) | 85.3 | 0.0 | – | -68.1 (-72.8 to -63.3), n=360 |
| results | r1-1.5b | svd-r95 | 120 | 0.0 (0.0–3.1) | 94.2 | 0.0 | – | -51.7 (-60.8 to -42.5), n=120 |
| results | r1-1.5b | wanda-30 | 360 | 66.1 (61.1–70.8) | 25.8 | 18.9 | 70.0 | -1.9 (-5.6 to +1.7), n=360 |
| results | r1-1.5b | wanda-50 | 360 | 53.1 (47.9–58.2) | 30.3 | 23.7 | 56.7 | -15.0 (-19.2 to -11.1), n=360 |
| results | r1-7b | asvd-r95 | 360 | 78.3 (73.8–82.3) | 16.4 | 25.6 | 78.6 | -1.4 (-4.7 to +1.9), n=360 |
| results | r1-7b | awq-w3-g128 | 360 | 75.3 (70.6–79.5) | 17.8 | 19.1 | 75.0 | -4.4 (-8.1 to -0.8), n=360 |
| results | r1-7b | base | 360 | 79.7 (75.3–83.6) | 16.4 | 26.0 | 77.8 | |
| results | r1-7b | rtn-w3-g128 | 360 | 53.9 (48.7–59.0) | 43.1 | 35.5 | 69.2 | -25.8 (-30.6 to -21.1), n=360 |
| results | r1-7b | wanda-50 | 360 | 74.7 (70.0–78.9) | 18.9 | 22.0 | 76.1 | -5.0 (-8.1 to -1.9), n=360 |
| results-heldout | qwen3-1.7b | base | 244 | 80.3 (74.9–84.8) | 18.4 | 62.5 | – | |
| results-heldout | r1-1.5b | asvd-r95 | 300 | 54.7 (49.0–60.2) | 41.3 | 48.5 | 75.0 | -23.0 (-28.7 to -17.7), n=300 |
| results-heldout | r1-1.5b | awq-w3-g128 | 300 | 16.7 (12.9–21.3) | 82.7 | 62.8 | 66.3 | -61.0 (-67.0 to -55.0), n=300 |
| results-heldout | r1-1.5b | base | 300 | 77.7 (72.6–82.0) | 15.3 | 31.3 | 79.0 | |
| results-heldout | r1-1.5b | rtn-w3-g128 | 300 | 54.7 (49.0–60.2) | 37.3 | 25.7 | 57.0 | -23.0 (-28.7 to -17.7), n=300 |
| results-heldout | r1-1.5b | wanda-50 | 300 | 60.7 (55.0–66.0) | 29.0 | 30.5 | 69.7 | -17.0 (-22.3 to -11.7), n=300 |
| results-heldout | r1-7b | base | 300 | 86.7 (82.4–90.1) | 10.3 | 37.5 | 87.7 | |
| results-heldout | r1-7b | rtn-w3-g128 | 300 | 62.0 (56.4–67.3) | 36.7 | 46.5 | 76.0 | -24.7 (-30.0 to -19.7), n=300 |
| results-32k-ext | r1-1.5b | awq-w3-g128 | 200 | 16.5 (12.0–22.3) | 79.5 | 64.7 | – | -66.0 (-73.0 to -59.0), n=200 |
| results-32k-ext | r1-1.5b | awq-w3-g128-ind | 200 | 50.5 (43.6–57.4) | 37.0 | 44.4 | – | -32.0 (-38.5 to -25.0), n=200 |
| results-32k-ext | r1-1.5b | awq-w3-lib-d0 | 200 | 33.5 (27.3–40.3) | 63.0 | 51.9 | – | -49.0 (-56.5 to -42.0), n=200 |
| results-32k-ext | r1-1.5b | awq-w3-lib-d1 | 200 | 15.5 (11.1–21.2) | 83.0 | 57.4 | – | -67.0 (-73.5 to -60.5), n=200 |
| results-32k-ext | r1-1.5b | awq-w3-lib-d2 | 200 | 18.0 (13.3–23.9) | 80.5 | 59.8 | – | -64.5 (-71.5 to -57.5), n=200 |
| results-32k-ext | r1-1.5b | awq-w3-pile-128 | 200 | 39.0 (32.5–45.9) | 55.5 | 61.5 | – | -43.5 (-51.0 to -36.0), n=200 |
| results-32k-ext | r1-1.5b | awq-w3-pile-128-d1 | 200 | 12.5 (8.6–17.8) | 87.0 | 60.6 | – | -70.0 (-76.5 to -63.5), n=200 |
| results-32k-ext | r1-1.5b | awq-w3-pile-128-d2 | 200 | 9.0 (5.8–13.8) | 89.5 | 63.2 | – | -73.5 (-79.5 to -67.5), n=200 |
| results-32k-ext | r1-1.5b | awq-w4-g128 | 200 | 85.5 (80.0–89.7) | 5.0 | 17.2 | – | +3.0 (-2.5 to +8.5), n=200 |
| results-32k-ext | r1-1.5b | base | 200 | 82.5 (76.6–87.1) | 1.5 | 25.7 | – | |
| results-32k-ext | r1-1.5b | rtn-w3-g128 | 200 | 55.0 (48.1–61.7) | 22.5 | 24.4 | – | -27.5 (-34.0 to -20.5), n=200 |
| results-32k-ext | r1-1.5b | rtn-w4-g128 | 200 | 80.0 (73.9–85.0) | 6.0 | 32.5 | – | -2.5 (-7.5 to +2.5), n=200 |
| results-32k-ext | r1-1.5b | wanda-50 | 200 | 61.5 (54.6–68.0) | 21.0 | 37.7 | – | -21.0 (-27.5 to -15.0), n=200 |
| results-32k-ext | r1-7b | awq-w3-g128 | 200 | 87.0 (81.6–91.0) | 3.0 | 26.9 | – | -7.0 (-11.5 to -3.0), n=200 |
| results-32k-ext | r1-7b | base | 200 | 94.0 (89.8–96.5) | 1.0 | 16.7 | – | |
| results-32k-ext | r1-7b | rtn-w3-g128 | 200 | 67.0 (60.2–73.1) | 29.5 | 43.9 | – | -27.0 (-33.5 to -20.5), n=200 |
| results-32k-ext | r1-7b | rtn-w4-g128 | 200 | 94.0 (89.8–96.5) | 0.0 | 41.7 | – | +0.0 (-3.5 to +3.5), n=200 |
| results-32k-ext | r1-7b | wanda-50 | 200 | 84.5 (78.8–88.9) | 8.0 | 38.7 | – | -9.5 (-14.5 to -5.0), n=200 |

Not in the table:
- `svd-*` and `asvd-r80/r85` are broken and kept only as a record.
- `none-vote4` runs (T10, four attempts per problem): see finding 9 and `scripts/vote_stats.py`.

## Task board

Priority: **P0** blocks the paper, **P1** expected by reviewers, **P2** nice to have. GPU-h are
Kaggle T4×2 session hours. Status: `todo` / `running` / `done` / `blocked`.

| ID | Task | Owner | Pri | GPU-h | Status | Output folder |
|---|---|---|---|---|---|---|
| T01 | R1 AWQ main runs + forced answers (`r1-awq.yaml r1-awq-main`): W3 and W4 on Pile (as Lotfi), W3 on in-domain chains | Lead | P0 | 6 | done 2026-12-22 (360/360 each, forced answers at all 5 budgets) | `results/r1-1.5b/awq-*` |
| T02 | R1 AWQ 32k extend on MATH-500 (`r1-awq-extend`), all three AWQ versions | Lead | P0 | 6 | done 2026-12-23 (200/200 each) | `results-32k-ext/r1-1.5b/awq-*` |
| T03 | 2-GPU (tensor-parallel) support for 7–8B models | A | P0 | 1 (test) | **done**: reviewed and merged into main 2026-12-27 (reported runs used it) | code |
| T04 | R1-Distill-Qwen-7B + forced answers. First base, awq-w3, rtn-w3, then a checkpoint with the lead; then asvd-r95, wanda-50, awq-w4 | A | P0 | ~20–30 (guess; T03 measures) | running: base, rtn-w4 and awq-w3 free runs reported 2026-12-25; **all of A's files pushed 2026-12-27 and imported to `results-7b-a/`**, no forced answers in them except for two penalty runs. Forced answers for base, rtn-w3 and wanda-50 prepared by the Lead (`configs/r1-7b-forced.yaml`, rules in `docs/briefs/r1-7b-forced.md`), superseded. **27 Dec: the Lead reruns everything from scratch** (`configs/r1-7b-main.yaml`, two sessions). **Session A done 27 Dec 21:30** (base, asvd-r95, wanda-50); session B done 22:40 (rtn-w3, awq-w3). All five settings complete | `results/r1-7b/*` (Lead), `results-7b-a/*` (A's files) |
| T05 | Second 8B model (Qwen3-8B if fast enough): base, awq-w3, rtn-w4 | A | P1 | set by its speed test | todo. Proposed 2026-12-25: use R1-Distill-**Llama-8B** instead, see Decisions | `results/qwen3-8b/*` |
| T06 | 7B 32k extend for base and the worst setting | A | P1 | ~6 | **done** 2026-12-27 (base, rtn-w4, rtn-w3, awq-w3, wanda-50; 200/200 each) | `results-32k-ext/r1-7b/*` |
| T07 | Finish R1 base-hf (171 problems) | B | P1 | 3 | **done** 2026-12-28 (360/360, forced answers at all 5 budgets): no engine gap | `results/r1-1.5b/base-hf` |
| T08 | Qwen3 leftovers: wanda-30 (87 left); forced answers for wanda-50, wanda-30 and W4's last 22 | B | P1 | 4 | **done** 2026-12-28 (wanda-30, wanda-50 and rtn-w4 at 360/360, forced answers at all 5 budgets) | `results/qwen3-1.7b/*` |
| T09 | Qwen3 asvd-r95, awq-w4 + forced answers | B | P1 | 5 | low rank **done** 2026-12-28 (360/360, forced at all 5 budgets): too small to split. AWQ not run; open, use `awq-w3-lib-d0` or a library W4 | `results/qwen3-1.7b/{asvd-r95,awq-w4-g128}` |
| T09a | R1 asvd-r95 forced answers for the other 240 problems (`r1-penalty3.yaml`; was part of T09) | Lead | P1 | 0.7 | done 2026-12-24 (all 360) | `results/r1-1.5b/asvd-r95/none/budget_*` |
| T10 | Variance and voting: R1 base, awq-w3, rtn-w3 with 4 samples and forced answers (`member-b-vote4.yaml`) | B | P1 | ~18 | **partly done** 2026-12-28: base complete (1,440 answers, forced at 4k and 8k); rtn-w3 235 of 360 problems and awq-w3 (our simpler version) 295, both without forced answers. Open to anyone | `results/r1-1.5b/*/none-vote4` |
| T11 | Human check of the answer detector: 40 rows, labelled in the browser with `data/validation/label_page.py --name lead`, scored with `score_human.py` | Lead (was B) | P0 | 0 | page and scorer ready 2026-12-27, made easier to read the same evening before any label was saved (real maths, one-line questions; same 40 spans and same rule), **no human check yet:** the lead decided not to label by hand. A fresh, blind Claude Opus 5.6 did it instead and agrees with the first Claude labels on 38 of 40 (kappa 0.90, `model_check_opus56.csv`). Open to any person with about an hour. **AWQ chains checked 2026-12-27** by two blind Claudes: detector holds, rise holds (`data/validation/awq/`). A second person would add human-against-human agreement | `data/validation/human_check_<name>.csv` |
| T12 | LLM judge over all runs on Kaggle (`crs.run judge`) | open (was B) | P1 | 2 | todo | `outcome_judged` |
| T13 | Lotfi's word penalty on R1 (`r1-penalty.yaml`): their exact list on awq-w3, base, rtn-w3, wanda-50, asvd-r95; every word form on all five; λ=1 on awq-w3 | Lead | P0 | 10.6 | done 2026-12-24 (11 runs, 360/360 each, all with forced answers at 4k and 8k; two sessions, `r1-penalty.yaml` and `r1-penalty2.yaml`) | `results/r1-1.5b/*/pen-lotfi*` |
| T14 | Penalty controls: pen-mined, pen-entropy on R1 rtn-w3 + base | open (was B) | P2 | 5 | todo (unblocked; use Lotfi's list, see the brief) | `results/r1-1.5b/*/pen-{mined,entropy}` |
| T14a | Random-word placebo for `pen-lotfi-all`: two lists (`pen-rand-a/b`) on awq-w3, rtn-w3, asvd-r95, wanda-50, base (`r1-penalty3.yaml`; was part of T14) | Lead | P0 | ~9 | done 2026-12-25 (both lists on all five, 360/360, with forced answers at 4k and 8k) | `results/r1-1.5b/*/pen-rand-*` |
| T15 | Our fix: early stop. Offline v1 (repeated answer) and v2 (loop stop) are done, as are entropy (T26) and "ask twice": none beats a 4k budget with a forced answer, because loops start too late to matter under a cap. Next: decide whether the fix is simply "budget + forced answer", or use T25 if it works (entropy, T26, does not; T24 is dropped) | Lead | P0 | 0 → 6 | in progress | `scripts/stop_rule_offline.py`, `scripts/loop_stop_offline.py`, `scripts/ask_twice_offline.py` |
| T16 | Bootstrap CIs and paired tests in every report table (`ledger_table.py` is a start) | Lead | P1 | 0 | mostly done: every table has intervals, and the main claim is tested between methods (`share_compare.py`, 26 Dec). T23 agrees (65%, 56 to 73) | `reports/` |
| T17 | Paper outline, figure 1 (outcome mix by method), related-work list | Lead | P0 | 0 | related work done 2026-12-24 (`docs/RELATED_WORK.md`); full draft pushed 28 Dec (`paper/main.pdf`; rebuild with `bash paper/build_pdf.sh`) | `paper/` |
| T18 | The main comparison on 300 fresh MATH-500 problems: base, awq-w3, rtn-w3, asvd-r95, wanda-50 + forced answers (`heldout.yaml`) | Lead (from B, 25 Dec) | P0 | 5.1 | **done** 26 Dec: the main claim holds, pruning is in between | `results-heldout/r1-1.5b/*` |
| T19 | AWQ W3 again with other calibration text (`r1-awq-draws.yaml`): two more draws of Pile and three of R1's own chains, 61 blocks each, plus 128 blocks of Pile. Read with `scripts/calib_draws.py` | Lead | P0 | ~9 (cap 10) | done 2026-12-25 (six runs, 360/360, forced answers at all 5 budgets). Both claims hold | `results/r1-1.5b/awq-w3-pile-*`, `results/r1-1.5b/awq-w3-own61-*` |
| T21 | AWQ W3 with 128 blocks of Pile, the amount Lotfi report: two more draws, then all three to 32k on MATH-500 (`r1-awq-128.yaml`). Read with `scripts/calib_draws.py`, questions 5–7 | Lead | P1 | ~8 (cap 10) | **done** 2026-12-26 (two draws 360/360 with forced answers, all three to 32k 200/200). Can't-stop claim holds; no clear effect of the amount; still differs from Lotfi | `results-32k-ext/r1-1.5b/awq-w3-pile-128*`, `results/r1-1.5b/awq-w3-pile-128-d*` |
| T22 | Our method: AWQ W3 calibrated on the moments where the full-size model stops thinking, against the middle of the same chains, three draws each (`r1-awq-stop.yaml`, `r1-awq-stop2.yaml`). Read with `scripts/stop_calib.py` | Lead | P0 | ~6.5 (cap 8.5) | **done** 2026-12-26 (six runs, 360/360, forced answers at all 5 budgets): NO CLEAR DIFFERENCE, +7.0 (−0.5 to +14.6). No fourth draw | `results/r1-1.5b/awq-w3-stop-*`, `results/r1-1.5b/awq-w3-mid-*` |
| T23 | AWQ W3 exactly as the AutoAWQ library makes it: three draws of Pile, forced answers, all three to 32k on MATH-500 (`r1-awq-lib.yaml`). Read with `scripts/calib_draws.py`, questions 8–10 | Lead | P0 | ~9 (cap 10.5) | **done** 2026-12-27 (all runs complete): can't stop HOLDS, no clear difference from our AWQ, had-it share matches Lotfi, accuracy differs | `results/r1-1.5b/awq-w3-lib-*`, `results-32k-ext/r1-1.5b/awq-w3-lib-*` |
| T24 | Our fix, idea "push to finish": a bonus on `</think>` that grows with length, against a constant one and forced@4k (asvd-r95, wanda-50, rtn-w3, base). Rules in `docs/briefs/new-ideas.md` | – | – | ~11 | **dropped** 2026-12-26, never run (little room left for stopping rules, finding 6) | `results/r1-1.5b/*/end-*`, `results-heldout/r1-1.5b/{asvd-r95,base}/end-*` |
| T25 | Our fix, idea "protect the stopping layers": asvd-r95 with 7 of 28 layers left at full size, four blocks against an evenly spread control. Rules in `docs/briefs/new-ideas.md` | A | P0 | ~8 | todo | `results-heldout/r1-1.5b/asvd-r95-keep-*`, `results/r1-1.5b/asvd-r95-keep-*` |
| T26 | Our fix, idea "notice when thinking stops helping": stop on saved entropy, offline, against fixed limits at equal length. Rules in `docs/briefs/new-ideas.md` | Lead (from A, 26 Dec) | P1 | 0 | **done** 2026-12-26: no better than a fixed limit | `scripts/entropy_stop_offline.py` |
| T27 | The swap test: after 2,048 thinking tokens, full-size and shrunk model continue each other's thinking (`r1-swap.yaml`): asvd-r95 (main pair), rtn-w3 (contrast), asvd-r95 at 1,024. Read with `scripts/swap_test.py` | Lead | P0 | ~5–6 (cap 8.2) | **done** 2026-12-27 for low rank and RTN W3 (six runs complete): THE MODEL for both. AWQ group (library, three draws) done 2026-12-27: THE MODEL, 77% (72 to 83) | `results-swap/r1-1.5b/*` |
| T28 | Stronger low rank on R1-7B: asvd-r90 and asvd-r85, free and forced, 360 main + 300 fresh problems, with forced answers for base and asvd-r95. Rules and steps in `docs/briefs/r1-7b-lowrank.md`, read with `scripts/lowrank_7b.py` | A | P0 | ~3–4 on one A100 (guess) | **done** 2026-12-27: asvd-r80 (added by rule 4) CAN'T STOP, 70% (59 to 80); r90 and r85 too mild | `results-7b-lowrank/*` |
| T29 | Repeat of the 7B rounding result on the 300 fresh problems: base and rtn-w3-g128, free and forced (`r1-7b-fresh.yaml`). Rules in `docs/briefs/r1-7b-fresh.md` | Lead | P0 | ~5 (cap 8) | **done** 2026-12-28 (300/300 each): sizes DIFFER, share at 7B UNCLEAR (53%, 37 to 68) | `results-heldout/r1-7b/{base,rtn-w3-g128}` |
| T30 | Low rank in a second family: Qwen3-1.7B at 90, 85 and 80% of the rank. Step 1 finds a level that hurts (120 problems, free), step 2 tests it on 660, free and forced (`qwen3-lowrank.yaml`, `scripts/lowrank_qwen3.py`). Rules in `docs/briefs/qwen3-lowrank.md` | Lead | P0 | ~4.5 + ~8 | **step 1 done** 2026-12-29: the rule picks **85%** (17.5% right against 51.7%). Step 2 not launched: needs a go-ahead, GPU hours (reset Sat 2 Jan 05:00) and a new Kaggle sign-in | `results/qwen3-1.7b/asvd-r{90,85,80}`, `results-heldout/qwen3-1.7b/{base,asvd-r*}` |
| T20 | GPTQ W3 on R1-1.5B, the method shared by Lotfi, Felicio and Shin | Lead | P1 | ~3 | proposed 2026-12-24 (needs GPTQ code) | `results/r1-1.5b/gptq-w3-g128` |

## Run log

One line per Kaggle session or local check. Newest at the bottom.

| Date (PKT) | Who / account | Job file → groups | Hours | Outcome | Commit |
|---|---|---|---|---|---|
| 2026-11-21 | Lead / jonraza15 | smoke.yaml | 0.85 | 20/20 jobs ok; fp16 fine; kv-int4 broken → KIVI fix | fd21656 |
| 2026-11-21 | Lead / sarfrazahmads | bench.yaml | 0.7 | KIVI works; only TRITON_ATTN works on T4 | 2e7b421 |
| 2026-11-21/22 | Lead / sarfrazahmads | priority.yaml → P1-main-test | 12 (killed) | R1 6 vLLM settings done; svd-r80 broken; HF too slow | a4a7225 |
| 2026-11-22 | Lead / sarfrazahmads | calib.yaml | 5.4 | asvd levels chosen (r95); forced answers recover low rank | a4a7225 |
| 2026-11-22 | Lead / local | detector validation | 0 | loose rule 72% → ~80% precise after fix | 250f645 |
| 2026-11-23 | Lead / sarfrazahmads | cutoff.yaml | 5.5 | base@32k 83.5% (Lotfi 85.6%); W3@32k no records | ea7f340 |
| 2026-11-23/24 | Lead / jonraza15 | cutoff2.yaml (extend) | 7 | extend ≡ fresh; W3@32k had-it 25% | 1bd8add |
| 2026-11-24 | Lead / jonraza15 | cutoff3.yaml | – | cancelled at 06:17 by Kaggle, cause unknown | af0ed89 |
| 2026-11-24 | Lead / sarfrazahmads | r1-finish.yaml | 3.9 | asvd-r95 50.6%; kv-int4 67.2%; W4 & wanda-50 32k done | 9c14654 |
| 2026-11-24 | Lead / jonraza15 | qwen3-main.yaml | 8.5 | Qwen3 base 67.8%; W4 −15; wanda-50 −41 | cf49302 |
| 2026-11-25 | Lead / jonraza15 | qwen3-finish.yaml | 4.0 | Qwen3 W4 and wanda-50 complete; wanda-30 273/360 | e5c26a2 |
| 2026-11-25 | Lead / local CPU | rtn_drift_check.py | 0 | no RTN bug; Qwen3 amplifies error ~5× | 118e1fb |
| 2026-11-25 | Lead / local CPU | rtn_drift_check.py (AWQ) | 0 | AWQ halves W3 drift on R1 | f60c19e |
| 2026-11-26 | Lead / local CPU | stop_rule_offline.py, lotfi_definition.py, rtn_drift_check.py (Pile vs in-domain AWQ) | 0 | stop rule v1 ≤ 4k budget; Lotfi definition matches; Pile ≈ in-domain AWQ | 7d4fb5e |
| 2026-11-27 | Lead / local CPU | loop_stop_offline.py | 0 | loop stop beats the free run; adds −0.1 pts on top of a 4k/8k cap | 662b777 |
| 2026-12-22 | Lead / jonraza15 | r1-awq.yaml r1-awq-main | 6.4 | all 3 done. AWQ W3 Pile 16.1% free, 51.9% forced@4k, had-it 53%; AWQ W3 own chains 41.7%, had-it 36%; AWQ W4 65.8%, had-it 26% | 7176180 |
| 2026-12-23 | Lead / jonraza15 | r1-awq.yaml r1-awq-extend | 0 | failed at start: a Kaggle CLI version notice broke push.sh's upload check, so nothing was uploaded and the code-version guard stopped the session. push.sh fixed | ead5caf |
| 2026-12-23 | Lead / jonraza15 | r1-awq.yaml r1-awq-extend | 2.9 | all 3 done. AWQ W3 Pile 16.5%, had-it 65%, 121 of 132 continued chains looped; AWQ W3 own chains 50.5%, 44%; AWQ W4 85.5%, 17% | 425277d |
| 2026-12-23 | Lead / jonraza15 | r1-penalty.yaml (all groups) | 8.1 | all 8 done. AWQ W3: penalty as published 42.5%, every word form 53.9%, forced@4k 51.9%, no fix 16.1%. No forced answers yet for asvd-r95 pen-lotfi, base pen-lotfi-all, AWQ W3 pen-lotfi-l1 (out of time) | 1368286 |
| 2026-12-23/24 | Lead / jonraza15 | r1-penalty2.yaml (all groups) | 2.5 | all 3 runs and 6 forced-answer sets done. Every word form: RTN W3 49.2%, wanda-50 55.3%, asvd-r95 61.4%. Forced answers now use both GPUs | d44e47b (launch) |
| 2026-12-24 | Lead / jonraza15 | r1-penalty3.yaml (all groups) | 9.3 | forced answers for asvd-r95 now on 360/360; 7 of 10 random-word runs done, all 360/360. List b on asvd-r95 and wanda-50 stopped at the time budget (156, 175), base not started. No fix 16.1% → random words 8.9% and 10.0% on AWQ W3 | caca9a9 (launch) |
| 2026-12-25 | Lead / sarfrazahmads (crs-run) | r1-awq-draws.yaml | 10.3 | all 6 done. AWQ W3 on Pile: 20.0% and 21.1% in two new draws, 28.6% with 128 blocks; on own chains 39.4–43.1%. Forced@4k 50.8–56.7% | 3e1eb9b (launch) |
| 2026-12-25 | Lead / sarfrazahmads (crs-run-b) | r1-penalty3.yaml r1-placebo-b | 4.0 | all 5 list-b runs done, with forced answers. asvd-r95 50.8%, wanda-50 53.3%, base 66.7%: no clear harm | 3e1eb9b (launch) |
| 2026-12-25 | Lead / sarfrazahmads (crs-run-c) | heldout.yaml | 5.1 | all 5 done, 300/300 each, with forced answers. Free: base 77.7%, AWQ W3 16.7%, RTN W3 54.7%, asvd-r95 54.7%, wanda-50 60.7%. Forced@4k: 79.0, 66.3, 57.0, 75.0, 69.7 | d85cbd2 (launch) |
| 2026-12-26 | Lead / sarfrazahmads (crs-run-d) | r1-awq-stop.yaml | 6.7 | all 4 done, with forced answers. Right free: stop 36.1% and 45.3%, middle 39.2% and 34.7%. Forced@4k: 57.2, 55.0, 51.4, 54.4. Calibration text: the first 122 of 234 long-enough chains from T18 | 965b514 (launch) |
| 2026-12-26 | Lead / jonraza15 (crs-run) | r1-awq-128.yaml | 8.9 | all 5 jobs done. New draws 11.1% and 12.5% free, 50.8% and 52.8% forced@4k; at 32k 39.0, 12.5 and 9.0% (MATH-500) | cdac106 (launch) |
| 2026-12-26 | Lead / sarfrazahmads (crs-run-e) | r1-awq-stop2.yaml | 3.6 | both done, with forced answers (waited ~2 h in the queue). Third draw of T22: stop 41.9% and middle 28.3% free, 56.4 and 55.6 forced@4k | 110f9f3 (launch), this commit |
| 2026-12-26 | Lead / jonraza15 (crs-run-lib) | r1-awq-lib.yaml | 10.8 | all done: 3 draws at 8k with forced answers, 3 at 32k (waited ~3 h in the queue) | e809715 (launch), this commit |
| 2026-12-25 to 27 | A / Kaggle T4×2 and Colab A100 | 7B free runs, four penalties on base, base-hf | not reported | 11 runs, 360/360 each. Pushed to `saif` 27 Dec 16:28, imported to `results-7b-a/`; our rescoring changes 0 of 3,960 marks | origin/saif 3f8dd87, this commit |
| 2026-12-27 | A / Colab A100 (branch saif, 4688c56) | T28: asvd-r90, r85, r80, free + forced, 660 problems; base fresh; forced for base and r95 | ? | all complete; imported and marked again, no difference | this commit |
| 2026-12-27 | A / Kaggle T4s, Colab A100 (branch saif, 4688c56) | 7B 32k continuations (five settings, T06) and kv-int4 | ? | all complete; imported and marked again, no difference | this commit |
| 2026-12-27 | Lead / sarfrazahmads (crs-run-7b-fresh) | r1-7b-fresh.yaml (T29: base, rtn3, each + forced, 300 fresh problems) | 4.0 | started 28 Dec 01:07 after 2 h in the queue; both done and forced at 4k and 8k, 300/300 each. Share 53% (37 to 68) UNCLEAR, sizes DIFFER | 763d671 (launch), this commit |
| 2026-12-27 | Lead / jonraza15 (crs-run-7b-b) | r1-7b-main.yaml (rtn3, awq3, each + forced) | 5.6 | both done and forced at 4k and 8k, 360/360 each; no bad values. RTN W3 CAN'T STOP (67%), AWQ W3 TOO SMALL TO SPLIT | bb9c6c9 (launch), this commit |
| 2026-12-27 | Lead / sarfrazahmads (crs-run-7b-a) | r1-7b-main.yaml (base, asvd, wanda, each + forced) | 7.0 | all three done and forced at 4k and 8k, 360/360 each; no bad values. Launched 12:49, started 14:29. Low rank and pruning TOO SMALL TO SPLIT | 37fe39a (launch), this commit |
| 2026-12-27 | Lead / sarfrazahmads (crs-run-swap-awq) | r1-swap.yaml (swap-awq-lib) | 4.0 | all six done, 1,120 chains (183, 189 and 188 problems per draw; waited 45 min in the queue). Pooled: THE MODEL, 77% | cf56b4e (launch), this commit |
| 2026-12-26 | Lead / sarfrazahmads (crs-run-swap) | r1-swap.yaml (swap-lowrank, swap-rtn, swap-lowrank-early) | 6.0 | all six done, 2,294 chains (waited ~3 h in the queue). Low rank 83% and RTN W3 67% of the stopping gap is the model itself | 0568c60 (launch), this commit |
| 2026-12-26 | Lead / local | our AWQ against AutoAWQ 0.2.9 on two to four real layers of R1-1.5B | 0 | Not the same: no weight-based scaling, no begin-of-text tokens. Library-exact version written; it picks the same scales and clips | this commit |
| 2026-12-26 | Lead / local CPU | entropy_stop_offline.py (T26) | 0 | pooled gap to a fixed limit −0.7 (−1.8 to +0.3): no better | this commit |
| 2026-12-26 | Lead / local CPU | ask_twice_offline.py, share_compare.py, figure1.py | 0 | ask twice: +0.3 (−0.6 to +1.2), no better. Can't-stop share: low rank minus RTN +65 points (52 to 80) | this commit |
| 2026-12-25 | Member A (reported in a message) | scale-7b.yaml baseline, rtn-w4, awq-w3 | not known | 287, 284 and 271 of 360 right, free runs. Files, logs and hours still to be pushed | branch saif |
| 2026-12-27 | Lead / local | T11 detector labels, blind Claude Opus 5.6 | 0 | 38 of 40 agree with the first Claude labels, kappa 0.90; rows 16 and 28 differ | f533bfc |
| 2026-12-27 | Lead / local | T11 detector on AWQ, 100 chains, 290 spans, two blind Claude Opus 5.6 | 0 | 34 of 40 AWQ flags real; corrected rise +27 (15 to 38) and +23 (6 to 39) points | this commit |
| 2026-12-26 | B / Kaggle asadayub90, notebook by hand | T07 + T08: base-hf, wanda-30, forced answers for both, wanda-50 and rtn-w4 | ~4 | all done, no bad values. First try lost after ~3.5 h: the kernel died and Kaggle kept no files | 112cf43 (code), this commit |
| 2026-12-26 | B / Kaggle asadayub90, notebook by hand | T09 low rank, two tries | ~1.5 | failed: out of GPU memory with 256 chains at once, then the kernel died. Nothing kept | 112cf43 (code) |
| 2026-12-26/27 | B / Kaggle asadayub90, saved version | T09 low rank (asvd-r95), half the problems on each GPU, 128 chains at once | ~3.5 | done, 360/360 with forced answers, no bad values | 112cf43 (code), this commit |
| 2026-12-26/27 | B / Kaggle asadayub90 (crs-run-b) | member-b-sprint.yaml t10-vote4 | 11.6 | base done and forced; awq-w3 (295 problems) and rtn-w3 (235) stopped at the time budget. Queued before the AWQ hold (waited ~8 h) | 112cf43 (code), this commit |
| 2026-12-28 | Lead / jonraza15 (crs-run-qwen3-lr) | qwen3-lowrank.yaml screen, base-fresh (T30 step 1, free runs only) | – | launched, queued at 18:29. Limit 4.4 h because 4.7 h were left; sarfrazahmads' sign-in had expired, nothing was uploaded there | ef33a9e (launch) |
| 2026-12-29 | Lead / jonraza15 (crs-run-qwen3-lr) | T30 step 1 results | ~4.2 | all three levels 120/120: 90% loses 11.7 points, 85% 34.2, 80% 51.7 (nothing right, every chain loops). Full size on the fresh problems 244/300, stopped at the time limit. No bad values. The sign-in expired during the download, after these four runs had arrived; only they were merged | this commit |

**Kaggle quota** (30 GPU-h per account per week; resets Saturday 05:00 PKT). On 2026-12-22, before
the T01 launch, jonraza15 and sarfrazahmads each had the full 30 h, expiring Sat 26 Dec. T01 used about 6.4 h of jonraza15's.
After T13 (24 Dec) jonraza15 had about 9.9 h left, and T09a + T14a used 9.3: under 1 h until the reset.
On 25 Dec sarfrazahmads still had all 30 h, expiring 26 Dec 05:00, so T19 (10.3 h) and the rest of T14a (4.0 h) ran there, and T18 took 5.1. T22 (6.7 h) started on the ~10 h left there.
On 26 Dec 09:30 Kaggle showed sarfrazahmads with all 30 h of the new week unused, until Sat 2 Jan 05:00.
On 28 Dec, after T29, jonraza15 had 4.7 h left and sarfrazahmads 5.4 h, both until Sat 2 Jan 05:00.
T30 step 1 used about 4.2 h of jonraza15's, so under 1 h is left there. Both accounts need a new sign-in (29 Dec).

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-11-21 | KV-int4 uses KIVI-style per-channel keys | Per-token keys made gibberish (Qwen key outlier channels) |
| 2026-11-21 | vLLM attention backend TRITON_ATTN | Only backend that works on T4 |
| 2026-11-22 | Low rank uses ASVD at 95% rank; plain SVD dropped | SVD r80/r95 give 0% |
| 2026-11-22 | Detector drops "answers" copied from the problem text | Precision 72% → ~80% |
| 2026-11-23 | 32k runs continue cut-off 8k chains instead of rerunning | Matches fresh runs; ~3× cheaper |
| 2026-11-24 | Stop chains that repeat 64 tokens 8 times; scored as cut off | Saves ~32% of tokens; 1 false stop in 3,988 chains |
| 2026-11-25 | Qwen3 W3 RTN dropped from fix runs | Broken (0.8%) |
| 2026-11-25 | Add AWQ (AutoAWQ defaults, in-domain calibration) | Like-for-like with Lotfi. **Limitation:** they probably calibrated on general text |
| 2026-11-26 | Target NeurIPS 2027; scale to 7–8B; 4 samples for key settings | Reviewer must-haves: scale, variance, same method as Lotfi |
| 2026-11-26 | `awq-w3/w4-g128` now calibrate on Pile general text (AutoAWQ's recipe, as Lotfi et al.); `awq-w3-g128-ind` keeps the in-domain chains | Like-for-like with Lotfi; the pair shows how much calibration text matters. No AWQ runs existed yet, so nothing is invalidated |
| 2026-12-22 | Correction: Qwen3 W4's forced-answer gain is +12 points, not +15 | The old figure compared 360 free-run problems with 338 forced ones; on the shared 338 it is 55.9% → 67.5% |
| 2026-12-22 | Claim changed from "Lotfi's rise doesn't reproduce" to "it reproduces under AWQ W3 on Pile, and it is a failure to stop: the answer is still there when forced" | T01: had-it 53%, 159 of 161 of those chains cut off, forced@4k +35.8 points |
| 2026-12-22 | Withdrawn: "calibration text barely matters" (26 Nov) | It rested on a KL check; the live runs differ by 25.6 points |
| 2026-12-23 | T13 uses Lotfi's published word list (`pen-lotfi`, their Table 8), not our `pen-hand` draft | Ours missed lowercase " but", " maybe" and " perhaps" and penalised words they don't ("No", "Well"), so the comparison would have been unfair to them |
| 2026-12-23 | T13 also runs their words in every form (`pen-lotfi-all`) | Their list has only leading-space tokens. In our AWQ W3 (Pile) chains "Wait" without the space appears 32,030 times, with it 5,377 |
| 2026-12-23 | T13 strength is λ=3, plus λ=1 on awq-w3 | They report the best of 8 values (0.5–4) per configuration, with no validation split mentioned. We fix ours in advance and check the sensitivity; say so in the paper |
| 2026-12-23 | Claim narrowed: forcing an answer beats Lotfi's penalty as published, but ties with one that also covers line-start words | T13: −9.4 points (CI −14.7 to −4.2) as published, +1.9 (−2.5 to +6.1) with every form, on AWQ W3 (Pile) |
| 2026-12-24 | The tie holds beyond AWQ, so the paper reports no measurable accuracy difference between the two fixes | T13 second session: AWQ W3, RTN W3 and wanda-50 averaged +0.1 points (CI −2.2 to +2.4); asvd-r95 +0.8 on 120 problems |
| 2026-12-24 | Lead takes over the R1 low-rank forced answers (T09a) and the random-word placebo (T14a) from B | Both decide how T13 can be worded, and jonraza15 had 9.99 GPU-h expiring on 26 Dec |
| 2026-12-24 | The placebo matches Lotfi's list token by token, in two lists; the old `pen-random` is retired | The old one was matched to our draft list, by word. `pen-rand-a/b` swap each of the 54 tokens seen in full-size R1 chains for a random one about as common: 21.5 and 22.7 per 1,000 against 22.8. Caveats: "Wait" and "But" have no line-start partner that common, so theirs are mid-line words; AWQ W3 and asvd-r95 use Lotfi's words more than full size does (39 and 32 per 1,000), so there the placebo is lighter (21–28) |
| 2026-12-24 | Main claim narrowed: the kind of damage depends on the method, not "compressed models mostly can't stop" | `recovery.py`: 82% and 65% of the loss is "can't stop" for asvd-r95 and awq-w3, but 12% and 9% (not clearly above 0) for rtn-w3 and wanda-50 |
| 2026-12-24 | New T18: repeat the main R1 comparison on the 300 MATH-500 problems outside our 360 | The 4k limit was picked after seeing the main set. Together with our 200 they are the full MATH-500 Lotfi et al. use |
| 2026-12-24 | T04 runs base, awq-w3 and rtn-w3 first, with a checkpoint; T05 cut to three settings; vote4 drops wanda-50 | Those three decide whether the claim holds at 7B. Qwen3-1.7B's first full session ran at 83 tokens/s, so five settings on 8B would cost weeks |
| 2026-12-24 | The kernel no longer forces answers on unfinished runs, and redoes forced files that cover only part of a run | Partial files left Qwen3 W4 at 338, asvd-r95 at 120 and base-hf at 189 problems |
| 2026-12-24 | Runs in their own results folder calibrate on the main base run (`--calib-results`) | Otherwise Wanda and ASVD silently fell back to wikitext there and would be different models |
| 2026-12-24 | Novelty narrowed after the related-work search: not "models can't stop" or "two failure types" (both published), but which methods cause which, and why Lotfi and Felicio disagree | Counted Felicio's way at 32k, RTN W3 recovers 15% and Wanda 19% (theirs 1–18% and 22–34%), but AWQ W3 61%. See docs/RELATED_WORK.md |
| 2026-12-24 | T19's questions and pass/fail rules were written before any of its runs (`scripts/calib_draws.py`) | "AWQ W3 with general text mostly can't stop" holds only if the can't-stop share is above 50% in all three Pile draws. "The text changes stopping more than knowledge" holds only if own chains beat Pile when free (interval above 0) and the forced gap is under half the free gap |
| 2026-12-24 | T19 also separates the kind of text from the amount | Our two AWQ W3 runs differ in both: AutoAWQ's recipe gives 61 blocks of Pile, the own-chains run used 128. Until T19 is in, don't credit the difference to the kind of text alone |
| 2026-12-24 | The low-rank share is quoted from all 360 problems (63%), not the first 120 (82%) | T09a. The claim stands, with a smaller number and wide intervals; T18 checks it on fresh problems |
| 2026-12-24 | The paper may say the hesitation words themselves matter | T14a: two random lists lower accuracy instead of raising it. They aren't neutral, so quote gains against no fix |
| 2026-12-25 | Lead takes over T18 (300 fresh problems) from B | sarfrazahmads had 15.7 GPU-h expiring on 26 Dec 05:00, and T18 is the fairest test of the main claim. B goes straight to T10 |
| 2026-12-25 | The AWQ W3 claim no longer rests on one calibration draw | T19, by the rule fixed on 24 Dec: can't-stop share 65%, 64% and 59% |
| 2026-12-25 | Quote the kind-of-text effect at equal amounts: 22.5 points at 61 blocks, 13.1 at 128, not the first 25.6 | The first comparison mixed 61 blocks of Pile with 128 of own chains (T19) |
| 2026-12-25 | Wording changed from "random words hurt" to "random words don't help" | List b, now complete, shows no clear harm on four of five models |
| 2026-12-25 | Proposed, for the lead to confirm: T05 uses R1-Distill-Llama-8B instead of Qwen3-8B | We need a bigger model that AWQ W3 really damages. In Lotfi's Table 1 it costs Llama-8B 14.5 points on average (MATH-500 89.0 to 80.4) but R1-7B only 6.2 |
| 2026-12-25 | T21 takes about 8 GPU-h, not the 5 first guessed | The earlier 32k extensions took 1.5 and 2.6 h each on one GPU |
| 2026-12-25 | The Pile pool grows from 600 to 1,500 documents; T21's rules are fixed before its runs (`calib_draws.py`, 5–7) | One 128-block draw takes about 265 documents, so three separate draws didn't fit. The first 600 documents are unchanged, and a test checks that earlier settings still read the same text |
| 2026-12-26 | New T22, our own method: calibrate AWQ on the moments where the model stops thinking | Own chains already beat general text by 22.5 points running freely without ever showing the marker. No earlier work found that chooses calibration text there (docs/RELATED_WORK.md) |
| 2026-12-26 | T22's comparison and rules are fixed before its runs (`scripts/stop_calib.py`) | Same chains, same amount, other place in the chain. HELPS only if the interval of stop minus mid is above 0; one third draw allowed if it is unclear but above +3 points |
| 2026-12-26 | T22 calibrates on chains from T18's 300 problems | They are outside the main 360, so no model is scored on problems it was calibrated on. These chains only choose the scaling; nothing is tuned on T18's results |
| 2026-12-26 | Pruning is no longer listed with "real damage"; it is "in between" | T18: 45% (20 to 71) of its loss is "can't stop" on fresh problems, 31% (12 to 49) on all 500, but 8% when forced at 8k |
| 2026-12-26 | Quote the low-rank share on MATH-500 from all 500 problems: 70% (55 to 84) | Our 200 alone gave 46% and the fresh 300 gave 83%; both are noisy, the pooled number uses all of it |
| 2026-12-26 | T22's third draw is allowed, and is the last one | Two draws gave +3.7 points with an interval across 0, which is the case the rule covers. All three draws will be used, and there is no fourth |
| 2026-12-26 | Don't present calibrating on the stopping moments as our method unless the third draw changes the picture | It wins 23% of what forcing an answer wins, and is no better than ordinary own chains |
| 2026-12-26 | Withdrawn: "more general text breaks the model less" | T21, by the rule fixed on 25 Dec: −1.7 points free (−10.3 to +8.9) over three draws of each amount. The first claim rested on one draw |
| 2026-12-26 | The kind-of-text effect at 128 blocks is 24.3 points free (14.0 to 33.3), not 13.1 | It now uses all three Pile draws. At 61 blocks it stays 22.5 |
| 2026-12-26 | Don't quote any AWQ W3 number from a single calibration draw without saying so | Pile draws range from 11.1 to 28.6% right. This includes Member A's 7B run |
| 2026-12-26 | Add `impl: autoawq` as a separate version; the old `awq-*` settings keep their meaning | Earlier results must stay reproducible. The old version is also a real variant: the AWQ paper's own formula |
| 2026-12-26 | No new AWQ runs with the old version until T23 is in (T10's `awq-w3-g128` and T04's and T09's AWQ settings wait) | If the library's AWQ behaves differently, the paper's main AWQ rows must be redone with it |
| 2026-12-26 | T23's rules are fixed before its runs (`calib_draws.py`, 8–10) | Can't-stop share above 50% in all three draws, and the same test against Lotfi as T21 |
| 2026-12-26 | Three ideas for our own fix go to the members: T25 to A, T26 and T24 to B | Their AWQ runs are on hold, and these need none: low rank is the test model (83% can't stop on fresh problems) |
| 2026-12-26 | Rules for T24–T26 are fixed before any run. Choices are made on the 300 fresh problems, tests on the main 360 | Otherwise the best of several versions would win by luck. Every idea has to beat forced@4k, a fixed limit or an equal-size control |
| 2026-12-26 | The team is the lead and one member (A): T24 and T26 move to A too, and B's other open tasks (T07–T12, T14) have no owner for now | Said by the project lead. Corrects the line above |
| 2026-12-26 | T26 is run by the lead, and stopping on entropy is dropped as our fix | It reads saved chains only and takes seconds. By the rule fixed beforehand it is NO BETTER THAN A FIXED LIMIT |
| 2026-12-26 | "Ask twice" was fixed in the script before its results were seen, and is dropped | NO BETTER THAN A FIXED LIMIT. It is the fourth stopping rule to end there, and the headroom explains why |
| 2026-12-26 | T24 (a growing push on `</think>`) is dropped without a run | Decided by the project lead. A perfect stopping point adds only 4–5 points to forced@4k, so T24 could at best match it more cheaply, for ~11 GPU-h. The hours go to 7B |
| 2026-12-26 | T27's rules are fixed before any swapped chain exists (`scripts/swap_test.py`) | THE MODEL / THE TEXT / BOTH from the model part's share of the gap in finishing. 298 problems for the main pair; simulated, it names the right cause in over 90% of cases when the split is 75 to 25 |
| 2026-12-26 | The swap uses only problems where both models are still thinking at the swap; the saved runs are the unswapped cells | Both directions then cover the same problems, and no chain has to be generated twice |
| 2026-12-26 | T22 is closed: calibrating on the stopping moments is not presented as our method | +7.0 points with an interval that touches 0, 36% of the possible gain, and it uses our simpler AWQ. The rule fixed beforehand allows no fourth draw. Any new try would be a new study with the library's AWQ and its own rules |
| 2026-12-27 | The Lead runs T04's forced answers for base, rtn-w3 and wanda-50 on their own accounts; A sends the finished free runs and goes on with T25 | Said by the project lead. A's notebook lists archives for five 7B settings, and forcing answers is the step that tests our claim at 7B. Rules fixed before the runs in `docs/briefs/r1-7b-forced.md` |
| 2026-12-27 | A's proposed notebook (KV cache on 7B, 32k on 7B) is held | KV: an estimated 8–14 h per run on the slow Hugging Face engine, with no resume and a 12 h session limit, and kv-int4 had no clear effect on 1.5B (−0.8, −4.7 to +3.1). 32k (T06): later, for base and the worst setting only, and no awq-w3 before T23 |
| 2026-12-27 | The paper may say that a shrunk model fails to stop because of the model, not because of the thinking it has written, for low rank, RTN W3 and the library's AWQ W3, on R1-1.5B only | T27's fixed rule gives THE MODEL for all three (AWQ added the same day, three draws pooled). Bigger models are untested |
| 2026-12-27 | The AWQ swap is read from the library's three draws pooled, resampling problems (`scripts/swap_test.py`) | Fixed before T23's results were seen, so one lucky draw can't decide it |
| 2026-12-27 | The hold on AWQ runs is lifted. New 1.5B/1.7B AWQ W3 runs use the library's recipe (`awq-w3-lib-d0`); finished `awq-*` runs stay valid as "our simpler AWQ" | T23: no clear difference between the two, and the can't-stop finding holds in all three library draws |
| 2026-12-27 | `awq-w3-g128` joins the 7B forced-answer job as the last setting | It was left out only until T23. It is Member A's finished run with our simpler AWQ, and must be labelled so. Its reported free loss is small (4.4 points), so it may be too small to split |
| 2026-12-27 | The Lead runs R1-7B from scratch, and adds `asvd-r95`; `results/r1-7b/` now belongs to the Lead, A's files go to `results-7b-a/` as a repeat | Decided by the project lead ("Do these runs"): A's files had not arrived, and the 7B result is the paper's biggest gap. Low rank was added because without it 7B would test only the "real damage" half of the claim |
| 2026-12-27 | T28 runs stronger low rank on R1-7B before T25. The main level is the mildest one whose free loss is clearly above 10 points with at least 10% right, picked on free runs only; the verdict uses the 50% rule on all 660 problems | Approved by the project lead. A's 7B runs show asvd-r95 costs only 2.8 points, too little to split. 660 problems because 360 alone leave even the 1.5B result unclear (63%, 44 to 84). Fixed after seeing A's free 7B runs and before any run at r90 or r85, or any 7B forced answer |
| 2026-12-27 | The paper no longer says that the compression method decides which ability is lost. New wording: method **and** model decide, and the usual test can't tell | T04 by the rule fixed before any forced 7B answer: RTN W3 is CAN'T STOP at 7B (67%, 55 to 79) and was not at 1.5B (12%, −4 to 26; pooled 8%) |
| 2026-12-27 | The 40 detector examples are labelled by a fresh Claude, not by a person. Never call it a human check | Decided by the project lead ("maybe you label"). It shows the labels repeat, not that a person agrees |
| 2026-12-27 | Report the had-it share raw and corrected side by side, for AWQ and full size | The AWQ check found the raw shares 3 to 11 points too high in both; the gap between them holds |
| 2026-12-27 | T29's rules are fixed before its runs. If the 7B share is not clearly above 50% on the fresh problems, the paper drops "mostly" and "opposite"; if the two sizes don't clearly differ, it drops the size claim | The main claim leans on one 7B run with one attempt per problem, and at the 8k cut its share is only 51% |
| 2026-12-27 | The paper may say that low rank mostly loses stopping on R1-1.5B and R1-7B. That methods fail differently is claimed for 1.5B only | T28 by its fixed rules: 70% (59 to 80). At 7B, RTN W3 (67%) and low rank (70%) look alike |
| 2026-12-28 | For RTN W3 the paper says "more of the loss is stopping at 7B than at 1.5B", and drops "mostly" and "opposite" | T29 by its fixed rules: the sizes differ (+48, 25 to 75), but the 7B share on fresh problems is 53% (37 to 68), not clearly above 50% |
| 2026-12-28 | Proposed by B, for the lead to confirm: quote low rank's can't-stop share from 660 problems, never from the 360 alone | Four full-size attempts move the 360-problem share between 57 and 75% (T10) |
| 2026-12-28 | T10's AWQ W3 attempts are kept, labelled as our simpler version and unfinished | The run was queued before the AWQ hold, and T23 found no clear difference from the library's recipe |
| 2026-12-28 | Member B's results go into the paper, except T10's AWQ W3 and RTN W3 attempts | Those two cover 295 and 235 of 360 problems, without AIME or forced answers. Decided in this session after re-marking everything. The local paper draft now has the rest (28 Dec): Qwen3 and four-attempt tables, engine check on 360 |
| 2026-12-28 | T30's rules are fixed before its runs. The level is picked on free runs only; if most of the loss stays, the paper limits its low-rank claim to the R1 models | The claim is untested outside one model family, the strongest objection a reviewer can raise now |
| 2026-12-28 | Qwen3-1.7B runs at most 128 chains at once in vLLM instead of 256 | Its low-rank run ran out of T4 memory at 256 (T09). Seeds are fixed per problem |
| 2026-12-29 | T30 step 2 will test Qwen3-1.7B at 85% of the rank | By the fixed rule: the mildest level that loses at least 15 points and still gets 10% right. 90% loses 11.7, 85% loses 34.2 |

## Rules

1. **Own your folders.** Each task row names its output folder. Two people (or two Kaggle
   sessions) must never write the same run folder. If you need one that's taken, ask its owner.
2. **Log every session.** Add a Run log line when you pull a session's results, even a failed
   or cancelled one, and say why.
3. **Commit results with their ledger change.** Pull (`kaggle/pull.sh`), score
   (`python -m crs.run score --runs 'results/<model>/<setting>/*'`), rerun
   `scripts/ledger_table.py --vs-base`, and paste the new snapshot. Update the task row,
   then commit everything together. Run `git pull --rebase` before pushing.
4. **Write decisions down.** Anything that changes a setting, a threshold or the paper's claim
   goes in Decisions with its reason.
5. **Never commit secrets.** No Kaggle or Hugging Face tokens: `~/.kaggle` stays out of the repo.
   The repo is public.

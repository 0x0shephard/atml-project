# Related work and what is still new

Searched 2026-12-24 (about 15 web searches, then reading the closest papers). Most of these are arXiv preprints, not
peer reviewed. Items marked † were read only in part or through a summary: check them before citing.

## In one paragraph

Several papers from the last seven months already say that compressed reasoning models fail to stop. The closest one
(Felicio, 7 Dec 2026) also runs our forced-answer test, on GPTQ, RTN and Wanda, and concludes the failure is
**not mainly one of stopping**. Lotfi et al. say the opposite about AWQ. **Neither tests the other's case, and our data
covers both:** for RTN and Wanda we get the same low numbers as Felicio, and for 3-bit AWQ and low rank we get much
higher ones. That disagreement, and our explanation of it, is the paper's best remaining story.

## The closest papers

| Paper | What it already shows | What it does not do |
|---|---|---|
| **Felicio**, *How Compression Breaks Long Chain-of-Thought*, [2612.11997](https://arxiv.org/abs/2612.11997), 7 Dec 2026 | 6 models (1.7B–14B), 84 model–task pairs, 4 samples. Heavy compression raises non-termination in 48 of 49 cases. Forcing an answer recovers 1–43% of the loss (median 20%). Stopping at a detected loop matches forcing with 29–64% fewer tokens | AWQ below 4 bits; low rank; Lotfi's penalty; reasoning text for calibration (listed as not studied) |
| **Lotfi et al.**, *Quantized Reasoning Models Think They Need to Think Longer*, [2606.00206](https://arxiv.org/abs/2606.00206), NeurIPS 2026 | "Had it, then lost it" rises from 26% to 52% of errors under 3-bit AWQ. Penalty on 50 words, with a random-word control | A forced-answer test; pruning; low rank |
| **Alimaskina et al.**, *Extreme Low-Bit Inference in Reasoning Models*, [2606.02011](https://arxiv.org/abs/2606.02011) | Names **two failure types** at 2 bits: never finding an answer, and finding it but not stopping. Shows loop rescue beating Lotfi's penalty when damage is heavy | 3-bit AWQ, pruning, low rank; its main rescue also reruns problems at full precision |
| **Shin**, *Does Three-Bit Quantization Make Reasoning Models Think Longer? It Depends on the Calibration Data*, [2612.01177](https://arxiv.org/abs/2612.01177), Dec 2026 | For 3-bit **GPTQ**, general text instead of the model's own reasoning roughly doubles answer length. 5 calibration draws, tests fixed in advance | AWQ; a forced-answer test |
| **Nguyen et al.**, *To Reason but Not to Stop*, [2610.19934](https://arxiv.org/abs/2610.19934), Oct 2026 † | Pruned models (mostly SparseGPT) increasingly reach the answer and then loop; a steering fix. Forcing an answer helps by only about 2 points at 60% sparsity | Quantization; low rank |
| **Choi et al.**, *RTAQ*, [2611.37751](https://arxiv.org/abs/2611.37751), Nov 2026 † | Near 2-bit mixture-of-experts models: many errors never close the thinking; forcing recovers 41% (GPTQ) and 55% (MC-MoE) of those | Ordinary small models; AWQ; pruning |
| **RECAP**, [2610.15259](https://arxiv.org/abs/2610.15259), Oct 2026 | Calibrates FlatQuant (4-bit) on long stretches of the model's own reasoning, every position weighted equally: R1-1.5B 66 to 79% on MATH-500 | Text chosen near the end of thinking; AWQ; how often models fail to stop |
| **FisherQuant**, [2612.33476](https://arxiv.org/abs/2612.33476), Dec 2026 † | Protects weights that matter for whole answers. On clean text cut just before `</think>`, a 3-bit model still predicts it (probability 1.0), yet closes its thinking only 43% of the time when running freely | Calibration text near the end of thinking |
| **Fan et al.**, *Quantized Models That Think Too Long*, [2612.12635](https://arxiv.org/abs/2612.12635), Dec 2026 | A thinking budget brings a 4-bit Qwen3.6-27B back to full-size accuracy | Comparing compression methods |
| **Liu et al.**, *Quantization Hurts Reasoning?*, [2504.04823](https://arxiv.org/abs/2504.04823), COLM 2025 | Calibration text matters for GPTQ but **not for AWQ**, on R1-1.5B (bit width of that test not confirmed †) | Stopping |

Also relevant:
- **Word suppression:** [NoWait](https://arxiv.org/abs/2506.08343) (EMNLP Findings 2025) already bans hesitation words in
  every form ("wait", " wait", "Wait", …).
- **Thinking-word penalty on R1-1.5B:** [2506.23840](https://arxiv.org/abs/2506.23840), at full size.
- **Token inflation:** [2606.25519](https://arxiv.org/abs/2606.25519) compares AWQ, GPTQ, HQQ and RTN by answer length.
- **Early stopping for quantized models:** [RAPS](https://arxiv.org/abs/2612.12491) probes for a stable answer.
- **Pruning calibrated on the model's own reasoning:** Lucas et al., *Reasoning Models Can be Accurately Pruned Via
  Chain-of-Thought Reconstruction* (ICLR 2026).

## Our numbers counted their way

Felicio's measure is (forced − free) / (full size − free), with a 16k limit. Ours below uses the 32k runs, so a short
limit can't explain the result: R1-1.5B, 200 MATH-500 problems, forced at 4,096 tokens.

| Version | Full size | Free, 32k | Forced | Recovered (95% CI) | Felicio, same method (MATH) |
|---|---|---|---|---|---|
| AWQ W3, general text (Pile) | 82.5 | 16.5 | 57.0 | **61%** (52 to 71) | not tested |
| AWQ W3, own reasoning | 82.5 | 50.5 | 62.0 | 36% (22 to 52) | not tested |
| RTN W3 | 82.5 | 55.0 | 59.0 | 15% (2 to 28) | 15%, 18%, 1% |
| Wanda 50% | 82.5 | 61.5 | 65.5 | 19% (4 to 34) | 22%, 34%, 22% |
| asvd-r95 (8k limit, all 360 problems) | 68.1 | 50.6 | 63.9 | **76%** (58 to 98) | not tested |

This agrees with an independent study where the two overlap, which supports our measurements. It isn't a matched
comparison: models, limits and problem samples differ.

## What we can and can't claim as new

| Idea | Status |
|---|---|
| **Normal testing (free running, token limit) ranks compression methods in the wrong order** | **No paper found that shows it** (one search, 26 Dec; search again). Alimaskina (2606.02011) warns that token caps distort low-bit results, but the snippets show no change of ranking. Ours is exploratory: two pairs on R1-1.5B |
| **Swapping half-finished reasoning between the full-size and the shrunk model, to see which one causes the non-stopping** | **Done before, in part** (corrected 27 Dec after reading the paper itself; our 26 Dec search missed it). Felicio (2612.11997, Sec. 5) continues prefixes in both directions, for RTN, GPTQ, Wanda and SparseGPT, and measures who starts or stays in a loop. Still ours: AWQ at 3 bits and low rank, finishing within the limit as the outcome, splitting the gap exactly into a model part and a text part, and the same split for right answers. Credit Felicio wherever the swap is described. FisherQuant is also close: on clean text its 3-bit model still predicts `</think>` |
| "Compressed models fail to stop" | **Taken** (Felicio, Nguyen, Choi, Fan) |
| Two kinds of failure: can't stop, can't solve | **Taken as an idea** (Alimaskina). We measure the split per compression method |
| Making the model answer early as a test or a fix | **Taken** (Felicio, Fan). Forcing full size too, with intervals, is a refinement |
| Penalising every form of the words | **Taken** (NoWait). Showing that Lotfi's list loses 11 points without it is a useful correction, not a new method |
| Calibration text changes how long the model thinks | **Taken for GPTQ** (Shin) |
| **3-bit AWQ is mostly a stopping failure, unlike RTN and pruning** | **Appears new.** Explains why Lotfi and Felicio disagree |
| **Low-rank compression is mostly a stopping failure** | **Appears new.** No study of low-rank weights and stopping found. All 360 problems: 63% of the loss (44 to 84); on all of MATH-500, 70% (55 to 84), with 83% on 300 fresh problems (T18) |
| **For AWQ, calibration text changes stopping but hardly changes what the model knows** | **Appears new,** and goes against Liu et al. on AWQ. Holds in three draws of each text (T19): own chains beat general text by 22.5 points running freely, 3.3 when forced. Twice as much general text changes nothing clear (T21: −1.7 free, −10.3 to +8.9), but which text is drawn does: 11 to 29% right |
| **A random-word control matched for how often the words appear** | **Appears new.** Lotfi's random words are ones like "preseason" and "goalie" that a maths chain almost never uses, so penalising them could hardly change anything. Ours give no gain on any model and lower accuracy on some (T14a), so the hesitation words are what helps |
| **Penalty and forced answer compared on the same compressed models** | **Partly new.** Alimaskina compares the penalty with loop rescue at 2 bits |
| **Calibrating on the moments where the model stops thinking** (T22) | **Appears new** (searched 26 Dec, below), but three draws show no clear gain: +7.0 points (−0.5 to +14.6). Nothing to claim |

"Appears new" means these searches found nothing. It isn't proof.

## Our method idea: calibrate on the stopping moments (searched 26 Dec)

**The idea (T22).** AWQ decides what to protect by looking at sample text. Our own-reasoning text never contained the
end-of-thinking marker, yet it still made the model stop far more often than general text did. So calibrate on the last
stretch of thinking, the marker and the start of the answer.

Seven more searches and seven papers (RTAQ, Nguyen, FisherQuant, RECAP, Shin, Lucas, RATIO; QuantLRM and RSQ also checked).
Several were read partly through summaries. **None picks or up-weights calibration text near the end of thinking.** The nearest:
- **RTAQ** (Choi et al.) uses the closing positions to choose which experts of a mixture-of-experts model to keep at
  higher precision. It doesn't choose text, and has no ordinary (dense) model and no AWQ. Cite it as the closest relative.
- **Lucas et al., RECAP and Shin** calibrate on whole reasoning chains, all positions alike.
- **RSQ** (2503.01820) and Shin's W3-cl weight tokens by importance (attention, or KL), not by where the thinking ends.

**A warning from the same papers.** Nguyen, Shin and FisherQuant all find that damaged models still recognise the stopping
point on clean text; they fail to get there on their own. So text around the marker may not be what matters. T22 therefore
uses the whole last stretch, and compares it with the middle of the same chains. A null result is quite possible.

**Result after two draws (26 Dec): no clear difference**, +3.7 points free (−4.4 to +11.9), and the draws disagree (−3.1 and +10.6).
**With the third and last draw: +7.0 (−0.5 to +14.6), still no clear difference.** Numbers in LEDGER.md, finding 3.

## Three more ideas for our own fix (searched 26 Dec; four searches, four papers read, partly via summaries)

| Idea | Status |
|---|---|
| T25: leave the layers that control stopping at full size | **Appears open** for ordinary models. RTAQ does it for experts of mixture-of-experts models; Lost in Rounding (2611.12127) does it for attention heads of recurrent hybrids, by rounding the state differently |
| T24 (dropped, never run): a `</think>` bonus that grows with length | **Partly taken.** ThinkBrake (2510.00546) uses a constant bonus at sentence ends, on full-size models only. TGAS (2610.19934) steers the inner state of pruned models |
| T26: stop on entropy | **Taken** for full-size models (EAT 2509.26522, EntroCut 2601.22617, RPDI-EE 2603.14251). Testing it on shrunk models appears new; done 26 Dec, no better than a fixed limit |

## Suggested pitch

> **Can't stop or can't solve? Why studies of compressed reasoning models disagree.** One line of work says these
> models overthink and lose answers they had; another says forcing an answer recovers little. Both are right, for
> different compression methods. 3-bit AWQ and low-rank models mostly fail to stop; rounding and pruning mostly do
> real damage; and for AWQ the calibration text decides how much of each.

## What this means for our plan

1. **The AWQ result now holds in six calibration draws** (T19 and T21); Shin used five. Our main model gets 16.5% where
   Lotfi's gets 47.0%, and using their amount of text doesn't close the gap (39.0, 12.5 and 9.0%). Our AWQ also differs
   from the AutoAWQ library (found 26 Dec); T23 (27 Dec) reran it with the library's exact recipe: the same failure to stop, no clear difference.
2. **Add 3-bit GPTQ on R1-1.5B** (proposed T20). Lotfi, Felicio and Shin all have it, so it ties the studies together.
3. **At 7B, AWQ and low rank matter most.** Felicio already has RTN and Wanda at 8B (T04).
4. **Fresh problems (T18) and 4 samples (T10) stay essential:** Felicio, Nguyen and Choi use 3–4 samples; we use one.
5. **Low rank on fresh problems (T18): done,** 83% (65 to 102). Pruning came out in between (45%), so compare it carefully
   with Felicio's Wanda numbers.
6. **Move fast.** Four of the closest papers are from December. An arXiv version in January or February would
   protect the claim before NeurIPS in May.
7. **Search again** before submission, and read the † papers in full.

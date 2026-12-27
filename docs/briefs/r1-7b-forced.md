# Forced answers on R1-7B: what we test and how we will read it

Written 27 December 2026, before any 7B forced answer existed. Part of T04. The free runs are Member A's; the lead runs this step.

**In plain words:** we cut the 7B model's thinking at 4,096 tokens and make it answer, for the full-size and the shrunk versions.
If a shrunk model catches up, its problem was stopping. If it stays behind, it was really damaged.

**Runs** (`configs/r1-7b-forced.yaml`, group `forced-7b`): `base`, `rtn-w3-g128`, `wanda-50`, 360 problems, cut at 4,096 and 8,192.
On the 1.5B model these two methods mostly showed real damage: the can't-stop share over 660 problems was 8% (−4 to 20) for RTN W3
and 27% (10 to 42) for pruning.

**Rules**, read once with `scripts/recovery.py` at 4,096 tokens, for each method on its own:
1. If the free loss is not clearly above 2 points, the script prints no share: **TOO SMALL TO SPLIT**. That is a result, not a failure.
2. Otherwise **REAL DAMAGE** if the whole interval of the can't-stop share is below 50%, **CAN'T STOP** if it is all above, else **UNCLEAR**.
3. Whether forcing changes the order of the two methods is exploratory.

**What it can't show.** The other half of our claim, that AWQ W3 and low rank mostly lose the ability to stop, is hardly tested here.
That needs a free run of `asvd-r95` on 7B.

**Added 27 December, after T23 and before any 7B forced answer:** `awq-w3-g128` (our simpler AWQ, which T23 could not tell from the
library's on 1.5B) runs last, with the same rules. Member A reports a free loss of only 4.4 points, so it may be TOO SMALL TO SPLIT.

**Before launching**
1. `python scripts/import_7b.py --check <archives>`, then the same without `--check`.
2. Score the free runs. The counts reported by Member A on 25 December were 287 (base), 284 (rtn-w4) and 271 (awq-w3) of 360. They must match.
3. If RTN W3 and pruning both lose nothing clear in the free runs, don't launch; tell the lead.
4. Compare the shrunk model that is rebuilt for this step with the one from the free run: `compress_stats` in the logs must agree.

## Changed 27 December, 12:50, still before any 7B result was in our hands

Member A's files had not arrived, so the lead runs everything from scratch (`configs/r1-7b-main.yaml`): `base`, `asvd-r95`, `wanda-50`,
`rtn-w3-g128` and `awq-w3-g128`, each free (8,192 tokens) and then forced. Rules 1 and 2 above stay, for each method on its own.
- **`asvd-r95` is new and the most important one.** On 1.5B, 73% (61 to 87) of its loss was "can't stop". CAN'T STOP here would show that
  half of the claim on a second size; REAL DAMAGE would limit the claim to the small model.
- These runs go to `results/r1-7b/` and are the ones the paper uses. If Member A's files arrive later, they go to `results-7b-a/`
  (`scripts/import_7b.py --results results-7b-a`) and serve as an independent repeat. They never replace ours because of what they show.

**Note, 27 December 17:00:** Member A's files arrived (`results-7b-a/`) while our session A was running and session B was queued. We have now seen
A's free runs: low rank loses 2.8 points, AWQ W3 4.4, pruning 5.3, RTN W3 28.1. The rules above are unchanged. No forced answer on a shrunk 7B
model has been seen.

**Result, 27 December 22:45** (read once, by the rules above): `rtn-w3-g128` **CAN'T STOP**, 67% (55 to 79); `asvd-r95`, `wanda-50` and `awq-w3-g128`
TOO SMALL TO SPLIT. Details in LEDGER.md, finding 3.

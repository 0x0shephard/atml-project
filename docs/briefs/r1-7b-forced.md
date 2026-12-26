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

**What it can't show.** The other half of our claim, that AWQ W3 and low rank mostly lose the ability to stop, is not tested here.
That needs `awq-w3-g128` (waits for T23, because our AWQ is simpler than the library's) and a free run of `asvd-r95` on 7B.

**Before launching**
1. `python scripts/import_7b.py --check <archives>`, then the same without `--check`.
2. Score the free runs. The counts reported by Member A on 25 December were 287 (base), 284 (rtn-w4) and 271 (awq-w3) of 360. They must match.
3. If RTN W3 and pruning both lose nothing clear in the free runs, don't launch; tell the lead.
4. Compare the shrunk model that is rebuilt for this step with the one from the free run: `compress_stats` in the logs must agree.

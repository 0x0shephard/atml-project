# Brief for Member B's agent: robustness, controls and measurement checks

> **Hold AWQ runs (26 December).** Our AWQ code turned out to differ from the AutoAWQ library that others use (LEDGER.md,
> finding 3). Don't start new `awq-*` runs until the lead has the result of T23. For T10, run `base` and `rtn-w3-g128` first and
> leave out `awq-w3-g128`; for T09, leave out `awq-w4-g128`. T11 (labelling) and T07 + T08 go on as planned.

> **New tasks, T26 and T24 (26 December): test two ideas for our own fix.** T26 (stop when more thinking isn't helping) needs no
> GPU: do it right after T11. T24 (push the model to finish) comes after T26 and before T10; ~11 GPU-h. Full instructions:
> `docs/briefs/new-ideas.md`. T10, T09, T14 and T12 follow in the old order.

You are working in the `atml-project` repository, a research harness that studies how compressed
reasoning LLMs fail. Your job is to make every number in the paper **defensible**:
- check the answer detector against human labels;
- repeat the main comparison on problems nobody has tuned on;
- measure how noisy one sample per problem is;
- finish the missing controls.

Most of this is launching well-defined Kaggle runs and careful checking, with little new code.
The paper we answer is Lotfi et al., arXiv 2606.00206 (NeurIPS 2026 oral). Reviewers will
compare our numbers with theirs line by line.

You have only this repository as context. Read before doing anything:
1. `CLAUDE.md`: the house rules.
2. `LEDGER.md`: the findings, task board (your tasks are **T07, T08, T09, T10, T11, T12,
   T14, T18**), run log and decisions.
3. `README.md`: the pipeline, Kaggle workflow, outcome labels and design notes.
4. `docs/TEAM_PLAN.md`: why the work is split this way.

## What the project has found

`scripts/recovery.py` splits a compressed model's lost accuracy into "can't stop" and real damage: it cuts
both the full-size and the compressed model at 4,096 thinking tokens, makes both answer, and sees how much of
the gap goes away. On R1-1.5B (24 Dec):

| Compressed model | Accuracy lost | Part that is "can't stop" (95% CI) |
|---|---|---|
| asvd-r95 | 18 points | **63%** (44 to 84) |
| awq-w3-g128 (Pile) | 52 points | **65%** (56 to 72) |
| rtn-w3-g128 | 24 points | 12% (−4 to 26) |
| wanda-50 | 15 points | 9% (−12 to 29) |

On 300 fresh problems (T18, 26 Dec) the shares are: AWQ W3 79% (71 to 87), low rank 83% (65 to 102), RTN W3 4% (−18 to 23),
pruning 45% (20 to 71). So the main claim holds, and pruning is in between rather than mostly real damage.

- **The methods seem to break models differently.** AWQ and low rank mostly lose the ability to stop; RTN and
  pruning mostly lose real ability. This is the claim to test, not a settled fact. On Qwen3-1.7B, 4-bit RTN
  sits in between at 38% (11 to 58), so the model matters too.
- **Lotfi's "had the right answer, then lost it" share** (26% → 52% under 3-bit AWQ) reproduces on R1-1.5B
  with AWQ (53%), but not with RTN (18%). Nearly all of those AWQ chains are cut off.

Three weak spots a reviewer will attack, and your task for each:
- The 4,096-token limit was picked **after** seeing results on these same problems → **T18**.
- Every number comes from **one sample per problem** → **T10**.
- The "had the answer" detector is about 80% precise, judged by two Claude labellers, **not humans** → **T11**.

## Your work, in order

| Step | Task | GPU-h | When |
|---|---|---|---|
| 1 | **T11:** two people label 40 examples | 0 | Today; ~2 h of reading each |
| 2 | **T07 + T08:** finish leftover runs, one launch | ~8 | Before Friday 25 Dec 20:00 PKT, to use this week's hours |
| 3 | **T18:** the main comparison on 300 fresh problems | – | **Done by the lead, 26 Dec. Skip it** |
| 4 | **T10:** four samples per problem, two launches | ~18 | Same week |
| 5 | **T09:** Qwen3 low rank and AWQ | ~5 | From 2 Jan |
| 6 | **T14:** two more penalty controls | ~5 | From 2 Jan |
| 7 | **T12:** LLM judge | ~2 | From 9 Jan, after all other runs |

## Hard rules

- **Only write to your folders:**
  - `results/r1-1.5b/base-hf`;
  - `results/qwen3-1.7b/*`;
  - `results/r1-1.5b/*/none-vote4`;
  - `results/r1-1.5b/*/pen-{mined,entropy}`;
  - `data/validation/human_check_*.csv` and new scripts you add.

  Teammates are writing other `results/` folders at the same time. Commit with explicit paths
  (`git add results/qwen3-1.7b LEDGER.md …`), never `git add -A`. Run `git pull --rebase`
  before every push.
- **Never read, print or commit credentials.** Leave alone `~/.kaggle`, any `access_token` and
  any Hugging Face token. Your human signs in to Kaggle (`kaggle auth login`); you only run the
  scripts. The repo is public.
- **Explain each Kaggle launch first.** Before launching, explain to your human in plain words
  what the run tests, how long it takes, and what each outcome would mean. Then wait for their go.
- **Keep the ledger.** After every pulled session, follow the ledger rules: snapshot, task
  status, a Run log line (also for failed sessions), and Decisions for any setting change.
- **Run the tests.** Run `.venv/bin/python -m pytest -q` before every commit; 60 tests pass
  today.
- **Stop and ask the lead** before changing scoring, sampling, prompts, the detector rule or any
  setting definition. Those would change every existing result.

## Setup

```bash
uv venv --python 3.11 .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pytest -q
uv tool install kaggle --with six      # then the human runs: kaggle auth login
kaggle quota                           # GPU hours left this week (30 per week, resets Sat 05:00 PKT)
```

The Kaggle account must be phone-verified, so it has GPU and internet access. `kaggle/push.sh
<user> <jobfile> [groups]` creates or updates two datasets under that account (`crs-code`,
`crs-results`) and the notebook `crs-run`, then starts it. Follow it with
`kaggle kernels logs -f <user>/crs-run`, and fetch it with `kaggle/pull.sh <user> crs-run`. The
pull merges chains by id and never overwrites. Score locally:

```bash
.venv/bin/python -m crs.run score --runs 'results/<model>/<setting>/*'
```

## Step 1. T11: human check of the answer detector (P0, no GPU, about 2 h of human time)

`data/validation/human_check.csv` has **40 spans**. Each shows a problem, the reference answer,
and an excerpt of the model's reasoning with one span marked `<<< >>>`. The question for each
row:

> Does the solver state the reference answer as its answer to the whole problem here, even
> tentatively?

Not as an intermediate quantity that happens to equal it, and not a value copied from the
problem.

1. **Get the labels.**
   - Make a copy for each human labeller: `data/validation/human_check_<initials>.csv`.
   - Your human (and ideally one more teammate, independently) fills `your_label` with YES or
     NO, using `note` for doubts.
   - **Labellers must not open** `human_check_key.json`, `labels_A.json`, `labels_B.json` or
     `sample.jsonl` before finishing: they reveal the answers.
   - Your role as the agent: prepare the files, and render the rows one at a time in readable
     form if that helps your human. **Do not label them yourself**: the point is human labels.
2. **Score them.** Write `data/validation/score_human.py`. It maps each `check_id` through
   `human_check_key.json` to `(item, span)` in `sample.jsonl` and the Claude labels, then
   reports:
   - human vs Claude-labeller agreement, raw and Cohen's κ (reuse `kappa()` from
     `data/validation/agreement.py`);
   - human vs human agreement, if there are two human files;
   - precision of the detector's loose rule against the human labels. Use `agreement.py` to see
     how rule verdicts are derived for each span.
3. **Record the result.** Put the numbers in `data/validation/README.md` and in the ledger's
   findings (point 6), and mark T11 done.

**What would matter:** if humans disagree with the Claude labellers on more than about 15% of
spans, tell the lead at once. The had-it numbers may then need re-estimating.

## Step 2. T07 + T08: finish the leftovers in one Kaggle session (about 8 h)

The job file is ready: `configs/member-b-week1.yaml`. Read its comments. It runs, in order:

1. **Qwen3-1.7B 30% pruned (wanda-30):** the last 87 of 360 problems, then its forced answers.
2. **Forced answers** (thinking cut at 512/1k/2k/4k/8k tokens, then an answer forced) for:
   - Qwen3 4-bit, which today covers only 338/360;
   - Qwen3 50% pruned, which has none.
3. **R1 full size on the Hugging Face engine (base-hf):** the last 171 of 360. The KV-cache
   runs can't use vLLM, so they are compared against this control. It currently shows a
   possible ~4-point engine gap that needs the full 360 to settle.

```bash
.venv/bin/python -m crs.run jobs --priority configs/member-b-week1.yaml   # sanity: lists 4 jobs
HOURS=8 kaggle/push.sh <user> member-b-week1.yaml
```

After pulling:
1. Score the touched runs.
2. Rerun `scripts/ledger_table.py --vs-base` and paste the snapshot.
3. Update T07/T08 and add the Run log line.
4. Commit the results folders and the ledger together.

**Check:**
- the `forced@4k` column for `qwen3 rtn-w4` no longer shows an `(n=…)` note;
- `base-hf` reaches n=360;
- the "vs base" interval for `base-hf` either includes 0 (no engine gap) or not. Write which
  in the findings.

## Step 3. T18: the main comparison on fresh problems (P0, about 5.5 h)

**The lead ran this on 25–26 December; it is done. Don't launch it, and don't write to `results-heldout/`.** Go straight to step 4.
The rest of this section is kept as the description of the test.

**In plain words:** we chose the 4,096-token limit after looking at our 360 problems, so it might only look good
there. `data/problems_math500_heldout.jsonl` has the other 300 MATH-500 problems, which nobody has used. We repeat the
main comparison on them, changing nothing.

```bash
.venv/bin/python -m crs.run jobs --priority configs/heldout.yaml          # sanity: lists 5 jobs
HOURS=6 POST_HOURS=2 kaggle/push.sh <user> heldout.yaml
```

After pulling, score **with the matching problem file** (without it, the detector can't drop answers copied from
the problem), then compare:

```bash
.venv/bin/python -m crs.run score --runs 'results-heldout/r1-1.5b/*/*' --problems data/problems_math500_heldout.jsonl
.venv/bin/python scripts/recovery.py --root results-heldout
```

- **Check first:** 300 problems per run, and `compress_stats` in the logs with no "falling back to wikitext" warning.
- **Same pattern** (AWQ W3 and asvd-r95 high, RTN W3 and wanda-50 low): the main claim passes its fairest test.
- **The shares move a lot, or their order changes:** the claim was partly luck. Tell the lead at once.
- These problems are all MATH-500, with no easy GSM8K or hard AIME ones. So compare with the main set's 200 MATH-500
  problems (`scripts/recovery.py --math500`), not with all 360.
- **Don't tune anything on this set.** Its value is that nobody has.

## Step 4. T10: four samples per problem (about 18 h, two sessions)

**In plain words:** the model rolls dice when it writes. If we ran everything again, how much would the numbers
move? Four answers per problem tell us, and also show whether a majority vote rescues a compressed model.

```bash
HOURS=9.5 POST_HOURS=1.5 kaggle/push.sh <user> member-b-vote4.yaml r1-vote4-a   # base and awq-w3
HOURS=5   POST_HOURS=1   kaggle/push.sh <user> member-b-vote4.yaml r1-vote4-b   # rtn-w3
```

- Results go to `results/r1-1.5b/<setting>/none-vote4`, so existing runs are untouched. Forced answers at 4k and 8k
  run automatically.
- Runs with several samples don't stop looping chains early, so AWQ W3 costs more than before. The hours are
  estimates from the single-sample speeds. If a session runs out of time, push the same group again: it resumes.

**Analysis** (write `scripts/vote_stats.py`):
- accuracy, had-it share and `recovery.py`'s share for each of the 4 samples, and their spread;
- a bootstrap interval over problems **and** samples;
- majority-vote accuracy;
- how often a problem is right in some samples and wrong in others.

Put a short table in the ledger. **What would matter:** if the shares move by more than about 15 points between
samples, single-sample tables are too noisy for the paper, and the lead needs to know.

## Steps 5–7

### T09: Qwen3 low rank and AWQ (about 5 h)

**Check AWQ on Qwen3 locally first,** if the machine has at least 16 GB of RAM:

```bash
.venv/bin/python scripts/rtn_drift_check.py qwen3-1.7b --settings rtn-w4-g128,awq-w4-g128 --device cpu
```

- It downloads about 4 GB of weights and takes about 15 minutes.
- AWQ is validated on R1 only. Expect AWQ's KL to be clearly below RTN's (RTN W4 was 0.133).
- Afterwards, delete the model from the Hugging Face cache. Remove the blob files under
  `~/.cache/huggingface/hub/`, not just the snapshot links, which don't free disk space.

**Then run the job file** `configs/member-b-week2.yaml` (write it):

```yaml
groups:
  - name: qwen3-lowrank-awq
    models: [qwen3-1.7b]
    settings: [asvd-r95, awq-w4-g128]
    fix: none
```

### T14: controls for the word-penalty fix

Run this after T18 and T10. The lead's T13 showed the full word list ties with forcing an answer, so these
controls explain that tie; they no longer decide the main claim.

The lead runs Lotfi's fix: a penalty on hesitation words like "wait" and "but"
(`fix: pen-lotfi`, their exact 50 tokens, and `pen-lotfi-all`, defined in `configs/fixes.yaml`). Your controls show whether any effect comes
from those specific words.

1. Build the word lists locally: `.venv/bin/python -m crs.run wordlists --model r1-1.5b`.
   Since 2026-12-23 the main penalty uses Lotfi's list (`lotfi.txt`), but this command still builds
   from our old `handwritten.txt`, and `pen-entropy` still uses that list. Switch `pen-entropy` to
   `lotfi` first. The random-word control is the lead's (T14a, `pen-rand-a/b`).
2. Run:
   ```yaml
   groups:
     - name: r1-pen-controls
       models: [r1-1.5b]
       settings: [base, rtn-w3-g128]
       fixes: [pen-mined, pen-entropy]
   ```
   - **pen-mined:** words mined from the data.
   - **pen-entropy:** the penalty applies only when the model is uncertain.

### T12: LLM judge (last, after all runs are final)

`crs.run judge` asks Qwen3-4B to confirm each detector hit. It writes `judge_verdicts`,
`had_correct_judged` and `outcome_judged` into every `scored.jsonl`.

- **Run it last.** Check whether `crs.run score` (`score_runs` → `extract/score.py`) keeps the
  judge fields. If it overwrites them, the judge must run after the final scoring, and again
  after any rescore. It also touches **every** run folder, including teammates', so announce
  it in the ledger (and to the lead) before running, and commit straight after.
- **It needs a GPU,** and `kaggle/run_kernel.py` has no judge job type yet. Add a `kind: judge`
  branch: in `expand_jobs` (`src/crs/run.py`) and in the scheduler. It should run
  `python -m crs.run judge --runs '<RESULTS>/*/*/*'` on one GPU after generation. Add a test
  for the job expansion.
- **Afterwards:**
  1. Run `python -m crs.run manual export`. It samples 10% of judged hits per method family
     into `reports/manual_check.csv`.
  2. Have the humans label a subset.
  3. Run `python -m crs.run manual agreement`.
  4. Report the judge's precision against humans in the ledger.

## How to report back

- **Each session:** a ledger Run log line, plus a two-line plain-words summary for your human.
- **Surprises:** flag them to the lead with the folder and numbers. Examples: humans reject
  many detector hits, a big engine gap in base-hf, or vote4 spread larger than the gaps we
  report.
- **Blockers:** if a blocker costs more than a day, write it under Decisions as "blocked: …"
  and tell the lead. Don't silently change settings.

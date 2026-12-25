# Run the R1-7B comparison on Kaggle

These jobs use DeepSeek-R1-Distill-Qwen-7B across two T4 GPUs. The main runs use the
same 360 problems, 8,192-token generation limit, and R1 sampling settings as the
1.5B experiment. They use simulated compression, with weights stored in FP16 for
inference.

## Smoke test

### From a Kaggle notebook

Select **GPU T4 x2** and enable internet access. Run these three cells in order
in the same notebook session. Wait for each cell to finish before moving on.

**Cell 1. Pull the repository**

```bash
%%bash
set -e
echo "Fetching the saif branch"
repo=/kaggle/temp/atml-project-saif
mkdir -p /kaggle/temp
if [ -d "$repo/.git" ]; then
  git -C "$repo" pull --ff-only
else
  git clone --branch saif --depth 1 --filter=blob:none --sparse \
    https://github.com/0x0shephard/atml-project.git "$repo"
fi
git -C "$repo" sparse-checkout set configs data kaggle src
git -C "$repo" log -1 --oneline
```

**Cell 2. Check GPUs and install dependencies**

```bash
%%bash
set -e
echo "Checking Kaggle GPUs"
nvidia-smi -L
python -u /kaggle/temp/atml-project-saif/kaggle/notebook_7b.py --setup-only --progress-minutes 1
```

**Cell 3. Run the baseline smoke test**

```bash
%%bash
set -e
python -u /kaggle/temp/atml-project-saif/kaggle/notebook_7b.py smoke-baseline --skip-install --progress-minutes 1
```

The runner prints elapsed time, attempts saved to disk, and its latest checkpoint
about every three minutes. Set `--progress-minutes 1` to check every minute.
While generation is in progress, some completed attempts can still be waiting
for their next write. Kaggle must start the session before the cell can print.

Use a fresh notebook session per group. Outputs are written under
`/kaggle/working`. Save the output, then attach it as an input in the next
notebook when that run needs it. Supply the mount directory containing
`results/` with `--resume-from /kaggle/input/...`. Forced-answer runs need their
matching free-run outputs. In-domain AWQ, Wanda, and ASVD need the complete baseline.

### From a terminal with the Kaggle CLI

From the repo root, use the existing [Kaggle setup](../README.md#kaggle) and sign
into the Kaggle CLI. Use an account with GPU and internet access. Allow disk space
for both the Hugging Face weights and a temporary compressed FP16 checkpoint.

```bash
KUSER=your-kaggle-username
bash kaggle/run-7b.sh "$KUSER" smoke-baseline
kaggle kernels logs -f "$KUSER/crs-r1-7b"
bash kaggle/pull.sh "$KUSER" crs-r1-7b
```

Once the baseline smoke session finishes and you pull its results, repeat with
`smoke-rtn-w4`. Each session has a two-hour cutoff and runs 10 problems at 2,048
tokens. Check that both runs write 10 readable chains with finite logprobs in
`results-smoke-7b/r1-7b/`. Check the logs for both GPUs and use the measured
throughput to plan the longer sessions.

For Experiment 3, start with `smoke-awq-w3` and run `awq-w3` after it passes.
Then use `smoke-awq-w4` before `awq-w4` and `smoke-awq-w3-ind` before
`awq-w3-ind`. Each smoke test runs 10 problems in its own session. The Pile
settings use calibration data from the repository. For both in-domain stages,
restore the completed 360-problem R1-7B baseline as an input, using the directory
that contains its extracted `results/` tree.

## Main experiment

Launch one group per session using `run-7b.sh`. The launcher requires exactly one
group, sets an eight-hour cutoff, and disables the automatic forced-answer step.
Wait for the session to finish, pull the output, and check the saved records and
job return codes before submitting the next group.
The baseline must finish all 360 problems before in-domain AWQ, Wanda, or ASVD calibrates on its
reasoning. The corresponding free runs must also finish before forcing answers.
Check the counts with `wc -l results/r1-7b/*/none/records.jsonl`.

| Setting | Free-run session | Forced-answer session at 4,096 tokens |
|---|---|---|
| Full precision | `baseline` | `forced-baseline` |
| RTN 4-bit | `rtn-w4` | `forced-rtn-w4` |
| RTN 3-bit | `rtn-w3` | `forced-rtn-w3` |
| AWQ 4-bit on Pile | `awq-w4` | `forced-awq-w4` |
| AWQ 3-bit on Pile | `awq-w3` | `forced-awq-w3` |
| AWQ 3-bit calibrated on R1-7B reasoning | `awq-w3-ind` | `forced-awq-w3-ind` |
| Wanda 50% sparsity | `wanda-50` | `forced-wanda-50` |
| ASVD 95% rank retention | `asvd-r95` | `forced-asvd-r95` |

```bash
bash kaggle/run-7b.sh "$KUSER" baseline
kaggle kernels logs -f "$KUSER/crs-r1-7b"
bash kaggle/pull.sh "$KUSER" crs-r1-7b
```

Each job uses both GPUs. If a generation session hits its time budget, pull
its outputs and submit the same group again to resume from saved attempts.
If a forced-answer job is interrupted before it writes its budget file, rerun
that pass. A completed budget file is reused on a relaunch.
The push script uploads inputs through the account's shared `crs-code` and
`crs-results` datasets. Coordinate launches if the account is already running
other experiments.

## Score the results locally

```bash
.venv/bin/python -m crs.run score --runs 'results/r1-7b/*/none'
.venv/bin/python scripts/ledger_table.py --vs-base
```

Compare the free-run gap and the forced-at-4K gap against the same 7B baseline.
Use only shared problem IDs when comparing an incomplete run. The smoke results
live in a separate directory from the main results.

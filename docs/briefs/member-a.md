# Brief for Member A's agent: scale the study to 7–8B models

> **AWQ runs are allowed again (27 December).** T23 is done: the official AutoAWQ recipe fails the same way as our simpler AWQ. New AWQ W3
> runs on the 1.5B and 1.7B models use `awq-w3-lib-d0`. The library version has not been tried on two GPUs, so ask the lead before
> any new 7B AWQ run.

> **New task, T25 (26 December): test an idea for our own fix.** Full instructions: `docs/briefs/new-ideas.md`.
> It uses R1-1.5B and no AWQ. Your order from now on:
> 1. **T28 first (new, 27 December):** stronger low rank on R1-7B, one Colab A100, ~3–4 h. Everything is ready: `docs/briefs/r1-7b-lowrank.md`.
> 2. **T25** (~8 GPU-h): shrink the layers that control stopping less than the others.
> 3. Nothing else on 7B without asking the lead.
>
> **Changed 27 December:** the lead now runs **all** the 7B settings, free and forced, including `asvd-r95`
> (`configs/r1-7b-main.yaml`), so don't start those. Your finished 7B files arrived on 27 December and are
> checked: `results-7b-a/`, LEDGER.md finding 3. Your
> two-GPU code is merged into `main`; branch from there. The KV-cache and 32k notebook is held (LEDGER.md, Decisions).

You are working in the `atml-project` repository, a research harness that studies how compressed
reasoning LLMs fail. Your job is the **scale-up workstream (W2)**: make the pipeline run 7–8B
models on Kaggle's two T4 GPUs, then produce the 7B results. This is the single biggest step
from a workshop paper to a NeurIPS-level one. Everything so far is on 1.5–1.7B models, and the
paper we answer (Lotfi et al., arXiv 2606.00206, NeurIPS 2026 oral) went up to 32B.

You have only this repository as context. Read before doing anything:
1. `CLAUDE.md`: the house rules.
2. `LEDGER.md`: the findings, task board (your tasks are **T03, T04, T05, T06**), run log and
   decisions.
3. `README.md`: the pipeline, Kaggle workflow and design notes.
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

**Your question:** does this table look the same at 7–8B?

**Update, 25 December.** Your first free runs answer part of it: AWQ W3 costs R1-7B only 4.4 points (79.7% → 75.3%),
close to what Lotfi et al. report for the same model. Next, in this order:
1. Push `results/r1-7b/{base,rtn-w4-g128,awq-w3-g128}` with the session logs' `compress_stats` lines, so they can be scored
   and compared problem by problem.
2. Forced answers at 4,096 tokens for `base` and `awq-w3-g128` (`forced-baseline`, `forced-awq-w3`).
3. `rtn-w3-g128` free, then forced. It hurt 1.5B by 24 points and is the real test of damage at 7B.
4. Stop there and tell the lead. The gap may be too small to split; the lead then picks a bigger model that AWQ W3 really
   damages (proposed: R1-Distill-Llama-8B, which loses 14.5 points on average in Lotfi's Table 1).

## Your work, in order

| Step | Task | GPU-h | Done when |
|---|---|---|---|
| 1 | **T03:** one model across both GPUs | ~1 | A 10-problem test gives readable text |
| 2 | **T04 core:** r1-7b `base`, `awq-w3-g128`, `rtn-w3-g128` | ~10–15 | 360 problems each, with forced answers |
| 3 | **Checkpoint:** run `recovery.py`, tell the lead what it shows | 0 | The lead says how to go on |
| 4 | **T04 rest:** `asvd-r95`, `wanda-50`, `awq-w4-g128` | ~10–15 | Same as step 2 |
| 5 | **T05:** a second 8B model, three settings | set by its speed test | Same table for that model |
| 6 | **T06:** 32k limit for two r1-7b settings | ~6 | 200 MATH-500 problems each |

The hours for 7B are guesses: nothing this size has run yet. The speed test in T03 replaces them.

## Hard rules

- **Only write to your folders:** `results/r1-7b/*`, `results/qwen3-8b/*`,
  `results-32k-ext/{r1-7b,qwen3-8b}/*`, `results-smoke-7b/*`, plus the code you change. Teammates are
  writing other `results/` folders at the same time. Commit with explicit paths
  (`git add results/r1-7b LEDGER.md …`), never `git add -A`. Run `git pull --rebase` before
  every push.
- **Never read, print or commit credentials.** Leave alone `~/.kaggle`, any `access_token` and
  any Hugging Face token. Your human signs in to Kaggle (`kaggle auth login`); you only run the
  scripts. The repo is public.
- **Explain each Kaggle launch first.** Before launching, explain to your human in plain words
  what the run tests, how long it takes, and what each outcome would mean. Then wait for their go.
- **Keep the ledger.** After every pulled session, follow the ledger rules: snapshot, task
  status, a Run log line (also for failed sessions), and Decisions for any setting change.
- **Run the tests.** Run `.venv/bin/python -m pytest -q` before every commit; 84 tests pass
  today. Add tests for new logic.
- **Stop and ask the lead** if a change would alter results for the existing 1.5B/1.7B runs:
  sampling, scoring, prompts or the compression code paths those runs use.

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
`kaggle kernels logs -f <user>/crs-run`, and fetch it with `kaggle/pull.sh <user> crs-run`.
Score locally with:

```bash
.venv/bin/python -m crs.run score --runs 'results/r1-7b/*/*'
```

## T03: run 7–8B models across both T4 GPUs (code)

**Why:** a 7B model in fp16 is about 15 GB. One T4 has 15 GB usable, so the model alone fills
it and leaves nothing for the KV cache. vLLM's tensor parallelism splits each layer across both
GPUs (about 7.6 GB of weights each, the rest for the cache). Today every job is pinned to one
GPU.

### Code changes

1. **`configs/models.yaml`.** Add two models, copying sampling and `chat_template_kwargs` from
   their small siblings:
   - `r1-7b`: `deepseek-ai/DeepSeek-R1-Distill-Qwen-7B`, family `r1-distill`, sampling as
     `r1-1.5b`.
   - `qwen3-8b`: `Qwen/Qwen3-8B`, family `qwen3-thinking`, sampling as `qwen3-1.7b`,
     `enable_thinking: true`.

   Give both `tensor_parallel: 2` and `dtype: float16`. T4 has no bf16. See the fp16 risk below.
2. **`src/crs/config.py`.** Add `tensor_parallel: int = 1` to `ModelConfig`, and read it in
   `models()` with `v.get("tensor_parallel", 1)`.
3. **`src/crs/run.py` `open_backend` and `src/crs/backends/vllm_backend.py`.**
   - Pass `tensor_parallel_size=mcfg.tensor_parallel` through `make_backend` into `LLM(...)`.
   - On T4s, vLLM's custom all-reduce needs GPU peer-to-peer access, which T4 pairs often
     lack. If startup hangs or errors, pass `disable_custom_all_reduce=True` and/or set the
     environment variable `NCCL_P2P_DISABLE=1`.
   - Check that `generate_stream` (the streaming path) and the loop stopper work unchanged
     with TP=2.
   - The budget step (`budget_run`), `extend_run` and `bench_run` also go through
     `open_backend`, so they get TP automatically. Verify it.
4. **`kaggle/run_kernel.py`, the scheduler loop in `main()`.** Today it starts one job per GPU
   with `CUDA_VISIBLE_DEVICES=<gpu>`. A job whose model has `tensor_parallel: 2` must:
   - wait until **both** GPUs are free;
   - start with `CUDA_VISIBLE_DEVICES=0,1`;
   - occupy both slots until it ends.

   Other rules:
   - The kernel can read the model's TP from `configs/models.yaml` in the code dataset
     (`CRS_CONFIG_DIR`), or `expand_jobs` can add it to the job dict.
   - Keep the time-budget and `killpg` cleanup logic working for TP jobs. vLLM starts worker
     processes, and they must all die with the job.
   - The forced-answer step at the end has its own scheduler, `run_on_gpus`, which also starts one job per
     GPU. It needs the same both-GPUs rule for these models. `forced_todo` picks its jobs and needs no change.
   - Factor the "which job can start on which GPUs" decision into a small pure function, and
     unit-test it.
5. **`src/crs/compress/apply.py` `build_checkpoint`.** It loads the full model with
   `.to(device)` onto one GPU, which won't fit at 7B.
   - Load with `device_map="auto"` across both GPUs (with a `max_memory` cap per GPU) whenever
     `tensor_parallel > 1`.
   - Check that every compression path still works when layers sit on different GPUs: RTN in
     `compress/quant.py`, Wanda's activation-norm hooks, AWQ in `compress/awq.py` (see
     `collect_inputs`, which sends input ids to `next(model.parameters()).device`) and ASVD.
   - After `save_pretrained`, **free both GPUs completely** (`del model`, `gc.collect()`,
     `torch.cuda.empty_cache()`) before vLLM starts in the same process. vLLM grabs 90% of each
     GPU.
   - CPU-only compression is not an option. Kaggle has about 29 GB of RAM, and AWQ on CPU for
     7B would take hours.
6. **Disk.** A compressed 7B checkpoint is about 15 GB under `/tmp/ckpt/gpu<N>`. Make sure each
   job's checkpoint is deleted when it ends (the scheduler already `rmtree`s it), and print
   `df -h /tmp` at kernel start.
7. **Tests.** Add tests for the scheduler function and the config field. The existing tiny-model
   tests must still pass.

### Smoke test (one short session, about 1 h)

Create `configs/scale-smoke.yaml`:

```yaml
groups:
  - name: smoke-7b
    models: [r1-7b]
    settings: [base, rtn-w4-g128]
    fix: none
    limit: 10
    max_tokens: 2048
    results: results-smoke-7b
```

Launch it with:
```bash
HOURS=1 POST_HOURS=0.3 kaggle/push.sh <user> scale-smoke.yaml
```
Explain it to your human first.

Check these in the `meta.json` of each run:
- `records_with_nonfinite_logprobs` must be 0;
- `tokens_per_s` (record it in the ledger);
- that the text reads normally.

**fp16 risk.** Qwen-family models have large activation outliers. Qwen3-1.7B peaked at about
17k against fp16's 65,504 limit, and 8B could overflow. If `qwen3-8b` shows non-finite
logprobs, record it in Decisions and tell the lead before trying a substitute. Candidates are
`deepseek-ai/DeepSeek-R1-Distill-Llama-8B` or keeping only `r1-7b`. Smoke-test `qwen3-8b` the
same way, with 10 problems, before T05.

**Done when:** both smoke runs produce finite, readable chains on two GPUs; the tests pass; and
the code is committed with a ledger Decision explaining the TP design.

### If two GPUs won't work

If T03 is still blocked after two working days (NCCL hangs, out of memory), stop and tell the lead. The fallback is
`Qwen/Qwen3-4B`: about 8 GB in fp16, so it should fit on one T4 with no new scheduler code, only a
`configs/models.yaml` entry. It is a smaller step up than 7B and Qwen3 is slow, so don't start with it.

## T04: R1-Distill-Qwen-7B main runs

Create `configs/scale-7b.yaml`:

```yaml
groups:
  # step 2: decides the paper's scope. None of these needs calibration text from base.
  - name: r1-7b-core
    models: [r1-7b]
    settings: [base, awq-w3-g128, rtn-w3-g128]
    fix: none
  # step 4: only after r1-7b-core is pulled and committed (ASVD and Wanda calibrate on base's chains)
  - name: r1-7b-rest
    models: [r1-7b]
    settings: [asvd-r95, wanda-50, awq-w4-g128]
    fix: none
```

- **Calibration text:**
  - **AWQ** uses Pile general text from the committed `data/calib/pile_val_pool.jsonl`, the same recipe as
    Lotfi et al., so it can run in the first group.
  - **ASVD and Wanda** read text from base's saved chains. If base isn't in the uploaded results, the code
    **silently falls back to wikitext** and the run can't be compared with 1.5B. So pull, score and commit the
    first group before you push the second.
- **Time:** use the smoke run's tokens per second. At 1.5B, 360 problems took 1.4M tokens at full size and
  2.4M for AWQ W3. A two-GPU job uses the whole machine, so jobs run one after another. Kaggle kills a session
  at 12 h, so keep `HOURS + POST_HOURS ≤ 11`. Unfinished runs resume next session.
- **Forced answers** at 512–8,192 tokens run at the end of the session (`POST_HOURS`, default 1.2; allow 2 for
  7B). Runs that didn't finish get theirs in the session that completes them. `recovery.py` needs them for
  base too.
- **After each session:** pull and score, run `scripts/ledger_table.py --vs-base` and paste the snapshot into
  `LEDGER.md`, update T04, add the Run log line, and commit `results/r1-7b` and `LEDGER.md` together.

### Checkpoint after the first group

```bash
.venv/bin/python scripts/recovery.py
```

Send the lead the two r1-7b rows and your reading of them:
- **AWQ mostly can't stop, RTN mostly real damage:** same as 1.5B. The main claim holds at a larger size.
- **Both, or neither, are "can't stop":** the split depends on size, not only on the method. The claim changes,
  so wait for the lead before the second group.
- **"loss too small":** 3-bit barely hurts 7B, so there is nothing to split. Tell the lead; the next step would
  be a harsher version, not the rest of the list.

Read the intervals, not only the middle value. With 360 problems the share is uncertain by 10–20 points.

## T05: a second 8B model (after T04)

Three settings: `base`, `awq-w3-g128`, `rtn-w4-g128`. The first choice is `qwen3-8b`, because Qwen3-1.7B is our second
small model. **Speed decides:** Qwen3's cache per token is large, and our first full Qwen3-1.7B session managed only 83
tokens per second per GPU, against about 300 for R1-1.5B. Run a 10-problem test first and work out the hours:
- **Under 6 h per setting:** run all 360 problems.
- **6 to 10 h:** ask the lead about running only the 200 MATH-500 problems.
- **Over 10 h, or fp16 overflow:** propose `deepseek-ai/DeepSeek-R1-Distill-Llama-8B` instead.

## T06: 32k extension for 7B (after T04)

This continues the chains that hit the 8,192 limit up to 32,768 tokens, on the 200 MATH-500
problems, for `base` and the worst-hit setting. Copy the `r1-awq-extend` group in
`configs/r1-awq.yaml` (`kind: extend`, `results: results-32k-ext`, `chunk_size: 20`). It reads
the finished 8k runs, so push it only after those are pulled.

## How to report back

- **Each session:** a ledger Run log line, plus a two-line plain-words summary for your human.
- **Surprises:** if anything contradicts the 1.5B findings, flag it to the lead with the run
  folder and numbers. Examples: AWQ-W3 had-it share near 50%, or no cut-off problem at 7B.
- **Blockers:** if a blocker costs more than a day (NCCL hang, OOM, fp16 overflow), write it
  under Decisions as "blocked: …" and tell the lead. Don't silently change models or settings.

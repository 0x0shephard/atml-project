# T28: does stronger low rank make R1-7B lose the ability to stop? (Member A)

Written 27 December 2026 by the lead, before any of these runs. **The rules below are fixed.** Read `CLAUDE.md` and `LEDGER.md` first.

## In plain words

On the small model, low rank mostly breaks one thing: the model can't stop thinking. If we cut its thinking and make it answer, most of the
lost points come back. On the 7B model the same setting (`asvd-r95`) costs only 2.8 points (−0.6 to 6.4, your run), so there is nothing to
test. Here we shrink the 7B model harder until it really loses points, then make it answer.

| What we may see | What it would mean |
|---|---|
| **Most of the loss comes back** when it must answer | "Can't stop" also happens in a bigger model. This is what the paper needs most |
| **Most of the loss stays** | At 7B low rank does real damage. The claim must be limited to the small model |
| **In between** | Unclear. We report it as unclear |
| It goes from fine to destroyed in one step | Nothing to test; tell the lead |

## What runs

| Version | 360 main problems | 300 fresh problems | |
|---|---|---|---|
| `base` (full size) | your finished run, now forced | free + forced | for comparison |
| `asvd-r95` | your finished run, now forced | – | too mild, for the dose curve |
| **`asvd-r90`** | free + forced | free + forced | new |
| **`asvd-r85`** | free + forced | free + forced | new |

On the 1.5B model these levels cost 17.5 (r95), 28.3 (r90, 120 problems) and 50.0 points (r85, 120 problems, 1.7% right, destroyed).
Free = 8,192 tokens. Forced = thinking cut at 4,096 (and 8,192) and an answer forced. Everything is calibrated on your full-size chains on the
main problems (`results-7b-a/`), like your `asvd-r95`. We use both problem sets because 360 alone are too few: on 1.5B they leave even
`asvd-r95` unclear (63%, 44 to 84), and with all 660 it is clear (73%, 61 to 87).

## Rules (`scripts/lowrank_7b.py` applies them)

1. A level **can be tested** if it has run on both problem sets (so `asvd-r95` is only for context), its whole 95% interval for the free loss is above 10 points and it still gets at least 10% right.
2. The **main level** is the mildest one that can be tested. It is picked on the free runs only, never on the forced answers.
3. For the main level: **CAN'T STOP** if the whole interval of the can't-stop share is above 50%, **REAL DAMAGE** if it is all below, else
   **UNCLEAR**. Other levels are reported and don't decide.
4. If every level is too mild, run again with `--levels 90 85 80`. If they go from too mild to destroyed, stop and tell the lead. No other levels
   without asking.

**What it can't show:** one model family, one sample per problem, our simplified low rank (one rank for every layer), and nothing about AWQ.

## How to run it: Colab, one A100 (40 or 80 GB), about 3–4 hours (a guess)

```python
from google.colab import drive
drive.mount("/content/drive")
```

```bash
%%bash
set -euo pipefail
cd /content
[ -d t28 ] || git clone --branch main --depth 1 --filter=blob:none --sparse https://github.com/0x0shephard/atml-project.git t28
cd t28
git sparse-checkout set configs data kaggle scripts src results-7b-a/r1-7b/base/none results-7b-a/r1-7b/asvd-r95/none
git log -1 --oneline
```

First a short test (two problems; it must end with `SMOKE TEST PASSED`):

```bash
!python -u /content/t28/kaggle/colab_lowrank_7b.py --out /content/drive/MyDrive/crs-t28 --install --smoke
```

Then the real run:

```bash
!python -u /content/t28/kaggle/colab_lowrank_7b.py --out /content/drive/MyDrive/crs-t28
```

- **If Colab disconnects:** run the cells again, with `--install` on the real run and without the short test. Finished chains and forced answers are kept on Drive. Never run it twice
  at the same time with the same `--out`.
- Don't edit the configs. The script makes its own copy that uses one GPU.
- At the end it prints the table and the verdict and writes `r1-7b-lowrank.tar.gz` to the same Drive folder.

## Send back

`r1-7b-lowrank.tar.gz` and the printed table, whatever it says. The archive holds the chains, forced answers, logs and `stats/` (how far each
shrunk model is from the original). Push it to your branch `saif` or send it directly. The lead checks it, marks it again and imports it into
`results-7b-lowrank/{main,fresh}/`:

```bash
python scripts/import_7b.py r1-7b-lowrank.tar.gz --results results-7b-lowrank/main
python scripts/import_7b.py r1-7b-lowrank.tar.gz --results results-7b-lowrank/fresh --inside results-heldout --problems data/problems_math500_heldout.jsonl
```

**Result, 27 December 23:45** (by the rules above): r90 and r85 TOO MILD, so r80 was added (rule 4). Main level **80%: CAN'T STOP**, 70% (59 to 80). Details in LEDGER.md, finding 3.

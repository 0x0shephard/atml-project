"""Turn a setting into a model checkpoint with simulated compression.

Every ``nn.Linear`` inside the decoder blocks is compressed; embeddings and ``lm_head``
are left untouched. The compressed values are written back into ordinary weights and the
model is saved as a normal HF checkpoint, which vLLM loads with no special support.
"""

from __future__ import annotations

import gc
import hashlib
import json
import logging
import random
from pathlib import Path

import torch
from torch import nn

from ..config import DATA_DIR, ModelConfig, Setting, calibration
from ..record import iter_records
from .awq import iter_awq
from .awq_ref import iter_autoawq
from .lowrank import asvd_truncate, svd_truncate
from .prune import collect_input_norms, magnitude_prune, wanda_prune
from .quant import fake_quant_rtn

log = logging.getLogger(__name__)

NEEDS_CALIBRATION = {"wanda", "asvd", "awq"}
NEEDS_NORMS = {"wanda", "asvd"}


def target_linears(model: nn.Module) -> dict[str, nn.Linear]:
    return {n: m for n, m in model.named_modules() if isinstance(m, nn.Linear) and ".layers." in n}


PILE_POOL = DATA_DIR / "calib" / "pile_val_pool.jsonl"


CHAIN_DRAWS = 4  # draws of the model's own chains start this many equal steps apart, so they never overlap


def pile_batches(tokenizer, n_samples: int, seq_len: int, pool: Path = PILE_POOL, draw: int = 0,  # noqa: ANN001
                 blocks: int | None = None, bos: bool = False) -> list[torch.Tensor]:
    """AutoAWQ's default calibration recipe on Pile validation text (what Lotfi et al. used): take
    the first ``n_samples`` documents (pool order is already shuffled with seed 42) that fit in
    ``seq_len`` tokens, join them and cut the result into ``seq_len``-token blocks. Short documents
    mean this gives fewer than ``n_samples`` blocks, as in AutoAWQ. The pool is built once by
    scripts/make_pile_calib.py and committed.

    ``draw`` k uses the k-th set of ``n_samples`` fitting documents (0 = AutoAWQ's). With ``blocks`` set,
    documents are added until there are that many full blocks, instead of stopping at ``n_samples``.
    ``bos`` puts the begin-of-text token before every document, as AutoAWQ does for models like R1 whose tokenizer
    adds one (found 2026-12-26; settings before that leave it out)."""
    if not pool.exists():
        raise FileNotFoundError(f"{pool} missing: run scripts/make_pile_calib.py")
    docs, skip, n_tok = [], draw * n_samples, 0
    with pool.open() as f:
        for line in f:
            ids = tokenizer(json.loads(line)["text"], add_special_tokens=False).input_ids
            if bos and tokenizer.bos_token_id is not None:
                ids = [tokenizer.bos_token_id, *ids]
            if not 0 < len(ids) <= seq_len:
                continue
            if skip:
                skip -= 1
                continue
            docs.append(torch.tensor(ids))
            n_tok += len(ids)
            if n_tok >= blocks * seq_len if blocks else len(docs) == n_samples:
                break
    if (n_tok < blocks * seq_len) if blocks else (draw and len(docs) < n_samples):
        raise ValueError(f"{pool} is too small for calibration draw {draw} ({n_samples} documents, {blocks} blocks)")
    cat = torch.cat(docs)
    n = blocks or len(cat) // seq_len
    return [cat[i * seq_len:(i + 1) * seq_len][None] for i in range(n)]


STOP_AFTER = 128  # tokens kept after the end-of-thinking marker in a `chain_ends` window


def stop_window(n_ids: int, end: int, seq_len: int) -> tuple[int, int]:
    """[start, stop) of the window around the end-of-thinking marker at position ``end``."""
    stop = min(n_ids, end + 1 + STOP_AFTER)
    return stop - seq_len, stop


def stop_batches(model_key: str, seq_len: int, where: str, draw: int, blocks: int,
                 pool: Path | None = None) -> list[torch.Tensor]:
    """T22: one ``seq_len``-token window from each of ``blocks`` finished chains of the full-size model.

    ``chain_ends``: the last stretch of thinking, the end-of-thinking marker and the start of the answer.
    ``chain_middles``: a random earlier stretch of thinking from the same chains, never touching the first window.
    Draw k uses the k-th set of ``blocks`` chains. The pool (scripts/make_stop_calib.py) holds chains from problems
    outside the main evaluation set, already shuffled, and long enough for both windows."""
    pool = pool or DATA_DIR / "calib" / f"stop_chains_{model_key}.jsonl"
    if not pool.exists():
        raise FileNotFoundError(f"{pool} missing: run scripts/make_stop_calib.py")
    with pool.open() as f:
        chains = [json.loads(line) for line in f][draw * blocks:(draw + 1) * blocks]
    if len(chains) < blocks:
        raise ValueError(f"{pool} is too small for draw {draw} of {blocks} chains")
    out = []
    for c in chains:
        start, stop = stop_window(len(c["ids"]), c["end"], seq_len)
        if start < seq_len:
            raise ValueError(f"chain {c['problem_id']} is too short for two windows of {seq_len} tokens")
        if where == "chain_middles":
            start = random.Random(c["problem_id"]).randint(0, start - seq_len)
        out.append(torch.tensor(c["ids"][start:start + seq_len])[None])
    return out


def calibration_batches(tokenizer, model_key: str, results_dir: Path | None, n_samples: int, seq_len: int,  # noqa: ANN001
                        source: str = "baseline_chains", draw: int = 0, blocks: int | None = None,
                        bos: bool = False) -> list[torch.Tensor]:
    """Calibration token blocks. ``source``: ``baseline_chains`` (the full-size model's own saved
    chains, falling back to wikitext if there are none), ``pile`` (AutoAWQ's recipe, see
    ``pile_batches``), ``chain_ends`` or ``chain_middles`` (see ``stop_batches``) or ``wikitext``.

    ``draw`` picks a different, non-overlapping part of the text and ``blocks`` fixes the number of blocks."""
    if source == "pile":
        return pile_batches(tokenizer, n_samples, seq_len, draw=draw, blocks=blocks, bos=bos)
    if source in ("chain_ends", "chain_middles"):
        return stop_batches(model_key, seq_len, source, draw, blocks or n_samples)
    texts: list[str] = []
    if source == "baseline_chains" and results_dir is not None:
        run = Path(results_dir) / model_key / "base" / "none"
        texts = [r["think_text"] + r["answer_text"] for r in iter_records(run)]
        if not texts:
            if draw:
                raise FileNotFoundError(f"calibration draw {draw} needs the base chains at {run}")
            log.warning("no baseline chains at %s; falling back to wikitext for calibration", run)
    if not texts:
        from datasets import load_dataset

        ds = load_dataset("wikitext", "wikitext-2-raw-v1", split="train")
        texts = ["\n\n".join(ds["text"])]
    ids = tokenizer("\n\n".join(texts), add_special_tokens=False, return_tensors="pt").input_ids[0]
    total = len(ids) // seq_len
    n = min(blocks or n_samples, total)
    if n == 0:
        return [ids[None, :seq_len]]
    start = draw * (total // CHAIN_DRAWS)
    if draw and (draw >= CHAIN_DRAWS or n > total // CHAIN_DRAWS):
        raise ValueError(f"calibration draw {draw} of {n} blocks does not fit in {total} blocks of text")
    return [ids[i * seq_len:(i + 1) * seq_len][None] for i in range(start, start + n)]


@torch.no_grad()
def compress_model(model: nn.Module, spec: dict, calib: list[torch.Tensor] | None = None) -> dict:
    """Apply ``spec`` (a setting's ``weight`` block) in place. Returns summary stats."""
    method = spec["method"]
    linears = target_linears(model)
    norms, extra = None, {}
    if method in NEEDS_CALIBRATION and calib is None:
        raise ValueError(f"{method} needs calibration batches")
    if method in NEEDS_NORMS:
        norms = collect_input_norms(model, linears, calib)
    if method == "awq" and spec.get("impl") == "autoawq":  # the library's own recipe, one decoder layer at a time
        order = iter_autoawq(model, calib, spec["bits"], spec.get("group_size", 128), stats=extra)  # type: ignore[arg-type]
    elif method == "awq":  # works a group of layers at a time, so walk its output instead
        order = iter_awq(model, linears, calib, spec["bits"], spec.get("group_size", 128),  # type: ignore[arg-type]
                         n_tokens=spec.get("n_tokens", 4096), clip=spec.get("clip", True), stats=extra)
    else:
        order = ((n, None) for n in linears)
    rel_err, zeros, total = [], 0, 0
    for name, awq_w in order:
        lin = linears[name]
        w = lin.weight.data
        wf = w.float()
        if awq_w is not None:
            new = awq_w.float()
        elif method == "rtn":
            new = fake_quant_rtn(wf, spec["bits"], spec.get("group_size", 128), spec.get("sym", False))
        elif method == "magnitude":
            new = magnitude_prune(wf, spec["sparsity"])
        elif method == "wanda":
            new = wanda_prune(wf, norms[name], spec["sparsity"])  # type: ignore[index]
        elif method == "svd":
            new = svd_truncate(wf, spec["rank_frac"])
        elif method == "asvd":
            new = asvd_truncate(wf, norms[name], spec["rank_frac"], spec.get("alpha", 0.5))  # type: ignore[index]
        else:
            raise ValueError(f"unknown method {method}")
        rel_err.append(float((new - wf).norm() / wf.norm().clamp_min(1e-12)))
        zeros += int((new == 0).sum())
        total += new.numel()
        lin.weight.data.copy_(new.to(w.dtype))
    return {
        "n_linear": len(linears),
        "mean_rel_frob_error": sum(rel_err) / max(len(rel_err), 1),
        "max_rel_frob_error": max(rel_err, default=0.0),
        "zero_fraction": zeros / max(total, 1),
        **extra,
    }


def build_checkpoint(model_cfg: ModelConfig, setting: Setting, out_root: Path, results_dir: Path | None = None,
                     device: str | None = None) -> str:
    """Return a path (or hub id) vLLM/HF can load for this setting, building it if needed."""
    if not setting.changes_weights:
        return model_cfg.hf_id  # type: ignore[return-value]
    out = Path(out_root) / model_cfg.key / setting.name
    if (out / "DONE").exists():
        return str(out)
    from transformers import AutoModelForCausalLM, AutoTokenizer

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    save_dtype = getattr(torch, model_cfg.dtype)
    work_dtype = save_dtype if device == "cuda" else torch.float32
    spec = dict(setting.weight)  # type: ignore[arg-type]
    sharded = model_cfg.tensor_parallel > 1
    if sharded:
        if device != "cuda" or torch.cuda.device_count() < model_cfg.tensor_parallel:
            raise RuntimeError(f"{model_cfg.key} needs {model_cfg.tensor_parallel} visible CUDA GPUs")
        if spec["method"] in NEEDS_CALIBRATION:
            source = spec.get("calib") or calibration().get("source", "baseline_chains")
            if source == "baseline_chains":
                baseline = Path(results_dir or "results") / model_cfg.key / "base" / "none" / "records.jsonl"
                if not baseline.is_file() or not baseline.stat().st_size:
                    raise FileNotFoundError(f"Run and pull the baseline before calibration: {baseline}")
        model = AutoModelForCausalLM.from_pretrained(
            model_cfg.hf_id, torch_dtype=save_dtype, device_map="balanced",
            max_memory={gpu: "12GiB" for gpu in range(model_cfg.tensor_parallel)},
        ).eval()
        if any(str(d) in {"cpu", "disk", "meta"} for d in model.hf_device_map.values()):
            raise RuntimeError(f"{model_cfg.key} did not fit on the GPUs: {model.hf_device_map}")
    else:
        model = AutoModelForCausalLM.from_pretrained(model_cfg.hf_id, torch_dtype=work_dtype).to(device).eval()
    tok = AutoTokenizer.from_pretrained(model_cfg.tokenizer_path)
    calib = None
    if spec["method"] in NEEDS_CALIBRATION:
        c = calibration()
        # AWQ uses AutoAWQ's calibration size (128 x 512 tokens) unless the setting says otherwise
        n_samples = spec.get("calib_samples", 128 if spec["method"] == "awq" else c.get("n_samples", 128))
        seq_len = spec.get("calib_seq_len", 512 if spec["method"] == "awq" else c.get("seq_len", 2048))
        # a setting may name its own calibration text (`calib: pile | baseline_chains | chain_ends | chain_middles | wikitext`)
        source = spec.pop("calib", None) or c.get("source", "baseline_chains")
        draw, blocks = spec.get("calib_draw", 0), spec.get("calib_blocks")
        calib = calibration_batches(tok, model_cfg.key, results_dir, n_samples, seq_len, source, draw, blocks,
                                    spec.get("calib_bos", False))
        digest = hashlib.sha256(b"".join(b.numpy().tobytes() for b in calib)).hexdigest()[:12]
        log.info("calibration for %s: %s draw %d, %d blocks of %d tokens, sha %s", setting.name, source, draw,
                 len(calib), seq_len, digest)
        spec_log = {**spec, "calib": source, "calib_n_blocks": len(calib), "calib_sha": digest}
    else:
        spec_log = spec
    stats = compress_model(model, spec, calib)
    log.info("compressed %s/%s: %s", model_cfg.key, setting.name, stats)
    out.mkdir(parents=True, exist_ok=True)
    if not sharded:
        model.to(save_dtype)
    model.save_pretrained(out, safe_serialization=True)
    tok.save_pretrained(out)
    (out / "compress_stats.json").write_text(json.dumps({"setting": setting.name, **spec_log, **stats}, indent=2))
    (out / "DONE").touch()
    del model
    if sharded:
        gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
    return str(out)

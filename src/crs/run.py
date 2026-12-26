"""Command-line entry point.

    python -m crs.run gen      --model r1-1.5b --setting rtn-w3-g128 --fix none [--samples 4] [--limit 10]
    python -m crs.run budget   --model r1-1.5b --setting rtn-w3-g128 --fix none
    python -m crs.run score    --runs 'results/r1-1.5b/*/*'
    python -m crs.run judge    --runs 'results/*/*/*'
    python -m crs.run wordlists --model r1-1.5b
    python -m crs.run manual   export|agreement ...
    python -m crs.run jobs     --priority configs/priority.yaml
    python -m crs.run report   --results results --out reports
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import logging
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

from . import config, data
from .backends.base import Backend, DecodeSpec, make_backend
from .decoding.budget import FORCED_MAX_TOKENS, budget_record, forced_prompt, needs_forcing
from .decoding.penalties import VARIANT_PREFIXES, expand_wordlist, logit_bias, read_tokens, read_wordlist
from .prompts import load_tokenizer, prompt_ids, token_info
from .record import GenResult, RunWriter, build_record, iter_records, load_arrays, run_dir, write_records

log = logging.getLogger("crs")

DEFAULT_RESULTS = Path("results")
DEFAULT_CKPT = Path("checkpoints")


@contextmanager
def generation_lock(directory: Path):
    """Keep a second local generation process from writing to the same run."""
    import fcntl

    directory = directory.resolve()
    key = hashlib.sha256(str(directory).encode()).hexdigest()
    lock_root = Path(tempfile.gettempdir()) / "crs-generation-locks"
    lock_root.mkdir(exist_ok=True)
    # Keep the lock file in place so all processes use the same inode. The OS
    # releases the lock on close or process exit, including after an interrupt.
    with (lock_root / key).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(f"Generation is already active for {directory}. Check the existing run before retrying.") from None
        yield


def stable_seed(seed: int, pid: str) -> int:
    return int(hashlib.sha256(f"{seed}-{pid}".encode()).hexdigest()[:8], 16)


def decode_spec(model_key: str, fix_name: str, tokenizer, max_tokens: int, samples: int) -> DecodeSpec:  # noqa: ANN001
    mcfg = config.models()[model_key]
    fx = config.fixes()[fix_name]
    gd = config.generation_defaults()
    s = mcfg.sampling
    spec = DecodeSpec(max_tokens=max_tokens, temperature=s["temperature"], top_p=s["top_p"], top_k=s.get("top_k", -1),
                      n=samples, logprobs_k=gd["logprobs_k"])
    if fx.type == "logit_bias" and "tokens" in fx.params:
        spec.logit_bias = logit_bias(read_tokens(fx.params["tokens"], tokenizer), fx.params["alpha"])
    elif fx.type == "logit_bias":
        wl = expand_wordlist(read_wordlist(fx.params["wordlist"], model_key), tokenizer,
                             fx.params.get("prefixes", VARIANT_PREFIXES))
        spec.logit_bias = logit_bias(wl.token_ids, fx.params["alpha"])
    elif fx.type == "entropy_adaptive":
        wl = expand_wordlist(read_wordlist(fx.params["wordlist"], model_key), tokenizer)
        spec.entropy_penalty = {
            "token_ids": wl.token_ids,
            "alpha_max": fx.params["alpha_max"],
            "h0": fx.params["h0"],
            "tau": fx.params["tau"],
            "think_end_ids": tokenizer.encode(mcfg.think_end, add_special_tokens=False),
        }
    elif fx.type == "budget":
        raise SystemExit(f"fix {fix_name!r} is derived from the 'none' run: use `crs.run budget` then `score`")
    return spec


def open_backend(model_key: str, setting_name: str, max_model_len: int, results: Path, ckpt_dir: Path,
                 entropy_penalty: bool = False, backend: str | None = None,
                 attention_backend: str | None = None) -> Backend:
    from .compress.apply import build_checkpoint

    mcfg = config.models()[model_key]
    st = config.settings()[setting_name]
    if mcfg.tensor_parallel > 1 and (backend or st.backend) != "vllm":
        raise ValueError(f"{model_key} requires the vLLM backend for multi-GPU inference")
    if st.changes_weights:
        log.info("stage: preparing %s checkpoint (loading weights, compressing, and saving)", setting_name)
    path = build_checkpoint(mcfg, st, ckpt_dir, results)
    log.info("stage: loading %s on %d GPU(s)", model_key, mcfg.tensor_parallel)
    engine = make_backend(
        backend or st.backend,
        model_path=path,
        tokenizer_path=mcfg.tokenizer_path,
        dtype=mcfg.dtype,
        max_model_len=max_model_len,
        seed=config.generation_defaults()["seed"],
        enable_entropy_penalty=entropy_penalty,
        kv=st.kv,
        batch_size=mcfg.hf_batch_size,
        attention_backend=attention_backend or config.generation_defaults().get("vllm_attention_backend"),
        tensor_parallel=mcfg.tensor_parallel,
        max_num_seqs=mcfg.vllm_max_num_seqs,
    )
    log.info("stage: model ready")
    return engine


def bench_run(model_key: str, attention_backend: str, concurrency: int, gen_tokens: int, results: Path,
              ckpt_dir: Path = DEFAULT_CKPT) -> dict:
    """vLLM throughput: `concurrency` problems at once, each generating exactly `gen_tokens`
    tokens (EOS ignored) with the real sampling and logprob settings. Writes one JSON file."""
    mcfg = config.models()[model_key]
    gd = config.generation_defaults()
    tok = load_tokenizer(mcfg.tokenizer_path)
    problems = data.load(limit=concurrency)
    prompts = [prompt_ids(p, mcfg, tok) for p in problems]
    out = {"model": model_key, "attention_backend": attention_backend, "concurrency": len(prompts),
           "gen_tokens": gen_tokens}
    t0 = time.time()
    be = open_backend(model_key, "base", max(len(p) for p in prompts) + gen_tokens + 16, results, ckpt_dir,
                      backend="vllm", attention_backend=attention_backend)
    out["startup_s"] = time.time() - t0
    spec = decode_spec(model_key, "none", tok, gen_tokens, 1)  # the real sampling and logprob settings
    spec.ignore_eos = True
    spec.seeds = [stable_seed(gd["seed"], p["id"]) for p in problems]
    t1 = time.time()
    res = be.generate(prompts, spec)
    dt = time.time() - t1
    n_tok = sum(len(r[0].token_ids) for r in res)
    out.update({"gen_s": dt, "tokens": n_tok, "tokens_per_s": n_tok / dt, "per_seq_tokens_per_s": n_tok / dt / len(prompts),
                "nonfinite": int(sum(not np.isfinite(r[0].logprobs).all() for r in res if r[0].logprobs is not None))})
    d = results / "bench"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{model_key}__{attention_backend}__c{len(prompts)}.json").write_text(json.dumps(out, indent=1))
    log.info("bench %s", out)
    return out


class _Saver:
    """Collects finished chains and writes them every ``every`` chains or ``every_s`` seconds."""

    def __init__(self, writer: RunWriter, every: int = 20, every_s: float = 300.0):
        self.writer, self.every, self.every_s = writer, every, every_s
        self.recs: list[dict] = []
        self.arrs: list[dict] = []
        self.t = time.time()
        self.n = 0

    def add(self, rec: dict, arr: dict) -> None:
        self.recs.append(rec)
        self.arrs.append(arr)
        self.n += 1
        if len(self.recs) >= self.every or time.time() - self.t >= self.every_s:
            self.flush()

    def flush(self) -> None:
        if self.recs:
            self.writer.write_chunk(self.recs, self.arrs)
            log.info("saved %d chains (%d so far)", len(self.recs), self.n)
        self.recs, self.arrs, self.t = [], [], time.time()


def _stop_check(gd: dict):  # noqa: ANN202
    from .decoding.loops import LoopRule, is_looping

    rule = LoopRule.from_config(gd.get("loop_stop"))
    return (None, 256) if rule is None else ((lambda ids: is_looping(ids, rule)), rule.every)


def _stream(backend: Backend, prompts: list, spec, on_done, stop, chunk: int, every: int) -> None:  # noqa: ANN001
    from .backends.vllm_backend import VLLMBackend

    if isinstance(backend, VLLMBackend):
        backend.generate_stream(prompts, spec, on_done, stop, chunk, check_every=every)
    else:
        backend.generate_stream(prompts, spec, on_done, stop, chunk)


def generate_run(model_key: str, setting: str, fix: str, samples: int = 1, limit: int | None = None,
                 max_tokens: int | None = None, shard: tuple[int, int] = (0, 1), results: Path = DEFAULT_RESULTS,
                 ckpt_dir: Path = DEFAULT_CKPT, backend: Backend | None = None, backend_kind: str | None = None,
                 problems_file: Path | None = None, chunk_size: int | None = None,
                 calib_results: Path | None = None) -> Path:
    """``calib_results``: where the full-size model's saved chains are, for settings calibrated on them
    (Wanda, ASVD, awq-*-ind). Needed when ``results`` is a separate folder without a base run: otherwise
    calibration silently falls back to wikitext and the compressed model differs from the main runs'."""
    mcfg = config.models()[model_key]
    gd = config.generation_defaults()
    max_tokens = max_tokens or gd["max_tokens"]
    problems = data.load(problems_file or data.PROBLEMS_FILE, limit=limit)
    problems = problems[shard[0]::shard[1]]
    rd = run_dir(results, model_key, setting, fix, samples)
    writer = RunWriter(rd)
    meta_file = rd / "meta.json"
    if meta_file.exists():
        # resume skips finished problems, so never mix chains generated with a different length limit
        # (e.g. 1,024-token smoke results inside an 8,192-token main run)
        old = {s.get("max_tokens") for s in json.loads(meta_file.read_text()).get("sessions", [])}
        if old - {max_tokens}:
            raise ValueError(f"{rd} holds results generated with max_tokens={sorted(old)}, not {max_tokens}; "
                             "move them aside before resuming")
    done = writer.done()
    todo = [p for p in problems if done.get(p["id"], 0) < samples]
    log.info("%s: %d/%d problems to do", rd, len(todo), len(problems))
    if not todo:
        return rd

    log.info("stage: loading tokenizer for %d remaining problems", len(todo))
    tok = load_tokenizer(mcfg.tokenizer_path)
    hand = expand_wordlist(read_wordlist("handwritten"), tok)
    tinfo = token_info(mcfg, tok, set(hand.token_ids))
    spec = decode_spec(model_key, fix, tok, max_tokens, samples)
    own_backend = backend is None
    if backend is None:
        backend = open_backend(model_key, setting, max_tokens + 2048, calib_results or results, ckpt_dir,
                               entropy_penalty=bool(spec.entropy_penalty), backend=backend_kind)

    t_start, n_tok, n_nonfinite = time.time(), 0, 0
    kind = backend_kind or config.settings()[setting].backend
    chunk = chunk_size or (gd.get("chunk_size_hf", gd["chunk_size"]) if kind == "hf" else gd["chunk_size"])
    saver = _Saver(writer, gd.get("save_every", chunk), gd.get("save_every_s", 300))
    stop, every = _stop_check(gd)
    n_loop = 0
    spec.seeds = [stable_seed(gd["seed"], p["id"]) for p in todo]

    def done_one(i: int, samples_out: list) -> None:
        nonlocal n_tok, n_nonfinite, n_loop
        for si, g in enumerate(samples_out):
            if g.logprobs is not None and not np.all(np.isfinite(g.logprobs)):
                n_nonfinite += 1
            n_loop += g.finish_reason == "loop"
            r, a = build_record(todo[i], model_key, setting, fix, si, g, tok, tinfo)
            saver.add(r, a)
            n_tok += len(g.token_ids)

    log.info("stage: generating reasoning for %d remaining problems", len(todo))
    _stream(backend, [prompt_ids(p, mcfg, tok) for p in todo], spec, done_one, stop, chunk, every)
    saver.flush()
    log.info("stage: saved generated reasoning")
    dt = time.time() - t_start
    writer.write_meta({
        "model": model_key, "setting": setting, "fix": fix, "samples": samples, "max_tokens": max_tokens,
        "n_problems": len(todo), "tokens": n_tok, "seconds": dt, "tokens_per_s": n_tok / max(dt, 1e-9),
        "records_with_nonfinite_logprobs": n_nonfinite, "hesitation_skipped_words": hand.skipped,
        "logit_bias_tokens": len(spec.logit_bias or {}), "stopped_looping": n_loop,
    })
    if n_nonfinite:
        log.warning("%d records had non-finite logprobs: check fp16 numerics (models.yaml dtype)", n_nonfinite)
    if own_backend:
        backend.close()
    return rd


def extend_run(model_key: str, setting: str, max_tokens: int, from_results: Path, results: Path,
               chunk_size: int = 20, ckpt_dir: Path = DEFAULT_CKPT, backend: Backend | None = None,
               problems_file: Path | None = None) -> Path:
    """Rerun a finished no-fix run with a longer length limit by continuing its cut-off chains.

    A chain that ended before the old limit is copied unchanged. A chain cut off at the old
    limit is continued from its last token (same sampling settings, a fresh seed) until it
    stops or reaches ``max_tokens`` in total. Sampling is token by token, so a continued chain
    is a draw from the same distribution as a chain generated with the longer limit from the
    start, and it stays paired with the short-limit chain it extends. Unlike a fresh run,
    this keeps every token already generated.
    """
    mcfg = config.models()[model_key]
    gd = config.generation_defaults()
    src = run_dir(from_results, model_key, setting, "none")
    rd = run_dir(results, model_key, setting, "none")
    if rd.resolve() == src.resolve():
        raise ValueError("extend needs a different results folder from the run it extends")
    meta_file = rd / "meta.json"
    if meta_file.exists():
        old = {s.get("max_tokens") for s in json.loads(meta_file.read_text()).get("sessions", [])}
        if old - {max_tokens}:
            raise ValueError(f"{rd} holds results with max_tokens={sorted(old)}, not {max_tokens}")
    wanted = {p["id"] for p in data.load(problems_file or data.PROBLEMS_FILE)}
    probs = {p["id"]: p for p in data.load(data.PROBLEMS_FILE)}
    if problems_file:
        probs.update({p["id"]: p for p in data.load(problems_file)})
    srcs = [r for r in iter_records(src) if r["problem_id"] in wanted and r["sample_idx"] == 0]
    writer = RunWriter(rd)
    done = writer.done()
    srcs = [r for r in srcs if r["problem_id"] not in done]
    arrs = load_arrays(src, srcs)
    keep = [r for r in srcs if r["finish_reason"] != "length"]
    cont = [r for r in srcs if r["finish_reason"] == "length" and r["n_tokens"] < max_tokens]
    log.info("%s: %d chains to copy, %d to continue (to %d tokens)", rd, len(keep), len(cont), max_tokens)
    tok = load_tokenizer(mcfg.tokenizer_path)
    hand = expand_wordlist(read_wordlist("handwritten"), tok)
    tinfo = token_info(mcfg, tok, set(hand.token_ids))

    def as_gen(r: dict) -> GenResult:
        a = arrs[r["rid"]]
        return GenResult(a["ids"].tolist(), a.get("lp"), a.get("ent"), r["finish_reason"])

    if keep:  # copied chains keep their original arrays; the record is rebuilt so the fields match
        out = [build_record(probs[r["problem_id"]], model_key, setting, "none", 0, as_gen(r), tok, tinfo) for r in keep]
        writer.write_chunk([o[0] for o in out], [o[1] for o in out])
    own = backend is None
    if cont and backend is None:
        backend = open_backend(model_key, setting, max_tokens + 2048, from_results, ckpt_dir)
    t_start, n_new, n_loop = time.time(), 0, 0
    if cont:
        olds = [as_gen(r) for r in cont]
        prompts = [prompt_ids(probs[r["problem_id"]], mcfg, tok) + g.token_ids for r, g in zip(cont, olds)]
        # every continued chain has the same room left only if the old ones all hit the same
        # limit, which they did (they were cut off); take the room of the longest to be safe
        spec = decode_spec(model_key, "none", tok, max_tokens - max(len(g.token_ids) for g in olds), 1)
        spec.seeds = [stable_seed(gd["seed"] + 1, r["problem_id"]) for r in cont]
        saver = _Saver(writer, gd.get("save_every", chunk_size), gd.get("save_every_s", 300))
        stop, every = _stop_check(gd)
        cat = lambda a, b: None if a is None or b is None else np.concatenate([np.asarray(a, np.float32), np.asarray(b, np.float32)])  # noqa: E731

        def done_one(i: int, o: list) -> None:
            nonlocal n_new, n_loop
            r, g, new = cont[i], olds[i], o[0]
            n_new += len(new.token_ids)
            n_loop += new.finish_reason == "loop"
            merged = GenResult(g.token_ids + list(new.token_ids), cat(g.logprobs, new.logprobs),
                               cat(g.entropy, new.entropy), new.finish_reason)
            rec, a = build_record(probs[r["problem_id"]], model_key, setting, "none", 0, merged, tok, tinfo)
            rec["extended_from"] = r["n_tokens"]
            saver.add(rec, a)

        # the loop check sees only the new tokens; a chain already looping at the old limit is
        # caught within its first few hundred new tokens
        _stream(backend, prompts, spec, done_one, stop, chunk_size, every)
        saver.flush()
    writer.write_meta({"model": model_key, "setting": setting, "fix": "none", "samples": 1, "max_tokens": max_tokens,
                       "extended_from": str(src), "n_copied": len(keep), "n_continued": len(cont), "stopped_looping": n_loop,
                       "new_tokens": n_new, "seconds": time.time() - t_start})
    if own and backend is not None:
        backend.close()
    return rd


def swap_run(model_key: str, setting: str, writer: str, at: int, max_tokens: int, sources: list[tuple[Path, Path]],
             results: Path, other: str | None = None, calib_results: Path = DEFAULT_RESULTS, chunk_size: int = 20,
             ckpt_dir: Path = DEFAULT_CKPT, backend: Backend | None = None) -> Path:
    """The swap test (T27): ``setting`` continues the first ``at`` thinking tokens that ``writer`` wrote.

    Only problems where BOTH models were still thinking after ``at`` tokens in their own saved runs are used, so
    the two directions of a pair cover the same problems. ``other`` is the second model of the pair (default: the
    writer). ``sources``: (results folder, problem file) pairs holding the saved runs. Each chain may reach
    ``max_tokens`` in total, like the saved runs, whose own continuations are the two unswapped cells: sampling is
    token by token, so they are draws from the same distribution as a continuation started at ``at``.
    """
    mcfg = config.models()[model_key]
    gd = config.generation_defaults()
    if writer == setting:
        raise ValueError("the unswapped cells are the saved runs; writer and setting must differ")
    rd = run_dir(results, model_key, setting, f"from-{writer}-{at}")
    meta_file = rd / "meta.json"
    if meta_file.exists():
        old = {s.get("max_tokens") for s in json.loads(meta_file.read_text()).get("sessions", [])}
        if old - {max_tokens}:
            raise ValueError(f"{rd} holds results with max_tokens={sorted(old)}, not {max_tokens}")
    out = RunWriter(rd)
    done = out.done()
    todo: list[tuple[dict, dict, list[int]]] = []  # (problem, writer's record, its first `at` tokens)
    n_used = 0
    for root, problems_file in sources:
        probs = {p["id"]: p for p in data.load(problems_file)}
        src = run_dir(root, model_key, writer, "none")
        going = {r["problem_id"] for r in iter_records(run_dir(root, model_key, other or setting, "none"))
                 if r["sample_idx"] == 0 and r["n_think_tokens"] > at}
        recs = [r for r in iter_records(src)
                if r["sample_idx"] == 0 and r["n_think_tokens"] > at and r["problem_id"] in going and r["problem_id"] in probs]
        n_used += len(recs)
        recs = [r for r in recs if r["problem_id"] not in done]
        arrs = load_arrays(src, recs, ("ids",))
        todo += [(probs[r["problem_id"]], r, arrs[r["rid"]]["ids"][:at].tolist()) for r in recs]
    log.info("%s: %d/%d chains to continue from token %d", rd, len(todo), n_used, at)
    if not n_used:
        raise ValueError(f"no problem where both models are still thinking after {at} tokens: are the saved runs there?")
    if not todo:
        return rd
    tok = load_tokenizer(mcfg.tokenizer_path)
    tinfo = token_info(mcfg, tok, set(expand_wordlist(read_wordlist("handwritten"), tok).token_ids))
    own = backend is None
    if backend is None:
        backend = open_backend(model_key, setting, max_tokens + 2048, calib_results, ckpt_dir)
    spec = decode_spec(model_key, "none", tok, max_tokens - at, 1)
    spec.seeds = [stable_seed(gd["seed"] + 2, p["id"]) for p, _r, _ids in todo]
    saver = _Saver(out, gd.get("save_every", chunk_size), gd.get("save_every_s", 300))
    stop, every = _stop_check(gd)
    t_start, n_new = time.time(), 0

    def done_one(i: int, o: list) -> None:
        nonlocal n_new
        p, _r, prefix = todo[i]
        n_new += len(o[0].token_ids)
        # no log-probs or entropies: the first part would be the writer's and the rest the continuing model's
        g = GenResult(prefix + list(o[0].token_ids), None, None, o[0].finish_reason)
        rec, a = build_record(p, model_key, setting, rd.name, 0, g, tok, tinfo)
        rec.update({"writer": writer, "swapped_at": at})
        saver.add(rec, a)

    _stream(backend, [prompt_ids(p, mcfg, tok) + ids for p, _r, ids in todo], spec, done_one, stop, chunk_size, every)
    saver.flush()
    out.write_meta({"model": model_key, "setting": setting, "fix": rd.name, "samples": 1, "max_tokens": max_tokens, "writer": writer,
                    "swapped_at": at, "n_problems": len(todo), "new_tokens": n_new, "seconds": time.time() - t_start})
    if own:
        backend.close()
    return rd


def budget_run(model_key: str, setting: str, fix: str, samples: int = 1, budgets: list[int] | None = None,
               results: Path = DEFAULT_RESULTS, ckpt_dir: Path = DEFAULT_CKPT, backend: Backend | None = None,
               backend_kind: str | None = None, problems_file: Path | None = None,
               calib_results: Path | None = None, resume: bool = False) -> Path:
    mcfg = config.models()[model_key]
    budgets = budgets or config.budgets()
    rd = run_dir(results, model_key, setting, fix, samples)
    recs = list(iter_records(rd))
    if resume:
        if not recs:
            raise FileNotFoundError(f"No free-run records in {rd}. Run generation before forcing answers.")
        record_ids = {r["rid"] for r in recs}
        budgets = [b for b in budgets if {r["rid"] for r in iter_records(rd, f"budget_{b}.jsonl")} != record_ids]
        if not budgets:
            log.info("%s: forced-answer outputs already cover all saved attempts", rd)
            return rd
    arrs = load_arrays(rd, recs, ("ids",))
    probs = {p["id"]: p for p in data.load(problems_file or data.PROBLEMS_FILE)}
    tok = load_tokenizer(mcfg.tokenizer_path)
    jobs: list[tuple[int, int, list[int]]] = []  # (budget, record idx, prompt)
    for b in budgets:
        for i, r in enumerate(recs):
            if needs_forcing(r, b):
                jobs.append((b, i, forced_prompt(prompt_ids(probs[r["problem_id"]], mcfg, tok), arrs[r["rid"]]["ids"].tolist(), b, tok)))
    conts: dict[tuple[int, int], str] = {}
    if jobs:
        own = backend is None
        if backend is None:
            backend = open_backend(model_key, setting, max(budgets) + 2048, calib_results or results, ckpt_dir,
                                   backend=backend_kind)
        log.info("stage: generating %d forced answers", len(jobs))
        outs = backend.generate([j[2] for j in jobs], DecodeSpec(max_tokens=FORCED_MAX_TOKENS, greedy=True, logprobs_k=0))
        for (b, i, _), o in zip(jobs, outs):
            conts[(b, i)] = tok.decode(o[0].token_ids, skip_special_tokens=True)
        if own:
            backend.close()
    for b in budgets:
        out = [budget_record(r, b, arrs[r["rid"]]["ids"].tolist(), tok, conts.get((b, i))) for i, r in enumerate(recs)]
        write_records(rd, out, f"budget_{b}.jsonl")
        log.info("stage: saved %d answers at the %d-token budget", len(out), b)
    return rd


def score_runs(runs: list[Path], problems_files: list[Path] | None = None) -> None:
    from .extract.score import score_run

    statements = {p["id"]: p["problem"] for pf in problems_files or [data.PROBLEMS_FILE] if pf.exists() for p in data.load(pf)}
    for run in runs:
        recs = list(iter_records(run))
        if not recs:
            continue
        tok = load_tokenizer(config.models()[recs[0]["model"]].tokenizer_path)
        rows = score_run(run, tok, problems=statements)
        for f in sorted(run.glob("budget_*.jsonl")):
            score_run(run, tok, f.name, "scored_" + f.name, problems=statements)
        acc = sum(r["correct"] for r in rows) / max(len(rows), 1)
        cf = sum(r["outcome"] == "commit_fail" for r in rows) / max(len(rows), 1)
        print(f"{run}: n={len(rows)} acc={acc:.3f} commit_fail={cf:.3f}")


def expand_jobs(spec_file: str | Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    spec = config.load_yaml(spec_file)
    jobs = []
    for g in spec["groups"]:
        if "bench" in g:  # speed benchmark: one job per model x attention backend x concurrency
            b = g["bench"]
            for m in g["models"]:
                for attn in b["attention_backends"]:
                    for c in b["concurrency"]:
                        jobs.append({"group": g["name"], "kind": "bench", "model": m, "attn": attn, "concurrency": c,
                                     "gen_tokens": b["gen_tokens"], "timeout_min": b.get("timeout_min")})
            continue
        if g.get("kind") == "extend":  # continue the cut-off chains of finished runs to a longer limit
            for m in g["models"]:
                for s in g["settings"]:
                    job = {"group": g["name"], "kind": "extend", "model": m, "setting": s, "fix": "none",
                           "samples": 1, "max_tokens": g["max_tokens"], "results": g["results"],
                           "chunk_size": g.get("chunk_size", 20)}
                    if g.get("problems"):
                        job["problems"] = g["problems"]
                    jobs.append(job)
            continue
        if g.get("kind") == "swap":  # each model of a pair continues the other's half-finished thinking (T27)
            for m in g["models"]:
                for a, b in g["pairs"]:
                    for setting, writer in ((b, a), (a, b)):
                        jobs.append({"group": g["name"], "kind": "swap", "model": m, "setting": setting, "writer": writer,
                                     "fix": f"from-{writer}-{g['at']}", "samples": 1, "at": g["at"], "max_tokens": g["max_tokens"],
                                     "results": g["results"], "sources": g["sources"]})
            continue
        if g.get("kind") == "budget":  # forced answers at every budget for finished no-fix runs
            for m in g["models"]:
                for s in g["settings"]:
                    job = {"group": g["name"], "kind": "budget", "model": m, "setting": s, "fix": "none",
                           "samples": 1}
                    if "budgets" in g:
                        job["budgets"] = g["budgets"]
                    jobs.append(job)
            continue
        fixes = g.get("fixes") or [g.get("fix", "none")]
        for fix in fixes:
            for m in g["models"]:
                for s in g["settings"]:
                    job = {"group": g["name"], "kind": "gen", "model": m, "setting": s, "fix": fix,
                           "samples": g.get("samples", 1)}
                    if g.get("limit"):  # per-group problem limit (first N problems), overrides the file's
                        job["limit"] = g["limit"]
                    # per-group length limit, problem file (under data/) and results folder; a run with
                    # another max_tokens needs its own results folder (resume guard in generate_run)
                    # `forced`: also force answers after generation for a run the kernel would skip
                    # (its own results folder, or several samples): true = every budget, or a list
                    for k in ("max_tokens", "problems", "results", "chunk_size", "forced"):
                        if g.get(k):
                            job[k] = g[k]
                    if "max_tokens" in job and "results" not in job:
                        raise ValueError(f"group {g['name']}: max_tokens needs its own `results` folder")
                    if "problems" in job and "results" not in job:
                        raise ValueError(f"group {g['name']}: `problems` needs its own `results` folder")
                    jobs.append(job)
    extra = {k: spec[k] for k in ("limit", "max_tokens") if k in spec}
    model_configs = config.models()
    for job in jobs:
        tensor_parallel = model_configs[job["model"]].tensor_parallel
        if tensor_parallel > 1:
            job["tensor_parallel"] = tensor_parallel
    return jobs, extra


def _runs(patterns: list[str]) -> list[Path]:
    out = []
    for p in patterns:
        out.extend(Path(x) for x in sorted(glob.glob(p)) if (Path(x) / "records.jsonl").exists())
    return out


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(prog="crs.run")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--model", required=True, choices=list(config.models()))
        p.add_argument("--setting", required=True, choices=list(config.settings()))
        p.add_argument("--fix", default="none", choices=list(config.fixes()))
        p.add_argument("--samples", type=int, default=1)
        p.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
        p.add_argument("--ckpt-dir", type=Path, default=DEFAULT_CKPT)
        p.add_argument("--backend", choices=["vllm", "hf"], default=None, help="override the setting's backend")
        p.add_argument("--problems", type=Path, default=None)
        p.add_argument("--calib-results", type=Path, default=None,
                       help="results folder with the base chains used for calibration (default: --results)")

    g = sub.add_parser("gen", help="generate reasoning chains for one run")
    common(g)
    g.add_argument("--limit", type=int, default=None)
    g.add_argument("--max-tokens", type=int, default=None)
    g.add_argument("--shard", default="0/1", help="i/n: take every n-th problem starting at i")

    g.add_argument("--chunk-size", type=int, default=None, help="problems per saved chunk (default: models.yaml)")

    e = sub.add_parser("extend", help="continue the cut-off chains of a finished run to a longer limit")
    common(e)
    e.add_argument("--max-tokens", type=int, required=True)
    e.add_argument("--from-results", type=Path, default=DEFAULT_RESULTS)
    e.add_argument("--chunk-size", type=int, default=20)

    sw = sub.add_parser("swap", help="let one model continue the half-finished thinking of another (T27)")
    sw.add_argument("--model", required=True, choices=list(config.models()))
    sw.add_argument("--setting", required=True, choices=list(config.settings()), help="the model that continues")
    sw.add_argument("--writer", required=True, choices=list(config.settings()), help="the model that wrote the first part")
    sw.add_argument("--at", type=int, required=True, help="hand over after this many thinking tokens")
    sw.add_argument("--max-tokens", type=int, required=True, help="limit for the whole chain, as in the saved runs")
    sw.add_argument("--source", nargs=2, action="append", required=True, metavar=("RESULTS", "PROBLEMS"))
    sw.add_argument("--results", type=Path, required=True)
    sw.add_argument("--calib-results", type=Path, default=DEFAULT_RESULTS)
    sw.add_argument("--ckpt-dir", type=Path, default=DEFAULT_CKPT)

    b = sub.add_parser("budget", help="evaluate smaller thinking budgets by truncation")
    common(b)
    b.add_argument("--budgets", type=int, nargs="*", default=None)
    b.add_argument("--resume", action="store_true", help="skip budgets already evaluated for all saved attempts")

    s = sub.add_parser("score", help="extract answers and label failures")
    s.add_argument("--runs", nargs="+", required=True, help="run directories or glob patterns")
    s.add_argument("--problems", type=Path, nargs="+", default=None, help="problem file(s), for runs not on data/problems.jsonl")

    j = sub.add_parser("judge", help="judge-model confirmation of scan hits (GPU)")
    j.add_argument("--runs", nargs="+", required=True)
    j.add_argument("--judge-model", default=None)

    w = sub.add_parser("wordlists", help="mine a word list and build the random control")
    w.add_argument("--model", required=True)
    w.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    w.add_argument("--comp-settings", nargs="+", default=["rtn-w3-g128", "rtn-w4-g128"])
    w.add_argument("--k", type=int, default=50)
    w.add_argument("--out-dir", type=Path, default=config.WORDLIST_DIR)

    m = sub.add_parser("manual", help="10%% manual check: export a CSV or score a labelled one")
    m.add_argument("action", choices=["export", "agreement"])
    m.add_argument("--runs", nargs="*", default=["results/*/*/*"])
    m.add_argument("--csv", type=Path, default=Path("reports/manual_check.csv"))

    be = sub.add_parser("bench", help="vLLM throughput benchmark (GPU)")
    be.add_argument("--model", required=True, choices=list(config.models()))
    be.add_argument("--attn", default="auto", help="VLLM_ATTENTION_BACKEND, or auto")
    be.add_argument("--concurrency", type=int, default=64)
    be.add_argument("--gen-tokens", type=int, default=1024)
    be.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    be.add_argument("--ckpt-dir", type=Path, default=DEFAULT_CKPT)

    jb = sub.add_parser("jobs", help="expand a priority/smoke file into jobs")
    jb.add_argument("--priority", default="priority.yaml")
    jb.add_argument("--json", action="store_true")

    r = sub.add_parser("report", help="analysis tables and figures")
    r.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    r.add_argument("--out", type=Path, default=Path("reports"))
    r.add_argument("--judged", action="store_true", help="use judge-confirmed outcomes")

    a = ap.parse_args(argv)
    if a.cmd == "gen":
        i, n = (int(x) for x in a.shard.split("/"))
        with generation_lock(run_dir(a.results, a.model, a.setting, a.fix, a.samples)):
            generate_run(a.model, a.setting, a.fix, a.samples, a.limit, a.max_tokens, (i, n), a.results, a.ckpt_dir,
                         backend_kind=a.backend, problems_file=a.problems, chunk_size=a.chunk_size, calib_results=a.calib_results)
    elif a.cmd == "extend":
        if a.fix != "none" or a.samples != 1:
            ap.error("extend only supports --fix none --samples 1")
        extend_run(a.model, a.setting, a.max_tokens, a.from_results, a.results, a.chunk_size, a.ckpt_dir,
                   problems_file=a.problems)
    elif a.cmd == "swap":
        swap_run(a.model, a.setting, a.writer, a.at, a.max_tokens, [(Path(r), Path(p)) for r, p in a.source], a.results,
                 calib_results=a.calib_results, ckpt_dir=a.ckpt_dir)
    elif a.cmd == "bench":
        bench_run(a.model, a.attn, a.concurrency, a.gen_tokens, a.results, a.ckpt_dir)
    elif a.cmd == "budget":
        budget_run(a.model, a.setting, a.fix, a.samples, a.budgets, a.results, a.ckpt_dir, backend_kind=a.backend,
                   problems_file=a.problems, calib_results=a.calib_results, resume=a.resume)
    elif a.cmd == "score":
        score_runs(_runs(a.runs), a.problems)
    elif a.cmd == "judge":
        from .extract.judge import JUDGE_MODEL, judge_runs

        probs = {p["id"]: p for p in data.load()}
        judge_runs(_runs(a.runs), probs, a.judge_model or JUDGE_MODEL)
    elif a.cmd == "wordlists":
        from .wordlists.mine import mine, random_control

        mcfg = config.models()[a.model]
        tok = load_tokenizer(mcfg.tokenizer_path)
        base = [run_dir(a.results, a.model, "base", "none")]
        comp = [run_dir(a.results, a.model, s, "none") for s in a.comp_settings]
        hand_words = read_wordlist("handwritten")
        hand = expand_wordlist(hand_words, tok)
        mined = mine(base, comp, tok, k=a.k)
        rand = random_control(list(hand.variants), set(hand.token_ids), base, tok)
        a.out_dir.mkdir(parents=True, exist_ok=True)
        hdr = f"# generated by `crs.run wordlists --model {a.model}` from {', '.join(a.comp_settings)} vs base\n"
        (a.out_dir / f"mined_{a.model}.txt").write_text(hdr + "\n".join(mined) + "\n")
        (a.out_dir / f"random_{a.model}.txt").write_text(hdr + "\n".join(rand) + "\n")
        print(f"mined ({len(mined)}): {mined}\nrandom ({len(rand)}): {rand}")
    elif a.cmd == "manual":
        from .extract import manual_sample

        if a.action == "export":
            probs = {p["id"]: p for p in data.load()}
            n = manual_sample.export(_runs(a.runs), probs, config.settings(), a.csv)
            print(f"wrote {n} rows to {a.csv}; fill in human_label (YES/NO), then run `manual agreement`")
        else:
            print(json.dumps(manual_sample.agreement(a.csv), indent=2))
    elif a.cmd == "jobs":
        jobs, extra = expand_jobs(a.priority)
        if a.json:
            print(json.dumps({"jobs": jobs, **extra}))
        else:
            for jb_ in jobs:
                if jb_["kind"] == "bench":
                    print(f"{jb_['group']}\t{jb_['model']}\tbench {jb_['attn']}\tc={jb_['concurrency']}")
                else:
                    print(f"{jb_['group']}\t{jb_['model']}\t{jb_['setting']}\t{jb_['fix']}\t{jb_['samples']}")
    elif a.cmd == "report":
        from .analysis.report import report

        report(a.results, a.out, judged=a.judged)


if __name__ == "__main__":
    main()

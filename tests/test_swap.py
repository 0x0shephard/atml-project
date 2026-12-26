"""The swap test (T27): one model continues another's half-finished thinking."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
from .conftest import make_tiny

from crs import config
from crs.backends.hf_backend import HFBackend
from crs.record import iter_records, load_arrays
from crs.run import expand_jobs, generate_run, score_runs, swap_run

ROOT = Path(__file__).resolve().parents[1]


def _mod(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


st, rk = _mod(ROOT / "scripts" / "swap_test.py"), _mod(ROOT / "kaggle" / "run_kernel.py")


def test_pooled_draws_keep_a_problem_together():
    rng = np.random.default_rng(0)
    c = [rng.random(300) < p for p in (0.6, 0.4, 0.55, 0.3)]
    one, ids = st.split(*c, iters=1000), [str(i) for i in range(300)]
    same = st.split(*[np.tile(x, 3) for x in c], iters=1000, problem=ids * 3)
    # three copies of the same outcomes add no information: same value, and the interval must not shrink
    assert abs(one["gap"][0] - same["gap"][0]) < 1e-9
    assert (same["gap"][2] - same["gap"][1]) > 0.85 * (one["gap"][2] - one["gap"][1])


def test_split_and_verdict():
    one, zero = np.ones(200), np.zeros(200)
    s = st.split(one, zero, one, zero, iters=200)  # finishing depends only on who continues
    assert s["share"][0] == 100 and st.verdict(s) == "THE MODEL"
    s = st.split(one, one, zero, zero, iters=200)  # ... only on who wrote the text
    assert s["share"][0] == 0 and s["text"][0] == 100 and st.verdict(s) == "THE TEXT"
    half = np.arange(200) % 2
    s = st.split(one, half, half, zero, iters=200)
    assert np.isclose(s["share"][0], 50) and st.verdict(s) == "BOTH"
    assert st.verdict(st.split(half, half, half, half, iters=200)).startswith("NO VERDICT")


def test_swap_jobs_cover_both_directions():
    jobs, _ = expand_jobs(config.CONFIG_DIR / "r1-swap.yaml")
    assert [(j["setting"], j["writer"]) for j in jobs[:2]] == [("asvd-r95", "base"), ("base", "asvd-r95")]
    assert len({rk.job_name(j) for j in jobs}) == len(jobs) == 12
    assert all(j["max_tokens"] == 8192 and j["setting"] in config.settings() and j["writer"] in config.settings() for j in jobs)
    a = rk.swap_args(jobs[0], "/w")
    assert a.count("--source") == 2 and "/w/results-heldout" in a and "data/problems_math500_heldout.jsonl" in a
    assert rk.forced_todo(jobs, "/nowhere") == []


def test_swap_continues_the_other_models_thinking(tmp_path, tok, problems_file):
    res, out = tmp_path / "results", tmp_path / "results-swap"
    bes = {s: HFBackend(model=make_tiny(tok, seed), tokenizer=tok, dtype="float32", batch_size=2, device="cpu")
           for seed, s in enumerate(("base", "rtn-w3-g128"))}
    kw = dict(limit=3, max_tokens=16, results=res, problems_file=problems_file)
    a, b = (generate_run("tiny", s, "none", backend=be, **kw) for s, be in bes.items())
    recs = list(iter_records(b))
    recs[0]["n_think_tokens"] = 5  # this one had finished thinking before the swap, so its problem is left out
    (b / "records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    want = {r["problem_id"] for r in iter_records(a) if r["n_think_tokens"] > 8} & {r["problem_id"] for r in recs if r["n_think_tokens"] > 8}
    assert want and recs[0]["problem_id"] not in want
    src = [(res, problems_file)]
    for cont, writer, wdir in (("rtn-w3-g128", "base", a), ("base", "rtn-w3-g128", b)):
        rd = swap_run("tiny", cont, writer, 8, 16, src, out, backend=bes[cont])
        new = list(iter_records(rd))
        assert rd.name == f"from-{writer}-8" and {r["problem_id"] for r in new} == want
        old = {r["problem_id"]: r for r in iter_records(wdir)}
        oa, na = load_arrays(wdir, old.values()), load_arrays(rd, new)
        for r in new:
            ids = na[r["rid"]]["ids"]
            assert np.array_equal(ids[:8], oa[old[r["problem_id"]]["rid"]]["ids"][:8]) and 8 < len(ids) <= 16
            assert (r["setting"], r["writer"], r["swapped_at"]) == (cont, writer, 8)
        swap_run("tiny", cont, writer, 8, 16, src, out, backend=bes[cont])  # resume: nothing left to do
        assert len(list(iter_records(rd))) == len(new)
    score_runs([rd], [problems_file, problems_file])
    assert len((rd / "scored.jsonl").read_text().splitlines()) == len(want)
    with pytest.raises(ValueError, match="must differ"):
        swap_run("tiny", "base", "base", 8, 16, src, out, backend=bes["base"])
    with pytest.raises(ValueError, match="no problem"):
        swap_run("tiny", "base", "rtn-w3-g128", 4000, 8192, src, out, backend=bes["base"])

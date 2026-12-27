"""The forced-answer scheduler of the Kaggle entry point (kaggle/run_kernel.py)."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from crs.run import expand_jobs

spec = importlib.util.spec_from_file_location("run_kernel", Path(__file__).parents[1] / "kaggle" / "run_kernel.py")
rk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rk)


def _run(n_jobs, out_of_time):
    busy, peak, cleaned = set(), [], []

    def start(job, gpus):
        assert busy.isdisjoint(gpus), "two jobs on one GPU"
        busy.update(gpus)
        peak.append(len(busy))
        return subprocess.Popen([sys.executable, "-c", f"import time; time.sleep(0.2); raise SystemExit({job['rc']})"],
                                start_new_session=True)

    def cleanup(gpus):
        busy.difference_update(gpus)
        cleaned.extend(gpus)

    jobs = [{"i": i, "rc": 3 if i == 1 else 0} for i in range(n_jobs)]
    return rk.run_on_gpus(jobs, 2, start, out_of_time, cleanup, poll_s=0.02), max(peak, default=0), cleaned


def test_forced_step_uses_both_gpus_and_keeps_going_after_a_failure():
    done, peak, cleaned = _run(5, lambda: False)
    assert sorted(j["i"] for j in done) == [0, 1, 2, 3, 4] and peak == 2 and len(cleaned) == 5
    assert {j["i"]: j["returncode"] for j in done}[1] == 3


def test_forced_step_out_of_time_lets_running_jobs_finish():
    calls = iter([False] + [True] * 1000)
    done, _, _ = _run(5, lambda: next(calls))
    assert sorted(j["i"] for j in done) == [0, 1]


def _job(setting, **kw):
    return {"model": "m", "setting": setting, "fix": "none", "samples": 1, "kind": "gen", **kw}


def test_forced_todo_picks_finished_runs_and_opted_in_ones(tmp_path):
    for d in ["results/m/a/none", "results/m/done/none", "results/m/partial/none", "results/m/stale/none", "results/m/v/none-vote4",
              "results-heldout/m/a/none", "results-32k/m/a/none"]:
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "records.jsonl").write_text("{}\n{}\n")
    (tmp_path / "results/m/done/none/budget_8192.jsonl").write_text("{}\n{}\n")
    (tmp_path / "results/m/stale/none/budget_8192.jsonl").write_text("{}\n")  # covers 1 of 2 chains
    partial = _job("partial")
    jobs = [_job("a"), _job("a"), _job("done"), partial, _job("stale"), _job("missing"), _job("v", samples=4),
            _job("v", samples=4, forced=[4096, 8192]), _job("a", results="results-32k"),
            _job("a", results="results-heldout", problems="p.jsonl", forced=True), _job("a", kind="budget")]
    todo = rk.forced_todo(jobs, str(tmp_path), unfinished=[partial])
    assert [(j["setting"], j["samples"], Path(root).name) for j, root in todo] == [
        ("a", 1, "results"), ("stale", 1, "results"), ("v", 4, "results"), ("a", 1, "results-heldout")]


def test_forced_args_point_calibration_at_the_main_results():
    a = rk.forced_args(_job("a", results="results-heldout", problems="p.jsonl", forced=True), "/w/results-heldout")
    assert a[a.index("--results") + 1] == "/w/results-heldout" and a[a.index("--calib-results") + 1] == rk.RESULTS
    assert a[a.index("--problems") + 1] == "data/p.jsonl" and "--budgets" not in a
    v = rk.forced_args(_job("v", samples=4, forced=[4096]), "/w/results")
    assert v[v.index("--samples") + 1] == "4" and v[-2:] == ["--budgets", "4096"]


def test_tensor_parallel_reserves_both_devices():
    job = {"model": "r1-7b", "tensor_parallel": 2}
    assert rk.next_gpus(job, 2, [(0,)]) == ()
    assert rk.next_gpus({}, 2, [(0,)]) == (1,)
    gpus = rk.next_gpus(job, 2, [])
    assert gpus == (0, 1)
    assert rk.gpu_env({}, gpus)["CUDA_VISIBLE_DEVICES"] == "0,1"
    assert rk.next_gpus({}, 2, [gpus]) == ()
    with pytest.raises(ValueError, match="needs 2 GPUs"):
        rk.next_gpus(job, 1, [])


def test_progress_counts_saved_results(tmp_path):
    job = {"model": "r1-7b", "setting": "base", "fix": "none", "samples": 1,
           "results": "results-smoke-7b"}
    smoke = tmp_path / "results-smoke-7b" / "r1-7b" / "base" / "none"
    smoke.mkdir(parents=True)
    (smoke / "records.jsonl").write_text("{}\n{}\n")
    assert "[3.0 min]" in rk.progress_line(job, 180, str(tmp_path), 10)
    assert "2/10 attempts saved" in rk.progress_line(job, 180, str(tmp_path), 10)

    full = tmp_path / "results" / "r1-7b" / "base" / "none"
    full.mkdir(parents=True)
    (full / "records.jsonl").write_text("{}\n{}\n")
    forced = {**job, "kind": "budget", "budgets": [4096]}
    assert "0/2 saved at 4,096 tokens" in rk.progress_line(forced, 180, str(tmp_path), 360)
    (full / "budget_4096.jsonl").write_text("{}\n{}\n")
    assert "2/2 saved at 4,096 tokens" in rk.progress_line(forced, 180, str(tmp_path), 360)


def test_fresh_7b_job_forces_the_fresh_problems():  # T29
    jobs, _ = expand_jobs(Path(__file__).parents[1] / "configs" / "r1-7b-fresh.yaml")
    assert [j["setting"] for j in jobs] == ["base", "rtn-w3-g128"] and all(j["tensor_parallel"] == 2 for j in jobs)
    a = rk.forced_args(jobs[1], "/w/results-heldout")
    assert a[a.index("--problems") + 1] == "data/problems_math500_heldout.jsonl" and a[a.index("--budgets") + 1:][:2] == ["4096", "8192"]

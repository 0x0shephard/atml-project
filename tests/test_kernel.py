"""The forced-answer scheduler of the Kaggle entry point (kaggle/run_kernel.py)."""

import importlib.util
import subprocess
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("run_kernel", Path(__file__).parents[1] / "kaggle" / "run_kernel.py")
rk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rk)


def _run(n_jobs, out_of_time):
    busy, peak, cleaned = set(), [], []

    def start(job, gpu):
        assert gpu not in busy, "two jobs on one GPU"
        busy.add(gpu)
        peak.append(len(busy))
        return subprocess.Popen([sys.executable, "-c", f"import time; time.sleep(0.2); raise SystemExit({job['rc']})"],
                                start_new_session=True)

    def cleanup(gpu):
        busy.remove(gpu)
        cleaned.append(gpu)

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

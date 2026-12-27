"""Archives of finished 7B runs are checked before they reach results/ (scripts/import_7b.py)."""
import importlib.util
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import numpy as np
import pytest

from crs.run import expand_jobs

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("import_7b", ROOT / "scripts" / "import_7b.py")
im = importlib.util.module_from_spec(spec)
spec.loader.exec_module(im)


def _archive(tmp_path, n_saved=5, name="run.tar.gz"):
    run = tmp_path / "src" / "results" / "r1-7b" / "base" / "none"
    (run / "arrays").mkdir(parents=True, exist_ok=True)
    recs = [{"rid": f"p{i}__s0", "problem_id": f"p{i}", "model": "r1-7b", "setting": "base", "fix": "none", "sample_idx": 0,
             "finish_reason": "stop", "n_tokens": 5, "array_file": "arrays/part-0000.npz"} for i in range(3)]
    np.savez_compressed(run / "arrays" / "part-0000.npz", **{f"p{i}__s0/ids": np.arange(n_saved) for i in range(3)})
    (run / "records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    out = tmp_path / name
    with tarfile.open(out, "w:gz") as t:
        t.add(tmp_path / "src" / "results", "results")
    return out


def _go(tmp_path, archive, *args, n=3):
    pf = tmp_path / "problems.jsonl"
    pf.write_text("".join(json.dumps({"id": f"p{i}"}) + "\n" for i in range(n)))
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "import_7b.py"), str(archive), "--results", str(tmp_path / "results"),
                           "--problems", str(pf), *args], capture_output=True, text=True)


def test_good_run_is_copied_once(tmp_path):
    a, dst = _archive(tmp_path), tmp_path / "results" / "r1-7b" / "base" / "none" / "records.jsonl"
    assert _go(tmp_path, a, "--check").returncode == 0 and not dst.exists()
    assert _go(tmp_path, a).returncode == 0 and dst.exists()
    r = _go(tmp_path, a)
    assert r.returncode == 1 and "already exists" in r.stdout


def test_incomplete_or_damaged_runs_are_refused(tmp_path):
    assert "3 records" in (r := _go(tmp_path, _archive(tmp_path), n=4)).stdout and r.returncode == 1
    r = _go(tmp_path, _archive(tmp_path, n_saved=4, name="b.tar.gz"))
    assert r.returncode == 1 and "saved tokens" in r.stdout and not (tmp_path / "results").exists()


def test_paths_that_leave_the_folder_are_refused(tmp_path):
    bad = tmp_path / "bad.tar.gz"
    with tarfile.open(bad, "w:gz") as t:
        info = tarfile.TarInfo("results/r1-7b/../../../evil")
        info.size = 1
        t.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(ValueError, match="unsafe path"):
        im.unpack(bad, tmp_path / "out")


def test_forced_jobs_reserve_both_gpus():
    jobs, _ = expand_jobs(ROOT / "configs" / "r1-7b-forced.yaml")
    core = [j for j in jobs if j["group"] == "forced-7b"]
    assert [j["setting"] for j in core] == ["base", "rtn-w3-g128", "wanda-50", "awq-w3-g128"]
    assert all(j["kind"] == "budget" and j["tensor_parallel"] == 2 and j["budgets"] == [4096, 8192] for j in core)


def test_7b_sessions_force_each_run_right_after_it():
    jobs, _ = expand_jobs(ROOT / "configs" / "r1-7b-main.yaml")
    assert all(j["tensor_parallel"] == 2 for j in jobs)
    assert [(j["setting"], j["kind"]) for j in jobs] == [
        (s, k) for s in ("base", "asvd-r95", "wanda-50", "rtn-w3-g128", "awq-w3-g128") for k in ("gen", "budget")]

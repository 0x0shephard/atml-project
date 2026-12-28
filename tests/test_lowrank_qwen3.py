"""T30: the rules for picking a low-rank level on Qwen3-1.7B and reading it, and the job file."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import lowrank_qwen3 as lq  # noqa: E402

from crs import config, data  # noqa: E402
from crs.run import expand_jobs  # noqa: E402

HELDOUT = data.PROBLEMS_FILE.with_name("problems_math500_heldout.jsonl")


def test_pick():
    assert lq.pick({90: (0.16, 0.5), 85: (0.4, 0.3), 80: None}).startswith("PICKED: 90%")
    assert "r85-main r85-fresh" in lq.pick({90: (0.14, 0.5), 85: (0.15, 0.3), 80: None})
    assert lq.pick({90: None, 85: (0.4, 0.3), 80: (0.6, 0.2)}).startswith("WAIT: 90%")
    assert lq.pick({90: (0.05, 0.6), 85: (0.7, 0.05), 80: (0.7, 0.0)}).startswith("BREAKS")
    assert lq.pick({90: (0.0, 0.7), 85: (0.05, 0.6), 80: (0.1, 0.6)}).startswith("ALL TOO MILD")


def _write(root, setting, ids, free, forced=None):
    d = root / "qwen3-1.7b" / setting / "none"
    d.mkdir(parents=True)
    for name, share in (("scored", free), ("scored_budget_4096", forced)):
        if share is not None:
            (d / f"{name}.jsonl").write_text("".join(json.dumps({"rid": f"{p}__s0", "problem_id": p, "correct": i % 100 < share, "source": "math500"}) + "\n"
                                                     for i, p in enumerate(ids)))


def _run(tmp_path, step):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "lowrank_qwen3.py"), step, "--main", str(tmp_path / "m"), "--fresh", str(tmp_path / "f")],
                          capture_output=True, text=True)


def test_both_steps(tmp_path):
    main, screen, fresh = ([p["id"] for p in data.load(f, limit=n)] for f, n in ((data.PROBLEMS_FILE, None), (data.PROBLEMS_FILE, 120), (HELDOUT, None)))
    assert (len(main), len(screen), len(fresh)) == (360, 120, 300) and not set(main) & set(fresh)
    _write(tmp_path / "m", "base", main, 80, 80)
    _write(tmp_path / "m", "asvd-r90", screen, 40)
    out = _run(tmp_path, "pick").stdout
    assert "| 90% | 120 |" in out and "PICKED: 90%" in out
    assert _run(tmp_path, "verdict").returncode != 0  # full size has no fresh run yet
    _write(tmp_path / "f", "base", fresh, 80, 80)
    assert "No level can be read yet" in _run(tmp_path, "verdict").stdout  # a screened level never gives a verdict
    _write(tmp_path / "m", "asvd-r85", main, 40, 78)
    _write(tmp_path / "f", "asvd-r85", fresh, 40, 78)
    assert "Main level: 85%. VERDICT: CAN'T STOP" in _run(tmp_path, "verdict").stdout


def test_job_file():
    jobs, _ = expand_jobs("qwen3-lowrank.yaml")
    groups = {}
    for j in jobs:
        groups.setdefault(j["group"], []).append(j)
    assert [j["setting"] for j in groups["screen"]] == ["asvd-r90", "asvd-r85", "asvd-r80"] and all(j["limit"] == 120 for j in groups["screen"])
    for k in lq.LEVELS:  # the groups that `pick` names
        for part in ("main", "fresh"):
            (j,) = groups[f"r{k}-{part}"]
            assert j["setting"] == f"asvd-r{k}" and j["forced"] == [4096, 8192] and "limit" not in j
            assert (j.get("results"), j.get("problems")) == (("results-heldout", HELDOUT.name) if part == "fresh" else (None, None))
    assert config.models()["qwen3-1.7b"].vllm_max_num_seqs == 128

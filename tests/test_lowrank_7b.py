"""T28: the runner for one large GPU and the reading rules for stronger low rank on R1-7B."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "kaggle")]
import colab_lowrank_7b as co  # noqa: E402
import lowrank_7b as lr  # noqa: E402

from crs import config  # noqa: E402


def test_rules():
    assert lr.state({"free": (0.2, 0.11, 0.3)}, 0.5) == "TESTABLE"
    assert lr.state({"free": (0.2, 0.09, 0.3)}, 0.5) == "TOO MILD"
    assert lr.state({"free": (0.2, 0.11, 0.3)}, 0.5, complete=False) == "FOR CONTEXT"
    assert lr.state({"free": (0.7, 0.6, 0.8)}, 0.05) == "DESTROYED"
    assert [lr.share_verdict(s) for s in ((0.8, 0.6, 0.9), (0.2, 0, 0.4), (0.5, 0.3, 0.7))] == ["CAN'T STOP", "REAL DAMAGE", "UNCLEAR"]
    assert lr.main_level({95: "TOO MILD", 90: "TESTABLE", 85: "TESTABLE"}) == 90
    assert lr.main_level({95: "TOO MILD", 90: "DESTROYED"}) is None
    assert lr.next_step({95: "TOO MILD", 90: "TOO MILD", 85: "TOO MILD"}).startswith("ALL TOO MILD: run again")
    assert lr.next_step({90: "TOO MILD", 85: "DESTROYED"}).startswith("BREAKS IN ONE STEP")


def test_one_gpu_configs(tmp_path, monkeypatch):
    models = yaml.safe_load((co.one_gpu_configs(tmp_path) / "models.yaml").read_text())["models"]
    ours = yaml.safe_load((ROOT / "configs" / "models.yaml").read_text())["models"]
    assert models["r1-7b"].pop("tensor_parallel") == 1 and ours["r1-7b"].pop("tensor_parallel") == 2
    assert models == ours


def test_commands_parse_and_cover_both_sets(tmp_path):
    todo = co.commands([90, 85], tmp_path, tmp_path / "ck")
    assert [n for n, _ in todo] == [
        "forced-base", "forced-asvd-r95", "free-asvd-r90", "forced-asvd-r90", "free-asvd-r85", "forced-asvd-r85",
        "free-base-fresh", "forced-base-fresh", "free-asvd-r90-fresh", "forced-asvd-r90-fresh", "free-asvd-r85-fresh", "forced-asvd-r85-fresh"]
    for name, args in todo + co.commands([90, 85, 80], tmp_path, tmp_path / "ck", smoke=True):
        assert args[args.index("--setting") + 1] in config.settings()
        assert args[args.index("--calib-results") + 1] == str(tmp_path / "results")
        assert ("--problems" in args) == name.endswith("-fresh")


def test_restore_keeps_what_is_there(tmp_path):
    for s in co.HAVE:
        d = tmp_path / "src" / "r1-7b" / s / "none"
        (d / "arrays").mkdir(parents=True)
        for f in ("records.jsonl", "meta.json", "scored.jsonl", "arrays/part-0000.npz"):
            (d / f).write_text("old")
    co.restore(tmp_path / "out", tmp_path / "src")
    d = tmp_path / "out" / "r1-7b" / "base" / "none"
    assert (d / "arrays" / "part-0000.npz").exists() and not (d / "scored.jsonl").exists()
    (d / "records.jsonl").write_text("new")
    co.restore(tmp_path / "out", tmp_path / "src")
    assert (d / "records.jsonl").read_text() == "new"
    with pytest.raises(SystemExit):
        co.restore(tmp_path / "out", tmp_path / "nothing")


def _write(root, setting, free, forced, start=0):
    d = root / "r1-7b" / setting / "none"
    d.mkdir(parents=True)
    for name, marks in (("scored.jsonl", free), ("scored_budget_4096.jsonl", forced)):
        (d / name).write_text("".join(json.dumps({"rid": f"p{start + i}", "problem_id": f"p{start + i}", "correct": bool(m), "source": "math500"}) + "\n"
                                      for i, m in enumerate(marks)))


def test_reading_pools_the_sets(tmp_path):
    for part, start in (("main", 0), ("fresh", 100)):
        _write(tmp_path / part, "base", [1] * 80 + [0] * 20, [1] * 80 + [0] * 20, start)
        _write(tmp_path / part, "asvd-r90", [1] * 40 + [0] * 60, [1] * 78 + [0] * 22, start)
        _write(tmp_path / part, "asvd-r85", [0] * 100, [0] * 100, start)
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "lowrank_7b.py"), "--roots", str(tmp_path / "main"), str(tmp_path / "fresh")],
                         capture_output=True, text=True, check=True).stdout
    assert "| 90% | 200 | 40.0 | 78.0 |" in out and "DESTROYED" in out
    assert "Main level: 90%. VERDICT: CAN'T STOP" in out

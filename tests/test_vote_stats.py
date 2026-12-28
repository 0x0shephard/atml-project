import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from vote_stats import by_problem, share  # noqa: E402


def test_by_problem_drops_unfinished_problems(tmp_path):
    rows = [{"rid": f"{p}__s{i}", "problem_id": p, "sample_idx": i} for p, n in (("a", 4), ("b", 1)) for i in reversed(range(n))]
    f = tmp_path / "scored.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    got = by_problem(f, 4)
    assert list(got) == ["a"] and [r["sample_idx"] for r in got["a"]] == [0, 1, 2, 3]
    assert by_problem(tmp_path / "missing.jsonl", 4) == {}


def test_share_matches_recovery():
    from recovery import recovery

    rows = [(1, 1, 0, 1), (1, 1, 0, 0), (1, 1, 1, 1), (0, 1, 0, 1)]
    assert share(rows) == recovery(rows, iters=1)["share"][0] == 0.5
    assert share([(0, 0, 1, 1)]) != share([(0, 0, 1, 1)])  # nothing lost: not a number

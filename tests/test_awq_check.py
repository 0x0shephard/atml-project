import importlib.util
import json
import shutil
from pathlib import Path

import pytest

D = Path(__file__).resolve().parents[1] / "data/validation/awq"
s = importlib.util.spec_from_file_location("awq_score", D / "score.py")
score = importlib.util.module_from_spec(s)
s.loader.exec_module(score)


def setup(tmp, rule):
    for f in ("sample.jsonl", "counts.json"):
        shutil.copy(D / f, tmp / f)
    items = [json.loads(l) for l in open(tmp / "sample.jsonl")]
    rows = [dict(item=x["item"], span=k, label=rule(x)) for x in items for k in range(len(x["spans"]))]
    for n in "AB":
        (tmp / f"labels_{n}.json").write_text(json.dumps(rows))


def test_all_flags_real_keeps_the_raw_share(tmp_path, capsys):
    setup(tmp_path, lambda x: "YES" if x["set"] == "hit" else "NO")
    score.main(tmp_path)
    out = capsys.readouterr().out
    assert "had-it share 53% raw, 53% corrected" in out and "NOT CLEARLY LOWER" in out and out.count("RISE HOLDS") == 2


def test_no_awq_flag_real(tmp_path, capsys):
    setup(tmp_path, lambda x: "YES" if x["set"] == "hit" and x["group"] == "base" else "NO")
    score.main(tmp_path)
    out = capsys.readouterr().out
    assert "-> CLEARLY LOWER" in out and out.count("RISE NOT SHOWN") == 2


def test_missing_label_is_refused(tmp_path):
    setup(tmp_path, lambda x: "NO")
    p = tmp_path / "labels_B.json"
    p.write_text(json.dumps(json.loads(p.read_text())[1:]))
    with pytest.raises(SystemExit):
        score.main(tmp_path)


def test_labeller_files_hide_the_group():
    t = "".join((D / f"labeller_part{k}.md").read_text() for k in (1, 2))
    for x in map(json.loads, open(D / "sample.jsonl")):  # drop the sampled text; only our own wording is left
        for part in [x["problem"].strip(), x["gold"], *(p for s in x["spans"] for p in s["ctx"])]:
            t = t.replace(part, "", 1) if part else t
    assert not any(w in t.lower() for w in ("awq", "base", "result", "flag", "recall", "r1-", "none__"))

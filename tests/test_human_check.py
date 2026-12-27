import csv
import importlib.util
import json
import re
from pathlib import Path

import pytest

D = Path(__file__).resolve().parents[1] / "data" / "validation"


def mod(name):
    s = importlib.util.spec_from_file_location(name, D / f"{name}.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


page, score = mod("label_page"), mod("score_human")


def fill(path, flip=0):
    """Labels equal to Claude's, with the first `flip` rows turned round."""
    ref = score.claude()
    key = {x["check_id"]: (x["item"], x["span"]) for x in json.load(open(D / "human_check_key.json"))}
    rows = page.load(path)
    for n, r in enumerate(rows):
        y = ref[key[int(r["check_id"])]]
        r[page.LABEL] = {"YES": "NO", "NO": "YES"}[y] if n < flip else y
    page.write(path, rows)


def test_page_shows_every_row_and_no_verdict():
    rows = [page.view(r) for r in page.load(D / "missing.csv")]
    assert len(rows) == 40 and all(r["span"] and not r["label"] for r in rows)
    assert set(rows[0]) == {"id", "problem", "answer", "before", "span", "after", "label", "note",
                            "asks", "figure", "english"}
    assert all(r["asks"] for r in rows)
    assert all(r["figure"] for r in rows if "[asy]" in r["problem"])


def test_translation_keeps_the_maths():
    r = page.load(D / "missing.csv")[32]
    digits = lambda t: re.sub(r"\D", "", t.split("Break it up as:")[-1].split("分解为：")[-1])
    assert digits(page.HELP["english"]["32"]) == digits(r[page.EXCERPT])


def test_saving_keeps_the_other_columns(tmp_path):
    p = tmp_path / "human_check_x.csv"
    fill(p)
    drop = lambda rs: [{k: v for k, v in r.items() if k != page.LABEL} for r in rs]
    assert drop(page.load(p)) == drop(list(csv.DictReader(open(D / "human_check.csv", newline=""))))


def test_score(tmp_path, capsys):
    p = tmp_path / "human_check_x.csv"
    fill(p)
    score.main([p])
    assert "40/40 = 100%, Cohen kappa 1.00" in capsys.readouterr().out
    fill(p, flip=8)
    score.main([p])
    out = capsys.readouterr().out
    assert "32/40 = 80%" in out and "MORE THAN 15% DIFFER" in out


def test_unfinished_file_is_refused():
    with pytest.raises(SystemExit):
        score.human(D / "human_check.csv")

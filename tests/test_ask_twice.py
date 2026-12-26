"""The "ask twice" rule: stop at the first limit whose forced answer matches the one before."""
import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "scripts" / "ask_twice_offline.py"
_s = importlib.util.spec_from_file_location("ask_twice_offline", _p)
at = importlib.util.module_from_spec(_s)
_s.loader.exec_module(at)


def _chain(preds, finished_at=None):
    out = []
    for lim, p in zip(at.LIMITS, preds):
        done = finished_at is not None and finished_at <= lim
        n = finished_at if done else lim
        out.append({"pred": p, "correct": p == "7", "forced": not done, "n_think_tokens": n, "n_tokens": n})
    return out


def test_ask_twice():
    assert at.ask_twice(_chain(["3", "7", "7", "4", "4"]), 0) == (True, 2048 + 90, 2)
    assert at.ask_twice(_chain(["3", "3", "7", "7", "7"]), 0) == (False, 1024 + 60, 1)
    assert at.ask_twice(_chain(["3", "3", "7", "7", "7"]), 1) == (True, 4096 + 90, 3)
    assert at.ask_twice(_chain(["", "", "1", "2", "7"]), 0) == (True, 8192 + 150, 4)  # empty answers never agree
    assert at.ask_twice(_chain(["3", "7", "7", "7", "7"], finished_at=900), 0) == (True, 900 + 30, 1)

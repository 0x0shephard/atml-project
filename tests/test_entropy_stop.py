"""The entropy stopping rule (T26): where it stops, and how a stop is scored."""
import importlib.util
from pathlib import Path

import numpy as np

_p = Path(__file__).resolve().parents[1] / "scripts" / "entropy_stop_offline.py"
_s = importlib.util.spec_from_file_location("entropy_stop_offline", _p)
es = importlib.util.module_from_spec(_s)
_s.loader.exec_module(es)


def test_stop_point_uses_only_the_past_window():
    ent = np.ones(3000)
    ent[1500:] = 0.0  # certain from token 1,500 on
    t, m = es.windowed(ent, 256)
    assert t[0] == 1024 and t[-1] < 3000 and np.isclose(m[0], 1.0)
    assert es.stop_point(t, m, 0.01, True) == 1792  # first check whose last 256 tokens are all past 1,500
    assert es.stop_point(t, m, 1.5, False) is None
    assert len(es.windowed(np.ones(900), 256)[0]) == 0  # a short chain is never stopped


def test_scoring_and_gap():
    ok, tok = np.array([0.0, 1, 1, 0]), np.array([1054.0, 2078, 4126, 8222])
    assert es.score_stop(3000, ok, tok) == (1.0, 3030)
    assert es.score_stop(1536, ok, tok) == (0.0, 1566)
    assert es.score_stop(1536, ok, tok, interpolated=True) == (0.5, 1566)
    assert es.score_stop(None, ok, tok) == (0.0, 8222)
    d = {"ok": np.tile(ok, (4, 1)), "tok": np.tile(tok, (4, 1))}
    w = np.full((1, 4), 0.25)
    assert np.isclose(es.gap(d, d["ok"][:, 1], d["tok"][:, 1], w)[0], 0)  # a fixed limit has no gap to itself

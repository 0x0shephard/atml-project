"""Build data/calib/stop_chains_<model>.jsonl: finished full-size chains for the T22 calibration.

    python scripts/make_stop_calib.py [--model r1-1.5b] [--results results-heldout]

Uses the full-size chains of T18, whose 300 problems are not in the main 360, so a model calibrated on them is never
scored on a problem it was calibrated on. Keeps chains that finished by themselves and are long enough for two
separate 512-token windows (see crs.compress.apply.stop_batches), shuffled with seed 42. Doesn't look at whether
the answer is right: the method must not need answer labels. Run once; the output is committed.
"""
import argparse
import json
import random
from pathlib import Path

from crs import config, data
from crs.compress.apply import stop_window
from crs.prompts import load_tokenizer
from crs.record import iter_records, load_arrays

SEQ_LEN, SEED = 512, 42


def eligible(ids: list[int], end_id: int) -> int | None:
    """Position of the end-of-thinking marker if the chain has room for both windows, else None."""
    if end_id not in ids:
        return None
    end = ids.index(end_id)
    return end if stop_window(len(ids), end, SEQ_LEN)[0] >= SEQ_LEN else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="r1-1.5b")
    ap.add_argument("--results", default="results-heldout")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    cfg = config.models()[a.model]
    end_ids = load_tokenizer(cfg.tokenizer_path).encode(cfg.think_end, add_special_tokens=False)
    assert len(end_ids) == 1, f"{cfg.think_end} is {len(end_ids)} tokens"
    rd = Path(a.results) / a.model / "base" / "none"
    main_set = {p["id"] for p in data.load(data.PROBLEMS_FILE)}
    recs = [r for r in iter_records(rd) if r["finish_reason"] == "stop" and r["think_closed"] and r["sample_idx"] == 0]
    clash = [r["problem_id"] for r in recs if r["problem_id"] in main_set]
    if clash:
        raise SystemExit(f"{len(clash)} chains are from the main evaluation set, e.g. {clash[0]}")
    arrs = load_arrays(rd, recs, ("ids",))
    rows = []
    for r in sorted(recs, key=lambda r: r["problem_id"]):
        ids = arrs[r["rid"]]["ids"].tolist()
        end = eligible(ids, end_ids[0])
        if end is not None:
            rows.append({"problem_id": r["problem_id"], "end": end, "ids": ids})
    random.Random(SEED).shuffle(rows)
    out = Path(a.out or f"data/calib/stop_chains_{a.model}.jsonl")
    with out.open("w") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    print(f"{len(recs)} finished chains, {len(rows)} long enough -> {out} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()

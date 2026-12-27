"""Bring Member A's R1-7B archives into results/, after checking them.

    python scripts/import_7b.py FILE.tar.gz [FILE.tar.gz ...] [--results results] [--check]

An archive holds results/r1-7b/<setting>/none/ (records.jsonl, arrays/, meta.json, maybe scored files). Only plain files
under that path are unpacked, first into a temporary folder. The run is copied only if it is a complete free run: all
360 problems once, one sample, the 8,192 limit, and saved tokens that match the records. An existing folder is never
overwritten. --check only reports.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath

import numpy as np

MODEL, LIMIT = "r1-7b", 8192


def unpack(archive: Path, out: Path, inside: str = "results") -> list[str]:
    """Extract the run folders under ``inside``/ of one archive into ``out``; returns their settings."""
    found = set()
    with tarfile.open(archive) as tar:
        for m in tar.getmembers():
            p = PurePosixPath(m.name)
            parts = [x for x in p.parts if x != "."]
            if p.is_absolute() or ".." in parts:
                raise ValueError(f"{archive.name}: unsafe path {m.name}")
            if not m.isfile() or parts[:2] != [inside, MODEL] or len(parts) < 5 or parts[3] != "none":
                continue
            if parts[-1].startswith("._"):  # macOS sidecar files
                continue
            dst = out.joinpath(*parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(m) as src, dst.open("wb") as f:
                shutil.copyfileobj(src, f)
            found.add(parts[2])
    if not found:
        raise ValueError(f"{archive.name}: no {inside}/{MODEL}/<setting>/none/ inside")
    return sorted(found)


def token_counts(array_file: Path) -> dict[str, int]:
    if not array_file.is_file():
        return {}
    with np.load(array_file) as z:
        return {k: len(z[k]) for k in z.files if k.endswith("/ids")}


def check(run: Path, setting: str, ids: set[str]) -> dict:
    """Problems found in one unpacked run (empty list = good), with a few numbers."""
    bad = []
    f = run / "records.jsonl"
    recs = [json.loads(x) for x in f.open() if x.strip()] if f.exists() else []
    if len(recs) != len(ids) or {r["problem_id"] for r in recs} != ids:
        bad.append(f"{len(recs)} records for {len({r['problem_id'] for r in recs} & ids)} of the {len(ids)} problems")
    if {(r["model"], r["setting"], r["fix"], r["sample_idx"]) for r in recs} - {(MODEL, setting, "none", 0)}:
        bad.append("records of another model, setting, fix or sample")
    if any(r["n_tokens"] > LIMIT or (r["finish_reason"] == "length" and r["n_tokens"] != LIMIT) for r in recs):
        bad.append(f"chains that don't fit the {LIMIT}-token limit")
    files: dict[str, dict[str, int]] = {}
    for r in recs:
        a = run / r["array_file"]
        if r["array_file"] not in files:
            files[r["array_file"]] = token_counts(a)
        ids_key = f"{r['rid']}/ids"
        if files[r["array_file"]].get(ids_key) != r["n_tokens"]:
            bad.append(f"saved tokens missing or of another length, first at {r['rid']}")
            break
    return {"setting": setting, "n": len(recs), "finish": dict(Counter(r["finish_reason"] for r in recs)), "bad": bad}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("archives", nargs="+", type=Path)
    ap.add_argument("--results", type=Path, default=Path("results"))
    ap.add_argument("--problems", type=Path, default=Path("data/problems.jsonl"))
    ap.add_argument("--inside", default="results", help="folder in the archive, e.g. results-heldout (with its --problems)")
    ap.add_argument("--check", action="store_true", help="report only, copy nothing")
    a = ap.parse_args()
    ids = {json.loads(x)["id"] for x in a.problems.open() if x.strip()}
    failed = False
    for archive in a.archives:
        with tempfile.TemporaryDirectory() as tmp:
            for s in unpack(archive, Path(tmp), a.inside):
                run, dst = Path(tmp) / a.inside / MODEL / s / "none", a.results / MODEL / s / "none"
                c = check(run, s, ids)
                if dst.exists():
                    c["bad"].append(f"{dst} already exists")
                failed |= bool(c["bad"])
                print(f"{archive.name}: {s}, {c['n']} records, {c['finish']}: {'; '.join(c['bad']) or 'good'}")
                if not c["bad"] and not a.check:
                    shutil.copytree(run, dst)
                    print(f"  copied to {dst}")
    sys.exit(failed)


if __name__ == "__main__":
    main()

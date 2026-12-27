"""T28 on one large GPU (Colab A100): R1-7B with stronger low rank, free runs, forced answers, scoring and one archive.

    python kaggle/colab_lowrank_7b.py --out /content/drive/MyDrive/crs-t28 --install     # everything, about 4 h
    python kaggle/colab_lowrank_7b.py --out ... --smoke                                  # two problems, a few minutes
    python kaggle/colab_lowrank_7b.py --out ... --levels 90 85 80                        # adds a level, keeps the rest

Safe to start again after a disconnect: finished chains and forced answers in --out are kept. The full-size and the 95% free runs
come from results-7b-a/ (Member A's), so the new levels are calibrated on the same chains as the finished 95% run.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MODEL, BUDGETS = "r1-7b", ["4096", "8192"]
HAVE = ("base", "asvd-r95")  # free runs on the main problems that are finished and only need forced answers
FRESH = "data/problems_math500_heldout.jsonl"
SETS = {"results": 360, "results-heldout": 300}  # results folder -> number of problems


def one_gpu_configs(out: Path) -> Path:
    """A copy of configs/ in which the 7B model uses one GPU instead of two."""
    dst = out / "configs"
    shutil.copytree(REPO / "configs", dst, dirs_exist_ok=True)
    f = dst / "models.yaml"
    text = f.read_text()
    if text.count("tensor_parallel: 2") != 1:
        raise SystemExit("configs/models.yaml changed: expected exactly one 'tensor_parallel: 2'")
    f.write_text(text.replace("tensor_parallel: 2", "tensor_parallel: 1"))
    return dst


def restore(results: Path, source: Path) -> None:
    """Copy the finished free runs into the output folder once."""
    for s in HAVE:
        src, dst = source / MODEL / s / "none", results / MODEL / s / "none"
        if not (src / "records.jsonl").is_file():
            raise SystemExit(f"{src} is missing: pull the main branch")
        for f in [src / "records.jsonl", src / "meta.json", *sorted((src / "arrays").glob("*.npz"))]:
            to = dst / f.relative_to(src)
            if not to.exists():
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, to)


def commands(levels: list[int], out: Path, ckpt: Path, smoke: bool = False) -> list[tuple[str, list[str]]]:
    """(name, arguments for `python -m crs.run`) in running order: every free run is forced right after it. First the main
    problems for all levels, then the fresh ones. Everything is calibrated on the full-size model's chains on the main problems."""
    new, todo = [f"asvd-r{k}" for k in levels], []
    for folder, settings in (("results-smoke", new),) if smoke else (("results", [*HAVE, *new]), ("results-heldout", ["base", *new])):
        fresh = folder == "results-heldout"
        for s in settings:
            where = ["--model", MODEL, "--setting", s, "--results", str(out / folder), "--calib-results", str(out / "results"),
                     "--ckpt-dir", str(ckpt), *(["--problems", str(REPO / FRESH)] if fresh else [])]
            name = f"{s}-fresh" if fresh else s
            if fresh or s not in HAVE:
                todo.append((f"free-{name}", ["gen", *where, *(["--limit", "2", "--max-tokens", "512"] if smoke else [])]))
            if not smoke:
                todo.append((f"forced-{name}", ["budget", *where, "--budgets", *BUDGETS, "--resume"]))
    return todo


def crs(name: str, args: list[str], out: Path, env: dict) -> None:
    log = out / "logs" / f"{name}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    print(f"== {name} (log: {log})", flush=True)
    with log.open("a") as f:
        p = subprocess.Popen([sys.executable, "-u", "-m", "crs.run", *args], env=env, text=True, errors="replace",
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for line in p.stdout:
            f.write(line)
            f.flush()
            if " crs" in line or "Error" in line:
                print(line.rstrip()[:200], flush=True)
    if p.wait():
        raise SystemExit(f"{name} failed: read {log}")


def pack(out: Path) -> Path:
    archive = out / "r1-7b-lowrank.tar.gz"
    with tarfile.open(archive, "w:gz") as t:
        for part in (*SETS, "logs", "stats", "runtime.txt", "table.txt"):
            if (out / part).exists():
                t.add(out / part, part)
    return archive


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="kept folder, e.g. on Google Drive")
    ap.add_argument("--ckpt", type=Path, default=Path("/content/crs-checkpoints"), help="fast local disk, ~15 GB per level")
    ap.add_argument("--levels", type=int, nargs="+", default=[90, 85], choices=[90, 85, 80])
    ap.add_argument("--install", action="store_true", help="install the pinned packages first (new session)")
    ap.add_argument("--smoke", action="store_true", help="two problems per level, 512 tokens, to test the setup")
    ap.add_argument("--dry-run", action="store_true", help="print the commands only")
    a = ap.parse_args()
    out = a.out.resolve()
    todo = commands(a.levels, out, a.ckpt, a.smoke)
    if a.dry_run:
        for name, args in todo:
            print(name, " ".join(args))
        return
    gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], text=True).splitlines()
    if len(gpu) != 1 or int(gpu[0].split(",")[1]) < 38000:
        raise SystemExit(f"needs exactly one GPU with 40 GB or more, found: {gpu}")
    if a.install:
        sys.path.insert(0, str(REPO / "kaggle"))
        import run_kernel

        run_kernel.install_runtime(str(REPO), 60)
    out.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    with (out / "runtime.txt").open("a") as f:
        f.write(f"commit {commit} | GPU {gpu[0]} | levels {a.levels} | smoke {a.smoke}\n")
    env = {**os.environ, "CRS_CONFIG_DIR": str(one_gpu_configs(out)), "PYTHONPATH": str(REPO / "src")}
    restore(out / "results", REPO / "results-7b-a")
    for name, args in todo:
        crs(name, args, out, env)
        setting = args[args.index("--setting") + 1]
        stats = a.ckpt / MODEL / setting / "compress_stats.json"
        if stats.exists():
            (out / "stats").mkdir(exist_ok=True)
            shutil.copy2(stats, out / "stats" / f"{setting}.json")
    if a.smoke:
        n = {s.name: sum(1 for _ in (s / "none" / "records.jsonl").open()) for s in (out / "results-smoke" / MODEL).iterdir()}
        print("SMOKE TEST PASSED" if n and set(n.values()) == {2} else f"SMOKE TEST FAILED: {n}")
        return
    runs = [(d / "none", n) for folder, n in SETS.items() for d in sorted((out / folder / MODEL).iterdir())]
    for r, n in runs:
        ids = {json.loads(x)["problem_id"] for x in (r / "records.jsonl").open()}
        if len(ids) != n:
            raise SystemExit(f"{r} has {len(ids)} of {n} problems: start this script again")
    files = [str(REPO / "data" / "problems.jsonl"), str(REPO / FRESH)]
    procs = [subprocess.Popen([sys.executable, "-m", "crs.run", "score", "--runs", str(r), "--problems", *files], env=env) for r, _ in runs]
    if any([p.wait() for p in procs]):  # CPU only, all at once
        raise SystemExit("scoring failed")
    table = subprocess.check_output([sys.executable, str(REPO / "scripts" / "lowrank_7b.py"), "--roots", *(str(out / f) for f in SETS)],
                                    text=True)
    (out / "table.txt").write_text(table)
    print(table)
    print("Send this file to the lead:", pack(out))


if __name__ == "__main__":
    main()

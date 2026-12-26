"""Kaggle entry point (pushed as a script kernel by kaggle/push.sh).

Inputs attached as datasets:
  <user>/crs-code     the repo (src/, configs/, data/, pyproject.toml)
  <user>/crs-results  results gathered so far (so finished problems are skipped)

Runs the jobs of JOB_FILE (optionally only GROUPS) on the visible GPUs. A job can reserve
multiple GPUs for tensor parallelism. When TIME_BUDGET_H runs out, running jobs are stopped
so the session ends cleanly. Then forces answers at each thinking budget. Scoring
is left to `crs.run score` locally. Everything is written to /kaggle/working.
"""

import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

JOB_FILE = "priority.yaml"  # set by push.sh
GROUPS: list = []  # set by push.sh; empty = all groups
CODE_VERSION = ""  # set by push.sh; must match CODE_VERSION in the crs-code dataset
TIME_BUDGET_H = 10.5  # generation stops here (set by push.sh); Kaggle kills the session at 12 h
POST_BUDGET_H = 1.2   # then the forced-answer step gets this long. Scoring runs locally (slow on CPU)
VLLM_SPEC = "vllm==0.11.0"  # needs AdapterLogitsProcessor (>= 0.11); T4 works in float16
# vLLM 0.11 breaks on transformers 5 (Kaggle's default image): tokenizers lost all_special_tokens_extended
TRANSFORMERS_SPEC = "transformers>=4.56,<5"

T0 = time.time()
WORK = "/kaggle/working"
RESULTS = f"{WORK}/results"
LOGS = f"{WORK}/logs"


def sh(cmd: str, *, progress_every: float | None = None, **kw) -> int:  # noqa: ANN003
    print("+", cmd, flush=True)
    if progress_every is None:
        return subprocess.call(cmd, shell=True, **kw)
    started = time.monotonic()
    with subprocess.Popen(cmd, shell=True, **kw) as proc:
        while True:
            try:
                return proc.wait(timeout=progress_every)
            except subprocess.TimeoutExpired:
                print(f"[{(time.monotonic() - started) / 60:.1f} min] Still installing dependencies.", flush=True)


def find_input(marker: str) -> str | None:
    """Directory holding `marker` under /kaggle/input. Datasets mount at
    /kaggle/input/datasets/<owner>/<slug>/ (older images: /kaggle/input/<slug>/), so search any depth."""
    hits = sorted(glob.glob(f"/kaggle/input/**/{marker}", recursive=True), key=len)
    return os.path.dirname(hits[0]) if hits else None


def unpack_dirs(root: str, names: list[str], destination: str | None = None) -> None:
    """`--dir-mode zip` uploads folders as <name>.zip; unpack any that Kaggle left zipped."""
    import zipfile

    for n in names:
        z = os.path.join(root, f"{n}.zip")
        if not os.path.isdir(os.path.join(root, n)) and os.path.isfile(z):
            print(f"unzipping {z}", flush=True)
            with zipfile.ZipFile(z) as archive:
                archive.extractall(os.path.join(destination or root, n))


def job_name(job: dict) -> str:
    if job.get("kind") == "bench":
        return f"bench__{job['model']}__{job['attn']}__c{job['concurrency']}"
    if job.get("kind") == "budget":
        return f"budget__{job['model']}__{job['setting']}"
    if job.get("kind") == "swap":
        return f"swap__{job['model']}__{job['setting']}__{job['fix']}"
    if job.get("kind") == "extend":
        return f"extend__{job['model']}__{job['setting']}__{job['results']}"
    name = f"{job['model']}__{job['setting']}__{job['fix']}__n{job['samples']}"
    return f"{name}__{job['results']}" if job.get("results") else name


def n_lines(path: str) -> int:
    if not os.path.exists(path):
        return 0
    with open(path, "rb") as f:
        return sum(1 for _ in f)


def forced_todo(jobs: list[dict], work: str = WORK, unfinished: list[dict] = ()) -> list[tuple[dict, str]]:
    """The generation jobs that still need forced answers, each with its results folder. Runs in their own
    results folder (e.g. a longer length limit) or with several samples only if the group sets `forced`.
    ``unfinished`` runs wait for the session that completes them: forcing a partial run writes files that
    cover only some problems. Older files like that (R1 base-hf: 189 of 360) are redone here."""
    seen, todo, skip = set(), [], {job_name(j) for j in unfinished}
    for job in jobs:
        if job.get("kind", "gen") != "gen" or job_name(job) in skip:
            continue
        n = job.get("samples", 1)
        if (n != 1 or job.get("results")) and not job.get("forced"):
            continue
        root = f"{work}/{job.get('results') or 'results'}"
        rd = f"{root}/{job['model']}/{job['setting']}/{job['fix']}" + (f"-vote{n}" if n != 1 else "")
        if rd not in seen and n_lines(f"{rd}/budget_8192.jsonl") < n_lines(f"{rd}/records.jsonl"):
            seen.add(rd)
            todo.append((job, root))
    return todo


def swap_args(job: dict, work: str = WORK) -> list[str]:
    """Arguments of `crs.run swap` for one job."""
    src = [x for root, problems in job["sources"] for x in ("--source", f"{work}/{root}", f"data/{problems}")]
    return ["--model", job["model"], "--setting", job["setting"], "--writer", job["writer"], "--at", str(job["at"]),
            "--max-tokens", str(job["max_tokens"]), *src, "--results", f"{work}/{job['results']}",
            "--calib-results", f"{work}/results"]


def forced_args(job: dict, root: str) -> list[str]:
    """Arguments of `crs.run budget` for one job. A run with a fix gets only the two budgets we report."""
    f = job.get("forced")
    budgets = f if isinstance(f, list) else [] if job["fix"] == "none" else [4096, 8192]
    return ["--model", job["model"], "--setting", job["setting"], "--fix", job["fix"],
            "--samples", str(job.get("samples", 1)), "--results", root, "--calib-results", RESULTS,
            *(["--budgets", *map(str, budgets)] if budgets else []),
            *(["--problems", f"data/{job['problems']}"] if job.get("problems") else [])]


def next_gpus(job: dict, n_gpu: int, allocations) -> tuple[int, ...]:  # noqa: ANN001
    """Reserve the next job's full GPU count or wait until enough slots are free."""
    count = job.get("tensor_parallel", 1)
    if not 1 <= count <= n_gpu:
        raise ValueError(f"{job.get('model', 'job')} needs {count} GPUs, found {n_gpu}")
    busy = {gpu for slots in allocations for gpu in slots}
    free = tuple(gpu for gpu in range(n_gpu) if gpu not in busy)
    return free[:count] if len(free) >= count else ()


def gpu_env(env: dict, gpus: tuple[int, ...]) -> dict:
    return {**env, "CUDA_VISIBLE_DEVICES": ",".join(str(gpu) for gpu in gpus)}


def run_on_gpus(todo: list[dict], n_gpu: int, start, out_of_time, cleanup, poll_s: float = 10) -> list[dict]:  # noqa: ANN001
    """Run jobs until `todo` is empty; once out of time, start no more but let the
    running ones finish. Returns the jobs that ran, with their return codes."""
    queue, running, done = list(todo), {}, []
    while queue or running:
        for gpus, (proc, job) in list(running.items()):
            if proc.poll() is not None:
                try:  # vLLM's engine process can outlive its parent and keep the GPU's memory
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                done.append({**job, "returncode": proc.returncode})
                cleanup(gpus)
                del running[gpus]
        if queue and out_of_time():
            print(f"out of time for the forced-answer step, {len(queue)} not started", flush=True)
            queue = []
        while queue and (gpus := next_gpus(queue[0], n_gpu, running)):
            job = queue.pop(0)
            running[gpus] = (start(job, gpus), job)
        if running:
            time.sleep(poll_s)
    return done


def progress_line(job: dict, elapsed: float, work: str, total: int) -> str:
    """Report saved output separately from model work still in flight."""
    kind = job.get("kind", "gen")
    if kind == "bench":
        return f"[{elapsed / 60:.1f} min] {job_name(job)} is running"
    root = "results" if kind == "budget" else job.get("results", "results")
    samples = job.get("samples", 1)
    fix = job.get("fix", "none") + (f"-vote{samples}" if samples != 1 else "")
    rd = f"{work}/{root}/{job['model']}/{job['setting']}/{fix}"
    if kind == "budget":
        available = n_lines(f"{rd}/records.jsonl")
        counts = [f"{n_lines(f'{rd}/budget_{b}.jsonl')}/{available} saved at {b:,} tokens"
                  for b in job.get("budgets", [])]
        saved = ", ".join(counts) or f"{available} source attempts"
    elif kind == "gen":
        saved = f"{n_lines(f'{rd}/records.jsonl')}/{total * samples} attempts saved"
    else:
        saved = f"{n_lines(f'{rd}/records.jsonl')} attempts saved"
    return f"[{elapsed / 60:.1f} min] {job['model']}/{job.get('setting', kind)}: {saved}"


def show_job_progress(job: dict, started: float, code: str, default_limit: int | None,
                      log_offset: int, *, failed: bool = False) -> None:
    problem_file = f"{code}/data/{job.get('problems', 'problems.jsonl')}"
    total = job.get("limit") or default_limit or n_lines(problem_file)
    print(progress_line(job, time.time() - started, WORK, total), flush=True)
    path = f"{LOGS}/{job_name(job)}.log"
    with open(path, "rb") as log:
        log.seek(max(log_offset, os.path.getsize(path) - 16_384))
        lines = log.read().decode(errors="replace").splitlines()
    if failed:
        print("\n".join(lines[-12:]), flush=True)
    else:
        stages = [line.split("stage: ", 1)[1] for line in lines if "stage: " in line]
        if stages:
            print(f"  Last checkpoint: {stages[-1]}", flush=True)
        stream = [line.split("stream: ", 1)[1] for line in lines if "stream: " in line]
        if stream:
            print(f"  Latest inference report: {stream[-1]}", flush=True)


def install_runtime(code: str, progress_every: float | None = None) -> None:
    if sh(f"pip install -q '{VLLM_SPEC}' '{TRANSFORMERS_SPEC}' 'math-verify[antlr4_13_2]' accelerate statsmodels tabulate",
          progress_every=progress_every):
        sys.exit("could not install Kaggle runtime dependencies")
    if sh(f"pip install -q --no-deps -e {code}", progress_every=progress_every):
        sys.exit("could not install crs")


def main(code_dir: str | None = None, resume_from: str | None = None,
         progress_every: float | None = None, install: bool = True) -> None:
    os.makedirs(LOGS, exist_ok=True)
    if code_dir is None:
        code_src = find_input("pyproject.toml")
        if code_src is None:
            sys.exit("crs-code dataset not attached")
        code = "/tmp/crs-code"  # outside /kaggle/working, so the code is not part of the output
        shutil.copytree(code_src, code, dirs_exist_ok=True)
        unpack_dirs(code, ["src", "configs", "data"])
    else:
        code = os.path.abspath(code_dir)
        if not os.path.isfile(os.path.join(code, "pyproject.toml")):
            sys.exit(f"No project checkout in {code}")
    if CODE_VERSION:
        vf = os.path.join(code, "CODE_VERSION")
        got = open(vf).read().strip() if os.path.exists(vf) else "missing"
        if got != CODE_VERSION:
            sys.exit(f"crs-code dataset is version {got}, but this kernel was pushed with {CODE_VERSION}: "
                     "Kaggle had not finished processing the upload. Push again.")
    if install:
        install_runtime(code, progress_every)

    import torch

    if not torch.cuda.is_available():
        sys.exit("no GPU: set the notebook accelerator to 'GPU T4 x2'")
    cc = torch.cuda.get_device_capability(0)
    if cc < (7, 0):
        sys.exit(f"GPU compute capability {cc} is too old for vLLM (P100?): set the accelerator to 'GPU T4 x2'")
    n_gpu = torch.cuda.device_count()

    prev = resume_from or find_input("crs-results.marker")
    if prev:
        # results/ plus any longer-limit folders (results-32k-ext/ ...), zipped or not
        names = sorted({n[:-4] if n.endswith(".zip") else n for n in os.listdir(prev)
                        if n == "results" or n.startswith("results-") or n.startswith("results.")})
        names = [n for n in names if n == "results" or n.startswith("results-")]
        unpack_dirs(prev, names, WORK)
        for n in names:
            if os.path.isdir(os.path.join(prev, n)):
                shutil.copytree(os.path.join(prev, n), f"{WORK}/{n}", dirs_exist_ok=True)
                print(f"restored {n}/ from {prev}", flush=True)
    os.makedirs(RESULTS, exist_ok=True)

    spec = json.loads(subprocess.check_output(
        [sys.executable, "-m", "crs.run", "jobs", "--priority", f"{code}/configs/{JOB_FILE}", "--json"], cwd=code))
    jobs = [j for j in spec["jobs"] if not GROUPS or j["group"] in GROUPS]
    if not jobs:
        sys.exit(f"No jobs matched {GROUPS} in {JOB_FILE}")
    for job in jobs:
        next_gpus(job, n_gpu, ())
    if any(job.get("tensor_parallel", 1) > 1 for job in jobs):
        sh("df -h /tmp")
    extra = []
    if "limit" in spec:
        extra += ["--limit", str(spec["limit"])]
    if "max_tokens" in spec:
        extra += ["--max-tokens", str(spec["max_tokens"])]
    print(f"{len(jobs)} jobs on {n_gpu} GPU(s)", flush=True)

    # Another notebook invocation can overlap this one briefly before its job
    # is rejected. Its cleanup must only remove its own temporary checkpoints.
    checkpoint_root = tempfile.mkdtemp(prefix="crs-ckpt-")
    env = dict(os.environ, CRS_CONFIG_DIR=f"{code}/configs", CRS_DATA_DIR=f"{code}/data")
    running: dict[tuple[int, ...], tuple[subprocess.Popen, dict, str, float]] = {}
    progress: dict[tuple[int, ...], tuple[float, int]] = {}
    queue = list(jobs)
    status = []
    while queue or running:
        for gpus, (proc, job, ck, started) in list(running.items()):
            limit = job.get("timeout_min")
            if proc.poll() is None and limit and time.time() - started > 60 * limit:
                print(f"GPUs {gpus}: {job_name(job)} hit its {limit} min limit, stopping it", flush=True)
                proc.kill()
                proc.wait()
                job = {**job, "timed_out": True}
            elif proc.poll() is None and (time.time() - T0) / 3600 > TIME_BUDGET_H:
                # session nearly over: stop now so the forced-answer step still runs. Finished
                # chunks are on disk, only the one in progress is lost; the job resumes next session.
                print(f"GPUs {gpus}: {job_name(job)} stopped at the session time budget", flush=True)
                proc.kill()
                proc.wait()
                job = {**job, "stopped_at_budget": True}
                queue.insert(0, {k: v for k, v in job.items() if k != "stopped_at_budget"})
            if proc.poll() is not None:
                # vLLM runs its engine in a child process that outlives a killed parent and keeps
                # holding GPU memory; in the 2026-11-21 bench run that made the next jobs on the
                # GPU fail. Each job gets its own process group, so clear the whole group.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                status.append({**job, "returncode": proc.returncode})
                if gpus in progress:
                    _, log_offset = progress.pop(gpus)
                    print(f"Job exited with code {proc.returncode}.", flush=True)
                    show_job_progress(job, started, code, spec.get("limit"), log_offset,
                                      failed=proc.returncode != 0)
                shutil.rmtree(ck, ignore_errors=True)
                del running[gpus]
            elif progress_every is not None:
                next_report, log_offset = progress[gpus]
                if time.monotonic() >= next_report:
                    show_job_progress(job, started, code, spec.get("limit"), log_offset)
                    progress[gpus] = (time.monotonic() + progress_every, log_offset)
        hours = (time.time() - T0) / 3600
        while queue and hours <= TIME_BUDGET_H and (gpus := next_gpus(queue[0], n_gpu, running)):
            job = queue.pop(0)
            ck = f"{checkpoint_root}/gpu{gpus[0]}"
            name = job_name(job)
            if job.get("kind") == "bench":
                cmd = [sys.executable, "-m", "crs.run", "bench", "--model", job["model"], "--attn", job["attn"],
                       "--concurrency", str(job["concurrency"]), "--gen-tokens", str(job["gen_tokens"]),
                       "--results", RESULTS, "--ckpt-dir", ck]
            elif job.get("kind") == "extend":
                cmd = [sys.executable, "-m", "crs.run", "extend", "--model", job["model"], "--setting", job["setting"],
                       "--max-tokens", str(job["max_tokens"]), "--from-results", RESULTS,
                       "--results", f"{WORK}/{job['results']}", "--chunk-size", str(job["chunk_size"]),
                       "--ckpt-dir", ck, *(["--problems", f"data/{job['problems']}"] if job.get("problems") else [])]
            elif job.get("kind") == "swap":
                cmd = [sys.executable, "-m", "crs.run", "swap", *swap_args(job), "--ckpt-dir", ck]
            elif job.get("kind") == "budget":
                cmd = [sys.executable, "-m", "crs.run", "budget", "--model", job["model"], "--setting", job["setting"],
                       "--fix", "none", "--results", RESULTS, "--ckpt-dir", ck]
                if job.get("budgets"):
                    cmd += ["--resume", "--budgets", *map(str, job["budgets"])]
            else:
                cmd = [sys.executable, "-m", "crs.run", "gen", "--model", job["model"], "--setting", job["setting"],
                       "--fix", job["fix"], "--samples", str(job["samples"]),
                       "--results", f"{WORK}/{job.get('results', 'results')}", "--calib-results", RESULTS,
                       "--ckpt-dir", ck, *extra,
                       *(["--limit", str(job["limit"])] if job.get("limit") else []),
                       *(["--max-tokens", str(job["max_tokens"])] if job.get("max_tokens") else []),
                       *(["--problems", f"data/{job['problems']}"] if job.get("problems") else []),
                       *(["--chunk-size", str(job["chunk_size"])] if job.get("chunk_size") else [])]
            print(f"[{hours:.2f} h] GPUs {gpus}: {name}", flush=True)
            with open(f"{LOGS}/{name}.log", "a") as log:
                if progress_every is not None:
                    progress[gpus] = (time.monotonic() + progress_every, log.tell())
                proc = subprocess.Popen(cmd, cwd=code, env=gpu_env(env, gpus),
                                        stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            running[gpus] = (proc, job, ck, time.time())
        if not running and (not queue or hours > TIME_BUDGET_H):
            break
        time.sleep(20)

    def write_status() -> None:
        json.dump({"jobs": status, "forced": forced, "hours": (time.time() - T0) / 3600, "left": queue},
                  open(f"{WORK}/status.json", "w"), indent=1)

    forced: list[dict] = []
    write_status()
    # forced answers at each thinking budget (incl. the 8,192 cut-off) for the single-sample runs
    # that have chains, first those that finished this session. Runs with a fix get only the two
    # budgets we report (4,096 and the 8,192 cut-off), to save time
    # (runs whose forced answers already cover every chain, e.g. from a `kind: budget` job this session, are skipped)
    unfinished = queue + [j for j in status if j["returncode"] != 0]
    todo = [{**job, "root": root} for job, root in forced_todo(status + jobs, unfinished=unfinished)]

    def start_forced(job: dict, gpus: tuple[int, ...]) -> subprocess.Popen:
        name = f"budget__{job_name(job)}"
        cmd = [sys.executable, "-m", "crs.run", "budget", *forced_args(job, job["root"]),
               "--ckpt-dir", f"{checkpoint_root}/budget{gpus[0]}"]
        print(f"[{(time.time() - T0) / 3600:.2f} h] GPUs {gpus}: {name}", flush=True)
        with open(f"{LOGS}/{name}.log", "a") as log:
            return subprocess.Popen(cmd, cwd=code, env=gpu_env(env, gpus),
                                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)

    if POST_BUDGET_H > 0:
        forced = run_on_gpus(todo, n_gpu, start_forced,
                             lambda: (time.time() - T0) / 3600 > TIME_BUDGET_H + POST_BUDGET_H,
                             lambda gpus: shutil.rmtree(f"{checkpoint_root}/budget{gpus[0]}", ignore_errors=True))
    open(f"{RESULTS}/KEEP", "w").close()
    write_status()
    shutil.rmtree(checkpoint_root, ignore_errors=True)
    print(json.dumps({"hours": (time.time() - T0) / 3600, "left": len(queue)}), flush=True)


if __name__ == "__main__":
    main()

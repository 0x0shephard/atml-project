"""Run one R1-7B job from a Git checkout in a Kaggle GPU notebook."""

import argparse
import math
from pathlib import Path

import run_kernel


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", help="one job group from docs/scale-7b.md")
    parser.add_argument("--progress-minutes", type=float, default=3,
                        help="minutes between notebook progress messages (default: 3)")
    parser.add_argument("--resume-from", type=Path,
                        help="attached prior notebook output containing results/ or results-*/")
    args = parser.parse_args()
    if not math.isfinite(args.progress_minutes) or args.progress_minutes <= 0:
        parser.error("--progress-minutes must be a positive number")
    if args.resume_from is not None and not args.resume_from.is_dir():
        parser.error(f"{args.resume_from} is not an attached output directory")
    smoke = args.group.startswith("smoke-")
    run_kernel.JOB_FILE = "scale-smoke.yaml" if smoke else "scale-7b.yaml"
    run_kernel.GROUPS = [args.group]
    run_kernel.TIME_BUDGET_H = 2 if smoke else 8
    run_kernel.POST_BUDGET_H = 0
    print(f"Starting {args.group}. Progress every {args.progress_minutes:g} min once the kernel is running.", flush=True)
    run_kernel.main(str(Path(__file__).resolve().parents[1]), str(args.resume_from) if args.resume_from else None,
                    progress_every=60 * args.progress_minutes)


if __name__ == "__main__":
    main()

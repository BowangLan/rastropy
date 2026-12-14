"""Profile a reference or candidate workflow; never use profiled times as benchmarks."""

import argparse
import cProfile
import pstats
from pathlib import Path

from .workloads import CASES, TIERS, build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--tier", choices=TIERS, default="medium")
    parser.add_argument("--backend", choices=["astropy", "rastropy"], default="astropy")
    parser.add_argument("--output", type=Path, default=Path("benchmark-results/workflow.prof"))
    args = parser.parse_args()
    workload = build(args.case, args.tier)
    call = workload.reference if args.backend == "astropy" else workload.candidate
    profiler = cProfile.Profile()
    profiler.runcall(call)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    profiler.dump_stats(args.output)
    with args.output.with_suffix(".txt").open("w") as output:
        pstats.Stats(profiler, stream=output).strip_dirs().sort_stats("cumulative").print_stats(40)
    print(args.output)


if __name__ == "__main__":
    main()

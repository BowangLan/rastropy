"""Measure one independent Linux high-water mark per tier and implementation."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ARMS = ("stock", "control", "previous", "current")
THREADS = (
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OMP_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "RAYON_NUM_THREADS",
)


def proc_kib(name):
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith(name + ":"):
            _, value, unit = line.split()
            if unit == "kB":
                return int(value)
    raise RuntimeError(f"cannot read {name}")


def child(root, tier, arm):
    from benchmarks.transit_survey import worker

    row = worker(root / "stars.npz", tier, arm)
    row["resident_kib"] = proc_kib("VmRSS")
    row["peak_kib"] = proc_kib("VmHWM")
    # These follow-up runs only measure memory. Do not pool their clocks.
    del row["elapsed_ns"], row["cpu_ns"]
    print(json.dumps(row, allow_nan=False))


def measure(folder, previous, current):
    # Keep the launcher small. Never decode the source Parquet in this process.
    plan = json.loads((folder / "plan.json").read_bytes())
    result = {}
    installs = {"previous": previous.resolve(), "current": current.resolve()}
    for tier in plan["tiers"]:
        rows = {}
        for arm in ARMS:
            cmd = [
                sys.executable,
                "-B",
                str(Path(__file__).resolve()),
                "sample",
                str(folder),
                tier,
                arm,
            ]
            packages = [str(installs[arm]), str(ROOT)] if arm in installs else [str(ROOT)]
            env = dict(
                os.environ,
                PYTHONPATH=os.pathsep.join(packages),
                PYTHONHASHSEED="0",
                **dict.fromkeys(THREADS, "1"),
            )
            row = json.loads(subprocess.check_output(cmd, env=env, cwd=ROOT))
            ref = json.loads((folder / f"{tier}.jsonl").read_text().splitlines()[0])
            if any(row[k] != ref[k] for k in ["versions", "input", "output", "warnings"]):
                raise ValueError("changed scientific results")
            if row["native"] != plan["native"].get(arm):
                raise ValueError("changed native library")
            rows[arm] = row
            print(tier, arm, row["peak_kib"], flush=True)
        result[tier] = rows
    with (folder / "memory.json").open("x") as f:
        json.dump(result, f, indent=1, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    command = sub.add_parser("measure")
    for name in ["folder", "previous", "current"]:
        command.add_argument(name, type=Path)
    command = sub.add_parser("sample")
    command.add_argument("folder", type=Path)
    command.add_argument("tier", choices=["medium", "large", "super"])
    command.add_argument("arm", choices=ARMS)
    args = parser.parse_args()
    if args.action == "sample":
        child(args.folder, args.tier, args.arm)
    else:
        measure(args.folder.resolve(), args.previous, args.current)

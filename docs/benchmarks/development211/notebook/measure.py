"""Randomized original / original / candidate rounds for the complete offline replay.

The clock includes interpreter launch, imports, verification of cached inputs, the scope,
all notebook cells, plotting, state capture, serialization and interpreter shutdown.
"""

import argparse
import hashlib
import json
import os
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from capture import THREADS, pin, read, write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from benchmarks.verify_transit_replay import compare  # noqa: E402


def sample(role, install):
    role.mkdir()
    env = dict(os.environ, PYTHONHASHSEED="0", MPLBACKEND="Agg", PYTHONPATH="")
    env.update({k: "1" for k in THREADS})
    for var in ("MPLCONFIGDIR", "IPYTHONDIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "HOME"):
        (role / var).mkdir()
        env[var] = str(role / var)
    command = [
        sys.executable,
        "-s",
        "-B",
        str(HERE / "replay.py"),
        "--child",
        "--output",
        str(role),
    ]
    if install:
        command.extend(["--installation", str(install)])
    with (role / "stdout").open("xb") as out, (role / "stderr").open("xb") as err:
        start = time.perf_counter_ns()
        job = subprocess.run(command, env=env, stdout=out, stderr=err, check=False)
        elapsed_ns = time.perf_counter_ns() - start
    terminal = role / "terminal.json"
    write(
        terminal,
        dict(
            portable_replay=True,
            returncode=job.returncode,
            elapsed_ns=elapsed_ns,
            files=[pin(p) for p in sorted((role / "observations").rglob("*")) if p.is_file()],
        ),
    )
    job.check_returncode()
    timings = {}
    for path in sorted((role / "observations").glob("cell-??.json")):
        timings[path.stem] = read(path)["clocks"]["wall_ns"]
    return dict(
        elapsed_ns=elapsed_ns, terminal_sha256=pin(terminal)["sha256"], cell_wall_ns=timings
    )


def summarize(rounds, seed):
    # Resample entire randomized rounds so all three roles stay paired.
    n = len(rounds)
    if n < 5:
        return dict(
            measured_rounds=n,
            inference="insufficient rounds",
            speedup=None,
            speedup_interval=None,
            aa_ratio=None,
            aa_interval=None,
        )
    reference, control, candidate = (
        np.array([r["samples"][role]["elapsed_ns"] for r in rounds], dtype=np.float64)
        for role in ("reference", "control", "candidate")
    )
    if any(not np.isfinite(a).all() or np.any(a <= 0) for a in (reference, control, candidate)):
        raise ValueError("Each timing must be positive and finite")
    indices = np.random.default_rng(seed).integers(0, n, size=(10000, n))
    baseline = np.median(reference[indices], axis=1)

    def interval(other):
        return np.percentile(baseline / np.median(other[indices], axis=1), [2.5, 97.5]).tolist()

    aa = interval(control)
    stable = 0.95 <= aa[0] <= aa[1] <= 1.05
    return dict(
        measured_rounds=n,
        inference="replay diagnostic only" if stable else "unstable original controls",
        speedup=statistics.median(reference) / statistics.median(candidate),
        speedup_interval=interval(candidate),
        aa_ratio=statistics.median(reference) / statistics.median(control),
        aa_interval=aa,
        aa_interval_inside_five_percent=stable,
    )


def run(wheel, output, rounds, warmups, seed):
    output.mkdir(parents=True)
    installation = output / "installed"
    plan = []
    rng = random.Random(seed)
    for i in range(warmups + rounds):
        order = ["reference", "control", "candidate"]
        rng.shuffle(order)
        plan.append(dict(index=i, warmup=i < warmups, order=order))
    source = {p.name: pin(p)["sha256"] for p in sorted(HERE.glob("*.py"))}
    profile = pin(HERE / "uv.lock")
    original_wheel = pin(wheel)
    write(
        output / "plan.json",
        dict(
            wheel=original_wheel,
            seed=seed,
            schedule=plan,
            python=sys.version,
            threads=1,
            affinity=sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
            source=source,
            profile=profile,
            clock="fresh process including capture and shutdown",
        ),
    )
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-deps",
            "--python",
            sys.executable,
            "--target",
            str(installation),
            str(wheel),
        ],
        check=True,
    )
    accepted = []
    for item in plan:
        folder = output / f"round-{item['index']:03d}"
        folder.mkdir()
        samples = {}
        for role in item["order"]:
            print(folder.name, role, flush=True)
            samples[role] = sample(folder / role, installation if role == "candidate" else None)
            write(folder / f"{role}.json", samples[role])
        for reference in ("reference", "control"):
            roles = [reference, "candidate"]
            result = compare(
                [folder / r for r in roles],
                [samples[r]["terminal_sha256"] for r in roles],
                portable=True,
            )
            write(folder / f"comparison-{reference}.json", result)
            if not result["selected_observations_match"] or result["inline_pngs_reference"] != 9:
                raise RuntimeError(f"Failed observation check for {folder} {reference}")
        completed = dict(**item, samples=samples)
        write(folder / "completed.json", completed)
        if not item["warmup"]:
            accepted.append(completed)
    assert source == {p.name: pin(p)["sha256"] for p in sorted(HERE.glob("*.py"))}
    assert pin(HERE / "uv.lock") == profile and pin(wheel) == original_wheel
    report = dict(
        plan_sha256=hashlib.sha256((output / "plan.json").read_bytes()).hexdigest(),
        project_votes=0,
        full_state_proven=False,
        performance_qualified=False,
        samples=accepted,
        statistics=summarize(accepted, seed),
    )
    write(output / "timings.json", report)
    print(json.dumps(report["statistics"]))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--seed", type=int, default=20261212)
    options = parser.parse_args()
    if options.rounds <= 0 or options.warmups < 0:
        parser.error("rounds must be positive and warmups nonnegative")
    run(
        options.wheel.resolve(),
        options.output.resolve(),
        options.rounds,
        options.warmups,
        options.seed,
    )

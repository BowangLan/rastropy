"""Paired Kepler-69 segmentation trials, with and without FITS input and ECSV output."""

import argparse
import hashlib
import json
import os
import platform
import resource
import subprocess
import tempfile
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.stats import Events, PointMeasures

import rastropy as r
import rastropy.stats
from benchmarks.kepler_clipping import kepler_inputs
from examples.kepler_blocks import read_flux, save, segment
from rastropy import _native

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SIZES = {"smoke": 1, "medium": 2, "large": 5, "super": 17}
ORDERS = ("ABC", "BCA", "CAB", "CBA", "ACB", "BAC")
THREADS = ("OMP", "OPENBLAS", "MKL", "NUMEXPR", "RAYON")
SOURCES = (
    "examples/kepler_blocks.py",
    "benchmarks/kepler_clipping.py",
    "rust/src/measure_blocks.rs",
    "rust/src/lib.rs",
    "src/rastropy/stats/_events.py",
    "src/rastropy/_config.py",
    "Cargo.lock",
    "uv.lock",
    "docs/benchmarks/development293/run.py",
    "docs/benchmarks/development293/METHOD.md",
    "docs/benchmarks/development293/measure.sh",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def state(a):
    return [a.dtype.str, a.size, a.strides[0], a.flags.num, sha(a.tobytes())]


def require(ok, desc):
    if not ok:
        raise ValueError(desc)


def clock():
    return time.perf_counter_ns(), time.process_time_ns()


def delta(start, end):
    return [b - a for a, b in zip(start, end, strict=True)]


def trial(paths, output, arm, initial):
    accelerated = arm == "C"
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        begin = clock()
        series = read_flux(paths)
        fit_start = clock()
        with r.accelerate_bayesian_blocks() if accelerated else nullcontext():
            edges = segment(series)
        fit_end = clock()
        save(edges, output)
        end = clock()
    require(not seen, str(seen[:2]))
    require(initial == (Events.fit, PointMeasures.fit), "leaked patch")
    require("fit" not in vars(PointMeasures) and "fit" not in vars(Events), "class state")
    observed = dict(
        series=[state(a) for a in series],
        edges=state(edges),
        ecsv=sha(output.read_bytes()),
    )
    output.unlink()
    return dict(
        role=arm,
        fit=delta(fit_start, fit_end),
        whole=delta(begin, end),
        result=observed,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def run(folder, tier, out):
    products = kepler_inputs(folder)
    paths = [Path(v["path"]) for v in list(products.values())[: SIZES[tier]]]
    affinity = sorted(os.sched_getaffinity(0))
    require(len(affinity) == 1, "use taskset with a single CPU")
    require(all(os.environ[k + "_NUM_THREADS"] == "1" for k in THREADS), "thread controls")
    info = dict(
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        run=os.environ.get("GITHUB_RUN_ID"),
        job=os.environ.get("GITHUB_JOB"),
        sources={name: sha((ROOT / name).read_bytes()) for name in SOURCES},
        native=sha(Path(_native.__file__).read_bytes()),
        packages={"numpy": np.__version__, "astropy": astropy.__version__},
        python=platform.python_version(),
        cpu=next(
            s.split(":", 1)[1].strip()
            for s in Path("/proc/cpuinfo").read_text().splitlines()
            if s.startswith("model name")
        ),
        platform=platform.platform(),
        affinity=affinity,
        inputs={p.name: products[p.name]["sha256"] for p in paths},
    )
    initial = (Events.fit, PointMeasures.fit)
    # Untimed probe, including reading, segmentation and restoration checks.
    curves = read_flux(paths)
    inputs = [state(a) for a in curves]
    with r.capture_dispatch() as calls, r.accelerate_bayesian_blocks():
        probe = segment(curves)
    require(inputs == [state(a) for a in curves], "input change")
    require(calls == {("stats.bayesian_blocks", "rust", "measures"): 1}, "missing dispatch")
    info["dispatch"] = [list(key) + [n] for key, n in calls.items()]
    rows = []
    orders = ("ABC",) if tier == "smoke" else ("ABC",) + ORDERS * 2
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        for i, order in enumerate(orders):
            for arm in order:
                row = trial(paths, Path(tmp) / "blocks.ecsv", arm, initial)
                observed = row["result"]
                require(observed["series"] == inputs, "input state")
                require(observed["edges"] == state(probe), "edge mismatch")
                if rows:
                    require(observed == rows[0]["result"], "output mismatch")
                row.update(round=i, warmup=i == 0)
                rows.append(row)
                print(tier, i, arm, row["whole"], flush=True)
    require(kepler_inputs(folder) == products, "FITS data changed")
    with out.open("x") as f:
        json.dump(
            dict(tier=tier, info=info, rows=rows), f, sort_keys=True, allow_nan=False, indent=1
        )
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tier", choices=SIZES)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.folder, args.tier, args.out)

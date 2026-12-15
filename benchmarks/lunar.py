"""Astroplan lunar illumination on observed NEOWISE timestamps, one process per call."""

import argparse
import gc
import hashlib
import json
import os
import platform
import random
import resource
import subprocess
import sys
import time
import warnings
from contextlib import ExitStack, nullcontext
from pathlib import Path
from unittest.mock import patch

from .time_objects import DATA, THREADS, WISE, require, sha

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "docs/benchmarks/development270"
SIZES = {"medium": (8192, 32), "large": (65536, 101), "super": (732246, 309)}
ARMS = ("stock", "control", "scope", "local", "unique")
SEED = 20261216
ROUNDS = 10


def jobs(tier, rounds=ROUNDS):
    """Balanced rotations and their reversals, with a seeded row shuffle."""
    rng = random.Random(SEED + list(SIZES).index(tier))
    result = []
    for _ in range(rounds // 10):
        order = [0, 1, 4, 2, 3]
        block = [tuple(ARMS[(i + j) % 5] for j in order) for i in range(5)]
        block += [a[::-1] for a in block]
        rng.shuffle(block)
        result.extend(block)
    require(len(result) == rounds and rounds > 0, "rounds must be a positive multiple of ten")
    return [(i, a) for i, order in enumerate(result, 1) for a in order]


def digest(a):
    return hashlib.sha256(a.tobytes(order="C")).hexdigest()


def signature(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def array(a):
    return [type(a).__name__, a.dtype.str, list(a.shape), list(a.strides), a.flags.num, digest(a)]


def clock(t):
    return dict(
        type=[type(t).__module__, type(t).__name__],
        params=[t.scale, t.format, t.precision, t.in_subfmt, t.out_subfmt, t.writeable],
        parts=[array(t.jd1), array(t.jd2)],
        cache=[[k, list(map(str, v))] for k, v in vars(t).get("cache", {}).items()],
        scales={k: [array(c.jd1), array(c.jd2)] for k, c in t.cache.get("scale", {}).items()},
    )


def trial(path, n, role):
    import astroplan
    import numpy as np
    import pyarrow.parquet as pq
    from astroplan import moon
    from astropy.time import Time

    if role in ("scope", "local"):
        from rastropy import accelerate_observing, accelerate_time_scales, capture_dispatch
        from rastropy.coordinates import get_body, get_sun
    else:
        capture_dispatch = nullcontext
    with warnings.catch_warnings(record=True) as seen, capture_dispatch() as calls:
        warnings.simplefilter("always")
        gc.collect()
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with ExitStack() as stack:
            if role == "scope":
                stack.enter_context(accelerate_observing())
            if role == "local":
                # Emulate the two substitutions at Astroplan's import site.
                stack.enter_context(patch.object(moon, "get_body", get_body))
                stack.enter_context(patch.object(moon, "get_sun", get_sun))
            if role in ("scope", "local"):
                stack.enter_context(accelerate_time_scales())
            with pq.ParquetFile(path) as file:
                batch = next(file.iter_batches(n, columns=["mjd"], use_threads=False))
                mjd = batch.column(0).to_numpy()
            if role == "unique":
                values, labels = np.unique(mjd, return_inverse=True)
            else:
                values = mjd
            t = Time(values, format="mjd", scale="utc", precision=6)
            ready = time.perf_counter_ns()
            fraction = astroplan.moon_illumination(t)
            if role == "unique":
                fraction = fraction[labels]
            computed = time.perf_counter_ns()
        elapsed = time.perf_counter_ns() - start
        cpu = time.process_time_ns() - cpu
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    require(type(fraction) is np.ndarray and fraction.shape == (n,), "output layout")
    require(fraction.dtype == np.float64 and np.all((0 <= fraction) & (fraction <= 1)), "fraction")
    result = dict(
        mjd=array(mjd),
        epochs=len(np.unique(mjd)),
        time=clock(t),
        output=array(fraction),
        extrema=[float(fraction.min()), float(fraction.max())],
        warnings=[[w.category.__module__, w.category.__name__, str(w.message)] for w in seen],
    )
    return dict(
        observations=result,
        routes=sorted([*k, v] for k, v in (calls or {}).items()),
        elapsed_ns=elapsed,
        cpu_ns=cpu,
        phase_ns=computed - ready,
        peak_kib=peak,
    )


def worker(path, tier, role):
    import astroplan
    import astropy
    import erfa
    import numpy as np
    import pyarrow
    from astroplan import moon
    from astropy.coordinates import solar_system
    from astropy.time import Time
    from astropy.utils import iers

    def bindings():
        return (
            moon.get_body,
            moon.get_sun,
            solar_system._get_apparent_body_position,
            erfa.epv00,
            erfa.moon98,
            erfa.pnm06a,
            erfa.c2i06a,
            Time._set_scale,
            Time.__sub__,
        )

    iers.conf.auto_download = False
    original = bindings()
    native = None
    if role in ("scope", "local"):
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "release build required")
        native = sha(_native.__file__)
    trial(path, 512, role)
    require(bindings() == original, "warmup leaked")
    row = trial(path, SIZES[tier][0], role)
    require(bindings() == original, "bindings changed")
    require((native is not None) == ("rastropy" in sys.modules), "reference contamination")
    row.update(
        tier=tier,
        arm=role,
        native=native,
        runtime=[
            sys.version.split()[0],
            platform.platform(),
            astropy.__version__,
            np.__version__,
            erfa.__version__,
            pyarrow.__version__,
            astroplan.__version__,
            sha(moon.__file__),
            sha(solar_system.__file__),
            sorted(os.sched_getaffinity(0)),
        ],
    )
    return row


def validate(row, observations, tier, arm):
    require((row["tier"], row["arm"]) == (tier, arm), "wrong worker")
    n, epochs = SIZES[tier]
    state = row["observations"]
    require(state["epochs"] == epochs and not state["warnings"], "dates or diagnostics")
    require(state["output"][:3] == ["ndarray", "<f8", [n]], "illumination array")
    require(state["mjd"][:3] == ["ndarray", "<f8", [n]], "date array")
    require(state["time"]["parts"][0][2] == [epochs if arm == "unique" else n], "clock length")
    require(0 <= state["extrema"][0] <= state["extrema"][1] <= 1, "range")
    require(
        all(
            type(row[k]) is int and row[k] > 0
            for k in ("elapsed_ns", "cpu_ns", "phase_ns", "peak_kib")
        ),
        "metrics",
    )
    require(row["elapsed_ns"] >= row["phase_ns"], "clock order")
    if arm in ("scope", "local"):
        route = "light time" if arm == "scope" else "geocentric"
        require(["coordinates.get_body", "rust", route, 1] in row["routes"], "body route")
        require(row["native"] and len(row["native"]) == 64, "native identity")
        if arm == "local":
            require(
                ["coordinates.get_sun", "rust", "distinct TDB dates", 1] in row["routes"],
                "solar route",
            )
    else:
        require(not row["routes"] and row["native"] is None, "control route")
    category = "unique" if arm == "unique" else "full"
    require(observations.setdefault(category, state) == state, "observations changed")
    if len(observations) == 2:
        a, b = observations["full"], observations["unique"]
        require(a["mjd"] == b["mjd"], "control dates")
        require(a["output"][-1] == b["output"][-1], "unique control values")


def metadata(path):
    def git(*args):
        return subprocess.check_output(["git", *args], text=True, cwd=ROOT).strip()

    require(not git("status", "--porcelain"), "time a clean revision")
    require(len(os.sched_getaffinity(0)) == 1, "select one CPU")
    require(all(os.environ.get(k) == "1" for k in THREADS), "single threads required")
    require(os.environ.get("PYTHONHASHSEED") == "0", "fix hash seed")
    require(sha(path) == DATA[WISE][0], "NEOWISE SHA-256")
    return dict(
        revision=git("rev-parse", "HEAD"),
        input=DATA[WISE][0],
        source=sha(__file__),
        lock=sha(STUDY / "consumer/uv.lock"),
        cpu=sorted(os.sched_getaffinity(0)),
        seed=SEED,
        rounds=ROUNDS,
    )


def run(path, out, tier, stop=None):
    env = metadata(path)
    out.mkdir(parents=True, exist_ok=True)
    schedule = jobs(tier)
    stop = len(schedule) if stop is None else stop
    require(1 <= stop <= len(schedule), "invalid stop")
    records = sorted(out.glob("*.json"))
    require(
        len(records) <= stop and not list(out.glob("*.pending")),
        "incomplete worker or invalid stop",
    )
    baseline = {}
    runtime = binary = None
    for i, (rnd, arm) in enumerate(schedule[:stop]):
        dest = out / f"{i + 1:03d}-{rnd:02d}-{arm}.json"
        if i < len(records):
            require(records[i] == dest, "worker order")
            record = json.loads(dest.read_bytes())
            require(record["environment"] == env, "build or environment changed")
            row = record["worker"]
            require(record["sha256"] == signature(row), "worker digest")
        else:
            print("start", tier, dest.name, flush=True)
            pending = dest.with_suffix(".pending")
            with pending.open("x") as stream:
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "benchmarks.lunar",
                        str(path),
                        "--tier",
                        tier,
                        "--worker",
                        arm,
                    ],
                    stdout=stream,
                    cwd=ROOT,
                    timeout=1800,
                    check=True,
                )
            row = json.loads(pending.read_bytes())
        validate(row, baseline, tier, arm)
        runtime = runtime or row["runtime"]
        binary = binary or row["native"]
        require(runtime == row["runtime"] and row["native"] in (None, binary), "runtime changed")
        if i >= len(records):
            require(metadata(path) == env, "end environment")
            with dest.open("x") as stream:
                json.dump(
                    dict(environment=env, worker=row, sha256=signature(row)),
                    stream,
                    indent=2,
                    allow_nan=False,
                )
                stream.write("\n")
            pending.unlink()
            print("accepted", tier, dest.name, round(row["elapsed_ns"] / 1e9, 5), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--tier", choices=SIZES, required=True)
    p.add_argument("--out", type=Path)
    p.add_argument("--stop", type=int)
    p.add_argument("--worker", choices=ARMS)
    args = p.parse_args()
    if args.worker:
        print(json.dumps(worker(args.input, args.tier, args.worker), allow_nan=False))
    else:
        if not args.out:
            p.error("--out required")
        run(args.input.resolve(), args.out, args.tier, args.stop)


if __name__ == "__main__":
    main()

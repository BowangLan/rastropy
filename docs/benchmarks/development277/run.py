"""Replay complete schedule and photon-window workloads in isolated Python processes."""

import argparse
import hashlib
import json
import os
import resource
import subprocess
import sys
import warnings
from contextlib import ExitStack, contextmanager, nullcontext
from pathlib import Path
from time import perf_counter_ns, process_time_ns

from benchmarks import observing, observing_schedule
from docs.benchmarks.development275.schedule import ENV, ROOT, host, orders, require, sha
from docs.benchmarks.development276.fetch import WEEK

HERE = Path(__file__).resolve().parent
OLD = ROOT / "docs/benchmarks/development271"
PREVIOUS = "a74da32919409cb62b3b523e3f2000a32ea3b6d3d90d445a8087822a3b1b8661"
ARMS = ("stock", "control", "previous", "current")
SCHEDULES = ("original", "adapted")
CASES = (*SCHEDULES, "medium", "large", "super")


def read(file):
    return json.loads(file.read_bytes())


def digest(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def plan(case):
    rounds = [] if case == "original" else orders(ARMS, 2)
    return [(i, arm) for i, row in enumerate([ARMS, *rounds]) for arm in row]


def scripts():
    return {
        name: sha(HERE / name)
        for name in ("run.py", "photons.py", "../development271/consumer/uv.lock")
    }


def source(case, folder):
    if case in SCHEDULES:
        return folder / observing_schedule.RST, observing_schedule.SOURCE[0]
    return folder / "fermi-w448.fits", WEEK[1]


def bindings():
    import erfa
    from astropy.time import Time, core, formats, utils

    return (
        *(getattr(erfa, k) for k in ("epv00", "pnm06a", "c2i06a", "moon98")),
        *(m.day_frac for m in (core, formats, utils)),
        Time.__add__,
        Time.__sub__,
        Time._set_scale,
        Time._get_time_fmt,
        Time.to_value,
        Time.light_travel_time,
        Time._call_erfa,
    )


def worker(case, number, folder):
    import astroplan
    import astropy
    import erfa
    import matplotlib
    import numpy as np
    from astropy.utils import data, iers
    from photons import SIZES, check, windows

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    rnd, arm = plan(case)[number]
    file, fingerprint = source(case, folder)
    with file.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == fingerprint, "source data")
    if case in SCHEDULES:
        iers.IERS_Auto.open()
    before = bindings()
    scopes = arm in ("previous", "current")
    native = adapter = None
    audit = nullcontext()
    if scopes:
        import rastropy
        from rastropy import _native
        from rastropy.time import _scales

        require(_native.build_info()["profile"] == "release", "release")
        native = sha(Path(_native.__file__))
        adapter = sha(Path(_scales.__file__))
        if rnd == 0:
            audit = rastropy.capture_dispatch()

    @contextmanager
    def scope():
        with ExitStack() as stack:
            if scopes:
                if case in SCHEDULES:
                    stack.enter_context(rastropy.accelerate_observing())
                stack.enter_context(rastropy.accelerate_time_scales())
            yield

    with audit as log:
        if case in SCHEDULES:
            elapsed, output = observing_schedule.replay(file, case == "adapted", scope)
            cpu = None
        else:
            n = SIZES[case]
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                started = process_time_ns()
                start = perf_counter_ns()
                with scope():
                    result = windows(file, n)
                elapsed = perf_counter_ns() - start
                cpu = process_time_ns() - started
                require(not caught, "unexpected photon warning")
            output = check(n, result)
    require(before == bindings() and ("rastropy" in sys.modules) == scopes, "scope restoration")
    return dict(
        case=case,
        number=number,
        arm=arm,
        round=rnd,
        elapsed_ns=elapsed,
        cpu_ns=cpu,
        source=fingerprint,
        code=scripts(),
        replay=observing.code(),
        native=native,
        adapter=adapter,
        output=output,
        host=host(),
        versions=[
            astropy.__version__,
            np.__version__,
            erfa.__version__,
            astroplan.__version__,
            matplotlib.__version__,
        ],
        calls=sorted([*k, v] for k, v in (log or {}).items()),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def validation(case, rows, *, complete=True):
    """Check the entire prefix, including all untimed dispatch gates."""
    from photons import SIZES

    jobs = plan(case)
    require(len(rows) == len(jobs) if complete else 0 < len(rows) <= len(jobs), "worker count")
    earlier = None
    pixels = {}
    if case in SCHEDULES:
        group = read(OLD / "measurements.json")["cases"][case]
        figs = [group["figures"][k] for k in group["samples"][0]["plots"]]
        earlier = observing.check_schedule(
            dict(group["output"], figures=figs), case == "adapted", pixels
        )
    first = None
    binaries = set()
    outputs = []
    for number, row in enumerate(rows):
        rnd, arm = jobs[number]
        require(
            [row[k] for k in ("case", "number", "round", "arm")] == [case, number, rnd, arm], "job"
        )
        require(row["elapsed_ns"] > 0 and row["peak_kib"] > 0, "clock or memory")
        require(row["host"] == rows[0]["host"] and row["host"]["environment"] == ENV, "host")
        require(len(row["host"]["cpus"]) == 1, "affinity")
        require(row["source"] == source(case, HERE)[1], "input")
        require(row["versions"] == ["7.2.4", "2.5.5", "2.0.1.5", "0.10.1", "3.10.9"], "libraries")
        require(row["code"] == scripts() and row["replay"] == observing.code(), "sources")
        calls = row["calls"]
        if arm in ("previous", "current"):
            adapter = PREVIOUS if arm == "previous" else sha(ROOT / "src/rastropy/time/_scales.py")
            require(row["adapter"] == adapter, "adapter")
            binaries.add(row["native"])
            require(observing.valid_hash(row["native"]) and len(binaries) == 1, "binary")
            if rnd == 0:
                require(any(x[1] == "rust" for x in calls), "missing dispatch")
                hits = sum(x[3] for x in calls if x[0:2] == ["time.utc_offset", "rust"])
                require((hits > 0) == (arm == "current"), "UTC dispatch")
                if arm == "current" and case not in SCHEDULES:
                    from photons import BLOCK

                    require(hits == 2 + 2 * ((SIZES[case] + BLOCK - 1) // BLOCK), "UTC calls")
        else:
            require(row["adapter"] is row["native"] is None and not calls, "stock")
        if rnd > 0:
            require(not calls, "timed instrumentation")
        out = row["output"]
        if case in SCHEDULES:
            out = observing.check_schedule(out, case == "adapted", pixels)
            require(out == earlier and row["cpu_ns"] is None, "prior schedule observations")
        else:
            n = SIZES[case]
            require(out["n"] == n and 0 < out["accepted"] < n and row["cpu_ns"] > 0, "events")
            for x, shape in zip(
                out["arrays"], [[n], [107], [107], [n, 3], [n, 3], [n]], strict=True
            ):
                require(x[1] == shape and observing.valid_hash(x[-1]), "product")
        if first is None:
            first = out
        require(first == out, f"observations changed in {case} {number}")
        outputs.append(digest(out))
    return outputs


def drive(args):
    output = args.output / args.case
    output.mkdir(exist_ok=True, parents=True)
    rows = []
    jobs = plan(args.case)
    if args.gate:
        jobs = jobs[:4]
    for number, (rnd, arm) in enumerate(jobs):
        dest = output / f"{number:02d}-{arm}.json"
        if dest.exists():
            row = read(dest)
            require(row["host"] == host(), "cannot combine runs")
        else:
            env = dict(os.environ, PYTHONPATH=str(ROOT))
            if arm in ("previous", "current"):
                folder = getattr(args, arm).resolve()
                env["PYTHONPATH"] = f"{folder}{os.pathsep}{ROOT}"
            cmd = [
                sys.executable,
                "-B",
                __file__,
                str(args.inputs),
                args.case,
                "--worker",
                str(number),
            ]
            print("start", args.case, number, arm, flush=True)
            proc = subprocess.run(cmd, capture_output=True, env=env)
            if proc.returncode or proc.stderr:
                sys.stderr.buffer.write(proc.stderr)
                raise RuntimeError(f"worker {number} stopped ({proc.returncode})")
            row = json.loads(proc.stdout)
            if arm in ("previous", "current"):
                (binary,) = (folder / "rastropy").glob("_native*.so")
                require(sha(binary) == row["native"], "worker extension")
        rows.append(row)
        validation(args.case, rows, complete=False)
        if not dest.exists():
            temp = dest.with_suffix(".partial")
            temp.write_text(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
            temp.replace(dest)
            print("accepted", args.case, rnd, arm, row["elapsed_ns"] / 1e9, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--current", type=Path)
    parser.add_argument("--worker", type=int)
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    if args.worker is not None:
        print(json.dumps(worker(args.case, args.worker, args.inputs), allow_nan=False))
    else:
        drive(args)

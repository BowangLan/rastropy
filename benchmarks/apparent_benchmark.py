"""Compare stock, scoped and import-only file-to-elongation workflows."""

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter_ns, process_time_ns

from benchmarks import gcrs_catalog as catalog
from benchmarks import index_order, observing, time_text
from benchmarks import observing_schedule as snapshot
from benchmarks.time_objects import require, sha

METRICS = ("total", "transform", "cpu")
ARMS = "ABCL"
SIZES = observing.SIZES


def code():
    return snapshot.digest([sha(__file__), catalog.fingerprint()])


def jobs(case):
    return [
        [case, turn, role]
        for turn, order in enumerate(("ACL", *index_order.ROUNDS), -1)
        for role in order
    ]


def trial(path, n, role):
    import numpy as np
    import pyarrow.parquet as pq

    if role == "L":
        from rastropy.coordinates import GCRS, SkyCoord, get_sun
        from rastropy.time import Time
    else:
        from astropy.coordinates import GCRS, SkyCoord, get_sun
        from astropy.time import Time

    observing_scope = scales = nullcontext
    if role == "C":
        from rastropy import accelerate_observing as observing_scope
        from rastropy import accelerate_time_scales as scales

    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        cpu = process_time_ns()
        start = perf_counter_ns()
        with observing_scope(), scales():
            with pq.ParquetFile(path) as data:
                batch = next(
                    data.iter_batches(batch_size=n, columns=["ra", "dec", "mjd"], use_threads=False)
                )
                cols = [batch.column(k).to_numpy() for k in ("ra", "dec", "mjd")]
            clock = Time(cols[2], format="mjd", scale="utc", precision=6)
            sky = SkyCoord(cols[0], cols[1], frame="icrs", unit="deg")
            sun = get_sun(clock)
            ready = perf_counter_ns()
            apparent = sky.transform_to(GCRS(obstime=clock))
            transformed = perf_counter_ns()
            separation = apparent.separation(sun)
        elapsed = perf_counter_ns() - start
        cpu = process_time_ns() - cpu
    require(len(clock) == n and np.isfinite(separation).all(), "invalid angles")
    tdb = clock.tdb
    values = [clock, tdb, sky, sun, sun.obstime, apparent, apparent.obstime]
    types = [f"{type(x).__module__}.{type(x).__qualname__}" for x in values]
    output = dict(
        rows=len(clock),
        epochs=int(np.unique(cols[2]).size),
        input=snapshot.encode(cols),
        catalog=snapshot.encode(sky),
        time=time_text.clock_state(clock),
        tdb=time_text.clock_state(tdb),
        sun=snapshot.encode(sun),
        apparent=snapshot.encode(apparent),
        obstimes=snapshot.encode([sun.obstime, apparent.obstime]),
        alias=[sun.obstime is clock, apparent.obstime is clock],
        separation=snapshot.array(separation),
        warnings=[[w.category.__name__, str(w.message)] for w in seen],
    )
    return dict(
        ns=dict(total=elapsed, transform=transformed - ready, cpu=cpu), types=types, output=output
    )


def worker(data, job):
    import astropy
    import erfa
    import numpy as np
    import pyarrow
    from astropy.coordinates import GCRS, ICRS, frame_transform_graph
    from astropy.time import Time
    from astropy.utils import iers

    def bindings():
        edge = frame_transform_graph._graph[ICRS][GCRS]
        return edge, edge.func, Time._set_scale, erfa.epv00, erfa.pnm06a, erfa.c2i06a

    case, turn, role = job
    cpu = os.sched_getaffinity(0)
    require(
        len(cpu) == 1 and all(os.environ.get(k) == v for k, v in observing.ENV.items()), "isolation"
    )
    path = data / observing.WISE
    digest = sha(path)
    require(digest == catalog.CELLS[0][2], "file")
    iers.conf.auto_download = False
    iers.IERS_Auto.open()
    before = bindings()
    native, capture = None, nullcontext
    if role in ("C", "L"):
        import rastropy as r
        from rastropy import _native

        native = sha(_native.__file__)
        if turn == -1:
            capture = r.capture_dispatch
    trial(path, 256, role)
    with capture() as counts:
        result = trial(path, SIZES[case], role)
    require(before == bindings(), "bindings")
    require(native or "rastropy" not in sys.modules, "stock imported Rastropy")
    return dict(
        job=job,
        input=digest,
        runner=code(),
        native=native,
        identity=[
            platform.python_version(),
            platform.machine(),
            platform.release(),
            next(iter(cpu)),
            astropy.__version__,
            erfa.__version__,
            np.__version__,
            pyarrow.__version__,
        ],
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        routes=sorted([*key, count] for key, count in (counts or {}).items()),
        **result,
    )


def validate(records, case, complete=True):
    plan = jobs(case)
    require(0 < len(records) <= len(plan) and (not complete or len(records) == len(plan)), "length")
    build = code()
    binaries = set()
    for row, job in zip(records, plan[: len(records)], strict=True):
        _, turn, role = job
        require(row["job"] == job and row["runner"] == build, "job or code")
        require(
            row["input"] == catalog.CELLS[0][2] and row["identity"] == records[0]["identity"],
            "input or runtime",
        )
        stock = role in ("A", "B")
        if stock:
            require(row["native"] is None, "stock")
        else:
            binaries.add(row["native"])
            require(len(binaries) == 1 and observing.valid_hash(row["native"]), "binary")
        routes = row["routes"]
        if not stock and turn == -1:
            required = [catalog.ROUTE, ["observing.epv00", "rust", "subset", 1]]
            required.append(catalog.SUN if role == "L" else ["observing.epv00", "rust", "reuse", 1])
            require(all(routes.count(k) == 1 for k in required), "missing acceleration")
            require(
                len(routes) == len({tuple(r[:3]) for r in routes})
                and all(type(r[3]) is int and r[3] > 0 for r in routes),
                "dispatch counts",
            )
        else:
            require(not routes, "instrumentation")
        times = row["ns"]
        require(
            set(times) == set(METRICS)
            and times["total"] > times["transform"]
            and all(type(v) is int and v > 0 for v in [*times.values(), row["peak_kib"]]),
            "metrics",
        )
        observing.check_catalog(row["output"], case)
        out = catalog.checked(row, role == "L")
        if turn == -1 and role == "A":
            reference = out
        require(
            reference == out,
            "parity failure in " + ", ".join(k for k in reference if out.get(k) != reference[k]),
        )


def summary(records, case):
    import numpy as np

    validate(records, case)
    roles = [[r for r in records if r["job"][1] >= 0 and r["job"][2] == role] for role in ARMS]
    idx, weights = index_order.bootstrap_plan(len(roles[0]))
    result = dict(
        case=case,
        rows=SIZES[case],
        epochs=records[0]["output"]["epochs"],
        identity=records[0]["identity"],
        native=records[1]["native"],
        workers=len(records),
        peak_kib=[max(r["peak_kib"] for r in role) for role in roles],
    )
    for metric in METRICS:
        ns = np.array([[r["ns"][metric] for r in role] for role in roles])
        med = np.median(ns, axis=1)
        boot = np.median(ns[:, idx], axis=2)
        ci = [index_order.interval(boot[0] / x, weights) for x in boot[1:]]
        stable = bool(ci[0][0] >= 0.95 and ci[0][1] <= 1.05)
        result[metric] = dict(
            median_ms=(med / 1e6).tolist(),
            control=float(med[0] / med[1]),
            control_ci=ci[0],
            stable=stable,
        )
        for i, role in enumerate(ARMS[2:], 2):
            result[metric][role] = dict(
                ratio=float(med[0] / med[i]),
                ratio_ci=ci[i - 1],
                clears_threshold=bool(metric == "total" and stable and ci[i - 1][0] >= 100),
            )
    return result


def run(data, path, case, cpu):
    require(cpu in os.sched_getaffinity(0), "CPU unavailable")
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with path.open("x") as stream:
        for job in jobs(case):
            proc = subprocess.run(
                [
                    "taskset",
                    "-c",
                    str(cpu),
                    sys.executable,
                    "-B",
                    "-m",
                    "benchmarks.apparent_benchmark",
                    "worker",
                    "--data",
                    str(data),
                    "--job",
                    json.dumps(job),
                ],
                env={**os.environ, **observing.ENV},
                check=True,
                timeout=900,
                text=True,
                stdout=subprocess.PIPE,
            )
            row = json.loads(proc.stdout)
            stream.write(json.dumps(row, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            rows.append(row)
            validate(rows, case, complete=False)
            print(*job, row["ns"]["total"] / 1e9, flush=True, file=sys.stderr)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "fetch", "audit", "worker"])
    parser.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    parser.add_argument("--output", type=Path, default=Path("benchmark-results/apparent"))
    parser.add_argument("--cases", choices=SIZES, nargs="+", default=list(SIZES))
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--job", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.mode == "fetch":
        catalog.source(args.data, 0)
    elif args.mode == "worker":
        print(json.dumps(worker(args.data, json.loads(args.job))))
    else:
        results = []
        for case in args.cases:
            path = args.output / f"{case}.jsonl"
            rows = (
                run(args.data, path, case, args.cpu)
                if args.mode == "run"
                else [json.loads(line) for line in path.read_text().splitlines()]
            )
            results.append(summary(rows, case))
        print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

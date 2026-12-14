"""Solar elongations from NEOWISE, solar positions at Fermi epochs, Astroplan schedules."""

import argparse
import json
import os
import platform
import re
import resource
import subprocess
import sys
import urllib.request
import warnings
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter_ns

from benchmarks import index_order, time_text
from benchmarks import observing_schedule as tutorial
from benchmarks import time_objects as clocks
from benchmarks.time_objects import DATA, FERMI, ROUNDS, THREADS, WISE, require, sha

FILES = {**DATA, tutorial.RST: tutorial.SOURCE}
SIZES = {"medium": 8192, "large": 65536, "super": 732246}
SURVEY_ORDERS = tuple(s.replace("L", "D") for s in index_order.ROUNDS)
CASES = {
    **dict.fromkeys(SIZES, WISE),
    "distinct": FERMI,
    "original": tutorial.RST,
    "adapted": tutorial.RST,
}
ENV = {
    **dict.fromkeys(THREADS, "1"),
    "PYTHONHASHSEED": "0",
    "TZ": "UTC",
    "SOURCE_DATE_EPOCH": "1483228800",
    "MPLBACKEND": "Agg",
}


def code():
    return tutorial.digest(
        [
            sha(f)
            for f in (
                __file__,
                tutorial.__file__,
                clocks.__file__,
                time_text.__file__,
                index_order.__file__,
            )
        ]
    )


def fetch(folder, cases):
    folder.mkdir(parents=True, exist_ok=True)
    for name in sorted({CASES[c] for c in cases}):
        fingerprint, url = FILES[name]
        dest = folder / name
        if not dest.exists():
            tmp = folder / (name + ".part")
            with urllib.request.urlopen(url, timeout=300) as stream, tmp.open("xb") as out:
                while chunk := stream.read(1 << 20):
                    out.write(chunk)
            require(sha(tmp) == fingerprint, "download")
            tmp.rename(dest)
        require(sha(dest) == fingerprint, name)


def elongations(path, n, scope=nullcontext, scales=nullcontext, direct=False):
    """Read a physical prefix of the catalog and retain all detections in file order."""
    import numpy as np
    import pyarrow.parquet as pq
    from astropy.coordinates import GCRS, SkyCoord, get_sun
    from astropy.time import Time

    # Both candidates use the same Time class and scale scope. The direct
    # version opens observing after get_sun so its import can run independently.
    early, late = scope, nullcontext
    if direct:
        from rastropy.coordinates import get_sun

        early, late = nullcontext, scope

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        start = perf_counter_ns()
        with early(), scales():
            with pq.ParquetFile(path) as data:
                batch = next(
                    data.iter_batches(batch_size=n, columns=["ra", "dec", "mjd"], use_threads=False)
                )
                cols = [batch.column(k).to_numpy() for k in ("ra", "dec", "mjd")]
            times = Time(cols[2], format="mjd", scale="utc", precision=6)
            catalog = SkyCoord(cols[0], cols[1], frame="icrs", unit="deg")
            ready = perf_counter_ns()
            sun = get_sun(times)
            positions = perf_counter_ns()
            with late():
                apparent = catalog.transform_to(GCRS(obstime=times))
                separation = apparent.separation(sun)
        end = perf_counter_ns()
    require(len(times) == n and np.isfinite(separation).all(), "missing or invalid angles")
    return (
        {"total": end - start, "get_sun": positions - ready},
        dict(
            rows=n,
            epochs=int(np.unique(cols[2]).size),
            input=tutorial.encode(cols),
            time=time_text.clock_state(times),
            tdb=time_text.clock_state(times.tdb),
            sun=tutorial.encode(sun),
            apparent=tutorial.encode(apparent),
            obstimes=tutorial.encode([sun.obstime, apparent.obstime]),
            separation=tutorial.array(separation),
            warnings=[[w.category.__name__, str(w.message)] for w in caught],
        ),
    )


def distinct(path, scope=nullcontext, scales=nullcontext):
    """Negative control for reuse. Only the get_sun call and scope costs are timed."""
    import numpy as np
    from astropy.coordinates import get_sun

    times = time_text.load_clock(path, "fermi", SIZES["medium"])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        start = perf_counter_ns()
        with scope(), scales():
            sun = get_sun(times)
        elapsed = perf_counter_ns() - start
    return (
        dict(total=elapsed),
        dict(
            rows=len(times),
            epochs=len(np.unique(np.stack((times.jd1, times.jd2), axis=1).view("u8"), axis=0)),
            time=time_text.clock_state(times),
            tdb=time_text.clock_state(times.tdb),
            sun=tutorial.encode(sun),
            warnings=[[w.category.__name__, str(w.message)] for w in caught],
        ),
    )


def worker(folder, job):
    import astropy
    import erfa
    import numpy as np
    from astropy.time import Time
    from astropy.utils import iers

    case, turn, role = job
    name = CASES[case]
    path = folder / name
    cpu = os.sched_getaffinity(0)
    require(len(cpu) == 1 and all(os.environ.get(k) == v for k, v in ENV.items()), "isolation")
    require(sha(path) == FILES[name][0], "file")
    identity = [
        platform.python_version(),
        platform.machine(),
        platform.release(),
        next(iter(cpu)),
        astropy.__version__,
        erfa.__version__,
        np.__version__,
    ]
    if name == tutorial.RST:
        import astroplan
        import matplotlib

        identity.extend([astroplan.__version__, matplotlib.__version__])
    elif name == WISE:
        import pyarrow

        identity.append(pyarrow.__version__)
    iers.conf.auto_download = False
    iers.IERS_Auto.open()

    def bindings():
        return erfa.epv00, erfa.pnm06a, erfa.c2i06a, Time._set_scale

    before = bindings()
    native = None
    scope = scales = capture = nullcontext
    if role in ("C", "D"):
        import rastropy as r
        from rastropy import _native

        native = sha(_native.__file__)
        scope, scales = r.accelerate_observing, r.accelerate_time_scales
        if turn == -1:
            capture = r.capture_dispatch

    # Warm imports, parser and scale machinery on separate small data. Each
    # time sample and cache is fresh. Tutorial replay includes first-use costs.
    if name == WISE:
        elongations(path, 256, scope, scales, role == "D")
    elif name == FERMI:
        from astropy.coordinates import get_sun

        with scope(), scales():
            get_sun(time_text.load_clock(path, "fermi", 128))

    with capture() as counts:
        if name == tutorial.RST:
            elapsed, out = tutorial.replay(path, case == "adapted", scope)
            times = {"total": elapsed}
        elif name == WISE:
            times, out = elongations(path, SIZES[case], scope, scales, role == "D")
        else:
            times, out = distinct(path, scope, scales)
    require(before == bindings(), "binding drift")
    require(role in ("C", "D") or "rastropy" not in sys.modules, "stock imported rastropy")
    return dict(
        identity=identity,
        runner=code(),
        native=native,
        input=FILES[name][0],
        output=out,
        ns=times,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        routes=sorted([*key, count] for key, count in (counts or {}).items()),
    )


def jobs(case):
    # The two tutorial variants are parity checks, never timing claims.
    orders = ("ABC",) if CASES[case] == tutorial.RST else ("AC", *ROUNDS)
    if case in SIZES:
        orders = ("ACD", *SURVEY_ORDERS)
    return [[case, turn, role] for turn, order in enumerate(orders, -1) for role in order]


def valid_hash(x):
    return isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x)


def check_schedule(out, adapted, pixels):
    require(out["steps"] == (84 if adapted else 45), "step count")
    failure = None if adapted else [322, "NameError", "name 'prior_schedule' is not defined"]
    require(out["failure"] == failure, "unexpected failure")
    n = 10 if adapted else 3
    require(
        len(out["tables"]) == len(out["schedules"]) == n
        and all(valid_hash(s[-1]) for s in out["schedules"])
        and all(map(valid_hash, out["tables"])),
        "schedules",
    )
    require(
        [v[0] for v in out["caches"]] == ([425, 6, 17, 6, 36, 36] if adapted else [413, 6])
        and all(valid_hash(s[-1]) for s in out["caches"]),
        "observer caches",
    )
    for name, total in zip(
        ("constraints", "scores", "displays", "warnings"),
        (1808, 9, 15, 272) if adapted else (1755, 2, 7, 68),
        strict=True,
    ):
        require(out[name][0] == total and valid_hash(out[name][1]), name)
    figures = out["figures"]
    require(len(figures) == (8 if adapted else 2), "figure count")
    curves = []
    for i, (order, raster, data) in enumerate(figures):
        require(
            valid_hash(data) and valid_hash(raster) and {"Deneb", "M13"}.issubset(order), "figure"
        )
        require(
            pixels.setdefault((i, tuple(order)), raster) == raster, "same order, different pixels"
        )
        curves.append([sorted(order), data])
    return {**out, "figures": curves}


def check_catalog(out, case):
    n, epochs = {
        "medium": (8192, 32),
        "large": (65536, 101),
        "super": (732246, 309),
        "distinct": (8192, 8192),
    }[case]
    require(
        (out["rows"], out["epochs"]) == (n, epochs) and not out["warnings"],
        "survey size or warning",
    )
    for name, scale in [("time", "utc"), ("tdb", "tdb")]:
        t = out[name]
        require(
            t["state"][0] == scale
            and len(t["jd"]) == 2
            and all(valid_hash(row[0]) and row[2] == [n] for row in t["jd"]),
            "time state",
        )
    for name in ["sun"] if case == "distinct" else ["sun", "apparent"]:
        frame, kind, components = out[name]
        require(
            frame == "gcrs"
            and kind in ("SphericalRepresentation", "UnitSphericalRepresentation")
            and [k for k, _ in components]
            == (["lon", "lat", "distance"] if name == "sun" else ["lon", "lat"])
            and all(row[3] == [n] and valid_hash(row[-1]) for _, row in components),
            "frame",
        )
    if case != "distinct":
        require(
            len(out["obstimes"]) == 2
            and out["obstimes"][0] == out["obstimes"][1]
            and out["separation"][1] == "deg"
            and out["separation"][3] == [n]
            and valid_hash(out["separation"][-1])
            and len(out["input"]) == 3
            and all(row[3] == [n] and valid_hash(row[-1]) for row in out["input"]),
            "separation",
        )
    return out


def validate(records, case, complete=True):
    plan = jobs(case)
    require(
        0 < len(records) <= len(plan) and (not complete or len(records) == len(plan)),
        "record count",
    )
    runner = code()
    pixels = {}
    native = set()
    first = None
    for row, job in zip(records, plan[: len(records)], strict=True):
        _, turn, role = job
        require(row["job"] == job and row["runner"] == runner, "job or source")
        require(
            row["input"] == FILES[CASES[case]][0] and row["identity"] == records[0]["identity"],
            "input or runtime",
        )
        if role in ("C", "D"):
            native.add(row["native"])
            require(valid_hash(row["native"]) and len(native) == 1, "native")
        else:
            require(row["native"] is None, "stock")
        routes = row["routes"]
        if role in ("C", "D") and turn == -1:
            calls = {tuple(route[:3]): route[3] for route in routes}
            require(
                len(routes) == len(calls)
                and all(type(count) is int and count > 0 for count in calls.values()),
                "route counts",
            )
            if case == "distinct":
                require(
                    calls.get(("observing.epv00", "astropy", "cold")) == 1
                    and not any(k[0].startswith("observing.") and k[1] == "rust" for k in calls),
                    "unique dates",
                )
            elif role == "D":
                require(
                    calls.get(("coordinates.get_sun", "rust", "distinct TDB dates")) == 1
                    and calls.get(("observing.epv00", "rust", "subset")) == 1,
                    "direct dispatch",
                )
            else:
                for fn in ["epv00"] if case in SIZES else ["epv00", "pnm06a"]:
                    for why in ("subset", "reuse"):
                        require(("observing." + fn, "rust", why) in calls, "missing dispatch")
        else:
            require(routes == [], "timing instrumentation")
        ns = row["ns"]
        require(
            set(ns) == ({"total", "get_sun"} if case in SIZES else {"total"})
            and all(type(v) is int and v > 0 for v in [*ns.values(), row["peak_kib"]])
            and ns.get("get_sun", 0) < ns["total"],
            "measurements",
        )
        out = row["output"]
        current = (
            check_schedule(out, case == "adapted", pixels)
            if CASES[case] == tutorial.RST
            else check_catalog(out, case)
        )
        if first is None:
            first = current
        require(
            first == current,
            "parity failure in " + ", ".join(k for k in first if current.get(k) != first[k]),
        )


def summary(records, case):
    import numpy as np

    validate(records, case)
    if CASES[case] == tutorial.RST:
        out = records[0]["output"]
        a, b, c = [r["output"]["figures"] for r in records]
        return dict(
            case=case,
            steps=out["steps"],
            schedules=len(out["schedules"]),
            constraints=out["constraints"][0],
            scores=out["scores"][0],
            cache_entries=sum(x[0] for x in out["caches"]),
            figures=len(a),
            identical_ab=sum(x == y for x, y in zip(a, b, strict=True)),
            identical_ac=sum(x == y for x, y in zip(a, c, strict=True)),
            identical_candidate_to_either=sum(z in (x, y) for x, y, z in zip(a, b, c, strict=True)),
            failure=out["failure"],
            curves_match=True,
        )
    letters = "ABCD" if case in SIZES else "ABC"
    roles = [
        [row for row in records if row["job"][1] >= 0 and row["job"][2] == role] for role in letters
    ]
    idx, weights = index_order.bootstrap_plan(len(roles[0]))
    result = dict(
        case=case,
        rows=records[0]["output"]["rows"],
        epochs=records[0]["output"]["epochs"],
        peak_kib=[max(r["peak_kib"] for r in role) for role in roles],
    )
    for metric in records[0]["ns"]:
        data = np.array([[row["ns"][metric] for row in role] for role in roles])
        med = np.median(data, axis=1)
        boot = np.median(data[:, idx], axis=2)
        bounds = [index_order.interval(boot[0] / x, weights) for x in boot[1:]]
        stable = bool(bounds[0][0] >= 0.95 and bounds[0][1] <= 1.05)
        result[metric] = dict(
            median_ms=(med / 1e6).tolist(),
            control=float(med[0] / med[1]),
            control_ci=bounds[0],
            stable=stable,
        )
        for i, role in enumerate(letters[2:], 2):
            result[metric][role] = dict(
                ratio=float(med[0] / med[i]),
                ratio_ci=bounds[i - 1],
                clears_threshold=bool(stable and bounds[i - 1][0] >= 100),
            )
    return result


def run(folder, output, case, cpu):
    require(cpu in os.sched_getaffinity(0), "CPU unavailable")
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with output.open("x") as stream:
        for job in jobs(case):
            result = subprocess.run(
                [
                    "taskset",
                    "-c",
                    str(cpu),
                    sys.executable,
                    "-B",
                    "-m",
                    "benchmarks.observing",
                    "worker",
                    "--data",
                    str(folder),
                    "--job",
                    json.dumps(job),
                ],
                check=True,
                env={**os.environ, **ENV},
                text=True,
                stdout=subprocess.PIPE,
                timeout=600,
            )
            row = dict(job=job, **json.loads(result.stdout))
            stream.write(json.dumps(row, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            rows.append(row)
            validate(rows, case, complete=False)
            print(*job, row["ns"]["total"] / 1e9, flush=True, file=sys.stderr)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["fetch", "run", "audit", "worker"])
    parser.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    parser.add_argument("--output", type=Path, default=Path("benchmark-results/observing"))
    parser.add_argument("--cases", choices=CASES, nargs="+", default=["medium"])
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--job", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.mode == "fetch":
        fetch(args.data, args.cases)
    elif args.mode == "worker":
        print(json.dumps(worker(args.data, json.loads(args.job))))
    else:
        results = []
        for case in args.cases:
            path = args.output / (case + ".jsonl")
            if args.mode == "run":
                rows = run(args.data, path, case, args.cpu)
            else:
                rows = [json.loads(s) for s in path.read_text().splitlines()]
            results.append(summary(rows, case))
        print(json.dumps(results, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

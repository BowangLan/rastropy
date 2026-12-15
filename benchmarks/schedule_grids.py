"""Compare Astroplan schedules and catalog observation windows in isolated processes."""

import argparse
import hashlib
import json
import os
import platform
import random
import resource
import subprocess
import sys
import warnings
from collections import Counter
from contextlib import nullcontext
from itertools import pairwise, permutations
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from . import observing as checks
from . import observing_schedule as guide
from .gaussian import SDSS_SHA, _positions
from .time_objects import require, sha

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "docs/benchmarks/development271"
SEED = 20261217
SIZES = {"medium": 64, "large": 256, "super": 1024}
CASES = ("original", "adapted", *SIZES)
CATALOG = "sdss-dr7qso.dat.gz"
PREVIOUS = "fbafbc590fcb2560969334456cbba74c45f929b4135b5fe92a3a6bdc00356502"
SCOPES = ("previous", "scope")


def signature(obj):
    raw = json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def arms(case):
    result = ["stock", "control", *SCOPES]
    if case in SIZES:
        result.append("batched")
    return result


def schedule(case):
    names = arms(case)
    n = len(names)
    base = [0, 1, 3, 2] if n == 4 else [0, 1, 4, 2, 3]
    rows = [[names[(i + shift) % n] for i in base] for shift in range(n)]
    rows.extend([row[::-1] for row in rows])
    random.Random(SEED + CASES.index(case)).shuffle(rows)
    for col in zip(*rows, strict=True):
        require(Counter(col) == Counter(names * 2), "slot balance")
    edges = Counter(p for row in rows for p in pairwise(row))
    require(edges == Counter({p: 2 for p in permutations(names, 2)}), "carryover balance")
    jobs = [(0, name) for name in names]
    if case != "original":
        jobs.extend((i, name) for i, row in enumerate(rows, 1) for name in row)
    return jobs


def catalog(path, n, scope, batched):
    import numpy as np
    from astroplan import Observer
    from astropy import units as u
    from astropy.coordinates import EarthLocation, SkyCoord
    from astropy.time import Time

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        start = perf_counter_ns()
        with scope():
            ra, dec = _positions(path, n, 0)
            coords = SkyCoord(ra, dec, unit="deg", frame="icrs")
            site = EarthLocation.from_geodetic(
                guide.APO["longitude"], guide.APO["latitude"], guide.APO["elevation"]
            )
            observer = Observer(location=site)
            times = Time("2016-07-06T19:00", scale="utc") + np.arange(4320) * 20 * u.s
            offsets = np.array([-300, 0, 300]) * u.s
            altitude = np.empty((n, 4320))
            azimuth = np.empty_like(altitude)
            center = np.empty(n, dtype=np.intp)
            alt = np.empty((n, 3))
            az = np.empty_like(alt)
            for i in range(0, n, 128 if batched else 32):
                group = slice(i, i + (128 if batched else 32))
                targets = coords[group]
                track = observer.altaz(times, targets, grid_times_targets=True)
                altitude[group] = track.alt.deg
                azimuth[group] = track.az.deg
                # A ten-minute window within 02:00–08:00 UTC. Include both endpoints.
                center[group] = 1275 + np.argmax(altitude[group, 1275:2326], axis=1)
                when = times[center[group, None]] + offsets
                exposure = observer.altaz(when, targets[:, None])
                alt[group] = exposure.alt.deg
                az[group] = exposure.az.deg
                del track, exposure
            usable = (alt >= 30).all(axis=1)
        elapsed = perf_counter_ns() - start
    require(np.isfinite(altitude).all() and np.isfinite(azimuth).all(), "nonfinite track")
    require(np.all((center >= 1275) & (center <= 2325)), "midpoint")
    require(np.isfinite(alt).all() and np.isfinite(az).all(), "nonfinite window")
    output = {
        key: guide.array(a)
        for key, a in [
            ("ra", ra),
            ("dec", dec),
            ("altitude", altitude),
            ("azimuth", azimuth),
            ("center", center),
            ("alt", alt),
            ("az", az),
            ("usable", usable),
        ]
    }
    output["accepted"] = int(usable.sum())
    output["time"] = guide.encode(times)
    output["warnings"] = [[w.category.__name__, str(w.message)] for w in caught]
    return elapsed, output


def trace_evaluations(stats):
    """Count ERFA rows at the gate only, including the retained warm probes."""
    from rastropy import _observing

    original = _observing._evaluate

    def traced(name, fn, a, b, cache, **kwargs):
        row = stats.setdefault(name, dict(calls=0, requested=0, evaluated=0))
        row["calls"] += 1
        row["requested"] += a.size

        def evaluate(d, p):
            row["evaluated"] += d.size
            return fn(d, p)

        return original(name, evaluate, a, b, cache, **kwargs)

    return patch.object(_observing, "_evaluate", traced)


def worker(data, case, rnd, arm):
    import astroplan
    import astropy
    import erfa
    import matplotlib
    import numpy as np
    from astropy.utils import iers

    require(all(os.environ.get(k) == v for k, v in checks.ENV.items()), "environment")
    require(len(os.sched_getaffinity(0)) == 1, "CPU affinity")
    source = data / (CATALOG if case in SIZES else guide.RST)
    expected = SDSS_SHA if case in SIZES else guide.SOURCE[0]
    require(sha(source) == expected, "input SHA-256")
    iers.conf.auto_download = False
    iers.IERS_Auto.open()
    before = (erfa.epv00, erfa.pnm06a, erfa.c2i06a, erfa.moon98)
    scope = capture = nullcontext
    stats = {}
    trace = nullcontext()
    native = adapter = None
    if arm in SCOPES:
        import rastropy
        from rastropy import _native, _observing

        require(_native.build_info()["profile"] == "release", "build profile")
        native, adapter = sha(_native.__file__), sha(_observing.__file__)
        require(
            adapter
            == (PREVIOUS if arm == "previous" else sha(ROOT / "src/rastropy/_observing.py")),
            "adapter",
        )
        scope = rastropy.accelerate_observing
        if rnd == 0:
            capture = rastropy.capture_dispatch
            trace = trace_evaluations(stats)
    with trace, capture() as calls:
        if case in SIZES:
            elapsed, out = catalog(source, SIZES[case], scope, arm == "batched")
        else:
            elapsed, out = guide.replay(source, case == "adapted", scope)
    require((erfa.epv00, erfa.pnm06a, erfa.c2i06a, erfa.moon98) == before, "binding leaks")
    require(("rastropy" in sys.modules) == (arm in SCOPES), "unexpected import")
    return dict(
        job=[case, rnd, arm],
        output=out,
        elapsed_ns=elapsed,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        native=native,
        adapter=adapter,
        trace=stats,
        routes=sorted([*k, v] for k, v in (calls or {}).items()),
        runtime=[
            platform.python_version(),
            platform.platform(),
            astropy.__version__,
            astroplan.__version__,
            erfa.__version__,
            np.__version__,
            matplotlib.__version__,
            sorted(os.sched_getaffinity(0)),
        ],
        input=expected,
        source=sha(__file__),
        replay=checks.code(),
        lock=sha(STUDY / "consumer/uv.lock"),
    )


def validate(rows, case, complete=True):
    jobs = schedule(case)
    require(0 < len(rows) <= len(jobs) and (not complete or len(rows) == len(jobs)), "worker count")
    pixels, builds = {}, {}
    reference = None
    for i, row in enumerate(rows):
        rnd, arm = jobs[i]
        require(row["job"] == [case, rnd, arm], "job order")
        for k in ("elapsed_ns", "peak_kib"):
            require(type(row[k]) is int and row[k] > 0, k)
        for k in ("source", "lock", "replay", "runtime", "input"):
            require(row[k] == rows[0][k], k)
        require(row["input"] == (SDSS_SHA if case in SIZES else guide.SOURCE[0]), "data")
        if arm in SCOPES:
            require(checks.valid_hash(row["native"]) and checks.valid_hash(row["adapter"]), "build")
            require((row["adapter"] == PREVIOUS) == (arm == "previous"), "implementation")
            pair = row["native"], row["adapter"]
            require(builds.setdefault(arm, pair) == pair, "binary changed")
        else:
            require(row["native"] is row["adapter"] is None, "stock")
        if rnd == 0 and arm in SCOPES:
            for name in ("epv00", "pnm06a"):
                trace = row["trace"][name]
                routes = [r for r in row["routes"] if r[0] == "observing." + name]
                require(sum(r[-1] for r in routes) == trace["calls"] > 0, "calls")
                require(0 < trace["evaluated"] <= trace["requested"], "rows")
                if arm == "scope":
                    require(any(r[1:3] == ["rust", "reuse"] for r in routes), "grid reuse")
        else:
            require(row["trace"] == {} and row["routes"] == [], "instrumentation")
        out = row["output"]
        if case in SIZES:
            n = SIZES[case]
            require(out["warnings"] == [] and 0 <= out["accepted"] <= n, "catalog")
            for k in ("altitude", "azimuth", "alt", "az", "ra", "dec", "center", "usable"):
                shape = (
                    [n, 4320]
                    if k in ("altitude", "azimuth")
                    else [n, 3]
                    if k in ("alt", "az")
                    else [n]
                )
                require(out[k][3] == shape and checks.valid_hash(out[k][-1]), "layout")
        else:
            out = checks.check_schedule(out, case == "adapted", pixels)
        if reference is None:
            reference = out
        require(out == reference, "parity failure for " + str(row["job"]))


def run(args):
    case = args.case
    folder = args.output / case
    folder.mkdir(parents=True, exist_ok=True)
    jobs = schedule(case)
    stop = len(jobs) if args.stop is None else args.stop
    files = sorted(folder.glob("*.json"))
    require(len(files) <= stop <= len(jobs) and stop > 0, "stop or record count")
    require(not list(folder.glob("*.pending")), "incomplete worker")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    lock = sha(STUDY / "consumer/uv.lock")
    source = sha(__file__)
    replay = checks.code()
    require(
        not subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT),
        "clean checkout required",
    )
    rows = []
    for i, (rnd, arm) in enumerate(jobs[:stop]):
        dest = folder / f"{i + 1:03d}-{rnd:02d}-{arm}.json"
        if i < len(files):
            require(files[i] == dest, "existing order")
            record = json.loads(dest.read_bytes())
            row = record["worker"]
            require(
                record["revision"] == revision and record["sha256"] == signature(row),
                "existing digest",
            )
        else:
            print("starting", case, i + 1, rnd, arm, flush=True)
            path = [str(ROOT)]
            if arm in SCOPES:
                library = args.previous if arm == "previous" else args.current
                path.insert(0, str(library.resolve()))
            env = dict(os.environ, **checks.ENV, PYTHONPATH=os.pathsep.join(path))
            cmd = [
                sys.executable,
                "-B",
                "-m",
                "benchmarks.schedule_grids",
                str(args.data),
                "--case",
                case,
                "--worker",
                arm,
                "--round",
                str(rnd),
            ]
            pending = dest.with_suffix(".pending")
            with pending.open("x") as f:
                subprocess.run(cmd, check=True, stdout=f, env=env, cwd=ROOT, timeout=900)
            row = json.loads(pending.read_bytes())
        require(
            (row["source"], row["lock"], row["replay"]) == (source, lock, replay), "worker changed"
        )
        require(row["runtime"][-1] == sorted(os.sched_getaffinity(0)), "worker CPU")
        if arm in SCOPES:
            package = (args.previous if arm == "previous" else args.current) / "rastropy"
            (binary,) = package.glob("_native*.so")
            require(
                sha(binary) == row["native"] and sha(package / "_observing.py") == row["adapter"],
                "wrong build",
            )
        require(
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
            == revision,
            "revision changed",
        )
        rows.append(row)
        validate(rows, case, complete=False)
        if i >= len(files):
            with dest.open("x") as f:
                json.dump(
                    dict(revision=revision, worker=row, sha256=signature(row)), f, allow_nan=False
                )
                f.write("\n")
            pending.unlink()
            print("accepted", case, i + 1, arm, round(row["elapsed_ns"] / 1e9, 4), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("--case", choices=CASES, required=True)
    p.add_argument("--output", type=Path)
    p.add_argument("--previous", type=Path)
    p.add_argument("--current", type=Path)
    p.add_argument("--stop", type=int)
    p.add_argument("--worker")
    p.add_argument("--round", type=int, default=0)
    args = p.parse_args()
    if args.worker:
        if args.worker not in arms(args.case):
            p.error("unknown arm")
        print(json.dumps(worker(args.data, args.case, args.round, args.worker), allow_nan=False))
    else:
        if not (args.output and args.previous and args.current):
            p.error("supply --output, --previous and --current")
        args.data = args.data.resolve()
        run(args)


if __name__ == "__main__":
    main()

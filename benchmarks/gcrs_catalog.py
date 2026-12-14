"""Verify import-only solar elongations against fresh Astropy on six NEOWISE sky cells."""

import argparse
import json
import os
import platform
import subprocess
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

from benchmarks import observing as obs
from benchmarks import observing_schedule as snapshot
from benchmarks import time_text
from benchmarks.time_objects import require, sha

CELLS = (
    (732246, 309, obs.DATA[obs.WISE][0]),
    (742254, 311, "43df54dd7fc125f4f480fb55ac9325f9a7a7838590cfd05942b5049a198d79af"),
    (727762, 309, "3251770a2f7e04276fa5306185979d25a6c29a889400b177b8dadc3962b175b7"),
    (795171, 309, "d74a5936de3a30d80fc71a3dff4a6f7589a377fd650ea18d36b23c6b698aa49d"),
    (759256, 321, "4ee1b2c26a6882c1c7d5611eee1d55770bcef23d40c3754dec695c6a4dc56109"),
    (742205, 355, "bcdf2dcebcd03255a1aa6e7ebbabc42010837cf2580824f12b7456a4ba1b9b89"),
)
FILES = {
    f"neowise-y1-k5-{i}.parquet": (
        digest,
        obs.DATA[obs.WISE][1].replace("healpix_k5=0/", f"healpix_k5={i}/"),
    )
    for i, (_, _, digest) in enumerate(CELLS)
}
JOBS = [[i, arm] for i in range(len(CELLS)) for arm in ("stock", "local")]
ROUTE = ["coordinates.icrs_to_gcrs", "rust", "exposures", 1]
SUN = ["coordinates.get_sun", "rust", "distinct TDB dates", 1]


def fingerprint():
    return snapshot.digest([sha(__file__), obs.code()])


def source(data, cell):
    name = tuple(FILES)[cell]
    digest, url = FILES[name]
    path = data / name
    if not path.exists():
        import shutil
        import tempfile
        import urllib.request

        data.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=data) as scratch:
            tmp = Path(scratch) / name
            with urllib.request.urlopen(url, timeout=300) as remote, tmp.open("xb") as out:
                shutil.copyfileobj(remote, out)
            require(sha(tmp) == digest, name)
            tmp.rename(path)
    require(sha(path) == digest, name)
    return path


def classes(local):
    time = "rastropy.time.Time" if local else "astropy.time.core.Time"
    sky = (
        "rastropy.coordinates.SkyCoord" if local else "astropy.coordinates.sky_coordinate.SkyCoord"
    )
    return [time, time, sky, "astropy.coordinates.sky_coordinate.SkyCoord", time, sky, time]


def calculate(path, local):
    import numpy as np
    import pyarrow.parquet as pq

    if local:
        from rastropy.coordinates import GCRS, SkyCoord, get_sun
        from rastropy.time import Time
    else:
        from astropy.coordinates import GCRS, SkyCoord, get_sun
        from astropy.time import Time

    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        with pq.ParquetFile(path) as data:
            table = data.read(columns=["ra", "dec", "mjd"], use_threads=False)
            cols = [table[k].to_numpy() for k in table.column_names]
        clock = Time(cols[2], format="mjd", scale="utc", precision=6)
        catalog = SkyCoord(cols[0], cols[1], frame="icrs", unit="deg")
        sun = get_sun(clock)
        directions = catalog.transform_to(GCRS(obstime=clock))
        angles = directions.separation(sun)
    require(np.isfinite(angles).all() and len(angles) == len(table), "invalid elongations")
    tdb = clock.tdb
    values = [clock, tdb, catalog, sun, sun.obstime, directions, directions.obstime]
    types = [f"{type(x).__module__}.{type(x).__qualname__}" for x in values]
    state = dict(
        rows=len(clock),
        epochs=int(np.unique(cols[2]).size),
        input=snapshot.encode(cols),
        catalog=snapshot.encode(catalog),
        time=time_text.clock_state(clock),
        tdb=time_text.clock_state(tdb),
        sun=snapshot.encode(sun),
        apparent=snapshot.encode(directions),
        obstimes=snapshot.encode([sun.obstime, directions.obstime]),
        alias=[sun.obstime is clock, directions.obstime is clock],
        separation=snapshot.array(angles),
        warnings=[[w.category.__name__, str(w.message)] for w in seen],
    )
    return types, state


def worker(folder, job):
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

    cell, arm = job
    cpu = os.sched_getaffinity(0)
    require(len(cpu) == 1 and all(os.environ.get(k) == v for k, v in obs.ENV.items()), "isolation")
    path = source(folder, cell)
    iers.conf.auto_download = False
    iers.IERS_Auto.open()
    before = bindings()
    local = arm == "local"
    capture, binary = nullcontext, None
    if local:
        import rastropy as r
        from rastropy import _native

        capture, binary = r.capture_dispatch, sha(_native.__file__)
    with capture() as counts:
        types, result = calculate(path, local)
    require(before == bindings(), "changed binding")
    require(local or "rastropy" not in sys.modules, "stock imported candidate")
    return dict(
        job=job,
        runner=fingerprint(),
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
        native=binary,
        input=CELLS[cell][2],
        types=types,
        output=result,
        routes=sorted([*key, count] for key, count in (counts or {}).items()),
    )


def checked(row, local):
    """Compare scientific state after checking the distinct public classes explicitly."""
    require(row["types"] == classes(local), "class identities")
    result = dict(row["output"])
    n = result["rows"]
    for k, scale in (("time", "utc"), ("tdb", "tdb")):
        state = dict(result[k])
        cls = state.pop("class")
        require(cls == [row["types"][0].rsplit(".", 1)[0], "Time", "TimeMJD"], "time class")
        require(
            state["state"][:3] == [scale, "mjd", 6]
            and len(state["jd"]) == 2
            and all(x[2] == [n] and obs.valid_hash(x[0]) for x in state["jd"]),
            "clock",
        )
        result[k] = state
    require(result["alias"] == [True, False] and len(result["input"]) == 3, "input state")
    require(
        len(result["obstimes"]) == 2 and result["obstimes"][0] == result["obstimes"][1], "times"
    )
    arrays = [*result["input"], result["separation"], *result["obstimes"][0][3:]]
    for k, frame in (("catalog", "icrs"), ("apparent", "gcrs"), ("sun", "gcrs")):
        name, rep, fields = result[k]
        expected = ["lon", "lat", "distance"] if k == "sun" else ["lon", "lat"]
        require(
            name == frame
            and rep == ("SphericalRepresentation" if k == "sun" else "UnitSphericalRepresentation")
            and [key for key, _ in fields] == expected,
            "coordinate frame",
        )
        arrays.extend(v for _, v in fields)
    require(all(a[2:4] == ["<f8", [n]] and obs.valid_hash(a[-1]) for a in arrays), "arrays")
    return result


def audit(rows, complete=True):
    require(0 < len(rows) <= len(JOBS) and (not complete or len(rows) == len(JOBS)), "job count")
    runner = fingerprint()
    binaries = set()
    for row, job in zip(rows, JOBS[: len(rows)], strict=True):
        cell, arm = job
        n, epochs, digest = CELLS[cell]
        require(row["job"] == job and row["runner"] == runner, "source or job")
        require(row["input"] == digest and row["identity"] == rows[0]["identity"], "file or build")
        out = checked(row, arm == "local")
        require((out["rows"], out["epochs"]) == (n, epochs) and not out["warnings"], "sample")
        require(
            out["separation"][1:4] == ["deg", "<f8", [n]] and obs.valid_hash(out["separation"][-1]),
            "angles",
        )
        if arm == "stock":
            require(row["native"] is None and row["routes"] == [], "stock dispatch")
            ref = out
        else:
            binaries.add(row["native"])
            require(len(binaries) == 1 and obs.valid_hash(row["native"]), "native")
            require(all(row["routes"].count(k) == 1 for k in (ROUTE, SUN)), "Rust dispatch")
            require(
                ref == out, "parity failure in " + ", ".join(k for k in ref if out.get(k) != ref[k])
            )


def run(data, output, cpu):
    require(cpu in os.sched_getaffinity(0), "CPU unavailable")
    rows = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        for job in JOBS:
            result = subprocess.run(
                [
                    "taskset",
                    "-c",
                    str(cpu),
                    sys.executable,
                    "-B",
                    "-m",
                    "benchmarks.gcrs_catalog",
                    "worker",
                    "--data",
                    str(data),
                    "--job",
                    json.dumps(job),
                ],
                check=True,
                env={**os.environ, **obs.ENV},
                text=True,
                stdout=subprocess.PIPE,
                timeout=900,
            )
            row = json.loads(result.stdout)
            stream.write(json.dumps(row, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            rows.append(row)
            audit(rows, complete=False)
            print(*job, "verified", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "fetch", "audit", "worker"])
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    parser.add_argument("--output", type=Path, default=Path("benchmark-results/apparent.jsonl"))
    parser.add_argument("--job", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.mode == "worker":
        print(json.dumps(worker(args.data, json.loads(args.job))))
        return
    if args.mode == "fetch":
        for cell in range(len(CELLS)):
            print(source(args.data, cell))
        return
    rows = (
        run(args.data, args.output, args.cpu)
        if args.mode == "run"
        else [json.loads(line) for line in args.output.read_text().splitlines()]
    )
    audit(rows)
    print(sum(n for n, _, _ in CELLS), "directions checked")


if __name__ == "__main__":
    main()

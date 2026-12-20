"""One pinned CPU and four interleaved processes for DR24 cone searches."""

import gc
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pyarrow as pa
from astropy import units as u
from astropy.coordinates import ICRS, Angle, Latitude, Longitude, SkyCoord, sky_coordinate
from astropy.coordinates.angles import core
from astropy.table import QTable, table
from astropy.units import quantity

from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development361.reference import reference, values
from docs.benchmarks.development361.study import (
    ARMS,
    BLOCKS,
    CASES,
    FILE,
    HERE,
    SELECTED,
    SHA,
    SIZES,
    SOURCES,
    expected,
)
from examples.ztf_angle_lists import cone_search, positions

CACHE = Angle._convert_unit_to_angle_unit
CLOCK = time.perf_counter_ns
CPU = time.process_time_ns


def accesses():
    info = CACHE.cache_info()
    return info.hits + info.misses


def table_state(t):
    require(type(t) is QTable and not t.masked and t.meta == {} and t.primary_key is None, "table")
    require(all(c.info.parent_table is t for c in t.columns.values()), "parent")
    return dict(
        names=t.colnames,
        rows=len(t),
        kind=[type(c).__name__ for c in t.columns.values()],
        units=[str(c.unit) for c in t.columns.values()],
        fields=[values(c) for c in t.columns.values()],
        strides=[list(c.strides) for c in t.columns.values()],
    )


def inspect_sky(ra, dec, sky, reference, n):
    require(type(sky) is SkyCoord and type(sky.frame) is ICRS, "frame")
    require(sky.shape == (n,) and not sky.masked, "shape or mask")
    require([values(ra), values(dec)] == reference["input"][1:], "changed input")
    lon, lat = sky.data.lon, sky.data.lat
    require(type(lon) is Longitude and type(lat) is Latitude, "angle types")
    require(
        lon.unit is lat.unit is u.deg and lon.wrap_angle is Longitude._default_wrap_angle, "unit"
    )
    require([values(lon), values(lat)] == reference["input"][1:], "changed coordinates")
    require(not np.shares_memory(lon, lat), "aliased coordinates")
    if type(ra) is np.ndarray:
        require(not np.shares_memory(lon, ra) and not np.shares_memory(lat, dec), "borrowed")
    return dict(
        input=reference["input"][1:],
        rows=n,
        frame=sky.frame.name,
        keys=list(vars(sky)),
        rep=type(sky.data).__name__,
        layout=[[v.dtype.str, list(v.strides), v.flags.num] for v in (lon, lat)],
    )


def sample(case, arm, clock, output, trace, calls):
    routes = {"|".join(k): v for k, v in (calls or {}).items()}
    require(routes == (expected(case, arm) if trace else {}), [arm, case, routes])
    result = dict(
        wall=clock[0],
        cpu=clock[1],
        count=1,
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        calls=routes,
        output=digest(canonical(output)),
    )
    if trace:
        result["evidence"] = output
    return result


def collect(path, dest, task, arm, scope, audit, trace, truth, radii):
    n = SIZES[task]
    use_array = arm == "array"
    inner = {}

    def construct(x, y):
        before = accesses()
        start, tick = CPU(), CLOCK()
        result = positions(x, y)
        duration = CLOCK() - tick, CPU() - start
        inner.update(
            arguments=(x, y, result),
            clock=duration,
            cache=accesses() - before,
            calls=dict(calls or {}),
        )
        return result

    gc.collect()
    with warnings.catch_warnings(record=True) as seen, audit() as calls:
        warnings.simplefilter("always")
        start, tick = CPU(), CLOCK()
        with scope():
            matches = cone_search(path, dest, n, array=use_array, build=construct)
        elapsed = CLOCK() - tick, CPU() - start
    require(not seen, [(w.category.__name__, str(w.message)) for w in seen])
    require(inner["cache"] == (6 if use_array else 6 * n + 10), ["unit cache", inner["cache"]])
    sky = inspect_sky(*inner["arguments"], truth, n)
    observed = table_state(matches)
    require(observed["fields"][:3] == truth["output"], "selection")
    require(observed["names"] == ["objectid", "ra", "dec", "radius"], "output order")
    require(observed["units"] == ["None", "deg", "deg", "deg"], "output units")
    require(len(matches) == SELECTED[task], "selected rows")
    require(np.max(np.abs(matches["radius"].value - radii)) < 1e-11, "independent radius")
    observed.update(file=sha(dest), bytes=dest.stat().st_size)
    answer = {
        "positions": sample("positions", arm, inner["clock"], sky, trace, inner["calls"]),
        "catalog": sample("catalog", arm, elapsed, observed, trace, calls),
    }
    answer["positions"]["cache"] = inner["cache"]
    dest.unlink()

    # A separate microbenchmark. Model a stream of per-source results by
    # handing previously computed radii to QTable as scalar Angle objects.
    ids = np.asarray(matches["objectid"])
    angles = Angle(matches["radius"].value, unit=u.deg)
    measurements = angles if use_array else list(angles)
    cols = {"objectid": ids, "radius": measurements}
    gc.collect()
    with warnings.catch_warnings(record=True) as seen, audit() as calls:
        warnings.simplefilter("always")
        start, tick = CPU(), CLOCK()
        with scope():
            result = QTable(cols)
        elapsed = CLOCK() - tick, CPU() - start
    require(not seen, [(w.category.__name__, str(w.message)) for w in seen])
    state = table_state(result)
    require(state["names"] == ["objectid", "radius"] and state["units"] == ["None", "deg"], "names")
    require(state["fields"] == [observed["fields"][i] for i in (0, 3)], "table bytes")
    require(not np.shares_memory(result["radius"], angles), "borrowed radii")
    require(values(ids) == truth["output"][0] and values(angles) == state["fields"][1], "mutation")
    if not use_array:
        require(all(type(x) is Angle and x.unit is u.deg for x in measurements), "scalar units")
        after = np.fromiter((x.value for x in measurements), dtype=float)
        require(values(after) == state["fields"][1], "scalar mutation")
    answer["table"] = sample("table", arm, elapsed, state, trace, calls)
    return answer


def worker(folder, task, arm):
    scope = nullcontext
    binary = build = None
    if arm == "current":
        import rastropy as rt
        from rastropy import _native

        binary = Path(_native.__file__)
        require(binary.parent == folder / "site/rastropy", "wrong wheel")
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "release")
        scope = rt.accelerate_angle_lists
        with scope():
            pass
    else:
        require("rastropy" not in sys.modules, "stock or array process imported Rastropy")

    path = folder / "inputs" / FILE
    require(sha(path) == SHA, "wrong input")
    truth, margin, radii = reference(path, task)
    require(truth == json.loads((HERE / "reference.json").read_bytes())[task], "input rows")
    saved = vars(Angle)["__new__"], SkyCoord.__init__, QTable.__init__
    info = dict(
        pid=os.getpid(),
        host=host(),
        inputs={FILE: SHA},
        reference={
            m.__name__: sha(Path(m.__file__)) for m in (sky_coordinate, core, table, quantity)
        },
        margin=margin,
        versions=[astropy.__version__, np.__version__, pa.__version__],
        binary=sha(binary) if binary else None,
        build=build,
    )
    print(canonical(info).decode(), flush=True)
    for index, line in enumerate(sys.stdin):
        if line == "stop\n":
            return
        trace = index == 0
        require(line == ("trace\n" if trace else "start\n"), "out of order")
        dest = folder / f"{arm}-{index}.fits"
        audit = rt.capture_dispatch if trace and arm == "current" else nullcontext
        row = collect(path, dest, task, arm, scope, audit, trace, truth, radii)
        require((vars(Angle)["__new__"], SkyCoord.__init__, QTable.__init__) == saved, "scope")
        require(("rastropy" in sys.modules) is (arm == "current"), "process isolation")
        print(canonical(row).decode(), flush=True)


def run(folder, task):
    target = folder / "records" / (task + ".json")
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "existing result")
    doc = dict(
        task=task,
        host=host(),
        sources={k: sha(ROOT / k) for k in SOURCES},
        processes={},
        gate={},
        samples=[],
    )
    children = {}

    def visit(arm, trace=False):
        proc = children[arm]
        proc.stdin.write("trace\n" if trace else "start\n")
        proc.stdin.flush()
        row = read(proc)
        require(set(row) == set(CASES), "cases")
        for case, entry in row.items():
            if trace:
                evidence = entry.pop("evidence")
                require(doc["gate"].setdefault(case, evidence) == evidence, [arm, case, "gate"])
            require(entry["output"] == digest(canonical(doc["gate"][case])), "output drift")
        return row

    try:
        for arm in ARMS:
            paths = [str(ROOT)]
            if arm == "current":
                paths.insert(0, str(folder / "site"))
            proc = subprocess.Popen(
                [sys.executable, "-Bs", str(HERE / "run.py"), str(folder), task, arm],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            children[arm] = proc
            item = doc["processes"][arm] = read(proc)
            require(item["host"] == doc["host"] and item["inputs"] == {FILE: SHA}, "environment")
            for key in ("reference", "versions", "margin"):
                require(item[key] == doc["processes"]["stock"][key], key)
        doc["warmup"] = {a: visit(a, True) for a in ARMS}
        print(task, "all warmups matched", flush=True)
        for i, order in enumerate(orders(ARMS, BLOCKS[task]), 1):
            doc["samples"].append(dict(order=order, arms={a: visit(a) for a in order}))
            print(task, i, "verified", flush=True)
        for p in children.values():
            p.stdin.write("stop\n")
            p.stdin.flush()
            require(p.wait(timeout=60) == 0, "shutdown")
    finally:
        for p in children.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    (binary,) = (folder / "site/rastropy").glob("_native*.so")
    require(doc["processes"]["current"]["binary"] == sha(binary), "native binary changed")
    require(host() == doc["host"], "runtime drift")
    require({k: sha(ROOT / k) for k in SOURCES} == doc["sources"], "source drift")
    require(sha(folder / "inputs" / FILE) == SHA, "input drift")
    target.write_bytes(canonical(doc) + b"\n")


if __name__ == "__main__":
    root, task = Path(sys.argv[1]).resolve(), sys.argv[2]
    if len(sys.argv) == 3:
        run(root, task)
    else:
        worker(root, task, sys.argv[3])

"""Balanced original, repeat and accelerated EarthLocation visits on one CPU."""

import gc
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import erfa
import numpy as np
from astropy.coordinates import EarthLocation, earth, sites
from astropy.coordinates.angles import core
from astropy.coordinates.representation import geodetic
from astropy.coordinates.sites import SiteRegistry
from astropy.io.fits import connect
from astropy.table import table
from astropy.utils import data, iers

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development363.outcomes import check_sites, check_track, output, prepare
from docs.benchmarks.development363.stage import FILES, HERE, checksum, verify
from docs.benchmarks.development363.study import (
    ARMS,
    BATCH,
    SOURCES,
    VERSIONS,
    clocks,
    orders,
    route,
    truth,
)
from examples.fermi_earth import locate, track
from examples.observatory_sites import positions

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def collect(inputs, dest, ref, prepared, tier, arm, scope, audit, trace):
    times, routes, nested = {}, {}, []
    registry = tier == "sites"

    def measure(key, fn, *args):
        cpu, start = CPU(), WALL()
        result = fn(*args)
        times[key] = dict(wall=WALL() - start, cpu=CPU() - cpu)
        return result

    def build(records):
        reg = measure("registry", SiteRegistry.from_json, records)
        nested.append((records, reg))
        return reg

    def convert(*args):
        loc = measure("call", locate, *args)
        nested.append((args, loc))
        return loc

    def full():
        with scope():
            if registry:
                return positions(inputs[0], dest, build=build)
            return track(inputs, dest, convert=convert)

    def scalar():
        return [EarthLocation.from_geodetic(*args) for args in prepared[1]]

    def vector():
        return [EarthLocation.from_geodetic(*prepared[2]) for _ in range(BATCH)]

    def visit(key, fn):
        with audit() as calls, nullcontext() if key == "job" else scope():
            result = measure(key, fn)
        if calls:
            routes[key] = {"|".join(k): v for k, v in calls.items()}
        return result

    gc.collect()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = visit("job", full)
        if registry:
            points = visit("call", scalar)
            vectors = visit("vector", vector)
    require(not caught, f"unexpected warnings {[str(w.message) for w in caught]}")
    require(set(times) == set(clocks(tier)), "clocks")
    require(routes == (route(tier, arm) if trace else {}), f"dispatch {routes}")
    (inner,) = nested
    for clock in ("wall", "cpu"):
        nested_time = times["registry" if registry else "call"][clock]
        require(0 < nested_time < times["job"][clock], "nested clocks")
    high_water = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    state = (
        check_sites(ref, prepared, inner, points, vectors) if registry else check_track(ref, inner)
    )
    evidence = dict(
        rows=ref["rows"],
        xyz=ref["xyz"],
        args=ref["args"],
        state=state,
        output=output(dest, result, ref, registry),
    )
    dest.unlink()
    sample = dict(times=times, output=digest(canonical(evidence)), rss=high_water, calls=routes)
    if trace:
        sample["evidence"] = evidence
    return sample


def source_hashes():
    return {path: sha(ROOT / path) for path in SOURCES}


def wheel_hash(folder):
    (wheel,) = (folder / "wheels").glob("*.whl")
    (binary,) = (folder / "site/rastropy").glob("_native*.so")
    return dict(wheel=checksum(wheel), native=checksum(binary))


def worker(folder, tier, arm):
    require(arm in ARMS and __debug__, "worker")
    versions = [astropy.__version__, np.__version__, erfa.__version__, erfa.version.erfa_version]
    require(versions == VERSIONS, "versions")
    data.conf.allow_internet = iers.conf.auto_download = False
    scoped = arm == "current"
    scope, build, wheel = nullcontext, None, None
    if scoped:
        import rastropy as rt
        from rastropy import _native

        binary = Path(_native.__file__).resolve()
        require(binary.is_relative_to(folder / "site"), "wheel")
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "release")
        scope = rt.accelerate_geodetic
        wheel = wheel_hash(folder)
        with scope():
            pass
    else:
        require("rastropy" not in sys.modules, "reference imported Rastropy")
    ref = truth(tier)
    inputs = [folder / "inputs" / k for k in FILES[tier]]
    prepared = prepare(inputs[0]) if tier == "sites" else None
    original = vars(EarthLocation)["from_geodetic"]
    modules = (earth, sites, core, geodetic, connect, table, erfa.ufunc)
    info = dict(
        pid=os.getpid(),
        host=host(),
        inputs=verify(folder / "inputs", tier),
        reference={m.__name__: sha(Path(m.__file__)) for m in modules},
        versions=versions,
        wheel=wheel,
        build=build,
    )
    require(info["inputs"] == ref["inputs"], "input digest")
    print(canonical(info).decode(), flush=True)
    for i, line in enumerate(sys.stdin):
        if line == "stop\n":
            return
        trace = i == 0
        require(line == ("trace\n" if trace else "start\n"), "worker order")
        audit = rt.capture_dispatch if trace and scoped else nullcontext
        ext = "ecsv" if tier == "sites" else "fits"
        dest = folder / f"{arm}-{i}.{ext}"
        sample = collect(inputs, dest, ref, prepared, tier, arm, scope, audit, trace)
        require(vars(EarthLocation)["from_geodetic"] is original, "scope restoration")
        require(scoped or "rastropy" not in sys.modules, "reference imported Rastropy")
        print(canonical(sample).decode(), flush=True)
    raise ValueError("early shutdown")


def run(folder, tier):
    target = folder / "records" / f"{tier}.json"
    target.parent.mkdir(exist_ok=False)
    doc = dict(tier=tier, host=host(), sources=source_hashes(), workers={}, gate=None, samples=[])
    children = {}
    ref = truth(tier)

    def visit(arm, trace=False):
        proc = children[arm]
        proc.stdin.write("trace\n" if trace else "start\n")
        proc.stdin.flush()
        sample = read(proc)
        if trace:
            result = sample.pop("evidence")
            if doc["gate"] is None:
                doc["gate"] = result
            require(doc["gate"] == result, f"warm-up {arm}")
        require(sample["output"] == digest(canonical(doc["gate"])), f"drift {arm}")
        return sample

    try:
        for arm in ARMS:
            paths = [str(ROOT)]
            if arm == "current":
                paths.insert(0, str(folder / "site"))
            p = subprocess.Popen(
                [sys.executable, "-Bs", str(HERE / "run.py"), str(folder), tier, arm],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            children[arm] = p
            info = doc["workers"][arm] = read(p)
            require(info["host"] == doc["host"] and info["inputs"] == ref["inputs"], "worker")
            for key in ("reference", "versions"):
                require(info[key] == doc["workers"][ARMS[0]][key], key)
        doc["warmup"] = {arm: visit(arm, True) for arm in ARMS}
        print(tier, "all warm-ups matched", flush=True)
        for i, order in enumerate(orders(tier), 1):
            doc["samples"].append(dict(order=order, arms={arm: visit(arm) for arm in order}))
            print(tier, i, "verified", flush=True)
        for p in children.values():
            p.stdin.write("stop\n")
            p.stdin.flush()
            require(p.wait(timeout=60) == 0, "shutdown")
    finally:
        for p in children.values():
            if p.poll() is None:
                p.kill()
                p.wait()

    require(wheel_hash(folder) == doc["workers"]["current"]["wheel"], "binary drift")
    require(host() == doc["host"], "runtime drift")
    require(source_hashes() == doc["sources"], "source drift")
    require(verify(folder / "inputs", tier) == ref["inputs"], "input drift")
    with target.open("xb") as file:
        file.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    folder, tier = Path(sys.argv[1]).resolve(), sys.argv[2]
    if len(sys.argv) == 3:
        run(folder, tier)
    else:
        worker(folder, tier, sys.argv[3])

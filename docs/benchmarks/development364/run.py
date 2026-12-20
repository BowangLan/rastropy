"""Original Astropy, repeat, geodetic, close and combined visits on one CPU."""

import gc
import os
import resource
import subprocess
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import erfa
import numpy as np
from astropy.coordinates import EarthLocation, earth
from astropy.coordinates.angles import core
from astropy.coordinates.representation import geodetic
from astropy.io.fits import BinTableHDU, FITS_rec, column, connect, file, fitsrec
from astropy.io.fits.hdu import base, hdulist
from astropy.io.fits.hdu import table as binary
from astropy.table import table
from astropy.utils import data, iers

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development363.outcomes import check_track, output
from docs.benchmarks.development363.run import wheel_hash
from docs.benchmarks.development363.stage import FILES, verify
from docs.benchmarks.development363.study import VERSIONS, truth
from docs.benchmarks.development364.close import CPU, WALL, observe
from docs.benchmarks.development364.storage import HERE, expected, identity
from docs.benchmarks.development364.study import (
    ARMS,
    CLOSE,
    GEODETIC,
    SCOPED,
    SOURCES,
    orders,
    route,
)
from examples.fermi_earth import locate, track


def source_hashes():
    return {path: sha(ROOT / path) for path in SOURCES}


def bindings():
    return vars(EarthLocation)["from_geodetic"], BinTableHDU._close, FITS_rec.__del__


def collect(inputs, dest, ref, layout, tier, arm, scopes, audit, trace):
    geo, close = scopes
    times, routes, nested = {}, {}, []
    fields, columns = layout

    def measure(key, fn, *args):
        cpu, start = CPU(), WALL()
        value = fn(*args)
        times[key] = dict(wall=WALL() - start, cpu=CPU() - cpu)
        return value

    def convert(*args):
        loc = measure("call", locate, *args)
        nested.append((args, loc))
        return loc

    def full():
        with geo(), close():
            return track(inputs, dest, convert=convert)

    def record(key, calls):
        if calls:
            routes[key] = {"|".join(k): v for k, v in calls.items()}

    gc.collect()
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        with audit() as calls:
            result = measure("job", full)
        record("job", calls)
        (inner,) = nested
        for clock in ("wall", "cpu"):
            require(0 < times["call"][clock] < times["job"][clock], "clock nesting")
        evidence = dict(
            rows=ref["rows"],
            xyz=ref["xyz"],
            args=ref["args"],
            state=check_track(ref, inner),
            output=output(dest, result, ref, False),
        )
        dest.unlink()
        nested.clear()
        del inner, result
        gc.collect()
        durations, retained = [], {}
        with audit() as calls, geo(), close():
            for path in inputs:
                elapsed, hashes = observe(path, fields, columns[path.name])
                durations.append(elapsed)
                retained[path.name] = hashes
        record("close", calls)
    require(not notes, f"unexpected warnings {[str(w.message) for w in notes]}")
    require(routes == (route(tier, arm) if trace else {}), f"dispatch {routes}")
    times["close"] = {key: sum(t[key] for t in durations) for key in ("wall", "cpu")}
    evidence["fields"] = identity(fields, retained)
    require(evidence["fields"] == identity(*layout), "retained columns")
    sample = dict(
        times=times,
        files=durations,
        output=digest(canonical(evidence)),
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        calls=routes,
    )
    if trace:
        sample["evidence"] = evidence
    return sample


def worker(folder, tier, arm):
    require(arm in ARMS and __debug__, "worker")
    versions = [astropy.__version__, np.__version__, erfa.__version__, erfa.version.erfa_version]
    require(versions == VERSIONS, "versions")
    data.conf.allow_internet = iers.conf.auto_download = False
    geo, close = nullcontext, nullcontext
    build = wheel = None
    original = bindings()
    if arm in SCOPED:
        import rastropy as rt
        from rastropy import _native

        require(Path(_native.__file__).resolve().is_relative_to(folder / "site"), "wheel")
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "release")
        wheel = wheel_hash(folder)
        if arm in GEODETIC:
            geo = rt.accelerate_geodetic
        if arm in CLOSE:
            close = rt.accelerate_fits_close
        with geo(), close():
            pass
    else:
        require("rastropy" not in sys.modules, "reference imported Rastropy")
    require(bindings() == original, "startup binding drift")
    ref = truth(tier)
    layout = expected(tier)
    inputs = [folder / "inputs" / k for k in FILES[tier]]
    modules = (
        earth,
        core,
        geodetic,
        connect,
        table,
        erfa.ufunc,
        file,
        fitsrec,
        column,
        base,
        hdulist,
        binary,
    )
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
        audit = rt.capture_dispatch if trace and arm in SCOPED else nullcontext
        dest = folder / f"{tier}-{arm}-{i}.fits"
        sample = collect(inputs, dest, ref, layout, tier, arm, (geo, close), audit, trace)
        require(bindings() == original, "scope restoration")
        require(arm in SCOPED or "rastropy" not in sys.modules, "reference imported Rastropy")
        print(canonical(sample).decode(), flush=True)
    raise ValueError("early shutdown")


def run(folder, tier):
    target = folder / "records" / f"{tier}.json"
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "existing measurement")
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
            if arm in SCOPED:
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

    for arm in SCOPED:
        require(wheel_hash(folder) == doc["workers"][arm]["wheel"], "binary drift")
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

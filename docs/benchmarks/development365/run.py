"""Compare the original and accelerated Gaia projection, propagation and file job."""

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
import lightkurve
import numpy as np
from astropy.coordinates import UnitSphericalRepresentation, baseframe, sky_coordinate
from astropy.coordinates.angles import core
from astropy.coordinates.representation import base, cartesian, spherical
from astropy.io import fits
from astropy.io.fits import column, file, fitsrec
from astropy.io.fits.hdu import table
from astropy.utils import data, iers
from lightkurve import interact

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development363.run import wheel_hash
from docs.benchmarks.development363.stage import checksum
from docs.benchmarks.development365.outcomes import PAIR, observations, state
from docs.benchmarks.development365.outcomes import sha as identity
from docs.benchmarks.development365.study import (
    ARMS,
    CLOCKS,
    HERE,
    SOURCES,
    VERSIONS,
    orders,
    route,
    truth,
)
from examples.gaia_motion import advance, catalog, chunks, inputs, julian_year

WALL = time.perf_counter_ns
CPU = time.process_time_ns
CORRECT = interact._correct_with_proper_motion


def source_hashes():
    return {path: sha(ROOT / path) for path in SOURCES}


def bindings():
    return (
        UnitSphericalRepresentation.represent_as,
        sky_coordinate.SkyCoord.apply_space_motion,
        interact._correct_with_proper_motion,
        erfa.pmsafe,
    )


def verify(folder, tier):
    path = folder / "inputs" / f"{tier}.fits"
    return {path.name: checksum(path)}


def collect(source, dest, ref, tier, arm, scope, audit, trace):
    events = {}
    times = {key: [] for key in CLOCKS}

    def measure(key, fn, *args, **kwargs):
        cpu, start = CPU(), WALL()
        value = fn(*args, **kwargs)
        times[key].append(dict(wall=WALL() - start, cpu=CPU() - cpu))
        return value

    corrected = []

    def correct(*args):
        result = measure("helper", CORRECT, *args)
        corrected.append((len(result[0]), result[2] is True))
        return result

    def job():
        with scope():
            return advance(source, dest, correct=correct)

    def record(key, calls):
        if calls:
            out = events.setdefault(key, {})
            for k, n in calls.items():
                name = "|".join(k)
                out[name] = out.get(name, 0) + n

    gc.collect()
    with warnings.catch_warnings(record=True) as notes, audit() as calls:
        warnings.simplefilter("always")
        rows = measure("job", job)
    record("job", calls)
    require(
        not notes and rows == ref["rows"] and corrected == [(n, True) for n in ref["lengths"]],
        "helper or input",
    )
    filehash = checksum(dest)
    require(dest.stat().st_size == ref["bytes"] and filehash == ref["fits"], "FITS output")
    dest.unlink()

    def one(data, part):
        args = inputs(data, part)
        c = catalog(*args, julian_year(2016.0))
        target = julian_year(2025.0)
        before = state(c)
        with warnings.catch_warnings(record=True) as notes:
            warnings.simplefilter("always")
            with audit() as calls, scope():
                middle = measure("basis", c.data.represent_as, *PAIR)
            record("basis", calls)
            require(not notes and before == state(c), "basis changed source")
            with audit() as calls, scope():
                result = measure("motion", c.apply_space_motion, new_obstime=target)
            record("motion", calls)
        return identity([before, observations(c, middle, result, notes)])

    gc.collect()
    with fits.open(source, memmap=True) as hdus:
        observations_hash = identity([one(hdus["GAIA"].data, part) for part in chunks(rows)])
    require(observations_hash == ref["state"], "state, values or warning mismatch")
    require(events == (route(tier, arm) if trace else {}), f"dispatch {events}")
    evidence = dict(
        state=observations_hash, fits=filehash, rows=rows, lengths=[n for n, _ in corrected]
    )
    totals = {
        k: {clock: sum(t[clock] for t in batch) for clock in ("wall", "cpu")}
        for k, batch in times.items()
    }
    for clock in ("wall", "cpu"):
        require(0 < totals["helper"][clock] < totals["job"][clock], "nested time")
    sample = dict(
        times=totals,
        output=digest(canonical(evidence)),
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        calls=events,
    )
    if trace:
        sample.update(evidence=evidence, parts=times)
    return sample


def worker(folder, tier, arm):
    require(arm in ARMS and __debug__, "worker")
    versions = [
        astropy.__version__,
        np.__version__,
        erfa.__version__,
        erfa.version.erfa_version,
        lightkurve.__version__,
    ]
    require(versions == VERSIONS, "versions")
    data.conf.allow_internet = iers.conf.auto_download = False
    scope, build, wheel = nullcontext, None, None
    original = bindings()
    if arm == "current":
        import rastropy as rt
        from rastropy import _native

        require(Path(_native.__file__).resolve().is_relative_to(folder / "site"), "wheel")
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "release")
        wheel = wheel_hash(folder)
        scope = rt.accelerate_space_motion
        with scope():
            require(bindings()[0] is not original[0], "inactive")
    else:
        require("rastropy" not in sys.modules, "reference imported Rastropy")
    require(bindings() == original, "startup binding drift")
    ref = truth(tier)
    source = folder / "inputs" / f"{tier}.fits"
    modules = (
        baseframe,
        sky_coordinate,
        core,
        base,
        cartesian,
        spherical,
        interact,
        erfa.ufunc,
        file,
        fitsrec,
        column,
        table,
    )
    info = dict(
        pid=os.getpid(),
        host=host(),
        inputs=verify(folder, tier),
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
        audit = rt.capture_dispatch if trace and arm == "current" else nullcontext
        dest = folder / f"{tier}-{arm}-{i}.fits"
        sample = collect(source, dest, ref, tier, arm, scope, audit, trace)
        require(bindings() == original, "scope restoration")
        require(arm == "current" or "rastropy" not in sys.modules, "reference imported Rastropy")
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

    for arm in ("current",):
        require(wheel_hash(folder) == doc["workers"][arm]["wheel"], "binary drift")
    require(host() == doc["host"], "runtime drift")
    require(source_hashes() == doc["sources"], "source drift")
    require(verify(folder, tier) == ref["inputs"], "input drift")
    with target.open("xb") as file:
        file.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    folder, tier = Path(sys.argv[1]).resolve(), sys.argv[2]
    if len(sys.argv) == 3:
        run(folder, tier)
    else:
        worker(folder, tier, sys.argv[3])

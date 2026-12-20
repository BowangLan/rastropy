"""Paired SDSS jobs with direct, repeated, grouped and native evaluations."""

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
import numpy as np
import scipy
from astropy import units as u
from astropy.cosmology import LambdaCDM
from astropy.cosmology._src import utils
from astropy.cosmology._src.flrw import base, lambdacdm, scalar_inv_efuncs
from astropy.io.fits import column, file, fitsrec
from astropy.io.fits.hdu import table
from astropy.utils import data, iers
from scipy.integrate import _quadpack, _quadpack_py

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development366.outcomes import (
    check_file,
    contents,
    file_sha,
    model_state,
    results,
    source_info,
)
from docs.benchmarks.development366.study import (
    ARMS,
    CLOCKS,
    HERE,
    METHODS,
    SOURCES,
    TASKS,
    TRIALS,
    VERSIONS,
    orders,
    route,
    truth,
)
from examples.sdss_cosmic_time import attach, distances

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def sources():
    return {path: sha(ROOT / path) for path in SOURCES}


def bindings():
    return (
        LambdaCDM._integral_lookback_time,
        LambdaCDM._integral_comoving_distance_z1z2_scalar,
        LambdaCDM.absorption_distance,
    )


def wheel_id(folder):
    (wheel,) = (folder / "wheels").glob("*.whl")
    (lib,) = (folder / "site/rastropy").glob("_native*.so")
    return dict(wheel=file_sha(wheel), native=file_sha(lib))


def collect(source, dest, ref, case, arm, scope, audit):
    clocks = {}
    seen = {}
    arguments = []
    grouped = arm == "unique"

    def measure(key, fn, *args, **kwargs):
        c, t = CPU(), WALL()
        result = fn(*args, **kwargs)
        clocks[key] = dict(wall=WALL() - t, cpu=CPU() - c)
        return result

    def invoke(method, z):
        arguments.append((method.__name__, z))
        return measure(method.__name__, method, z)

    def compute(m, z, *, unique):
        before = list(vars(m))
        values = measure("calculate", distances, m, z, unique=unique, invoke=invoke)
        seen.update(obj=m, before=before, z=z, values=values)
        return values

    def job():
        with scope():
            return attach(source, dest, **case.options, unique=grouped, compute=compute)

    gc.collect()
    with warnings.catch_warnings(record=True) as notes, audit() as events:
        warnings.simplefilter("always")
        n = measure("job", job)
    require(not notes and n == case.rows and set(clocks) == set(CLOCKS), "job")
    calls = {"|".join(k): v for k, v in (events or {}).items()}
    require(tuple(k for k, _ in arguments) == METHODS, "method order")
    values = arguments[0][1]
    require(all(z is values for _, z in arguments), "one redshift vector")
    require((values is seen["z"]) != grouped, "distinct vector")
    require(
        len(values) == (ref["distinct"] if grouped else case.rows)
        and contents(values) == (ref["unique"] if grouped else ref["sample"]["redshifts"]),
        "method inputs",
    )
    require(contents(seen["z"]) == ref["sample"]["redshifts"], "input mutation")
    report = results(seen["values"], n)
    require(report == ref["outputs"], "values or storage")
    require(model_state(seen["obj"], seen["before"]) == ref["state"], "model caches")
    product = check_file(dest, case, ref["sample"], report)
    require(product == ref["fits"], "saved file")
    dest.unlink()
    return dict(
        times=clocks,
        calls=calls,
        arguments=len(values),
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        output=digest(canonical(ref)),
    )


def worker(folder, tier, arm):
    require(arm in ARMS and __debug__, "worker")
    versions = [astropy.__version__, np.__version__, scipy.__version__]
    require(versions == VERSIONS, "stack")
    data.conf.allow_internet = iers.conf.auto_download = False
    scope, build, wheel = nullcontext, None, None
    original = bindings()
    if arm == "current":
        import rastropy as rt
        from rastropy import _native

        require(Path(_native.__file__).resolve().is_relative_to(folder / "site"), "wheel")
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "release")
        wheel = wheel_id(folder)
        scope = rt.accelerate_curved_distances
        with scope():
            require(all(a is not b for a, b in zip(bindings(), original, strict=True)), "inactive")
    else:
        require("rastropy" not in sys.modules, "reference imported Rastropy")
    require(bindings() == original, "binding drift")
    ref = truth(tier)
    case = TRIALS[tier]
    source = folder / "inputs" / case.name
    modules = (
        base,
        lambdacdm,
        utils,
        scalar_inv_efuncs,
        u.quantity,
        _quadpack,
        _quadpack_py,
        column,
        file,
        fitsrec,
        table,
        np.lib._function_base_impl,
    )
    info = dict(
        pid=os.getpid(),
        host=host(),
        inputs=source_info(folder / "inputs", case),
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
        require(line == ("trace\n" if trace else "start\n"), "visit order")
        audit = rt.capture_dispatch if trace and arm == "current" else nullcontext
        dest = folder / f"{tier}-{arm}-{i}.fits"
        sample = collect(source, dest, ref, case, arm, scope, audit)
        require(sample["calls"] == (route(arm) if trace else {}), "dispatch")
        require(bindings() == original, "binding restoration")
        require(arm == "current" or "rastropy" not in sys.modules, "reference isolation")
        print(canonical(sample).decode(), flush=True)
    raise ValueError("early shutdown")


def run(folder, tier):
    require(tier in TASKS and "rastropy" not in sys.modules, "parent")
    target = folder / "records" / f"{tier}.json"
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "existing measurements")
    ref = truth(tier)
    gate = digest(canonical(ref))
    doc = dict(tier=tier, host=host(), sources=sources(), workers={}, gate=gate, samples=[])
    procs = {}

    def visit(arm, trace=False):
        proc = procs[arm]
        proc.stdin.write("trace\n" if trace else "start\n")
        proc.stdin.flush()
        sample = read(proc)
        require(sample["output"] == gate, f"output drift {arm}")
        require(sample["calls"] == (route(arm) if trace else {}), f"dispatch {arm}")
        return sample

    try:
        for arm in ARMS:
            paths = [str(ROOT)]
            if arm == "current":
                paths.insert(0, str(folder / "site"))
            child = subprocess.Popen(
                [sys.executable, "-Bs", str(HERE / "run.py"), str(folder), tier, arm],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            procs[arm] = child
            info = doc["workers"][arm] = read(child)
            require(info["host"] == doc["host"] and info["inputs"] == ref["inputs"], "worker")
            require(info["reference"] == doc["workers"][ARMS[0]]["reference"], "reference")
        doc["warmup"] = {arm: visit(arm, True) for arm in ARMS}
        print(tier, "all warm-ups matched", flush=True)
        for i, order in enumerate(orders(tier), 1):
            doc["samples"].append(dict(order=order, arms={arm: visit(arm) for arm in order}))
            print(tier, i, "verified", flush=True)
        for p in procs.values():
            p.stdin.write("stop\n")
            p.stdin.flush()
            require(p.wait(timeout=60) == 0, "shutdown")
    finally:
        for p in procs.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    require(wheel_id(folder) == doc["workers"]["current"]["wheel"], "binary drift")
    require(host() == doc["host"] and sources() == doc["sources"], "source drift")
    require(source_info(folder / "inputs", TRIALS[tier]) == ref["inputs"], "input drift")
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    folder, tier = Path(sys.argv[1]).resolve(), sys.argv[2]
    if len(sys.argv) == 3:
        run(folder, tier)
    else:
        worker(folder, tier, sys.argv[3])

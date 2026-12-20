"""Pair one scope with the original call, retain all measured visits and check every output."""

import gc
import io
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext, redirect_stdout
from pathlib import Path

import astropy
import numpy as np
from astropy import coordinates, units, wcs
from astropy.io.fits import column, connect, fitsrec, header
from astropy.io.fits.hdu import hdulist, table
from astropy.table import column as table_columns
from astropy.utils import data

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development378.bindings import bindings, changed, restored
from docs.benchmarks.development379.outcome import arguments, outcome
from docs.benchmarks.development379.study import (
    ARMS,
    PACKAGE,
    SOURCES,
    VERSIONS,
    accelerated,
    expected,
    mode,
    orders,
    route,
)
from docs.benchmarks.development379.tasks import CASES, HERE, TASKS, identity, prepare
from examples import quantity_scalars

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def sources():
    doc = {path: sha(ROOT / path) for path in SOURCES}
    doc["package"] = digest(canonical({path: sha(ROOT / path) for path in PACKAGE}))
    return doc


def wheel_id(folder):
    (wheel,) = (folder / "wheels").glob("*.whl")
    (lib,) = (folder / "site/rastropy").glob("_native*.so")
    return dict(wheel=sha(wheel), native=sha(lib))


def reference(folder, tier):
    raw = (folder / "observed.jsonl").read_bytes().splitlines()
    require(len(raw) == len(TASKS), "observations")
    info = json.loads(raw[TASKS.index(tier)])[tier]
    target = expected(tier)
    require(target == info, (tier, "changed stock behavior", target, info))
    return info


def scope(api, arm):
    return (
        api.accelerate_quantities(scalars=True)
        if mode(arm) == "current"
        else api.accelerate_quantities()
    )


def collect(ref, api, trace, tier, arm):
    fn = getattr(quantity_scalars, CASES[tier].function)
    before = bindings()
    args = prepare(Path("."), tier)
    sig = arguments(tier, args)
    require(sig == ref["before"], "unexpected arguments")
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as notes,
        api.capture_dispatch() if api and trace else nullcontext() as audit,
        io.StringIO() as stream,
        redirect_stdout(stream),
    ):
        warnings.simplefilter("always")
        c, t = CPU(), WALL()
        if api is None:
            result = fn(*args)
        else:
            with scope(api, arm):
                result = fn(*args)
        elapsed, cost = WALL() - t, CPU() - c
        restored(before)
        text = stream.getvalue()
        info = outcome(tier, args, sig, result, text, notes)
        require(info == ref, (tier, "state drift", [k for k in ref if info[k] != ref[k]]))
        require(stream.getvalue() == text, "unexpected stdout")
        del result, args
    gc.collect()
    return dict(
        wall=elapsed,
        cpu=cost,
        output=digest(canonical(info)),
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        calls={"|".join(k): v for k, v in (audit or {}).items()},
    )


def worker(folder, tier, arm):
    require(arm in ARMS and __debug__, "worker")
    versions = [astropy.__version__, np.__version__]
    require(versions == VERSIONS, "stack")
    data.conf.allow_internet = False
    original = bindings()
    api = build = wheel = None
    if accelerated(arm):
        import rastropy as api
        from rastropy import _native

        require(
            Path(_native.__file__).resolve().is_relative_to((folder / "site").resolve()), "wheel"
        )
        build = _native.build_info()
        wheel = wheel_id(folder)
        require(build["profile"] == "release" and not build["fast_math"], "release")
        with scope(api, arm):
            want = {key for key in original if key[0] == "scalar"}
            require(len(want) == 3 and changed(original) == want, "Quantity scope")
    else:
        require("rastropy" not in sys.modules, "reference imported Rastropy")
    restored(original)
    ref = reference(folder, tier)
    os.chdir(folder / "inputs")
    modules = (
        wcs.wcs,
        wcs._wcs,
        coordinates.sky_coordinate,
        coordinates.baseframe,
        units.core,
        units.quantity,
        units.format.generic,
        column,
        connect,
        fitsrec,
        header,
        hdulist,
        table,
        table_columns,
        np._core._multiarray_umath,
    )
    info = dict(
        pid=os.getpid(),
        host=host(),
        inputs=identity(Path("."), CASES[tier].group),
        reference={m.__name__: sha(Path(m.__file__)) for m in modules},
        versions=versions,
        wheel=wheel,
        build=build,
    )
    print(canonical(info).decode(), flush=True)
    for i, line in enumerate(sys.stdin):
        if line == "stop\n":
            return
        trace = i == 0
        require(line == ("trace\n" if trace else "start\n"), "visit order")
        sample = collect(ref, api, trace, tier, arm)
        require(
            sample["calls"] == (route(arm, tier) if trace else {}), ("dispatch", sample["calls"])
        )
        restored(original)
        require(api or "rastropy" not in sys.modules, "reference isolation")
        print(canonical(sample).decode(), flush=True)
    raise ValueError("early shutdown")


def run(folder, tier):
    require(tier in TASKS and "rastropy" not in sys.modules, "parent")
    target = folder / "records" / f"{tier}.json"
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "existing measurements")
    ref = reference(folder, tier)
    inputs = identity(folder / "inputs", CASES[tier].group)
    gate = digest(canonical(ref))
    doc = dict(
        tier=tier, reference=ref, host=host(), sources=sources(), workers={}, gate=gate, samples=[]
    )
    procs = {}

    def visit(arm, trace=False):
        proc = procs[arm]
        proc.stdin.write("trace\n" if trace else "start\n")
        proc.stdin.flush()
        sample = read(proc)
        require(sample["output"] == gate, f"output drift {arm}")
        require(sample["calls"] == (route(arm, tier) if trace else {}), f"dispatch {arm}")
        return sample

    try:
        for arm in ARMS:
            paths = [str(ROOT)]
            if accelerated(arm):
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
            require(info["host"] == doc["host"] and info["inputs"] == inputs, "worker")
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
    require(
        all(
            (wheel_id(folder) if accelerated(k) else None) == v["wheel"]
            for k, v in doc["workers"].items()
        ),
        "binary drift",
    )
    require(host() == doc["host"] and sources() == doc["sources"], "source drift")
    require(
        identity(folder / "inputs", CASES[tier].group) == inputs,
        "input drift",
    )
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    folder, tier = Path(sys.argv[1]).resolve(), sys.argv[2]
    if len(sys.argv) == 3:
        run(folder, tier)
    else:
        worker(folder, tier, sys.argv[3])

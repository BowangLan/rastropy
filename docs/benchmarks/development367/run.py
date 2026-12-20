"""Compare constructing a full Astropy Table and retaining the low-level FITS columns."""

import gc
import os
import resource
import subprocess
import sys
import time
import warnings
import weakref
from contextlib import ExitStack, nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.io import fits
from astropy.io.fits import column, file, fitsrec
from astropy.io.fits.hdu import base, table
from astropy.table import Table
from astropy.table import column as table_column
from astropy.table import table as tables
from astropy.utils import data

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development367.outcomes import inspect_close, inspect_fields
from docs.benchmarks.development367.reference import source_info
from docs.benchmarks.development367.study import (
    ARMS,
    CLOCKS,
    HERE,
    SOURCES,
    TASKS,
    TRIALS,
    VERSIONS,
    orders,
    route,
    truth,
)

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def sources():
    return {path: sha(ROOT / path) for path in SOURCES}


def bindings():
    return (
        Table._init_from_ndarray,
        fitsrec.decode_ascii,
        fits.BinTableHDU._close,
        fits.FITS_rec.__del__,
        fits.getdata,
        fits.open,
    )


def wheel_id(folder):
    (wheel,) = (folder / "wheels").glob("*.whl")
    (lib,) = (folder / "site/rastropy").glob("_native*.so")
    return dict(wheel=sha(wheel), native=sha(lib))


def collect(source, ref, arm, api, trace):
    clocks = {}

    def measure(key, fn, *args):
        c, t = CPU(), WALL()
        value = fn(*args)
        clocks[key] = dict(wall=WALL() - t, cpu=CPU() - c)
        return value

    def catalog():
        with ExitStack() as stack:
            if api:
                stack.enter_context(api.accelerate_table_records())
            if arm == "current":
                stack.enter_context(api.accelerate_fits_text())
            rows = fits.getdata(source, 1, memmap=True)
            pointer = weakref.ref(rows)
            return measure("table", Table, rows), pointer

    def retained():
        with api.accelerate_fits_close() if api else nullcontext():
            hdus = fits.open(source, memmap=True)
            hdu = hdus[1]
            pointer = weakref.ref(hdu.data)
            cols = hdu.columns
            identity = tuple(cols)
            measure("close", hdus.close)
            return hdus, cols, identity, pointer

    gc.collect()
    with (
        warnings.catch_warnings(record=True) as notes,
        api.capture_dispatch() if api and trace else nullcontext() as audit,
    ):
        warnings.simplefilter("always")
        result, rows = measure("catalog", catalog)
        require(rows() is None, "live input record")
        inspect_fields(result, ref, table=True)
        del result
        gc.collect()
        hdus, cols, identity, rows = measure("retained", retained)
        inspect_close(hdus, cols, identity, rows)
        inspect_fields(cols, ref, table=False)
    require(not notes and set(clocks) == set(CLOCKS), "notifications or missing time")
    return dict(
        times=clocks,
        calls={"|".join(k): v for k, v in (audit or {}).items()},
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        output=digest(canonical(ref)),
    )


def worker(folder, tier, arm):
    require(arm in ARMS and __debug__, "worker")
    versions = [astropy.__version__, np.__version__]
    require(versions == VERSIONS, "stack")
    data.conf.allow_internet = False
    original = bindings()
    api = build = wheel = None
    if arm in ("copies", "current"):
        import rastropy as api
        from rastropy import _native

        require(Path(_native.__file__).resolve().is_relative_to(folder / "site"), "wheel")
        build = _native.build_info()
        wheel = wheel_id(folder)
        require(build["profile"] == "release" and not build["fast_math"], "release")
        with (
            api.accelerate_table_records(),
            api.accelerate_fits_close(),
            api.accelerate_fits_text(),
        ):
            changes = [x is not y for x, y in zip(bindings(), original, strict=True)]
            require(changes == [True] * 3 + [False] * 3, "scope bindings")
    else:
        require("rastropy" not in sys.modules, "reference imported Rastropy")
    require(bindings() == original, "binding drift")
    ref = truth(tier)
    case = TRIALS[tier]
    source = folder / "inputs" / case.filename
    modules = (
        column,
        file,
        fitsrec,
        base,
        table,
        tables,
        table_column,
        fits.convenience,
        np._core._multiarray_umath,
        np._core.strings,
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
    print(canonical(info).decode(), flush=True)
    for i, line in enumerate(sys.stdin):
        if line == "stop\n":
            return
        trace = i == 0
        require(line == ("trace\n" if trace else "start\n"), "visit order")
        sample = collect(source, ref, arm, api, trace)
        require(sample["calls"] == (route(arm, tier) if trace else {}), "dispatch")
        require(bindings() == original, "binding restoration")
        require(api or "rastropy" not in sys.modules, "reference isolation")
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
        require(sample["calls"] == (route(arm, tier) if trace else {}), f"dispatch {arm}")
        return sample

    try:
        for arm in ARMS:
            paths = [str(ROOT)]
            if arm in ("copies", "current"):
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

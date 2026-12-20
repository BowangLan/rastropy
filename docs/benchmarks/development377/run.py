"""Single-CPU, paired visits. Time the read and complete catalog job in one invocation."""

import gc
import io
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
from astropy.io.fits import column, connect, fitsrec, header
from astropy.io.fits.hdu import hdulist, table
from astropy.table import Table
from astropy.table import column as table_columns
from astropy.utils import data

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development377.oracle import truth
from docs.benchmarks.development377.outcome import projection
from docs.benchmarks.development377.study import (
    ARMS,
    SOURCES,
    TASKS,
    VERSIONS,
    accelerated,
    expected,
    mode,
    orders,
    route,
)
from docs.benchmarks.development377.tasks import CATALOGS, HERE, check_file
from examples.catalog_counts import read_table, write_map

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def sources():
    return {path: sha(ROOT / path) for path in SOURCES}


def wheel_id(folder):
    (wheel,) = (folder / "wheels").glob("*.whl")
    (lib,) = (folder / "site/rastropy").glob("_native*.so")
    return dict(wheel=sha(wheel), native=sha(lib))


def bindings():
    return (
        connect.read_table_fits,
        connect.table_to_hdu,
        connect.np,
        np.isnan,
        connect.fits_open,
        fitsrec.FITS_rec.field,
        Table.__dict__["read"],
    )


def scope(api, arm):
    if api is None:
        return nullcontext()
    if mode(arm) == "prior":
        return api.accelerate_fits_tables()
    require(mode(arm) == "current", "scope")
    return api.accelerate_fits_tables(masks=True)


def collect(source, ref, arm, api, trace, tier, target):
    case = CATALOGS[tier]
    before = bindings()
    require(not target.exists(), "existing output")
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as notes,
        api.capture_dispatch() if api and trace else nullcontext() as audit,
        io.StringIO() as stream,
        redirect_stdout(stream),
    ):
        warnings.simplefilter("always")
        c, t = CPU(), WALL()
        with scope(api, arm):
            result = read_table(source, case.hdu)
        read_ns, read_cpu = WALL() - t, CPU() - c
        count = write_map(result, target, case.ra, case.dec)
        elapsed, cost = WALL() - t, CPU() - c
        info = projection(result, count, target, tier, ref, notes)
        require(info == expected(tier), (tier, arm, info, expected(tier)))
        require(not stream.closed and not stream.getvalue(), "unexpected stdout")
        require(bindings() == before, "scope restoration")
        target.unlink()
        del result
    gc.collect()
    return dict(
        wall=dict(read=read_ns, map=elapsed),
        cpu=dict(read=read_cpu, map=cost),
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
            changes = [a is not b for a, b in zip(bindings(), original, strict=True)]
            require(changes == [True, True, False, False, False, False, False], "scope bindings")
    else:
        require("rastropy" not in sys.modules, "reference imported Rastropy")
    require(bindings() == original, "binding drift")
    ref = truth(tier)
    os.chdir(folder)
    source = folder / "inputs" / CATALOGS[tier].filename
    target = folder / f"result-{os.getpid()}.fits"
    modules = (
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
        inputs=check_file(source, CATALOGS[tier]),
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
        sample = collect(source, ref, arm, api, trace, tier, target)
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
    gate = digest(canonical(expected(tier)))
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
    require(
        all(
            (wheel_id(folder) if accelerated(k) else None) == v["wheel"]
            for k, v in doc["workers"].items()
        ),
        "binary drift",
    )
    require(host() == doc["host"] and sources() == doc["sources"], "source drift")
    require(
        check_file(folder / "inputs" / CATALOGS[tier].filename, CATALOGS[tier]) == ref["inputs"],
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

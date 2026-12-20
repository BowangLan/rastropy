"""Preserve the original clock and change only the post-timing no-fit comparison."""

import gc
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl, core, methods
from astropy.utils import data

from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import outcome, snapshot
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.eclipse_selection.study import (
    ARMS,
    check_science,
    decide,
    inputs,
    rows,
)
from docs.benchmarks.keller_sample.worker import bindings
from examples import keller_population as app

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def band_search(t, flux, band, api):
    a, b = CPU(), WALL()
    model, p, w, df = app.prepare(t, flux, band)
    c, d = WALL(), CPU()
    before = snapshot(model, t, flux, p, w)
    e, f = CPU(), WALL()
    ctx = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with ctx:
        result = app.peak(model, t, p, w)
    candidate = app.candidate(result)
    g, h = WALL(), CPU()
    # The shared state recorder expects a reference period. Give it the
    # first solution itself and discard all reference-dependent fields.
    audited, missing = bridge.defined(result, (t, flux, p, w))
    measured = outcome((model, t, flux, p, w, df, candidate["days"], None), audited, before)
    for key in ("truth", "true", "recovered"):
        del measured[key]
    for tie in measured["ties"]:
        del tie["steps"]
    measured["candidate"] = candidate
    measured["no_fit"] = missing
    route = None
    if api:
        route = [ctx.accepted, ctx.declined, ctx.last_workers, ctx.restored]
        require(route == bridge.route(measured), "dispatch and restoration")
    return measured, dict(grid=[c - b, d - a], search=[g - f, h - e], route=route)


def worker(index, case, arm, site, smoke):
    require(__debug__ and arm in ARMS and "rastropy" not in sys.modules, "worker isolation")
    data.conf.allow_internet = False
    before = bindings()
    machine = host()
    api = native = build = None
    if arm == "rust":
        import rastropy as api
        from rastropy import _native

        lib = Path(_native.__file__).resolve()
        require(lib.is_relative_to(site.resolve()), "binary location")
        native = sha(lib)
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "release")
    stack = dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            mod.__name__: sha(Path(mod.__file__))
            for mod in (core, _impl, methods, np._core._multiarray_umath)
        },
    )
    require(stack["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "reference versions")
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        series, meta = inputs(index, case, *rows(index, smoke), smoke)
        gc.collect()
        values, clocks = {}, {}
        if series.info["eligible"]:
            for band in app.BANDS:
                values[band], clocks[band] = band_search(series.time, series.flux, band, api)
                require(bindings() == before, "bindings")
            require(digest(np.stack(series[:3])) == meta["fingerprint"], "photometry mutation")
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        decision = decide(values, meta["injection"]) if values else None
        science = dict(inputs=meta, bands=values, decision=decision)
        check_science(science, series, meta)
    require(not notes, [(n.category.__name__, str(n.message)) for n in notes])
    if arm == "stock":
        require("rastropy" not in sys.modules, "unexpected import")
    require(host() == machine and bindings() == before, "worker state")
    sample = dict(
        pid=os.getpid(),
        arm=arm,
        clocks=clocks,
        kib=peak,
        outcome=digest(canonical(science)),
    )
    return dict(
        host=machine, stack=stack, build=build, native=native, visit=sample, science=science
    )


if __name__ == "__main__":
    index, case, arm, site, mode = sys.argv[1:]
    require(mode in ("smoke", "full"), "mode")
    print(canonical(worker(int(index), case, arm, Path(site), mode == "smoke")).decode())

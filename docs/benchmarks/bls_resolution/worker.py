"""A fresh process using the same installed reference or one public Rust wheel."""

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

from docs.benchmarks.bls_resolution import study
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import outcome, snapshot
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.keller_sample.scoring import labels
from docs.benchmarks.keller_sample.worker import bindings
from examples import ztf_resolution as app

CPU, WALL = time.process_time_ns, time.perf_counter_ns


def one(t, flux, band, slot, name, api):
    a, b = CPU(), WALL()
    model, p, w, step = app.prepare(t, flux, band, slot)
    c, d = WALL(), CPU()
    prior = snapshot(model, t, flux, p, w)
    e, f = CPU(), WALL()
    ctx = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with ctx:
        result = app.original.peak(model, t, p, w)
    candidate = app.original.candidate(result)
    g, h = WALL(), CPU()
    checked, missing = bridge.defined(result, (t, flux, p, w))
    inputs = (model, t, flux, p, w, step, labels(name)["keller"], None)
    fields = outcome(inputs, checked, prior)
    fields["candidate"] = candidate
    record = dict(fit=fields, no_fit=missing)
    route = None
    if api:
        route = [ctx.accepted, ctx.declined, ctx.last_workers, ctx.restored]
        require(route == bridge.route(record), "unexpected route")
    clocks = dict(
        grid=[c - b, d - a], search=[g - f, h - e], route=route, digest=digest(canonical(record))
    )
    return record, clocks


def execute(index, arm, folder, practice):
    require("rastropy" not in sys.modules and __debug__, "worker isolation")
    data.conf.allow_internet = False
    machine = host()
    original = bindings()
    api = build = native = None
    if arm in study.RUST:
        import rastropy as api
        from rastropy import _native

        lib = Path(_native.__file__).resolve()
        require(lib.is_relative_to((folder / "site").resolve()), "wrong module")
        native = sha(lib)
        require(native == study.NATIVE, "release")
        build = _native.build_info()
    stack = dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            m.__name__: sha(Path(m.__file__))
            for m in (core, _impl, methods, np._core._multiarray_umath)
        },
    )
    require(digest(canonical(stack)) == study.STACK, "reference stack")
    require(bindings() == original, "import changed bindings")
    name = study.TARGETS[index]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        a, b = CPU(), WALL()
        t, flux, error = study.photometry(index, practice)
        gates = app.original.cuts(flux, error)
        c, d = WALL(), CPU()
        read = [c - b, d - a]
        records, clocks = {}, {}
        for key in study.keys(arm):
            records[key], clocks[key] = one(t, flux, key[:-1], int(key[-1]), name, api)
            require(bindings() == original, "binding changes")
        a, b = CPU(), WALL()
        chosen = study.select(records, arm)
        c, d = WALL(), CPU()
        selected = [c - b, d - a]
    require(api or "rastropy" not in sys.modules, "reference import")
    require(host() == machine and bindings() == original, "worker state")
    visit = dict(
        arm=arm,
        pid=os.getpid(),
        order=list(records),
        read=read,
        subsets=clocks,
        select=selected,
        winner=chosen,
        native=native,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    return dict(visit=visit, records=records, initial=gates, stack=stack, host=machine, build=build)


if __name__ == "__main__":
    target, arm, folder, mode = sys.argv[1:]
    require(mode in ("full", "practice"), "mode")
    print(canonical(execute(int(target), arm, Path(folder), mode == "practice")).decode())

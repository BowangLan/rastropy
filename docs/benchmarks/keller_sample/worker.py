"""One fresh process. Record both bands and check state outside the application clocks."""

import gc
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
from docs.benchmarks.eclipse_grid.study import ARMS, REFERENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import outcome, snapshot
from docs.benchmarks.keller_sample.archive import HERE
from docs.benchmarks.keller_sample.scoring import labels, score
from examples import keller_population as app

CPU = time.process_time_ns
WALL = time.perf_counter_ns


def bindings():
    return (
        _impl.bls_impl,
        methods.bls_impl,
        app.BoxLeastSquares.power,
        app.BoxLeastSquares.transit_mask,
    )


def run_band(name, t, flux, band, api):
    a, b = CPU(), WALL()
    model, p, w, df = app.prepare(t, flux, band)
    c, d = WALL(), CPU()
    before = snapshot(model, t, flux, p, w)
    e, f = CPU(), WALL()
    ctx = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with ctx:
        answer = app.peak(model, t, p, w)
    candidate = app.candidate(answer)
    g, h = WALL(), CPU()
    # Access the reference period only for the subsequent scoring and validation.
    inputs = (model, t, flux, p, w, df, labels(name)["keller"], None)
    values = outcome(inputs, answer, before)
    values["candidate"] = candidate
    route = None
    if api:
        route = [ctx.accepted, ctx.declined, ctx.last_workers, ctx.restored]
        require(route == [1, 0, 1, True], "native dispatch and restoration")
    clocks = dict(grid=[c - b, d - a], search=[g - f, h - e], route=route)
    return values, clocks


def worker(name, arm, site, smoke=False):
    require(__debug__ and arm in ARMS and "rastropy" not in sys.modules, "worker isolation")
    data.conf.allow_internet = False
    machine = host()
    original = bindings()
    api = binary = build = None
    if arm not in REFERENCE:
        import rastropy as api
        from rastropy import _native

        lib = Path(_native.__file__).resolve()
        require(lib.is_relative_to(site.resolve()), "installed release")
        binary = sha(lib)
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "optimization")
    stack = dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            m.__name__: sha(Path(m.__file__))
            for m in (core, _impl, methods, np._core._multiarray_umath)
        },
    )
    require(stack["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "pinned stack")
    gc.collect()
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        a, b = CPU(), WALL()
        t, flux, error = app.read(HERE / "epochs.csv", name)
        initial = app.cuts(flux, error)
        c, d = WALL(), CPU()
        if smoke:
            # Local plumbing test, never a scientific result.
            t = t * (6.0 / t[-1])
        clocks = dict(read=[c - b, d - a])
        bands = {}
        for band in app.BANDS:
            bands[band], clocks[band] = run_band(name, t, flux, band, api)
            require(bindings() == original, "changed bindings")
        science = dict(
            name=name, smoke=smoke, initial=initial, bands=bands, decision=score(name, bands)
        )
    require(not notes, [(n.category.__name__, str(n.message)) for n in notes])
    require(api or "rastropy" not in sys.modules, "reference isolation")
    require(host() == machine, "worker machine")
    entry = dict(
        arm=arm,
        clocks=clocks,
        kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        output=digest(canonical(science)),
    )
    return dict(host=machine, stack=stack, native=binary, build=build, visit=entry, science=science)


if __name__ == "__main__":
    name, arm, site, mode = sys.argv[1:]
    require(mode in ("smoke", "full"), "mode")
    print(canonical(worker(name, arm, Path(site), mode == "smoke")).decode())

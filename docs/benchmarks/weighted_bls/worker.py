"""One fresh process for two full grids using archived magnitude uncertainties."""

import gc
import os
import platform
import resource
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import _impl, core, methods
from astropy.utils import data

from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.bls_objective.worker import CPU, WALL, record
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.eclipse_selection.completion import bridge, ties
from docs.benchmarks.keller_sample.worker import bindings
from docs.benchmarks.weighted_bls import study
from examples.compare_bls_scores import peak
from examples.keller_population import candidate


def search(series, key, objective, api):
    t, x, error = series[:3]
    a, b = CPU(), WALL()
    p, widths, df = grid(key, np.ptp(t))
    model = BoxLeastSquares(t, x, dy=error)
    c, d = WALL(), CPU()
    args = (model, t, x, p, widths)
    before = snapshot(*args)
    require(model.dy.tobytes() == error.tobytes(), "exposure errors")
    e, f = CPU(), WALL()
    ctx = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with ctx:
        result = peak(model, t, p, widths, objective)
    chosen = candidate(result)
    g, h = WALL(), CPU()
    checked, missing = bridge.defined(result, (*args[1:], error))
    require(type(checked[0].objective) is str and checked[0].objective == objective, "score")
    capture = record if objective == "snr" else ties.record
    measured = capture((*args, df), checked, before)
    measured.update(candidate=chosen, no_fit=missing)
    route = None
    if api:
        route = [ctx.accepted, ctx.declined, ctx.last_workers, ctx.restored]
        require(route == bridge.route(measured), "dispatch and restoration")
    return measured, dict(grid=[c - b, d - a], search=[g - f, h - e], route=route)


def worker(index, objective, arm, site, practice):
    require(__debug__ and "rastropy" not in sys.modules, "worker isolation")
    data.conf.allow_internet = False
    before, machine = bindings(), host()
    api = native = build = None
    if study.timing.variant(arm):
        import rastropy as api
        from rastropy import _native

        lib = Path(_native.__file__).resolve()
        require(lib.is_relative_to(site.resolve()), "binary location")
        native, build = sha(lib), _native.build_info()
        study.base.check_build(build)
    stack = dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            mod.__name__: sha(Path(mod.__file__))
            for mod in (core, _impl, methods, np._core._multiarray_umath)
        },
    )
    require(digest(canonical(stack)) == study.base.STACK, "reference libraries")
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        gc.collect()
        a, b = CPU(), WALL()
        series = study.read(index, practice)
        c, d = WALL(), CPU()
        meta = study.metadata(index, practice, series)
        values, clocks = {}, dict(read=[c - b, d - a])
        for band in BANDS:
            values[band], clocks[band] = search(series, band, objective, api)
            require(bindings() == before, "bindings")
            require(digest(np.stack(series[:3])) == meta["fingerprint"], "photometry mutation")
        science = dict(inputs=meta, bands=values, decision=study.base.decision(values, meta))
        study.check_science(science, series, meta, objective)
    require(not notes, [(n.category.__name__, str(n.message)) for n in notes])
    require((api is None) == ("rastropy" not in sys.modules), "import state")
    require(host() == machine and bindings() == before, "worker state")
    visit = dict(
        arm=arm,
        pid=os.getpid(),
        clocks=clocks,
        native=native,
        kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        outcome=digest(canonical(science)),
    )
    study.base.check_visit(visit, arm, science)
    return dict(host=machine, stack=stack, build=build, visit=visit, science=science)


if __name__ == "__main__":
    index, objective, arm, path, mode = sys.argv[1:]
    require(mode in ("full", "practice") and objective in study.OBJECTIVES, "mode")
    event = worker(int(index), objective, arm, Path(path), mode == "practice")
    sys.stdout.buffer.write(canonical(event) + b"\n")

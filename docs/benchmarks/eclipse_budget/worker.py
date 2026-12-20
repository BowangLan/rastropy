"""Time the public file workflow. Account separately for the full-array audit."""

import gc
import os
import platform
import resource
import sys
import time
import warnings
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl, core, methods
from astropy.utils import data

from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_budget.study import ARMS
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.keller_sample.worker import bindings
from examples import ztf_eclipses as app

WALL = time.perf_counter_ns
CPU = time.process_time_ns


class Audit:
    """One hook immediately before and one immediately after each grid search."""

    def __init__(self):
        self.wall = self.cpu = 0
        self.routes = {}
        self.bands = {}
        self.prior = None
        self.original = bindings()

    def before(self, *args):
        a, b = CPU(), WALL()
        require(self.prior is None and bindings() == self.original, "state on entry")
        self.prior = snapshot(*args)
        self.wall += WALL() - b
        self.cpu += CPU() - a

    def check(self, name, band, args, output, scope):
        require(
            bindings() == self.original and self.prior == snapshot(*args), "changed inputs or model"
        )
        _, t, flux, p, w = args
        checked, missing = bridge.defined(output, (t, flux, p, w))
        result, k, mask = checked
        require(type(result.objective) is str and result.objective == "likelihood", "objective")
        require(
            type(mask) is np.ndarray and mask.shape == t.shape and mask.dtype == np.bool_, "mask"
        )
        require(all(not np.shares_memory(mask, x) for x in (t, flux, p, w)), "mask aliases input")
        ties = np.flatnonzero(result.power == result.power[k])
        require(len(ties) and ties[0] == k, "first maximum")
        hits = self.bands.setdefault(name, {})
        require(band not in hits, "duplicate grid")
        hits[band] = dict(
            input=digest(np.stack([t, flux])),
            state=digest(canonical(self.prior[0])),
            arrays={field: digest(result[field]) for field in SCIENCE},
            mask=digest(mask),
            periods=len(p),
            candidate=app.bls.candidate(output),
            maxima=len(ties),
            ties=digest(ties.astype("<i8", copy=False)),
            no_fit=len(missing),
            missing=digest(np.asarray(missing, dtype="<i8")),
        )
        route = None
        if scope is not None:
            route = [scope.accepted, scope.declined, scope.last_workers, scope.restored]
            require(route == (bridge.DELEGATED if missing else bridge.NATIVE), "dispatch")
        self.routes.setdefault(name, {})[band] = route
        self.prior = None

    def after(self, *args):
        a, b = CPU(), WALL()
        self.check(*args)
        self.wall += WALL() - b
        self.cpu += CPU() - a


def timings(total, audit):
    return dict(total=total, audit=audit, work=total - audit)


def worker(folder, arm):
    require(__debug__ and "rastropy" not in sys.modules and arm in ARMS, "worker isolation")
    data.conf.allow_internet = False
    machine = host()
    observer = Audit()
    rust = arm.startswith("rust")
    build = native = None
    if rust:
        from rastropy import _native

        code = Path(_native.__file__).resolve()
        require(code.is_relative_to((folder / "site").resolve()), "module path")
        build = _native.build_info()
        native = sha(code)
    stack = dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            mod.__name__: sha(Path(mod.__file__))
            for mod in (_impl, core, methods, np._core._multiarray_umath)
        },
    )
    screen = arm.split("_")[1] == "screen"
    source = folder / "batch.csv"
    output = folder / "csv" / f"{arm}.csv"
    initial = sha(source)
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        gc.collect()
        a, b = CPU(), WALL()
        rows = app.run(source, output, screen=screen, rust=rust, audit=observer)
        c, d = WALL(), CPU()
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    require(not notes, [(n.category.__name__, str(n.message)) for n in notes])
    require(("rastropy" in sys.modules) == rust, "stock imported Rastropy")
    require(
        machine == host() and bindings() == observer.original and observer.prior is None, "state"
    )
    require(initial == sha(source), "input file")
    outcome = dict(rows=rows, file=sha(output), bands=observer.bands)
    visit = dict(
        pid=os.getpid(),
        arm=arm,
        kib=peak,
        wall=timings(c - b, observer.wall),
        cpu=timings(d - a, observer.cpu),
        routes=observer.routes,
        digest=digest(canonical(outcome)),
    )
    return dict(
        host=machine,
        stack=stack,
        build=build,
        native=native,
        input=initial,
        outcome=outcome,
        visit=visit,
    )


if __name__ == "__main__":
    sys.stdout.buffer.write(canonical(worker(Path(sys.argv[1]), sys.argv[2])) + b"\n")

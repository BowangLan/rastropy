"""A fresh interpreter, one discovery window and a streaming search in three ranges."""

import os
import sys
import time
import warnings
from pathlib import Path

from astropy.timeseries.periodograms.bls import _impl, methods
from astropy.utils import data

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.double_wd import audit, protocol
from docs.benchmarks.eclipse_grid.study import REFERENCE, canonical, digest
from examples import double_wd_search as app


def bindings():
    return (
        _impl.bls_impl,
        methods.bls_impl,
        app.BoxLeastSquares.power,
        app.BoxLeastSquares.transit_mask,
    )


def search(star, through, api, practice):
    saved = bindings()
    marks = [(time.process_time_ns(), time.perf_counter_ns())]
    first, t, x = app.observations(star, through)
    model = app.BoxLeastSquares(t, x)
    bands = {}
    routes = {}
    best = None
    record = dict(
        star=star,
        through=through,
        n=len(t),
        first=first,
        span=float(t[-1]),
        times=digest(t),
        values=digest(x),
        bands=bands,
    )
    marks.append((time.process_time_ns(), time.perf_counter_ns()))
    for key in app.RANGES:
        result, route = audit.fit_band(model, t, x, key, api, practice=practice)
        bands[key] = result
        routes[key] = route
        best = app.choose(best, result["peak"])
        if key == "long":
            record["standard"] = best
        elif key == "extension":
            record["extended"] = best
        require(saved == bindings(), "restore Astropy functions")
        marks.append((time.process_time_ns(), time.perf_counter_ns()))
    costs = {}
    for col, clock in enumerate(("cpu_ns", "wall_ns")):
        costs[clock] = {
            name: marks[j + 1][col] - marks[j][col]
            for j, name in enumerate(("prepare", *app.RANGES))
        }
    return dict(science=record, route=routes, costs=costs)


def worker(star, through, arm, practice, wheel):
    import resource

    data.conf.allow_internet = False
    require(star in protocol.STARS and through in protocol.YEARS, "target")
    saved = bindings()
    api, stack = protocol.runtime(wheel, arm)
    require(saved == bindings(), "import state")
    machine = protocol.machine()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        answer = search(star, through, api, practice)
    require(protocol.isolated() == (arm in REFERENCE), "stock isolation")
    require(machine == protocol.machine(), "execution host")
    return dict(
        arm=arm,
        practice=practice,
        pid=os.getpid(),
        stack=stack,
        host=machine,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        warnings=[[w.category.__name__, str(w.message)] for w in caught],
        **answer,
    )


if __name__ == "__main__":
    _, star, through, arm, mode, wheel = sys.argv
    require(mode in ("full", "practice"), "explicit measurement mode")
    print(canonical(worker(star, int(through), arm, mode == "practice", Path(wheel))).decode())

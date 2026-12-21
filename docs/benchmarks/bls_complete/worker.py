"""One source, two contiguous grids and one weighting and score choice per process."""

import gc
import json
import os
import resource
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares
from astropy.utils import data

from docs.benchmarks.bls_complete import study
from docs.benchmarks.bls_objective.worker import record
from docs.benchmarks.bls_wide.worker import CPU, WALL, reference
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.eclipse_selection.completion import bridge, ties
from docs.benchmarks.keller_sample.worker import bindings
from examples.compare_bls_scores import peak
from examples.keller_population import candidate


def search(series, key, setting, api, times, timed):
    t, x, error = series[:3]
    weighted, objective = study.pilot.SETTINGS[setting]
    if timed:
        a, b = CPU(), WALL()
    p, w, df = study.pilot.grid(key, np.ptp(t))
    model = BoxLeastSquares(t, x, dy=error if weighted else None)
    if timed:
        c, d = WALL(), CPU()
        times[key + "_grid"] = dict(cpu=d - a, wall=c - b)
    args = model, t, x, p, w
    before = snapshot(*args)
    require(model.dy.tobytes() == error.tobytes() if weighted else model.dy is None, "weights")
    if timed:
        a, b = CPU(), WALL()
    scope = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with scope:
        result = peak(model, t, p, w, objective)
    choice = candidate(result)
    if timed:
        c, d = WALL(), CPU()
        times[key] = dict(cpu=d - a, wall=c - b)
    checked, missing = bridge.defined(result, (*args[1:], error))
    require(not missing and checked[0].objective == objective, "defined score")
    require(all(np.isfinite(checked[0][k]).all() for k in SCIENCE), "finite fields")
    mask = checked[2]
    require(
        not any(
            np.shares_memory(a, mask) for a in (*args[1:], error, *(checked[0][k] for k in SCIENCE))
        ),
        "mask alias",
    )
    capture = record if objective == "snr" else ties.record
    measured = capture((*args, df), checked, before)
    measured.update(candidate=choice, no_fit=missing)
    route = None
    if api:
        route = [scope.accepted, scope.declined, scope.last_workers, scope.restored]
        require(route == [1, 0, 1, True], "Rust execution")
    return measured, route, [len(p), study.dense_count(series, p, w, weighted)]


def worker(index, setting, arm, site, practice):
    require(__debug__ and "rastropy" not in sys.modules, "separate process")
    data.conf.allow_internet = False
    machine, saved = host(), bindings()
    mode = study.pilot.variant(arm)
    stack = digest(canonical(reference()))
    require(stack == study.pilot.scores.STACK, "Python environment")
    api = build = native = counter = None
    if mode != "stock":
        import rastropy as api
        from rastropy import _native

        location = Path(_native.__file__).resolve()
        require(location.is_relative_to(site.resolve()), "native binary")
        native, build = sha(location), _native.build_info()
        require(
            build.pop("bls_wide_trials", None) == (0 if mode == "wide" else None), "trial build"
        )
        study.pilot.scores.check_build(build)
    else:
        require(practice, "untimed reference")
    times, routes, counts, values = {}, {}, {}, {}
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        gc.collect()
        if not practice:
            a, b = CPU(), WALL()
        series = study.population.read(index, practice)
        if not practice:
            c, d = WALL(), CPU()
            times["read"] = dict(cpu=d - a, wall=c - b)
        info = study.population.metadata(index, practice, series)
        for band in study.pilot.BANDS:
            values[band], routes[band], counts[band] = search(
                series, band, setting, api, times, not practice
            )
            require(bindings() == saved, "Astropy bindings")
            require(digest(np.stack(series[:3])) == info["fingerprint"], "photometry mutation")
        result = dict(
            inputs=info,
            bands=values,
            decision=study.pilot.scores.decision(values, info),
            counts=counts,
            weighted=study.pilot.SETTINGS[setting][0],
        )
        study.check_science(result, index, setting, practice)
        if api:
            after = _native.build_info()
            counter = after.pop("bls_wide_trials", None)
            require(after == build and sha(location) == native, "binary identity")
    require(not notes, [(n.category.__name__, str(n.message)) for n in notes])
    require((api is None) == ("rastropy" not in sys.modules), "imports")
    require(host() == machine and bindings() == saved, "worker state")
    visit = dict(
        index=index,
        setting=setting,
        arm=arm,
        pid=os.getpid(),
        host=machine,
        stack=stack,
        build=build,
        native=native,
        wide=counter,
        timings=times,
        routes=routes,
        kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        warnings=[],
        outcome=digest(canonical(result)),
    )
    return dict(visit=visit, science=result)


if __name__ == "__main__":
    index, setting, arm, folder, practice = sys.argv[1:]
    answer = worker(int(index), setting, arm, Path(folder), json.loads(practice))
    sys.stdout.buffer.write(canonical(answer) + b"\n")

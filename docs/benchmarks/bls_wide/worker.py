"""One isolated pass over the same 33 light curves and four BLS settings."""

import gc
import json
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
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import _impl, core, methods
from astropy.utils import data

from docs.benchmarks.bls_wide import study
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import layout, snapshot
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.keller_sample.worker import bindings
from examples.compare_bls_scores import peak

CPU, WALL = time.process_time_ns, time.perf_counter_ns


def reference():
    return dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            mod.__name__: sha(Path(mod.__file__))
            for mod in (core, _impl, methods, np._core._multiarray_umath)
        },
    )


def search(inputs, setting, api, timings):
    name, band, t, y, errors, p, d, ids = inputs
    weighted, objective = study.SETTINGS[setting]
    model = BoxLeastSquares(t, y, dy=errors if weighted else None)
    args = (model, t, y, p, d)
    before = snapshot(*args)
    input_sha = digest(np.stack((t, y, errors)))
    if weighted:
        require(model.dy.tobytes() == errors.tobytes(), "weight state")
    saved = bindings()
    if timings is not None:
        a, b = CPU(), WALL()
    ctx = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with ctx:
        output = peak(model, t, p, d, objective)
    if timings is not None:
        c, e = WALL(), CPU()
        timings["cpu"] += e - a
        timings["wall"] += c - b
    if api:
        require(
            (ctx.accepted, ctx.declined, ctx.last_workers, ctx.restored) == (1, 0, 1, True),
            "dispatch",
        )
    require(bindings() == saved and before == snapshot(*args), "caller state")
    require(digest(np.stack((t, y, errors))) == input_sha, "photometry mutation")
    checked, missing = bridge.defined(output, (t, y, p, d, errors))
    require(not missing, "no-fit trial")
    fit, k, mask = checked
    require(type(fit.objective) is str and fit.objective == objective, "objective")
    require(all(np.all(np.isfinite(fit[col])) for col in SCIENCE), "finite results")
    require(layout(mask)[:-1] == [[len(t)], [1], "|b1", 1287, "NoneType"], "mask layout")
    require(
        not any(np.shares_memory(a, mask) for a in (*args[1:], errors, *[fit[q] for q in SCIENCE])),
        "mask alias",
    )
    hashes = {col: digest(fit[col]) for col in SCIENCE}
    hashes["mask"] = digest(mask)
    return dict(
        name=name,
        band=band,
        weights=weighted,
        objective=objective,
        size=[len(t), len(p), len(d)],
        input=input_sha,
        state=digest(canonical(before[0])),
        ids=digest(ids),
        hashes=hashes,
        winner=int(k),
        days=float(fit.period[k]),
        original_index=int(ids[k]),
        inside=int(mask.sum()),
        center=float(fit.transit_time[k]),
        duration=float(fit.duration[k]),
        power=float(fit.power[k]),
        ties=int(np.sum(fit.power == fit.power[k])),
        dense=study.dense_count(t, y, errors, p, d, weighted),
    )


def run(arm, mark, site, practice=False):
    require(__debug__ and "rastropy" not in sys.modules, "isolated process")
    data.conf.allow_internet = False
    machine, original = host(), bindings()
    stack = digest(canonical(reference()))
    require(stack == study.scores.STACK, "reference stack")
    variant = study.variant(arm)
    api = native = build = wide = None
    if variant != "stock":
        import rastropy as api
        from rastropy import _native

        path = Path(_native.__file__).resolve()
        require(path.is_relative_to(site.resolve()), "native location")
        native = sha(path)
        build = _native.build_info()
        require(
            build.pop("bls_wide_trials", None) == (0 if variant == "wide" else None), "build mode"
        )
        study.scores.check_build(build)
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        trials = list(study.inputs(practice))
        gc.collect()
        cases = {}
        times = {}
        for key in study.SETTINGS:
            if mark >= 0:
                times[key] = {"cpu": 0, "wall": 0}
            cases[key] = [search(row, key, api, times.get(key)) for row in trials]
        if api:
            after = _native.build_info()
            wide = after.pop("bls_wide_trials", None)
            require(after == build and sha(path) == native, "build stable")
        require(host() == machine and bindings() == original, "binding state")
    require((api is None) == ("rastropy" not in sys.modules), "stock isolation")
    require(not captured, [(x.category.__name__, str(x.message)) for x in captured])
    visit = dict(
        arm=arm,
        round=mark,
        pid=os.getpid(),
        host=machine,
        stack=stack,
        build=build,
        native=native,
        timings=times,
        kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        calls=0 if not api else sum(map(len, cases.values())),
        wide=wide,
        warnings=[],
        outcome=digest(canonical(cases)),
    )
    return dict(visit=visit, cases=cases)


if __name__ == "__main__":
    arm, mark, site, practice = sys.argv[1:]
    doc = run(arm, int(mark), Path(site), json.loads(practice))
    sys.stdout.buffer.write(canonical(doc) + b"\n")

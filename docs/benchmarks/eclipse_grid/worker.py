"""One complete BLS search in a fresh interpreter. Only Rust visits import Rastropy."""

import gc
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from itertools import combinations
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl, core, methods
from astropy.utils import data

from benchmarks.keller_bls import BANDS, BoxLeastSquares, grid, inject, j1637_curve
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_grid.study import (
    ARMS,
    CASES,
    OLD,
    REFERENCE,
    SCIENCE,
    canonical,
    digest,
    verify_outcome,
)


def prepare(case):
    band = "short" if case == "short" else "long"
    if case == "j1637":
        t, flux = j1637_curve(OLD / "j1637.csv")
        model = BoxLeastSquares(t, flux)
        truth, eclipse = 0.04270769, None
    else:
        t, flux, eclipse = inject(band, 6.0 if case == "smoke" else 365.0, 421)
        model = BoxLeastSquares(t, flux, dy=0.01)
        truth = BANDS[band][3]
    periods, durations, step = grid(band, np.ptp(t))
    require((t.size, periods.size, durations.size) == CASES[case], "grid shape")
    return model, t, flux, periods, durations, step, truth, eclipse


def layout(a):
    require(type(a) is np.ndarray, "plain array")
    return [
        list(a.shape),
        list(a.strides),
        a.dtype.str,
        int(a.flags.num),
        type(a.base).__name__,
        digest(a if a.flags.c_contiguous else a.tobytes()),
    ]


def snapshot(model, t, flux, periods, durations):
    state = {k: None if v is None else layout(v) for k, v in vars(model).items()}
    args = [layout(a) for a in (t, flux, periods, durations)]
    return [state, args], tuple(map(id, vars(model).values()))


def outcome(inputs, output, before):
    model, t, flux, periods, durations, df, truth, eclipse = inputs
    result, k, mask = output
    require(before == snapshot(*inputs[:5]), "changed inputs or model")
    require(set(result) == {*SCIENCE, "objective"} and type(result.objective) is str, "fields")
    require(type(mask) is np.ndarray and mask.shape == t.shape and mask.dtype == np.bool_, "mask")
    fields = {name: layout(result[name]) for name in SCIENCE} | {"mask": layout(mask)}
    for name in SCIENCE:
        a = result[name]
        require(a.shape == periods.shape and a.dtype == np.float64, "output layout")
    arrays = [result[name] for name in SCIENCE]
    require(all(not np.shares_memory(a, b) for a, b in combinations(arrays, 2)), "shared outputs")
    require(
        all(not np.shares_memory(a, b) for a in arrays for b in (t, flux, periods, durations)),
        "shared input",
    )
    require(fields["period"][-1] == before[0][1][2][-1], "period order")
    peak = result.power[k]
    tied = np.flatnonzero(result.power == peak)
    require(0 < len(tied) <= 10000 and tied[0] == k, "first peak or pathological series")
    winners = []
    for index in tied:
        picked = model.transit_mask(
            t, result.period[index], result.duration[index], result.transit_time[index]
        )
        winners.append(
            dict(
                index=int(index),
                days=float(result.period[index]),
                steps=float(abs(1 / result.period[index] - 1 / truth) / df),
                mask=digest(picked),
            )
        )
    return dict(
        sizes=[t.size, periods.size, durations.size],
        input_sha256=digest(np.stack([t, flux])),
        state=digest(canonical(before[0])),
        layouts={key: v[:-1] for key, v in fields.items()},
        sha256={key: v[-1] for key, v in fields.items()},
        objective=result.objective,
        oversample=10,
        baseline_days=float(np.ptp(t)),
        widths=durations.tolist(),
        truth=truth,
        df=float(df),
        winner=k,
        ties=winners,
        peak=float(peak),
        recovered=winners[0]["steps"] <= 1.0,
        inside=int(mask.sum()),
        true=None if eclipse is None else int((mask & eclipse).sum()),
    )


def run(case, arm, index, site):
    require(__debug__ and arm in ARMS and case in CASES, "case")
    require("rastropy" not in sys.modules, "initial isolation")
    data.conf.allow_internet = False
    machine = host()
    bindings = (
        _impl.bls_impl,
        methods.bls_impl,
        BoxLeastSquares.power,
        BoxLeastSquares.transit_mask,
    )
    binary = build = scope = None
    if arm not in REFERENCE:
        import rastropy as api
        from rastropy import _native

        lib = Path(_native.__file__).resolve()
        require(lib.is_relative_to(site.resolve()), "wrong binary")
        binary = sha(lib)
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "release binary")
        scope = api.accelerate_transit_search(workers=1)
    stack = dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            m.__name__: sha(Path(m.__file__))
            for m in (core, _impl, methods, np._core._multiarray_umath)
        },
    )
    require(stack["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "pinned versions")
    inputs = prepare(case)
    model, t, _, periods, durations = inputs[:5]
    before = snapshot(*inputs[:5])
    gc.collect()
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        start_cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with scope or nullcontext():
            result = model.power(
                periods, durations, objective="likelihood", method="fast", oversample=10
            )
            k = int(np.argmax(result.power))
            mask = model.transit_mask(
                t, result.period[k], result.duration[k], result.transit_time[k]
            )
        wall = time.perf_counter_ns() - start
        cpu = time.process_time_ns() - start_cpu
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        science = outcome(inputs, (result, k, mask), before)
    require(not notes, [(n.category.__name__, str(n.message)) for n in notes])
    verify_outcome(case, science)
    require(
        bindings
        == (_impl.bls_impl, methods.bls_impl, BoxLeastSquares.power, BoxLeastSquares.transit_mask),
        "bindings",
    )
    route = [0, 0, 0]
    if scope:
        require(scope.restored, "scope exit")
        route = [scope.accepted, scope.declined, scope.last_workers]
    else:
        require("rastropy" not in sys.modules, "stock isolation")
    require(host() == machine, "worker environment")
    sample = dict(
        pid=os.getpid(),
        arm=arm,
        index=index,
        wall=wall,
        cpu=cpu,
        peak_kib=peak,
        route=route,
        outcome=digest(canonical(science)),
    )
    return dict(host=machine, site=binary, build=build, stack=stack, science=science, visit=sample)


if __name__ == "__main__":
    case, arm, index, site = sys.argv[1:]
    print(canonical(run(case, arm, int(index), Path(site))).decode())

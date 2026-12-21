"""One SNR visit. The two fresh reference arms never import the candidate."""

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

from docs.benchmarks.bls_objective import study
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import layout, snapshot
from docs.benchmarks.eclipse_selection.completion import bridge, ties
from docs.benchmarks.keller_sample.worker import bindings
from examples import compare_bls_scores as example
from examples import keller_population as app

WALL, CPU = time.perf_counter_ns, time.process_time_ns


def masks(t, period, center, width):
    """The stock relative-time mask, broadcast across a short batch of tied trials."""
    p = period[:, None]
    half = 0.5 * p
    distance = np.abs((t[None, :] - center[:, None] + half) % p - half)
    return distance < 0.5 * width[:, None]


def packed(model, t, result, ids, first):
    """Bound temporary memory even when millions of periods share the same score."""
    k = int(ids[0])
    rows = np.empty((len(ids), (len(t) + 7) // 8), dtype=np.uint8)
    for start in range(0, len(ids), ties.CHUNK):
        chunk = ids[start : start + ties.CHUNK]
        p = result.period[chunk]
        center = result.transit_time[chunk]
        w = result.duration[chunk]
        batch = masks(t, p, center, w)
        for j in (0, -1):
            expected = model.transit_mask(t, p[j], w[j], center[j])
            require(np.array_equal(expected, batch[j]), "Astropy mask agreement")
        if start == 0:
            require(np.array_equal(batch[0], first), "first membership")
        rows[start : start + len(chunk)] = np.packbits(batch, bitorder="little", axis=1)
    return dict(
        first=dict(index=k, days=float(result.period[k]), mask=digest(first)),
        count=len(ids),
        trials=ties.pack(np.packbits(result.power == result.power[k], bitorder="little")),
        periods_sha256=digest(result.period[ids]),
        membership=ties.pack(rows),
    )


def record(inputs, output, before):
    """The compact form of the existing tie record, extended to the SNR objective."""
    model, t, x, p, w, df = inputs
    result, k, mask = output
    require(type(result.objective) is str and result.objective == "snr", "objective")
    if np.count_nonzero(result.power == result.power[k]) <= ties.LIMIT:
        return ties.record(inputs, output, before)
    ids = np.flatnonzero(result.power == result.power[k])
    require(ids[0] == k and before == snapshot(model, t, x, p, w), "winner and state")
    require(type(mask) is np.ndarray and mask.shape == t.shape and mask.dtype == np.bool_, "mask")
    fields = {key: layout(result[key]) for key in SCIENCE} | {"mask": layout(mask)}
    require(fields["period"][-1] == before[0][1][2][-1], "period grid")
    return dict(
        sizes=[len(t), len(p), len(w)],
        input_sha256=digest(np.stack([t, x])),
        state=digest(canonical(before[0])),
        layouts={key: v[:-1] for key, v in fields.items()},
        sha256={key: v[-1] for key, v in fields.items()},
        objective=result.objective,
        oversample=10,
        baseline_days=float(np.ptp(t)),
        widths=w.tolist(),
        df=float(df),
        winner=k,
        ties=packed(model, t, result, ids, mask),
        peak=float(result.power[k]),
        inside=int(mask.sum()),
    )


def band_search(t, flux, band, api):
    a, b = CPU(), WALL()
    model, p, w, df = app.prepare(t, flux, band)
    c, d = WALL(), CPU()
    before = snapshot(model, t, flux, p, w)
    e, f = CPU(), WALL()
    ctx = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with ctx:
        result = example.peak(model, t, p, w, "snr")
    candidate = app.candidate(result)
    g, h = WALL(), CPU()
    verified, missing = bridge.defined(result, (t, flux, p, w))
    measured = record((model, t, flux, p, w, df), verified, before)
    measured.update(candidate=candidate, no_fit=missing)
    route = None
    if api:
        route = [ctx.accepted, ctx.declined, ctx.last_workers, ctx.restored]
        require(route == bridge.route(measured), "dispatch and restoration")
    return measured, dict(grid=[c - b, d - a], search=[g - f, h - e], route=route)


def worker(index, case, arm, site, practice):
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
        study.check_build(build)
    stack = dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            mod.__name__: sha(Path(mod.__file__))
            for mod in (core, _impl, methods, np._core._multiarray_umath)
        },
    )
    require(digest(canonical(stack)) == study.STACK, "reference libraries")
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        gc.collect()
        a, b = CPU(), WALL()
        series, meta = study.prepare(index, case, practice)
        c, d = WALL(), CPU()
        values, clocks = {}, dict(read=[c - b, d - a])
        if series.info["eligible"]:
            for band in app.BANDS:
                values[band], clocks[band] = band_search(series.time, series.flux, band, api)
                require(bindings() == before, "bindings")
            require(digest(np.stack(series[:3])) == meta["fingerprint"], "photometry mutation")
        science = dict(inputs=meta, bands=values, decision=study.decision(values, meta))
        study.check_science(science, series, meta)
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
    study.check_visit(visit, arm, science)
    return dict(host=machine, stack=stack, build=build, visit=visit, science=science)


if __name__ == "__main__":
    index, case, arm, path, mode = sys.argv[1:]
    require(mode in ("full", "practice"), "mode")
    data_out = worker(int(index), case, arm, Path(path), mode == "practice")
    sys.stdout.buffer.write(canonical(data_out) + b"\n")

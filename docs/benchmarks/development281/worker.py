"""One arm, one interpreter. Exercise the public APIs and verify obtained values."""

import gc
import hashlib
import importlib.metadata
import os
import resource
import sys
import time
import warnings
from contextlib import ExitStack, contextmanager
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.cosmology import FLRW
from astropy.cosmology import FlatLambdaCDM as Model
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp
from protocol import CASES, INPUT, QUERIES, SCALES, SCOPED, WRAPPERS, prior, require, sha

from docs.benchmarks.development264.lensing import replay
from docs.benchmarks.development275.consumer.chain import trace_grids


def bindings():
    return (
        Model.__init__,
        Model.__post_init__,
        tuple(vars(FLRW)),
        tuple(vars(Model)),
        *(getattr(Model, k) for k in SCALES),
        CosmoInterp._interpolate_comoving_distance,
        *(getattr(CosmoInterp, k) for k in QUERIES),
    )


def describe(seen):
    return [[w.category.__module__, w.category.__name__, str(w.message)] for w in seen]


@contextmanager
def measured(task, arm, gate, row):
    before = bindings()
    with ExitStack() as observe:
        tracer = {}
        grid = None
        if arm in SCOPED:
            import rastropy as rt

            if gate:
                tracer = observe.enter_context(rt.capture_dispatch())
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with ExitStack() as stack:
            if arm in SCOPED:
                if task != "sdss":
                    stack.enter_context(rt.accelerate_flat_models())
                    if arm == "current":
                        stack.enter_context(rt.accelerate_hubble_scales())
                if task in ("lens", "sdss"):
                    grid = stack.enter_context(rt.accelerate_lensing())
                    if arm == "current":
                        stack.enter_context(rt.accelerate_lensing_distances())
            yield start
        row["wall_ns"] = time.perf_counter_ns() - start
        row["cpu_ns"] = time.process_time_ns() - cpu
    row["rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    row["restored"] = bindings() == before
    row["calls"] = {":".join(k): n for k, n in tracer.items()}
    row["grid"] = None if grid is None else grid.snapshot()


def notebook(path, arm, gate):
    setup, mock, sampling, plot = replay.program(path)
    ns = {}
    row = {"trace": {}}
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        exec(setup, ns)
        from lenstronomy.Cosmo.kde_likelihood import KDELikelihood

        require(ns["FlatLambdaCDM"] is Model, "constructor identity")
        before = (KDELikelihood.logLikelihood, CosmoInterp._interpolate_comoving_distance)
        with trace_grids(gate, row["trace"]):
            with measured("lens", arm, gate, row) as start:
                exec(mock, ns)
                prepared = time.perf_counter_ns()
                exec(sampling, ns)
                fitted = time.perf_counter_ns()
                exec(plot, ns)
                ns["plt"].gcf().canvas.draw()
        require(
            before == (KDELikelihood.logLikelihood, CosmoInterp._interpolate_comoving_distance),
            "lens restoration",
        )
        row["phases"] = [prepared - start, fitted - prepared, row["wall_ns"] - (fitted - start)]
        result = replay.observe(ns, None)
        result["warnings"] = describe(seen)
    row["result"] = result
    return row


def scales(data):
    h, d, t = np.empty((3, len(data)))
    for i, (_, rate, matter) in enumerate(data):
        model = Model(H0=rate, Om0=matter)
        h[i] = model.h
        d[i] = model.hubble_distance.value
        t[i] = model.hubble_time.value
    return (h, d, t), model


def lens_plane(z):
    model = Model(H0=70, Om0=0.3)
    grid = CosmoInterp(model, z_stop=6.0, num_interp=1024)
    ds, dds = np.empty((2, len(z)))
    for i, source in enumerate(z):
        ds[i] = grid.angular_diameter_distance(source).value
        dds[i] = grid.angular_diameter_distance_z1z2(0.05, source).value
    return (ds, dds), grid


def catalog(task, data, arm, gate):
    row = {}
    sdss = task == "sdss"
    op = lens_plane if sdss else scales
    gc.collect()
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        with measured(task, arm, gate, row):
            arrays, last = op(data)
    if sdss:
        model = last._cosmo
        start = time.perf_counter_ns()
        reference = (
            last.angular_diameter_distance(data).value,
            last.angular_diameter_distance_z1z2(0.05, data).value,
        )
    else:
        model = last
        require(
            model.hubble_distance.unit is u.Mpc and model.hubble_time.unit is u.Gyr, "output units"
        )
        rate = data[:, 1]
        start = time.perf_counter_ns()
        reference = (rate / 100.0, (299792458.0 / rate) * 0.001, (1.0 / rate) * 977.7922216807891)
    row["numpy_ns"] = time.perf_counter_ns() - start
    for x, y in zip(arrays, reference, strict=True):
        require(x.tobytes() == y.tobytes() and np.isfinite(x).all(), "vector check")
    row["result"] = dict(
        draws=len(data),
        columns=[replay.array(a) for a in arrays],
        last=repr(model),
        keys=list(vars(model)),
        warnings=describe(seen),
        inputs=hashlib.sha256(data.tobytes()).hexdigest(),
    )
    return row


def main():
    task, arm, source, target, *flags = sys.argv[1:]
    gate = flags == ["--gate"]
    path = Path(source)
    require((not flags or gate) and task in CASES and arm in prior.ARMS, "arguments")
    require(sha(path) == INPUT[task] and "rastropy" not in sys.modules, "input or isolation")
    entry = dict(
        task=task,
        arm=arm,
        gate=gate,
        cpus=sorted(os.sched_getaffinity(0)),
        versions={p: importlib.metadata.version(p) for p in replay.PACKAGES},
        native=None,
        wrappers=None,
        input=INPUT[task],
        rows={},
    )
    if arm in SCOPED:
        from rastropy import _native

        native = Path(_native.__file__)
        require(_native.build_info()["profile"] == "release", "native build")
        entry.update(native=sha(native), wrappers={k: sha(native.with_name(k)) for k in WRAPPERS})
    if task == "lens":
        entry["rows"]["notebook"] = notebook(path, arm, gate)
    else:
        data = np.fromfile(path, dtype="<f8")
        if task != "sdss":
            data = data.reshape(prior.N, 3)
        data.flags.writeable = False
        for k, n in CASES[task].items():
            entry["rows"][k] = catalog(task, data[:n], arm, gate)
        require(hashlib.sha256(data.tobytes()).hexdigest() == INPUT[task], "input mutation")
    require(
        sha(path) == INPUT[task] and ("rastropy" in sys.modules) == (arm in SCOPED), "isolation"
    )
    with Path(target).open("xb") as f:
        f.write(prior.canonical(entry) + b"\n")


if __name__ == "__main__":
    main()

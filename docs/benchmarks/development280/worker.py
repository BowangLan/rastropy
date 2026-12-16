"""One isolated cosmology worker. Only explicitly scoped arms import Rastropy."""

import argparse
import gc
import hashlib
import importlib.metadata
import os
import resource
import sys
import time
import warnings
from contextlib import ExitStack, contextmanager, nullcontext
from pathlib import Path

import numpy as np
from astropy.cosmology import FlatLambdaCDM as Model
from design import ARMS, CASES, DRAWS, NOTEBOOK, ROUTED, N, canonical, require, sha

from docs.benchmarks.development264.lensing import replay
from docs.benchmarks.development275.consumer.chain import trace_grids


def describe(warnings_seen):
    return [
        [type(w.message).__module__, type(w.message).__name__, str(w.message)]
        for w in warnings_seen
    ]


def bindings():
    return (
        Model.__init__,
        Model.__post_init__,
        Model.critical_density0,
        Model._optimize_flat_norad,
        tuple(vars(Model)),
    )


@contextmanager
def measured(arm, gate, row, lens=False):
    before = bindings()
    scoped = arm in ROUTED
    tracing = nullcontext()
    if scoped:
        import rastropy

        if gate:
            tracing = rastropy.capture_dispatch()
    with tracing as trace:
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with ExitStack() as stack:
            if arm == "current":
                stack.enter_context(rastropy.accelerate_flat_models())
            if arm == "previous":
                prior = stack.enter_context(rastropy.reuse_density_units())
            if scoped and lens:
                grid = stack.enter_context(rastropy.accelerate_lensing())
            yield start
        row["wall_ns"] = time.perf_counter_ns() - start
        row["cpu_ns"] = time.process_time_ns() - cpu
    row["rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    require(bindings() == before, "class state after exit")
    row["calls"] = {
        backend + ":" + reason: count
        for (op, backend, reason), count in (trace or {}).items()
        if op == "cosmology.FlatLambdaCDM.__init__"
    }
    row["prior"] = prior.snapshot() if arm == "previous" else None
    if lens:
        row["grid"] = grid.snapshot() if scoped else None


def notebook(path, arm, gate):
    setup, mock, sampling, plot = replay.program(path)
    ns = {}
    row = {"trace": {}}
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        exec(setup, ns)
        from lenstronomy.Cosmo.cosmo_interp import CosmoInterp
        from lenstronomy.Cosmo.kde_likelihood import KDELikelihood

        require(ns["FlatLambdaCDM"] is Model, "constructor identity")
        before = (KDELikelihood.logLikelihood, CosmoInterp._interpolate_comoving_distance)
        with trace_grids(gate, row["trace"]):
            with measured(arm, gate, row, lens=True) as start:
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


def summarize(weight, density):
    ordered = np.argsort(density, kind="stable")
    cumulative = np.cumsum(weight[ordered])
    positions = np.searchsorted(cumulative, cumulative[-1] * np.array([0.16, 0.5, 0.84]))
    return density[ordered[positions]]


def compute(data):
    weight, hubble, matter = data.T
    critical = np.empty(len(data))
    density = np.empty(len(data))
    for j, (h, m) in enumerate(zip(hubble, matter, strict=True)):
        model = Model(H0=h, Om0=m)
        critical[j] = model.critical_density0.value
        density[j] = model.Om0 * critical[j]
    return critical, density, summarize(weight, density), model


def direct(data):
    weight, hubble, matter = data.T
    critical = (3.0 * (hubble * hubble) / (8.0 * np.pi * 6.67430e-11)) * 1.0502650402891521e-42
    density = matter * critical
    return critical, density, summarize(weight, density)


def survey(data, arm, gate):
    row = {}
    gc.collect()
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        with measured(arm, gate, row):
            critical, density, quantiles, last = compute(data)
    # Same numerical output without a cosmology object. Time separately.
    start = time.perf_counter_ns()
    arrays = direct(data)
    row["numpy_ns"] = time.perf_counter_ns() - start
    for a, b in zip((critical, density, quantiles), arrays, strict=True):
        require(a.tobytes() == b.tobytes() and np.isfinite(a).all(), "direct calculation")
    require(
        type(last) is Model
        and last.critical_density0.unit == last_unit()
        and last.H0.value == data[-1, 1]
        and last.Om0 == data[-1, 2],
        "final model",
    )
    row["result"] = dict(
        draws=len(data),
        weight=int(data[:, 0].sum()),
        critical=replay.array(critical),
        matter=replay.array(density),
        quantiles=[float(v).hex() for v in quantiles],
        last=repr(last),
        last_keys=list(vars(last)),
        warnings=describe(seen),
        inputs=hashlib.sha256(data.tobytes()).hexdigest(),
    )
    return row


def last_unit():
    from astropy import units as u

    return u.g / u.cm**3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=CASES)
    parser.add_argument("arm", choices=ARMS)
    parser.add_argument("path", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    require(__debug__ and "rastropy" not in sys.modules, "unscoped process start")
    expected = NOTEBOOK if args.task == "lens" else DRAWS
    require(sha(args.path) == expected, "input hash")
    entry = dict(
        arm=args.arm,
        task=args.task,
        gate=args.gate,
        input=expected,
        cpus=sorted(os.sched_getaffinity(0)),
        native=None,
        wrapper=None,
        versions={p: importlib.metadata.version(p) for p in replay.PACKAGES},
        rows={},
    )
    if args.arm in ROUTED:
        import rastropy
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "native profile")
        entry.update(
            native=sha(Path(_native.__file__)),
            wrapper=sha(Path(rastropy.__file__).with_name("_flat_models.py")),
        )
    if args.task == "lens":
        entry["rows"]["notebook"] = notebook(args.path, args.arm, args.gate)
    else:
        data = np.fromfile(args.path, dtype="<f8").reshape(N, 3)
        data.flags.writeable = False
        for label, n in CASES[args.task].items():
            entry["rows"][label] = survey(data[:n], args.arm, args.gate)
        require(hashlib.sha256(data.tobytes()).hexdigest() == DRAWS, "mutated draws")
    require(sha(args.path) == expected, "changed input")
    require(("rastropy" in sys.modules) == (args.arm in ROUTED), "reference isolation")
    with args.output.open("xb") as f:
        f.write(canonical(entry) + b"\n")


if __name__ == "__main__":
    main()

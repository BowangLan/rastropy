"""Run one arm with a fresh RNG, interpreter, script namespace and scope."""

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
from astropy.cosmology import FlatLambdaCDM
from hierarc.Likelihood.hierarchy_likelihood import LensLikelihood
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp
from lenstronomy.Cosmo.kde_likelihood import KDELikelihood
from study import ARMS, CASES, ROOT, ROUTED, WRAPPERS, require, sha

from docs.benchmarks.development264.lensing import replay
from docs.benchmarks.development275.consumer.chain import trace_grids
from docs.benchmarks.development280.design import canonical
from examples import lens_predictions


@contextmanager
def likelihood_trace(trace):
    """Observe inputs and scalar results just outside lenstronomy."""
    from hierarc.Likelihood.LensLikelihood.ddt_dd_kde_likelihood import DdtDdKDELikelihood

    original = DdtDdKDELikelihood.log_likelihood
    digest = hashlib.sha256()
    count = 0

    def observe(self, ddt, dd, aniso_scaling=None):
        nonlocal count
        answer = original(self, ddt, dd, aniso_scaling)
        require(type(answer) is np.float64, "likelihood type")
        digest.update(np.asarray([dd, ddt, answer], dtype="<f8").tobytes())
        count += 1
        return answer

    predict = LensLikelihood.hyper_param_likelihood
    inputs = hashlib.sha256()
    predictions = 0

    def seen(lens, ddt, dd, delta_lum_dist, *args, **kwargs):
        nonlocal predictions
        values = (ddt, dd, delta_lum_dist)
        require(all(type(v) is np.float64 for v in values), "prediction type")
        inputs.update(np.asarray(values, dtype="<f8").tobytes())
        predictions += 1
        return predict(lens, ddt, dd, delta_lum_dist, *args, **kwargs)

    LensLikelihood.hyper_param_likelihood = seen
    DdtDdKDELikelihood.log_likelihood = observe
    try:
        yield
    finally:
        LensLikelihood.hyper_param_likelihood = predict
        DdtDdKDELikelihood.log_likelihood = original
        trace["predictions"] = dict(count=predictions, sha256=inputs.hexdigest())
        trace["likelihood"] = dict(count=count, sha256=digest.hexdigest())


def bindings():
    return (
        FlatLambdaCDM.__init__,
        FlatLambdaCDM.__post_init__,
        *(getattr(FlatLambdaCDM, name) for name in ("h", "hubble_time", "hubble_distance")),
        CosmoInterp._interpolate_comoving_distance,
        CosmoInterp.angular_diameter_distance,
        CosmoInterp.angular_diameter_distance_z1z2,
        KDELikelihood.logLikelihood,
        LensLikelihood.lens_log_likelihood,
        LensLikelihood.hyper_param_likelihood,
    )


def execute(task, arm, path, gate):
    name, _, expected, n = CASES[task]
    book = name is None
    require(
        arm in ARMS and sha(path) == expected and "rastropy" not in sys.modules, "worker admission"
    )
    row = dict(
        task=task,
        arm=arm,
        gate=gate,
        input=expected,
        versions={p: importlib.metadata.version(p) for p in replay.PACKAGES},
        cpus=sorted(os.sched_getaffinity(0)),
        native=None,
        trace={},
    )
    before = bindings()
    if arm in ROUTED:
        import rastropy as rt
        from rastropy import _native

        native = Path(_native.__file__)
        require(_native.build_info()["profile"] == "release", "build")
        require(
            all(sha(native.with_name(k)) == sha(ROOT / "src/rastropy" / k) for k in WRAPPERS),
            "wrappers",
        )
        row["native"] = sha(native)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        if book:
            ns = {}
            setup, mock, sampling, plot = replay.program(path)
            exec(setup, ns)
            require(ns["FlatLambdaCDM"] is FlatLambdaCDM, "model")
        with ExitStack() as audit:
            counts = {}
            grid = None
            if gate:
                if arm in ROUTED:
                    counts = audit.enter_context(rt.capture_dispatch())
                if book:
                    audit.enter_context(trace_grids(True, row["trace"]))
                audit.enter_context(likelihood_trace(row["trace"]))
            cpu = time.process_time_ns()
            start = time.perf_counter_ns()
            with ExitStack() as stack:
                if arm in ROUTED:
                    stack.enter_context(rt.accelerate_flat_models())
                    stack.enter_context(rt.accelerate_hubble_scales())
                    grid = stack.enter_context(rt.accelerate_lensing())
                    stack.enter_context(rt.accelerate_lensing_distances())
                    stack.enter_context(rt.accelerate_lensing_kde())
                    if arm == "current":
                        stack.enter_context(rt.accelerate_lens_predictions())
                if book:
                    exec(mock, ns)
                    t1 = time.perf_counter_ns()
                    exec(sampling, ns)
                    t2 = time.perf_counter_ns()
                    exec(plot, ns)
                    ns["plt"].gcf().canvas.draw()
                else:
                    dd, ddt = lens_predictions.load(name, path)
                    t1 = time.perf_counter_ns()
                    result = lens_predictions.scan(name, dd, ddt)
            end = time.perf_counter_ns()
            row.update(
                cpu=time.process_time_ns() - cpu,
                wall=end - start,
                phases=[t1 - start, t2 - t1, end - t2] if book else [t1 - start, end - t1],
            )
        if book:
            data = replay.observe(ns, None)
        else:
            require(
                dd.shape == ddt.shape == (n,)
                and result.shape == (32, 2)
                and np.isfinite(result).all(),
                "scan shape or values",
            )
            data = dict(
                lens=name,
                dd=replay.array(dd),
                ddt=replay.array(ddt),
                grid=replay.array(result),
                values=result.tolist(),
            )
        data["warnings"] = [
            [w.category.__module__, w.category.__name__, str(w.message)] for w in seen
        ]
    require(
        sha(path) == expected and ("rastropy" in sys.modules) == (arm in ROUTED), "input or import"
    )
    row.update(
        result=data,
        restored=bindings() == before,
        calls={":".join(k): v for k, v in counts.items()},
        grid=grid.snapshot() if grid is not None else None,
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    return row


if __name__ == "__main__":
    task, arm, path, target, gate = sys.argv[1:]
    result = execute(task, arm, Path(path), gate == "gate")
    with Path(target).open("xb") as dest:
        dest.write(canonical(result))

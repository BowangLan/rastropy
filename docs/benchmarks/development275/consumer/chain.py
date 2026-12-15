"""Fresh-process replay of the original three-lens cosmography notebook."""

import argparse
import contextlib
import hashlib
import importlib.metadata
import json
import os
import platform
import resource
import sys
import warnings
from pathlib import Path
from time import perf_counter_ns

from docs.benchmarks.development264.lensing import replay

HERE = Path(__file__).resolve().parent
BACKENDS = ("stock", "repeat", "density", "grid")


def sha(path):
    return replay.sha(Path(path).read_bytes())


@contextlib.contextmanager
def trace_grids(enabled, log):
    """Untimed only. Observe the interpolator after each likelihood construction."""
    if not enabled:
        yield
        return
    import numpy as np
    from hierarc.Likelihood.cosmo_likelihood import CosmoLikelihood

    method = CosmoLikelihood.cosmo_instance
    state = hashlib.sha256()
    n = 0

    def observe(self, kwargs_cosmo):
        nonlocal n
        obj = method(self, kwargs_cosmo)
        f = obj._comoving_distance_interpolation_func
        model = obj._cosmo
        assert type(model) is ns_class and model is obj._comoving_interp._cosmo
        state.update(np.array([model.H0.value, model.Om0, model.Ode0, obj.Ok0]).tobytes())
        for a in (f.x, f.y, f._y):
            assert a.size == 101 and a.dtype == np.float64
            state.update(repr((a.shape, a.strides, a.flags.num, type(a.base))).encode())
            state.update(a.tobytes())
        n += 1
        return obj

    from astropy.cosmology import FlatLambdaCDM as ns_class

    CosmoLikelihood.cosmo_instance = observe
    try:
        yield
    finally:
        unchanged = CosmoLikelihood.cosmo_instance is observe
        CosmoLikelihood.cosmo_instance = method
        assert unchanged
        log.update(count=n, digest=state.hexdigest())


def run(notebook, backend, audit):
    code = replay.program(notebook)
    ns = {}
    trace = {}
    enabled = backend in ("grid", "density")
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        exec(code[0], ns)
        from lenstronomy.Cosmo.cosmo_interp import CosmoInterp
        from lenstronomy.Cosmo.kde_likelihood import KDELikelihood

        cls = ns["FlatLambdaCDM"]
        before = (KDELikelihood.logLikelihood, CosmoInterp._interpolate_comoving_distance)
        prior = vars(cls).get("critical_density0")
        native = None
        if enabled:
            import rastropy
            from rastropy import _native

            assert _native.build_info()["profile"] == "release"
            native = sha(_native.__file__)
        else:
            assert "rastropy" not in sys.modules
        with trace_grids(audit, trace):
            cpu = os.times()
            start = perf_counter_ns()
            with contextlib.ExitStack() as stack:
                if enabled:
                    density = stack.enter_context(rastropy.reuse_density_units())
                if backend == "grid":
                    grid = stack.enter_context(rastropy.accelerate_lensing())
                exec(code[1], ns)
                mock = perf_counter_ns()
                exec(code[2], ns)
                sample = perf_counter_ns()
                exec(code[3], ns)
                ns["plt"].gcf().canvas.draw()
            end = perf_counter_ns()
            stop = os.times()
        assert before == (KDELikelihood.logLikelihood, CosmoInterp._interpolate_comoving_distance)
        assert vars(cls).get("critical_density0") is prior
        if not enabled:
            assert "rastropy" not in sys.modules
        else:
            assert density.restored
            if backend == "grid":
                assert grid.restored
        observed = replay.observe(ns, None)
        observed["warnings"] = [[w.category.__name__, str(w.message)] for w in messages]
    return dict(
        backend=backend,
        audit=audit,
        grids=trace,
        native=native,
        density=density.snapshot() if enabled else None,
        grid=grid.snapshot() if backend == "grid" else None,
        lock=sha(HERE / "uv.lock"),
        runner=sha(__file__),
        program=sha(replay.__file__),
        notebook=sha(notebook),
        python=platform.python_version(),
        versions={k: importlib.metadata.version(k) for k in replay.PACKAGES},
        cpus=sorted(os.sched_getaffinity(0)),
        mock_ns=mock - start,
        sample_ns=sample - mock,
        draw_ns=end - sample,
        total_ns=end - start,
        cpu_s=stop.user + stop.system - cpu.user - cpu.system,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        observed=observed,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notebook", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("backend", choices=BACKENDS)
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    result = run(args.notebook, args.backend, args.audit)
    with args.output.open("x") as f:
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False), file=f)

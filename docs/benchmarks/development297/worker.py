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

import emcee
import numpy as np
from astropy.cosmology import FlatLambdaCDM
from hierarc.Likelihood.hierarchy_likelihood import LensLikelihood
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp
from lenstronomy.Cosmo.kde_likelihood import KDELikelihood
from study import ARMS, BATCH, CASES, ROOT, ROUTED, WRAPPERS, require, sha

from docs.benchmarks.development264.lensing import replay
from docs.benchmarks.development280.design import canonical
from examples import lens_ensemble


@contextmanager
def observe(trace, batch):
    """Hash physical values in walker order, independent of representation."""
    from emcee.moves.red_blue import RedBlueMove
    from hierarc.Likelihood.cosmo_likelihood import CosmoLikelihood
    from hierarc.Likelihood.LensLikelihood.ddt_dd_kde_likelihood import DdtDdKDELikelihood

    hashes = {k: hashlib.sha256() for k in ("grids", "terms", "moves")}
    counts = dict.fromkeys(hashes, 0)

    def grid(p, knots, y):
        counts["grids"] += 1
        for a in (p, knots, y):
            hashes["grids"].update(np.asarray(a, dtype="<f8").tobytes())

    def term(ddt, dd, modulus, x, y, logp):
        counts["terms"] += 1
        hashes["terms"].update(np.asarray([ddt, dd, modulus, x, y, logp], dtype="<f8").tobytes())

    def native(parameters, knots, grids, values, logp):
        for p, g, row, terms in zip(parameters, grids, values, logp, strict=True):
            grid(p, knots, g)
            for (delay, d, lum, anchor), score in zip(row, terms, strict=True):
                delta = 5 * np.log10(lum) - 5 * np.log10(anchor)
                term(delay, d, delta, d, delay, score)

    instance = CosmoLikelihood.cosmo_instance
    method = LensLikelihood.hyper_param_likelihood
    density = DdtDdKDELikelihood.log_likelihood
    proposal = RedBlueMove.propose
    pending = []

    def construct(self, kwargs_cosmo):
        obj = instance(self, kwargs_cosmo)
        model = obj._cosmo
        f = obj._comoving_distance_interpolation_func
        require(type(model) is FlatLambdaCDM and model.Ok0 == 0, "model")
        grid([model.H0.value, model.Om0], f.x, f.y)
        return obj

    def prediction(self, ddt, dd, delta_lum_dist, *args, **kwargs):
        require(
            not pending and all(type(x) is np.float64 for x in (ddt, dd, delta_lum_dist)), "order"
        )
        pending.extend((ddt, dd, delta_lum_dist))
        return method(self, ddt, dd, delta_lum_dist, *args, **kwargs)

    def evaluate(self, ddt, dd, aniso_scaling=None):
        score = density(self, ddt, dd, aniso_scaling)
        require(type(score) is np.float64 and aniso_scaling == [1], "density")
        term(*pending, dd * aniso_scaling[0], ddt, score)
        pending.clear()
        return score

    def move(self, model, state):
        updated, accepted = proposal(self, model, state)
        counts["moves"] += 1
        for arr in (updated.coords, updated.log_prob, accepted):
            hashes["moves"].update(canonical(replay.array(arr)))
        for rng in (np.random, model.random):
            kind, words, pos, cached, tail = rng.get_state()
            hashes["moves"].update(canonical([kind, replay.array(words), pos, cached, tail.hex()]))
        return updated, accepted

    if batch:
        from rastropy._lens_ensembles import _TRACE

        token = _TRACE.set(native)
    else:
        CosmoLikelihood.cosmo_instance = construct
        LensLikelihood.hyper_param_likelihood = prediction
        DdtDdKDELikelihood.log_likelihood = evaluate
    RedBlueMove.propose = move
    try:
        yield
    finally:
        RedBlueMove.propose = proposal
        if batch:
            _TRACE.reset(token)
        else:
            CosmoLikelihood.cosmo_instance = instance
            LensLikelihood.hyper_param_likelihood = method
            DdtDdKDELikelihood.log_likelihood = density
    require(not pending, "pending prediction")
    trace.update({key: dict(count=counts[key], sha256=h.hexdigest()) for key, h in hashes.items()})


def bindings():
    return (
        emcee.EnsembleSampler.compute_log_prob,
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
        else:
            np.random.seed(41)
        with ExitStack() as audit:
            counts = {}
            grid = None
            if gate:
                if arm in ROUTED:
                    counts = audit.enter_context(rt.capture_dispatch())
                audit.enter_context(observe(row["trace"], arm in BATCH))
            cpu = time.process_time_ns()
            start = time.perf_counter_ns()
            with ExitStack() as stack:
                if arm in BATCH:
                    stack.enter_context(rt.accelerate_lens_ensembles(workers=len(row["cpus"])))
                elif arm == "previous":
                    stack.enter_context(rt.accelerate_flat_models())
                    stack.enter_context(rt.accelerate_hubble_scales())
                    grid = stack.enter_context(rt.accelerate_lensing())
                    stack.enter_context(rt.accelerate_lensing_distances())
                    stack.enter_context(rt.accelerate_lensing_kde())
                    stack.enter_context(rt.accelerate_lens_predictions())
                if book:
                    exec(mock, ns)
                    t1 = time.perf_counter_ns()
                    exec(sampling, ns)
                    t2 = time.perf_counter_ns()
                    exec(plot, ns)
                    ns["plt"].gcf().canvas.draw()
                else:
                    dd, ddt = lens_ensemble.load(name, path)
                    t1 = time.perf_counter_ns()
                    result = lens_ensemble.scan(name, dd, ddt)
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
                and result.shape == (32, 3)
                and np.isfinite(result).all(),
                "scan shape or values",
            )
            data = dict(
                rng=replay.random_state(np),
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

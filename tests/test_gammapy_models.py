"""Public joint model lookups including writes observed through older arrays."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import numpy as np
import pytest

import rastropy as rt

pytest.importorskip("gammapy")
from gammapy.datasets import Datasets  # noqa: E402
from gammapy.modeling import Fit, Parameters  # noqa: E402
from gammapy.modeling.covariance import Covariance  # noqa: E402
from test_gammapy_sensitivity import array, example, state  # noqa: E402

OP = "gammapy.Datasets.models"
FAST = (OP, "rust", "shared variance")
REF = (OP, "gammapy", "reference")


def setup(n=2, var=2.0):
    est, ds = example(5, n)
    p = est.parameter
    ds._covariance = Covariance(Parameters([p]), data=[[var]])
    sky = ds[0].models[0]
    ds.models  # materialize all three covariance matrices
    return est, ds, sky, sky.spectral_model


def observe(fast, n, error, var):
    est, ds, sky, spectral = setup(n)
    p = est.parameter
    parent = ds._covariance.data
    snapshots = []
    with (
        rt.accelerate_gammapy_covariance(shared_model=True) if fast else nullcontext(),
        rt.capture_dispatch() as calls,
        warnings.catch_warnings(record=True) as warnings_seen,
    ):
        warnings.simplefilter("always")
        for value in (var, 0.125, -0.0, 10.0):
            parent[0, 0] = value
            p.error = error
            old = (sky._covariance.data, spectral._covariance.data)
            models = ds.models
            assert models[0] is sky and models.parameters[0] is p
            assert models._covariance.data is parent and ds._covariance.data is parent
            new = (sky._covariance.data, spectral._covariance.data)
            all_arrays = [parent, *old, *new]
            assert all(
                not np.shares_memory(a, b) for k, a in enumerate(all_arrays) for b in all_arrays[:k]
            )
            snapshots.append(
                (
                    tuple((array(x), x.flags.num, x.base is None) for x in all_arrays),
                    array(models._covariance._variance),
                    array(p.error),
                    tuple(vars(models)),
                    tuple(vars(models._covariance)),
                    models._penalties,
                    state(est, ds),
                )
            )
            new[0][0, 0] = 28.0
            new[1][0, 0] = -37.0
        assert calls[FAST] == (4 if fast else 0)
    return snapshots, [(w.category, str(w.message)) for w in warnings_seen]


@pytest.mark.parametrize("n", [1, 4])
@pytest.mark.parametrize("var", [0.0, -0.0, np.finfo(float).smallest_subnormal, 2.0, 1e200])
@pytest.mark.parametrize("error", [-0.0, 0.35, 1e100])
def test_scalar_writes_aliases_and_rounding(n, error, var):
    assert observe(False, n, error, var) == observe(True, n, error, var)


@pytest.mark.parametrize(
    "reason",
    [
        "lazy",
        "alias",
        "nan",
        "negative",
        "inf",
        "wide",
        "absent",
        "other",
        "readonly",
        "view",
        "prior-model",
    ],
)
def test_decline_before_updating_either_child(reason):
    def run(fast):
        e, ds, m, s = setup()
        p = e.parameter
        if reason == "lazy":
            ds._covariance = Covariance(Parameters([p]))
        elif reason == "alias":
            m._covariance.data = ds._covariance.data
        elif reason in {"nan", "negative", "inf", "wide"}:
            ds._covariance.data[...] = dict(nan=np.nan, negative=-3.0, inf=np.inf, wide=1e201)[
                reason
            ]
        elif reason == "absent":
            ds._covariance = None
        elif reason == "other":
            ds._covariance = Covariance(Parameters([p.copy()]), data=[[1.0]])
        elif reason == "readonly":
            m._covariance.data.flags.writeable = False
        elif reason == "view":
            m._covariance.data = m._covariance.data.view()
        elif reason == "prior-model":
            ds[1].models = m.copy(name="different")
        old = (m._covariance.data, s._covariance.data)
        p.error = 0.412
        with (
            warnings.catch_warnings(record=True) as caught,
            rt.capture_dispatch() as log,
            rt.accelerate_gammapy_covariance(shared_model=True) if fast else nullcontext(),
        ):
            warnings.simplefilter("always")
            try:
                result = ds.models
                status = result.names, result._covariance is None
            except Exception as exc:
                status = type(exc), exc.args
        assert not log[FAST] and log[REF] == int(fast)
        return (
            status,
            [(w.category, str(w.message)) for w in caught],
            [array(a) for a in old],
            array(p.error),
            array(m._covariance.data),
            array(s._covariance.data),
        )

    assert run(True) == run(False)


def test_restore_after_failure_thread_context_and_saved_getter():
    _, ds, _, _ = setup()
    original = Datasets.models
    with rt.capture_dispatch() as calls:
        with pytest.raises(RuntimeError, match="interrupted"):
            with rt.accelerate_gammapy_covariance(shared_model=True):
                getter = Datasets.models.fget
                with rt.accelerate_gammapy_covariance(shared_model=True):
                    getter(ds)
                with rt.use_backend("astropy"):
                    getter(ds)
                with ThreadPoolExecutor(1) as pool:
                    pool.submit(copy_context().run, getter, ds).result()
                raise RuntimeError("interrupted")
        assert Datasets.models is original
        getter(ds)
        assert calls[FAST] == 1


@pytest.mark.parametrize("method", ["optimize", "confidence", "stat_profile"])
def test_solver_integration(method):
    def run(fast):
        est, ds, _, _ = setup(4)
        p = est.parameter
        fitter = Fit(confidence_opts={"backend": "scipy"})
        with (
            rt.accelerate_gammapy_covariance(shared_model=fast),
            rt.accelerate_gammapy_fits(),
            rt.capture_dispatch() as log,
        ):
            if method == "optimize":
                fit = fitter.optimize(ds)
                out = fit.success, fit.nfev, array(fit.total_stat), fit.message
            elif method == "confidence":
                fit = fitter.confidence(ds, p, reoptimize=False)
                out = {k: array(v) if isinstance(v, np.generic) else v for k, v in fit.items()}
            else:
                fit = fitter.stat_profile(ds, p)
                out = {k: array(v) for k, v in fit.items() if k != "fit_results"}
        assert bool(log[FAST]) == fast
        return out, state(est, ds), array(ds._covariance.data)

    assert run(True) == run(False)

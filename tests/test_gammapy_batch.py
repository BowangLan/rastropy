"""Per-observation WStat, evaluator state and retained covariance references."""

import warnings
from contextlib import nullcontext

import numpy as np
import pytest

import rastropy as rt

pytest.importorskip("gammapy")
from gammapy.datasets import Datasets  # noqa: E402
from gammapy.modeling import Fit, Parameters  # noqa: E402
from gammapy.modeling.covariance import Covariance  # noqa: E402
from test_gammapy_sensitivity import array, example, state  # noqa: E402

from rastropy import _gammapy_batch as batch  # noqa: E402

FAST = batch._OP, "rust", "shared norm"


def observe(enabled, bins, method, parent, *, invalid=None, n=3):
    est, ds = example(bins, n)
    p = est.parameter
    if parent:
        ds._covariance = Covariance(Parameters([p]), data=[[0.135]])
    first = ds.models[0]
    if invalid == "mask":
        ds[-1].mask_fit = ds[-1].mask_safe.copy()
    if invalid == "cache":
        next(iter(ds[-1].evaluators.values())).use_cache = False
    if invalid == "norm":
        ds[-1].models = first.copy()
        ds[-1].npred_signal()
    if invalid == "methods":
        native = ds[0].stat_sum_likelihood
        ds[0].stat_sum_likelihood = lambda: native()
    if invalid == "anchor":
        ev = next(iter(ds[-1].evaluators.values()))
        p.value = 1.25
        ev._computation_cache = None
        ev.compute_npred()
        p.value = 1.0
    ds[0].counts.data = ds[0].counts.data.astype(">f8")
    ds[-1].counts_off.data = ds[-1].counts_off.data.astype(">f4")
    if bins > 2:
        ds[0].counts.data[1] = 0
        ds[1].counts_off.data[2] = 0
    fit = Fit(confidence_opts={"backend": "scipy"})
    p.scan_values = np.array([1.1, 1.25, 1.25, 3.0, 0.4, -0.5, 1.0, 0.0, 2.0, 3.0])
    snapshots = []
    original = Datasets.stat_sum, Datasets.models
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() as dispatch,
        rt.accelerate_gammapy_covariance(shared_model=True) if enabled else nullcontext(),
        rt.accelerate_gammapy_fits(batch=True, joint=True) if enabled else nullcontext(),
    ):
        warnings.simplefilter("always")
        for _ in range(2):
            evs = [next(iter(d.evaluators.values())) for d in ds]
            saved = [ev.compute_npred() for ev in evs]
            old = [m.covariance.data for m in (first, first.spectral_model)]
            p.error = 0.2
            if method == "confidence":
                ans = fit.confidence(ds, p, reoptimize=False)
                result = {k: array(v) if isinstance(v, np.generic) else v for k, v in ans.items()}
            else:
                ans = fit.stat_profile(datasets=ds, parameter=p)
                result = {k: array(v) for k, v in ans.items() if k != "fit_results"}
                assert ans["fit_results"] == []
            assert Datasets.stat_sum is original[0]
            new = [m._covariance.data for m in (first, first.spectral_model)]
            snapshots.append(
                (
                    result,
                    state(est, ds),
                    [array(a) for a in old + new],
                    [x is y for x, y in zip(old, new, strict=True)],
                    [array(m.data) for m in saved],
                    [ev._compute_npred is m for ev, m in zip(evs, saved, strict=True)],
                    [array(d.npred_signal().data) for d in ds],
                )
            )
            ds[0].counts.data[0] += 1
            ds[1].mask_safe.data[...] = ~ds[1].mask_safe.data
            ds[-1].acceptance_off.data[...] *= 2.0
            if parent:
                ds._covariance.data[0, 0] = 0.042
    assert original == (Datasets.stat_sum, Datasets.models)
    return (snapshots, [(w.category, str(w.message)) for w in seen]), dispatch[FAST]


@pytest.mark.parametrize("bins", [1, 4, 9, 33, 129])
@pytest.mark.parametrize("parent", [True, False])
@pytest.mark.parametrize("method", ["profile", "confidence"])
def test_solver_and_retained_state(bins, method, parent):
    expected, _ = observe(False, bins, method, parent)
    actual, calls = observe(True, bins, method, parent)
    assert actual == expected
    assert calls > 0


@pytest.mark.parametrize("reason", ["mask", "norm", "methods", "cache", "anchor"])
def test_delegation(reason):
    expected, _ = observe(False, 4, "profile", True, invalid=reason)
    actual, calls = observe(True, 4, "profile", True, invalid=reason)
    assert expected == actual
    assert not calls


def test_rejects_incorrect_first_total(monkeypatch):
    monkeypatch.setattr(batch, "_TOTAL", lambda *args: 1e30)
    monkeypatch.setattr(batch._native, "wstat_total", batch._TOTAL)
    expected, _ = observe(False, 5, "profile", False)
    actual, calls = observe(True, 5, "profile", False)
    assert actual == expected
    assert not calls


def test_type_errors_cleanup_and_exit():
    original = Datasets.stat_sum
    est, ds = example(3, 4)
    est.parameter.scan_values = np.array([2.0, 2.5, np.nan, 1.0])
    with (
        pytest.raises(TypeError, match="batch must be a bool"),
        rt.accelerate_gammapy_fits(batch=1),
    ):
        pass
    with rt.accelerate_gammapy_fits(batch=True):
        with pytest.raises(TypeError):
            Fit().stat_profile(ds, est.parameter, extra="unexpected")
        assert Datasets.stat_sum is original
        with rt.use_backend("astropy"), rt.capture_dispatch() as log:
            Fit().stat_profile(ds, est.parameter)
            assert not log
    assert Datasets.stat_sum is original

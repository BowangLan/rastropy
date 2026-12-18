"""Compare Minuit normalization trials, retained callbacks and later dataset edits."""

import warnings
from contextlib import nullcontext

import pytest

import rastropy as rt

pytest.importorskip("gammapy")
from gammapy.datasets import Datasets  # noqa: E402
from gammapy.modeling import Fit, Parameters  # noqa: E402
from gammapy.modeling.covariance import Covariance  # noqa: E402
from test_gammapy_sensitivity import array, example, state  # noqa: E402

from rastropy import _gammapy_batch as batch  # noqa: E402

FAST = batch._OP, "rust", "minuit norm"


def observed(enabled, bins=3, n=4, *, parent=False, mode="optimize", invalid=None):
    est, ds = example(bins, n)
    p = est.parameter
    if parent:
        ds._covariance = Covariance(Parameters([p]), data=[[0.135]])
    if invalid == "mask":
        ds[-1].mask_fit = ds[-1].mask_safe.copy()
    if invalid == "custom likelihood":
        ds[-1].stat_sum_likelihood = ds[-1].stat_sum_likelihood
    if invalid == "cache":
        next(iter(ds[0].evaluators.values())).use_cache = False
    ds[0].counts.data = ds[0].counts.data.astype(">f8")
    ds[-1].counts_off.data = ds[-1].counts_off.data.astype(">f4")
    if bins > 2:
        ds[0].counts.data[-1] = 0
        ds[-1].counts_off.data[0] = 0
    fit = Fit(store_trace=invalid == "trace")
    retained = []
    records = []
    before = batch.backend.setup_iminuit, Datasets.stat_sum, Datasets.models, Fit.optimize
    with (
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() as calls,
        rt.accelerate_gammapy_covariance(shared_model=True) if enabled else nullcontext(),
        rt.accelerate_gammapy_fits(minuit_batch=True, batch=True) if enabled else nullcontext(),
    ):
        warnings.simplefilter("always")
        for iteration in range(2):
            maps = [next(iter(d.evaluators.values())).compute_npred() for d in ds]
            if mode == "run":
                res = fit.run(ds).optimize_result
            else:
                res = fit.optimize(datasets=ds)
            assert batch.backend.setup_iminuit is before[0] and Datasets.stat_sum is before[1]
            m = fit._minuit
            callback = m.fcn._fcn.__self__
            assert callback.function.__self__ is ds and callback.function.__func__ is before[1]
            retained.append(callback)
            records.append(
                (
                    res.success,
                    res.nfev,
                    res.message,
                    array(res.total_stat),
                    array(m.fval),
                    array(m.values),
                    array(m.errors),
                    array(m.covariance),
                    array(res.trace.as_array()) if len(res.trace) else None,
                    state(est, ds),
                    [array(x.data) for x in maps],
                )
            )
            if iteration == 0:
                ds[0].counts.data[0] += 1
                ds[-1].acceptance_off.data[...] *= 2
                ds[1].mask_safe.data[...] = ~ds[1].mask_safe.data
    assert (batch.backend.setup_iminuit, Datasets.stat_sum, Datasets.models, Fit.optimize) == before
    # Both optimizers must still see the current data, even after another fit.
    ds[-1].counts.data[...] += 7
    for objective in retained:
        records.append((array(objective.fcn(0.712)), state(est, ds)))
    return (records, [(w.category, str(w.message)) for w in log]), calls[FAST]


@pytest.mark.parametrize("bins,n", [(1, 2), (3, 4), (9, 3), (33, 2), (129, 2)])
@pytest.mark.parametrize("parent", [False, True])
@pytest.mark.parametrize("mode", ["optimize", "run"])
def test_minuit_norms_and_retained_objectives(bins, n, parent, mode):
    expected, _ = observed(False, bins, n, parent=parent, mode=mode)
    result, count = observed(True, bins, n, parent=parent, mode=mode)
    assert result == expected
    assert count > 0


@pytest.mark.parametrize("invalid", ["trace", "cache", "mask", "custom likelihood"])
def test_ineligible_optimizer(invalid):
    expected, _ = observed(False, invalid=invalid)
    result, count = observed(True, invalid=invalid)
    assert result == expected
    assert count == 0


def test_opt_in_and_custom_setup(monkeypatch):
    with pytest.raises(TypeError, match="minuit_batch must be a bool"):
        with rt.accelerate_gammapy_fits(minuit_batch=1):
            pass
    original = batch.backend.setup_iminuit
    _, ds = example(3, 4)
    with rt.accelerate_gammapy_fits(batch=True), rt.capture_dispatch() as calls:
        Fit().optimize(ds)
    assert not calls[FAST]
    seen = []

    def custom(*args, **kwargs):
        seen.append(kwargs["function"])
        return original(*args, **kwargs)

    monkeypatch.setattr(batch.backend, "setup_iminuit", custom)
    with rt.accelerate_gammapy_fits(minuit_batch=True), rt.capture_dispatch() as calls:
        Fit().optimize(ds)
    assert not calls[FAST] and seen == [ds.stat_sum]
    assert batch.backend.setup_iminuit is custom


def test_minuit_failure_releases_borrowed_function(monkeypatch):
    _, ds = example(4, 4)
    seen = []
    setup = batch.backend.setup_iminuit

    # Fail during a qualified batch, after the likelihood has escaped to Minuit.
    def fail(self, datasets, parameter):
        import sys

        frame = sys._getframe(1)
        assert frame.f_code.co_name == "evaluate"
        likelihood = frame.f_back.f_locals["self"]
        assert likelihood.function.__func__ is not Datasets.stat_sum
        seen.append(likelihood)
        raise RuntimeError("interrupted trial")

    monkeypatch.setattr(batch._Batch, "run", fail)
    with rt.accelerate_gammapy_fits(minuit_batch=True):
        with pytest.raises(RuntimeError, match="interrupted trial"):
            Fit().optimize(ds)
    assert batch.backend.setup_iminuit is setup and len(seen) == 1
    assert seen[0].function == ds.stat_sum
    assert batch.fits._TRIALS.get() is None


@pytest.mark.parametrize("fault", ["disabled", "different anchors", "total", "one observation"])
def test_ineligible_initial_values_and_retained_binding(monkeypatch, fault):
    if fault == "total":
        monkeypatch.setattr(batch, "_TOTAL", lambda *args: 1e30)
        monkeypatch.setattr(batch._native, "wstat_total", batch._TOTAL)
    n = 1 if fault == "one observation" else 3
    est, ds = example(6, n)
    if fault == "different anchors":
        ev = next(iter(ds[-1].evaluators.values()))
        est.parameter.value = 1.1
        ev._computation_cache = None
        ev.compute_npred()
        est.parameter.value = 1.0
    fit = Fit()
    with (
        rt.use_backend("astropy" if fault == "disabled" else "auto"),
        rt.accelerate_gammapy_fits(minuit_batch=True),
        rt.capture_dispatch() as calls,
    ):
        fit.optimize(ds)
    assert not calls[FAST]
    assert fit._minuit.fcn._fcn.__self__.function == ds.stat_sum

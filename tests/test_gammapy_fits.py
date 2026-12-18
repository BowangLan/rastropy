"""Differential tests for normalization-only WStat fits and cache lifetimes."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import numpy as np
import pytest

import rastropy as rt
from rastropy import _native

pytest.importorskip("gammapy")
from test_gammapy_sensitivity import array, example, state  # noqa: E402

from rastropy import _gammapy_fits as g  # noqa: E402

FAST = g._OP, "rust", "profile"
REF = g._OP, "gammapy", "reference"


def bindings():
    return [vars(g.Fit)[name] for name in g._ORIGINAL] + [vars(g._W)["stat_sum_dataset"]]


def observe(m):
    return type(m), type(m.geom), str(m.unit), repr(m.meta), array(m.data), m.data.flags.num


def snapshot(fast, bins, n, method):
    est, ds = example(bins, n)
    p = est.parameter
    p.scan_values = np.array([1.0, 1.1, 1.1, 1.3, 0.0, -1.0, 1.0, 0.5, 0.7, 2.0])
    ds[0].counts_off.data = ds[0].counts_off.data.astype(">f4")
    ds[0].counts.data = ds[0].counts.data.astype(">f8")
    if bins > 1:
        ds[0].counts_off.data[1] = 0
        ds[0].counts.data[-1] = 0
    fit = g.Fit(confidence_opts={"backend": "scipy"})
    with (
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() as dispatch,
        rt.accelerate_gammapy_fits() if fast else nullcontext(),
    ):
        records = []
        for i in range(2):
            # An externally held result must survive the entire subsequent fit.
            evs = [next(iter(d.evaluators.values())) for d in ds]
            prior = [ev.compute_npred() for ev in evs]
            saved = list(map(observe, prior))
            if method == "optimize":
                result = fit.optimize(ds)
                value = (result.success, result.nfev, array(result.total_stat), result.message)
            elif method == "confidence":
                value = fit.confidence(ds, p, reoptimize=False)
                value = {k: array(v) if isinstance(v, np.generic) else v for k, v in value.items()}
            else:
                result = fit.stat_profile(ds, p)
                value = {key: array(x) for key, x in result.items() if key != "fit_results"}
                assert result["fit_results"] == []
            assert list(map(observe, prior)) == saved
            records.append(
                (
                    value,
                    state(est, ds),
                    [observe(e._compute_npred) for e in evs],
                    [m is e._compute_npred for m, e in zip(prior, evs, strict=True)],
                    [
                        np.shares_memory(e._compute_npred.data, e._computation_cache.data)
                        for e in evs
                    ],
                    [array(d.npred_signal().data) for d in ds],
                )
            )
            if not i:
                ds[0].counts.data[0] += 1
                ds[0].mask_safe.data[...] = ~ds[0].mask_safe.data
                ds[-1].acceptance_off.data[...] *= 2
    if fast:
        assert dispatch[FAST] > 0 and dispatch[REF] >= 2
    else:
        assert not dispatch
    return records, [(item.category, str(item.message)) for item in log]


@pytest.mark.parametrize("method", ["optimize", "confidence", "profile"])
@pytest.mark.parametrize("bins,n", [(1, 1), (6, 2), (33, 1)])
def test_public_solvers(method, bins, n):
    before = bindings()
    assert snapshot(False, bins, n, method) == snapshot(True, bins, n, method)
    assert bindings() == before


def test_unrelated_calls_and_cache_boundaries():
    est, ds = example()
    fit, p = g.Fit(), est.parameter
    p.scan_values = np.array([1.0, 2.0, 3.0, 0.0, 2.0, 3.0, 1.0, 4.0])
    with rt.accelerate_gammapy_fits(), rt.capture_dispatch() as log:
        ds.stat_sum()
        with rt.use_backend("astropy"):
            stock = fit.stat_profile(ds, p)["stat_scan"]
        with ThreadPoolExecutor(1) as pool:
            remote = pool.submit(fit.stat_profile, ds, p).result()
        assert not log
        with rt.accelerate_gammapy_fits():
            actual = fit.stat_profile(ds, p)["stat_scan"]
    assert array(stock) == array(actual) == array(remote["stat_scan"])
    assert log[FAST] == log[REF] == 8


@pytest.mark.parametrize("reason", ["trace", "dtype", "mask", "cache", "errors", "versions"])
def test_delegation(reason, monkeypatch):
    est, ds = example(n=1)
    p = est.parameter
    p.scan_values = np.array([1.0, 2.0, 3.0, 4.0])
    fit = g.Fit(store_trace=reason == "trace")
    if reason == "dtype":
        ds[0].acceptance.data = ds[0].acceptance.data.astype("f4")
        ds[0].acceptance_off.data = ds[0].acceptance_off.data.astype("f4")
    if reason == "mask":
        ds[0].mask_fit = ds[0].mask_safe.copy()
    if reason == "cache":
        next(iter(ds[0].evaluators.values())).use_cache = False
    if reason == "versions":
        monkeypatch.setattr(g.gammapy, "__version__", "unknown")
    with np.errstate(over="raise" if reason == "errors" else "warn"):
        expected = fit.stat_profile(ds, p)
        with rt.accelerate_gammapy_fits(), rt.capture_dispatch() as log:
            actual = fit.stat_profile(ds, p)
    assert array(actual["stat_scan"]) == array(expected["stat_scan"])
    assert not log[FAST]


def test_exception_cleanup_and_preservation():
    est, ds = example(n=1)
    fit, p = g.Fit(), est.parameter
    before = bindings()
    for args in [(), (ds, "missing"), (ds, p, True, "extra")]:

        def run(scope):
            with pytest.raises(Exception) as err, scope:
                fit.stat_profile(*args)
            return type(err.value), str(err.value)

        assert run(nullcontext()) == run(rt.accelerate_gammapy_fits())
        assert bindings() == before
        assert g._TRIALS.get() is None

    def custom(*args):
        return 12

    try:
        with rt.accelerate_gammapy_fits():
            g.Fit.optimize = custom
        assert g.Fit.optimize is custom
    finally:
        g.Fit.optimize = before[0]
    assert bindings() == before


def test_untrusted_first_trial_is_rejected():
    _, ds = example(n=1)
    d = ds[0]
    value = d.stat_sum_likelihood()
    assert g._prepare(d, value) is not None
    assert g._prepare(d, np.nextafter(value, np.inf)) is None


def test_native_inputs_and_nonpublication():
    kernel = _native.wstat_profile
    columns = np.ones((4, 9))
    columns.setflags(write=False)
    out = kernel(columns, -0.5)
    assert out.shape == columns.shape and out.flags.owndata
    assert not np.shares_memory(out, columns)
    for values in (np.ones((4, 0)), columns[:, ::2], columns[:3], np.empty((4, 2**20 + 1))):
        assert kernel(values, 1.0) is None
    for bad in (-1.0, np.nan, np.inf):
        for i in range(4):
            values = columns.copy()
            values[i, -1] = bad
            before = array(values)
            assert kernel(values, 2.0) is None
            assert array(values) == before

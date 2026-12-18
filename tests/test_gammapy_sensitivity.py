"""Original Gammapy 2.2 objects and side effects of searches on ON/OFF spectra."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import numpy as np
import pytest

import rastropy as r

pytest.importorskip("gammapy")
from gammapy.datasets import Datasets, SpectrumDataset, SpectrumDatasetOnOff  # noqa: E402
from gammapy.estimators.parameter import ParameterSensitivityEstimator  # noqa: E402
from gammapy.maps import MapAxis, RegionGeom  # noqa: E402
from gammapy.modeling.models import PowerLawSpectralModel, ScaleSpectralModel, SkyModel  # noqa: E402

from rastropy import _gammapy_sensitivity as a  # noqa: E402

FAST = (a._OP, "rust", "normalization")
REF = (a._OP, "gammapy", "reference")


def example(bins=4, n=2):
    axis = MapAxis.from_energy_bounds("1 TeV", "10 TeV", nbin=bins, name="energy")
    geom = RegionGeom.create("icrs;circle(83.6,22.0,0.2)", axes=[axis])
    model = SkyModel(spectral_model=ScaleSpectralModel(PowerLawSpectralModel()), name="star")
    all_d = []
    for i in range(n):
        d = SpectrumDataset.create(geom, name=str(i))
        d.mask_safe.data[...] = True
        d.mask_safe.data[i % bins] = bins == 1
        d.exposure.data[...] = 1e9 * (i + 1)
        d.counts.data[:, 0, 0] = np.arange(bins) + 2
        off = d.counts.copy()
        off.data[...] *= 2
        d = SpectrumDatasetOnOff.from_spectrum_dataset(
            dataset=d, acceptance=1.0, acceptance_off=4.0 + i, counts_off=off
        )
        d.models = model
        d.npred_signal()
        all_d.append(d)
    p = model.spectral_model.norm
    p.error = 0.35
    return ParameterSensitivityEstimator(p, 0), Datasets(all_d)


def array(x):
    a = np.asarray(x)
    return type(x), a.dtype.str, a.shape, a.strides, a.tobytes()


def state(est, datasets):
    p = est.parameter
    rows = []
    for d in datasets:
        ev = next(iter(d.evaluators.values()))
        m = ev.model
        rows.append(
            (
                m.spectral_model.norm is p,
                ev._compute_npred is ev._computation_cache,
                *(
                    array(x)
                    for x in (
                        ev._cached_parameter_values,
                        ev._cached_parameter_values_previous,
                        ev._compute_npred.data,
                        ev._computation_cache.data,
                        d.counts.data,
                        d.counts_off.data,
                        d.mask_safe.data,
                        d.acceptance.data,
                        d.acceptance_off.data,
                    )
                ),
                *(
                    array(x._covariance.data) if x._covariance is not None else None
                    for x in (d.models, m, m.spectral_model)
                ),
            )
        )
    return array(p.value), array(p.factor), array(p.error), p.frozen, rows


@pytest.mark.parametrize("bins,n", [(1, 1), (4, 2), (17, 3)])
def test_complete_search_and_all_trials(monkeypatch, bins, n):
    def run(fast):
        e, d = example(bins, n)
        # Include a reopened FITS-like big-endian column, metadata and empty off bins.
        d[0].counts_off.data = d[0].counts_off.data.astype(">f4")
        d[0].counts_off.meta["EXTNAME"] = "COUNTS_OFF"
        d[0].counts_off.data[0] = 0
        old = [next(iter(x.evaluators.values()))._compute_npred for x in d]
        trace = []

        def observe(self, ds):
            value = e.parameter.value
            result = a._TS(self, ds)
            trace.append((array(value), array(result), state(e, d)))
            return result

        def trial(self):
            value = e.parameter.value
            result = original(self)
            trace.append((array(value), array(result), state(e, d)))
            return result

        original = a._Search.trial
        with monkeypatch.context() as patch, r.capture_dispatch() as log:
            if fast:
                patch.setattr(a._Search, "trial", trial)
            else:
                patch.setattr(a.Selection, "ts_asimov", observe)
            with (
                r.accelerate_gammapy_sensitivity() if fast else nullcontext(),
                warnings.catch_warnings(record=True) as seen,
            ):
                value = e.run(d)
                after = state(e, d)
                alias = [
                    x is next(iter(row.evaluators.values()))._compute_npred
                    for x, row in zip(old, d, strict=True)
                ]
                subsequent = [array(row.npred_signal().data) for row in d]
            if fast:
                assert log[FAST] >= 95 and log[REF] >= 1
                assert len(trace) == sum(log.values())
        return (
            array(value),
            trace,
            after,
            alias,
            subsequent,
            [(x.category, str(x.message)) for x in seen],
        )

    stock = run(False)
    current = run(True)
    assert len(stock[1]) >= 101
    assert current == stock


def test_fallback_at_zero_and_template_refresh():
    gold, left = example()
    trial, right = example()
    search = a._Search(trial, right)
    with r.capture_dispatch() as log:
        for val in (0.0, 0.2, np.nextafter(0.0, 1.0), 0.75, 1.0, 0.0, 0.31, 1.25, 1e5):
            gold.parameter.value = trial.parameter.value = val
            expected = gold.test.ts_asimov(left)
            result = search.trial()
            assert array(result) == array(expected)
            assert state(gold, left) == state(trial, right)
    assert log[FAST] >= 2 and log[REF] >= 3


def test_mutations_are_seen_between_searches(monkeypatch):
    e, d = example()
    with r.accelerate_gammapy_sensitivity(), r.capture_dispatch() as log:
        before = e.run(d)
        assert log[FAST] > 90
        d[0].counts_off.data[...] *= 20
        d[1].mask_safe.data[...] = False
        after = e.run(d)
        assert before != after and log[FAST] > 180
        with r.use_backend("astropy"), r.capture_dispatch() as reference:
            assert array(e.run(d)) == array(after) and not reference
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        assert not a.acceleration_enabled()


@pytest.mark.parametrize(
    "reason", ["mask", "units", "zero", "negative", "cache", "metadata", "nan"]
)
def test_unsupported_plans(reason):
    e, d = example()
    e._fcn(0.3, d)
    ev = next(iter(d[0].evaluators.values()))
    if reason == "mask":
        d[0].mask_fit = d[0].mask_safe
    elif reason == "units":
        d[0].counts_off._unit = a.u.m
    elif reason == "zero":
        d[0].acceptance_off.data[0] = 0
    elif reason == "negative":
        d[0].counts_off.data[0] = -1
    elif reason == "metadata":
        ev._computation_cache.meta["opaque"] = object()
    elif reason == "nan":
        d[0].counts_off.data[0] = np.nan
    else:
        ev.use_cache = False
    assert a._prepare(d, e.parameter) is None


def test_scope_preserves_errors_and_restores_bindings():
    e, d = example()
    old = (a.Estimator.parameter_matching_significance, a.Selection.ts_asimov)

    def fail():
        with pytest.raises(TypeError) as exc:
            e.parameter_matching_significance(d, unexpected=123)
        return str(exc.value)

    message = fail()
    with pytest.raises(RuntimeError, match="abort"):
        with r.accelerate_gammapy_sensitivity(), r.accelerate_gammapy_sensitivity():
            assert fail() == message
            assert a.Estimator.parameter_matching_significance is not old[0]
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(a._ACTIVE.get).result() is None
            raise RuntimeError("abort")
    assert old == (a.Estimator.parameter_matching_significance, a.Selection.ts_asimov)
    # Patching inside the scope would make pytest restore the temporary
    # wrapper at teardown. Restore the pre-scope method after checking drift.
    try:
        with r.accelerate_gammapy_sensitivity():
            a.Selection.ts_asimov = None
        assert a.Selection.ts_asimov is None
        assert a.Estimator.parameter_matching_significance is old[0]
    finally:
        a.Selection.ts_asimov = old[1]
    assert a.Selection.ts_asimov is a._TS


def test_modified_statistic_and_nonzero_null_are_delegated(monkeypatch):
    e, d = example()
    e.test.null_values = [0.001]
    assert not a._eligible(e, d)
    e.test.null_values = [0]
    assert a._eligible(e, d)
    monkeypatch.setattr(a.stats, "wstat", lambda *args: None)
    assert not a._eligible(e, d)


def test_packed_predictions_with_extreme_ratios_and_invalid_buffers():
    rng = np.random.default_rng(292)
    for rows, cols in ((1, 1), (32, 32), (64, 256), (1024, 1024)):
        anchors = 10.0 ** rng.uniform(-10, 10, size=rows)
        anchors[0] = 1.0
        template = rng.uniform(0, 1e5, size=rows * cols)
        template[0] = -0.0
        bg = rng.uniform(0, 100, size=rows * cols)
        for n in (np.nextafter(0.0, 1.0), 1e-305, 0.57, 1e30):
            reference = 0.0 + template.reshape(rows, cols) * (n / anchors[:, None])
            expected = np.concatenate((reference.ravel(), reference.ravel() + bg))
            assert array(a._PREDICT(template, bg, anchors, n)) == array(expected)
        assert a._PREDICT(template, bg, anchors, 1.0) is None
    for t, b, z in (
        (template[::2], bg[::2], anchors),
        (template, bg[:-1], anchors),
        (template, bg, anchors[:-1]),
        (np.ones(1048577), np.ones(1048577), anchors),
    ):
        assert a._PREDICT(t, b, z, 0.57) is None


def test_wrong_prediction_rejected_before_use(monkeypatch):
    e, d = example()
    trial = a._Search(e, d)
    monkeypatch.setattr(a, "_statistic", lambda *args: np.float64(-999.0))
    with r.capture_dispatch() as log:
        for x in (0.2, 0.3):
            e.parameter.value = x
            assert trial.trial() != -999
    assert log[FAST] == 0 and log[REF] == 2


def test_scoped_failure_in_reference_trial_restores_state():
    def observe(scoped):
        e, d = example()

        def fail():
            raise ValueError("spectrum unavailable")

        d[0].npred_signal = fail
        with scoped, pytest.raises(ValueError) as exc:
            e.run(d)
        assert a._CURRENT.get() is None
        return str(exc.value), state(e, d)

    assert observe(nullcontext()) == observe(r.accelerate_gammapy_sensitivity())

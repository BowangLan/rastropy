"""Observable state of fixed flux point fits on the locked Gammapy profile."""

import warnings
from contextlib import nullcontext

import numpy as np
import pytest
from astropy import units as u
from astropy.table import Table

import rastropy

pytest.importorskip("gammapy")
from gammapy.datasets import Datasets, FluxPointsDataset  # noqa: E402
from gammapy.estimators import FluxPoints  # noqa: E402
from gammapy.modeling import Fit  # noqa: E402
from gammapy.modeling.models import PowerLawSpectralModel, SkyModel  # noqa: E402

from rastropy import _gammapy_flux as fp  # noqa: E402


def sample(kind="chi2", n=17):
    model = PowerLawSpectralModel(index=2.2, amplitude="2.3e-11 cm-2 s-1 TeV-1")
    ref = PowerLawSpectralModel(index=2, amplitude="2e-11 cm-2 s-1 TeV-1")
    axis = np.geomspace(0.12, 24, n) * u.TeV
    obs = (model(axis) / ref(axis)).to_value("") * (1 + 0.04 * np.sin(np.arange(n)))
    t = Table()
    t["e_ref"] = axis
    t["norm"] = obs
    t["ref_dnde"] = ref(axis)
    t["norm_err"] = obs * 0.1
    t["norm_errn"] = obs * 0.08
    t["norm_errp"] = obs * 0.14
    t["norm_ul"] = obs * 1.3
    t["is_ul"] = np.arange(n) % 11 == 7
    t["stat"] = np.zeros(n)
    scan = np.geomspace(0.1, 10, 21)
    t["norm_scan"] = np.tile(scan, (n, 1))
    t["stat_scan"] = ((scan - obs[:, None]) / (0.1 * obs[:, None])) ** 2
    data = FluxPoints.from_table(t, sed_type="likelihood", reference_model=ref)
    d = FluxPointsDataset(
        models=SkyModel(spectral_model=model, name="target"),
        data=data,
        stat_type=kind,
        name="survey",
    )
    return d


def bits(x):
    a = np.asarray(x)
    return type(x), a.shape, a.dtype.str, a.strides, a.tobytes()


def inputs(d):
    return [(k, str(m.unit), bits(m.data)) for k, m in d.data._data.items()] + [
        bits(d.mask),
        bits(d.data.reference_spectral_model.parameters.value),
    ]


def bindings():
    return Fit.run, {k: vars(cls)["stat_array_dataset"] for k, cls in fp._FITS.items()}


def fit_state(d, result):
    m = d.models[0].spectral_model
    return (
        type(result),
        result.success,
        result.message,
        result.nfev,
        bits(result.total_stat),
        bits(result.models.covariance.data),
        bits(result.covariance_result.matrix),
        [
            (p.name, str(p.unit), bits(p.value), bits(p.error), p.frozen, bits(p.scale))
            for p in m.parameters
        ],
        bits(d.stat_array()),
        bits(d.flux_pred()),
        inputs(d),
    )


def observe(kind, fast, n):
    d = sample(kind, n)
    if kind == "distrib":
        d.data.norm_errn.data[1] = np.nan
        d.data.norm_errp.data[1] = np.nan
    d.mask_fit = np.ones((n, 1, 1), dtype=bool)
    d.mask_fit[3] = False
    before = bindings()
    model = d.models[0]
    history = []
    with (
        warnings.catch_warnings(record=True) as log,
        rastropy.capture_dispatch() as calls,
        rastropy.accelerate_gammapy_fits(flux_points=True) if fast else nullcontext(),
    ):
        warnings.simplefilter("always")
        for step in range(2):
            if step:
                d.data.norm.data[4] *= 1.25
                d.data.reference_spectral_model.amplitude.value *= 1.1
                d.mask_fit[3] = True
            saved = inputs(d)
            result = Fit().run(datasets=Datasets([d])) if step else Fit().run([d])
            assert result.success and d.models[0] is model
            assert inputs(d) == saved
            assert bindings()[1] == before[1]
            history.append(fit_state(d, result))
    assert bindings() == before
    assert calls[fp._OP, "gammapy", kind] == (2 if fast else 0)
    assert bool(calls[fp._OP, "rust", kind]) is fast
    return history, [(w.category, str(w.message)) for w in log]


@pytest.mark.parametrize("kind", fp._FITS)
@pytest.mark.parametrize("n", [14, 27])
def test_complete_fit_and_refresh(kind, n):
    assert observe(kind, False, n) == observe(kind, True, n)


@pytest.mark.parametrize("kind", fp._FITS)
def test_trial_boundaries(kind):
    d = sample(kind)
    orig = d.stat_array()
    plan = fp._prepare(d, orig)
    assert plan is not None
    amp = d.models[0].spectral_model.amplitude
    start = amp.value
    for factor in (0.0, 0.001, 0.5, 1.0, 1.2, 4.0, 12.0, 1.0):
        amp.value = start * factor
        expected = d.stat_array()
        assert bits(plan.calculate()) == bits(expected)
    amp.value = 1.1e10
    assert plan.calculate() is None


@pytest.mark.parametrize(
    "why",
    (
        "trace",
        "options",
        "shared",
        "unit",
        "patched",
        "errors",
        "disabled",
        "multiple",
        "wrong kernel",
    ),
)
def test_decline(why, monkeypatch):
    d = sample()
    f = Fit()
    datasets = [d]
    errors = {}
    if why == "trace":
        f = Fit(store_trace=True)
    elif why == "options":
        f = Fit(optimize_opts={"tol": 0.01})
    elif why == "shared":
        d.models[0].spectral_model.index = d.data.reference_spectral_model.index
    elif why == "unit":
        d.models[0].spectral_model.reference.quantity = 1000 * u.GeV
    elif why == "patched":
        monkeypatch.setattr(d, "flux_pred", d.flux_pred)
    elif why == "errors":
        errors["divide"] = "ignore"
    elif why == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    elif why == "multiple":
        other = sample()
        other._name = "second"
        other.models = d.models
        datasets.append(other)
    elif why == "wrong kernel":

        def wrong(rows, x):
            return np.ones_like(x)

        monkeypatch.setattr(fp, "_KERNEL", wrong)
        monkeypatch.setattr(fp._native, "flux_statistics", wrong)
    before = bindings()
    with (
        np.errstate(**errors),
        rastropy.accelerate_gammapy_fits(flux_points=True),
        rastropy.capture_dispatch() as calls,
    ):
        f.run(datasets)
    assert bindings() == before
    assert not calls[fp._OP, "rust", "chi2"]


@pytest.mark.parametrize("reason", ["missing", "exception", "frozen", "default"])
def test_failures_and_lifetime(reason):
    before = bindings()

    def attempt(active):
        d = sample()
        if reason == "frozen":
            d.models.freeze()
        if reason == "exception":
            del d.data._data["norm_err"]
            del d.data._data["norm_errp"]
        with (
            warnings.catch_warnings(record=True) as log,
            rastropy.capture_dispatch() as calls,
            rastropy.accelerate_gammapy_fits(flux_points=reason != "default")
            if active
            else nullcontext(),
        ):
            try:
                if reason == "missing":
                    Fit().run()
                else:
                    Fit().run([d])
                error = None
            except Exception as exc:
                error = type(exc), str(exc)
        assert bindings() == before
        assert not calls[fp._OP, "rust", "chi2"]
        assert (error is None) == (reason == "default")
        return error, [(w.category, str(w.message)) for w in log], inputs(d)

    assert attempt(True) == attempt(False)


def test_invalid_opt_in_does_not_change_bindings():
    before = bindings()
    with (
        pytest.raises(TypeError, match="flux_points must be a bool"),
        rastropy.accelerate_gammapy_fits(flux_points=1),
    ):
        pass
    assert bindings() == before


@pytest.mark.parametrize("col", [0, 1, 2, -3, -2, -1])
def test_spline_admission_checks_even_unused_padding(col):
    d = sample("profile")
    d._profile_interpolators[0]._spline.t[col] = np.nan
    assert fp._splines(d, 17) is None


@pytest.mark.parametrize("kind", ["chi2", "distrib"])
@pytest.mark.parametrize("missing", [False, True])
def test_masked_column_and_single_dataset(kind, missing):
    def run(enabled):
        d = sample(kind)
        for name in ("norm", "norm_err"):
            m = d.data._data[name]
            a = m.data.copy()
            if missing:
                a[8] = np.nan
            mask = np.zeros_like(a, dtype=bool)
            mask[8] = True
            m.data = np.ma.MaskedArray(a, mask=mask)
            assert type(m.data) is np.ma.MaskedArray
        d.mask_fit = np.ones((17, 1, 1), dtype=bool)
        d.mask_fit[8] = False
        with (
            warnings.catch_warnings(record=True) as log,
            rastropy.capture_dispatch() as calls,
            rastropy.accelerate_gammapy_fits(flux_points=True) if enabled else nullcontext(),
        ):
            fit = Fit().run(d)
        assert fit.success
        assert bool(calls[fp._OP, "rust", kind]) == (enabled and kind == "chi2")
        return fit_state(d, fit), [(w.category, str(w.message)) for w in log]

    assert run(False) == run(True)


def test_no_silent_suppression_of_reference_warning():
    def run(enabled):
        d = sample()
        d.data.norm_err.data[1] = 0

        def get():
            with warnings.catch_warnings(record=True) as log:
                warnings.simplefilter("always")
                values = [bits(d.stat_array()) for _ in range(3)]
            return values, [(w.category, str(w.message)) for w in log]

        if enabled:
            with fp.trials(lambda: True, (Fit(), [d]), {}):
                return get()
        return get()

    original = bindings()
    ref = run(False)
    assert ref[1] and ref == run(True)
    assert bindings() == original

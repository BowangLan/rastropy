"""Differential tests of joint WStat fits, spectral scans and covariance effects."""

import warnings
from contextlib import nullcontext

import numpy as np
import pytest

import rastropy as rt

pytest.importorskip("gammapy")
from gammapy.modeling import Fit  # noqa:E402
from gammapy.modeling.models import (  # noqa:E402
    ExpCutoffPowerLawSpectralModel,
    PowerLawSpectralModel,
    SkyModel,
)
from test_gammapy_sensitivity import example  # noqa:E402

from rastropy import _gammapy_joint as j  # noqa:E402

FAST = j.fits._OP, "rust", j._REASON
REF = j.fits._OP, "gammapy", j._REASON
REUSE = j._INTEGRAL, "reuse", j._REASON
COV = "gammapy.Datasets.models", "rust", j._REASON


def packed(values):
    # Match the two bytes of FITS row padding in live H.E.S.S. maps.
    stride = values.shape[1] * 8 + 2
    result = np.ndarray(
        values.shape,
        dtype=">f8",
        buffer=bytearray(1 + stride * len(values)),
        offset=1,
        strides=(stride, 8),
    )
    result[:] = values
    assert not result.flags.aligned and not result.flags.c_contiguous
    return result


def spectrum(form="power", layout="native", n=3, bins=8):
    _, ds = example(bins, n)
    model = PowerLawSpectralModel if form == "power" else ExpCutoffPowerLawSpectralModel
    spec = model(index=2.1, amplitude="1e-11 cm-2 s-1 TeV-1")
    sky = SkyModel(spectral_model=spec, name="target")
    ds.models = [sky]
    for d in ds:
        d.npred_signal()
        e = next(iter(d.evaluators.values()))
        if layout == "fits":
            e.edisp.data = packed(e.edisp.pdf_matrix)
            e.exposure.data = packed(e.exposure.data.reshape(-1, 1))[:, :, None]
            assert not e.edisp.data.dtype.isnative and not e.exposure.data.flags.aligned
        elif layout == "double":
            e.edisp.data = e.edisp.data.astype(float)
            e.exposure.data = e.exposure.data.astype(float)
        e.reset_cache_properties()
    return ds, sky, spec


def bits(x):
    if x is None:
        return None
    a = np.asarray(x)
    return type(x), a.dtype.str, a.shape, a.strides, a.flags.num, a.tobytes()


def reading(m):
    return type(m), type(m.geom), str(m.unit), repr(m.meta), bits(m.data)


def bindings():
    return Fit.run, Fit.stat_profile, vars(j.fits._W)["stat_sum_dataset"], j.Datasets.models


def snapshot(ds, sky, spec, parents):
    current = [v._covariance.data for v in (ds, sky, spec)]
    rows = []
    for d in ds:
        e = next(iter(d.evaluators.values()))
        rows.append(
            (
                reading(e._compute_npred),
                reading(e._computation_cache),
                e._compute_npred is e._computation_cache,
                bits(e._cached_parameter_values),
                bits(e._cached_parameter_values_previous),
                bits(d.mask),
                bits(e.exposure.data),
                bits(e.edisp.pdf_matrix),
                bits(d.counts.data),
                bits(d.counts_off.data),
            )
        )
    return (
        rows,
        [(p.name, bits(p.value), bits(p.error), p.frozen) for p in sky.parameters],
        [bits(a) for a in parents + current],
        [a is b for a in parents for b in current],
    )


def replay(fast, form, layout, kind):
    ds, sky, spec = spectrum(form, layout)
    before = bindings()
    ds.stat_sum()
    parents = [v._covariance.data for v in (ds, sky, spec)]
    evs = [next(iter(d.evaluators.values())) for d in ds]
    sequences = [e.methods_sequence for e in evs]
    public = [e._compute_npred for e in evs]
    saved = [reading(m) for m in public]
    output = []
    with (
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() as calls,
        rt.accelerate_gammapy_covariance(shared_model=True) if fast else nullcontext(),
        rt.accelerate_gammapy_fits(joint=True) if fast else nullcontext(),
    ):
        warnings.simplefilter("always")
        if kind == "fit":
            fit = Fit().run(ds)
            output.append(
                (
                    fit.nfev,
                    fit.success,
                    fit.message,
                    bits(fit.total_stat),
                    bits(fit.covariance_result.matrix),
                )
            )
        else:
            for step in range(2):
                if step:
                    ds[1].counts.data[0] += 3
                    ds[0].mask_safe.data[0] = True
                    evs[-1].exposure.data[0] *= 1.4
                    evs[-1].reset_cache_properties()
                if kind == "index":
                    p = spec.index
                    p.scan_values = np.array([1.8, 2.1, 2.1, 2.5, 2.0, 1.9])
                else:
                    p = spec.amplitude
                    p.scan_values = np.array([1.0, 1.0, 2.0, 0.0, 1.7, 1.0]) * 1e-11
                old = p.value
                result = (
                    Fit().stat_profile(ds, p)
                    if step
                    else Fit().stat_profile(datasets=ds, parameter=p)
                )
                assert p.value == old and result["fit_results"] == []
                output.append([(key, bits(value)) for key, value in result.items()])
                output.append(snapshot(ds, sky, spec, parents))
        output.append(snapshot(ds, sky, spec, parents))
    assert bindings() == before and j.fits._TRIALS.get() is None
    assert all(e.methods_sequence is seq for e, seq in zip(evs, sequences, strict=True))
    assert saved == [reading(m) for m in public]
    assert bool(calls[FAST]) is fast and bool(calls[COV]) is fast
    if kind == "index":
        assert bool(calls[REUSE]) is fast
    return output, [(w.category, str(w.message)) for w in log]


@pytest.mark.parametrize("form", ["power", "cutoff"])
@pytest.mark.parametrize("layout", ["native", "fits", "double"])
@pytest.mark.parametrize("kind", ["index", "norm"])
def test_scans_and_second_call(form, layout, kind):
    assert replay(True, form, layout, kind) == replay(False, form, layout, kind)


@pytest.mark.parametrize("layout", ["native", "fits"])
def test_minuit_fit(layout):
    assert replay(True, "power", layout, "fit") == replay(False, "power", layout, "fit")


@pytest.mark.parametrize("form", ["power", "cutoff"])
@pytest.mark.parametrize("variance", [0.0, -0.0, 1e-20, 0.25, 9.0])
def test_covariance_updates_visible_on_old_arrays(form, variance):
    def once(active):
        ds, sky, spec = spectrum(form, n=2, bins=3)
        ds.models
        pars = spec.parameters
        n = len(pars)
        ds._covariance.data = np.full((n, n), 0.7)
        parent = ds._covariance.data
        first, second = [obj._covariance.data for obj in (sky, spec)]
        first[:] = 0.8
        second[:] = 0.3
        for i, p in enumerate(pars):
            parent[i, i] = variance
            p.error = 1.1
            second[i, i] = p.error**2 + (1e-7 if i % 2 else 0.1)
        arrays = [parent, first, second]
        status = j._covariance(ds, sky) if active else ds.models
        assert status is not None and status._covariance.data is parent
        arrays.extend([obj._covariance.data for obj in (sky, spec)])
        assert len({id(a) for a in arrays}) == 5
        return (
            [bits(a) for a in arrays],
            bits(status._covariance._variance),
            [bits(p.error) for p in pars],
            list(vars(status)),
        )

    assert once(False) == once(True)


@pytest.mark.parametrize(
    "reason", ["alias", "readonly", "negative", "nonzero-int", "nan", "lazy", "strided"]
)
def test_invalid_covariance_never_partially_written(reason):
    ds, sky, spec = spectrum(n=2, bins=3)
    ds.models
    parent, first, child = [v._covariance for v in (ds, sky, spec)]
    parent.data = np.eye(3)
    if reason == "alias":
        first.data = child.data
    elif reason == "readonly":
        child.data.flags.writeable = False
    elif reason == "negative":
        parent.data[1, 1] = -1
    elif reason == "nonzero-int":
        parent.data = np.eye(3, dtype=int)
    elif reason == "nan":
        parent.data[2, 1] = np.nan
    elif reason == "lazy":
        child._data = None
    elif reason == "strided":
        child.data = np.eye(6)[::2, ::2]
    old = [a._data for a in (parent, first, child)]
    before = list(map(bits, old))
    assert j._covariance(ds, sky) is None
    assert before == list(map(bits, old))
    assert all(a._data is b for a, b in zip((parent, first, child), old, strict=True))


@pytest.mark.parametrize(
    "reason",
    [
        "distinct",
        "trace",
        "prior-iteration",
        "single",
        "mask",
        "disabled",
        "backend",
        "errors",
        "options",
        "outside",
        "changed-method",
    ],
)
def test_unqualified_fits_keep_gammapy(reason, monkeypatch):
    ds, sky, spec = spectrum(n=2, bins=3)
    f = Fit()
    settings = {}
    if reason == "distinct":
        ds[1].models = SkyModel(spectral_model=PowerLawSpectralModel(), name="second")
    elif reason == "trace":
        f = Fit(store_trace=True)
    elif reason == "prior-iteration":
        spec.index.scan_values = np.array([2.0, 2.5], dtype=np.float32)
    elif reason == "single":
        ds = j.Datasets([ds[0]])
    elif reason == "mask":
        ds[0].mask_fit = ds[0].mask_safe.copy()
    elif reason == "backend":
        f = Fit(backend="scipy")
    elif reason == "options":
        f = Fit(optimize_opts={"tol": 1.0e-5})
    elif reason == "errors":
        settings["over"] = "raise"
    elif reason == "changed-method":
        original = j.MapEvaluator.compute_flux_spectral
        monkeypatch.setattr(j.MapEvaluator, "compute_flux_spectral", lambda e: original(e))
    elif reason == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    if reason != "prior-iteration":
        spec.index.scan_values = np.array([1.95, 2.0, 2.1])
    before = bindings()
    with (
        rt.capture_dispatch() as calls,
        np.errstate(**settings),
        rt.accelerate_gammapy_fits(joint=reason != "outside"),
    ):
        assert np.isfinite(f.stat_profile(ds, spec.index)["stat_scan"]).all()
    assert not calls[FAST] and not calls[REUSE] and bindings() == before


def test_unknown_parameters_and_failures_restore_bindings(monkeypatch):
    ds, sky, spec = spectrum(n=2, bins=3)
    before = bindings()
    spec.index.scan_values = np.array([1.9, 2.1, 2.2])
    original = spec.index.value

    def run(active):
        with rt.accelerate_gammapy_fits(joint=active):
            with pytest.raises(Exception) as info:
                Fit().stat_profile(ds, "does_not_exist")
        return type(info.value), str(info.value)

    assert run(False) == run(True)
    assert bindings() == before
    ev = next(iter(ds[0].evaluators.values()))
    methods = ev.methods_sequence

    def injected(self, group, record=True):
        if record:
            raise RuntimeError("observation interrupted")
        return ref(self, group, record)

    ref = j._Response.project
    monkeypatch.setattr(j._Response, "project", injected)
    with (
        pytest.raises(RuntimeError, match="observation interrupted"),
        rt.accelerate_gammapy_fits(joint=True),
    ):
        Fit().stat_profile(ds, spec.index)
    assert spec.index.value == original and ev.methods_sequence is methods
    assert j.fits._TRIALS.get() is None and bindings() == before
    with (
        pytest.raises(TypeError, match="joint must be a bool"),
        rt.accelerate_gammapy_fits(joint=1),
    ):
        pass
    assert bindings() == before


def test_different_grids_and_failed_probe(monkeypatch):
    ds, sky, spec = spectrum(n=3, bins=4)
    group = j.admit((Fit(), ds), {})
    d = ds[0]
    expected = d.stat_sum_likelihood()
    assert j._prepare(group, d, expected) is not None
    assert j._prepare(group, d, np.nextafter(expected, np.inf)) is None
    group.edges = b"unequal"
    assert j._prepare(group, d, expected) is None
    calls = []

    def mismatch(*args):
        calls.append(args[1].name)
        return None

    monkeypatch.setattr(j, "_prepare", mismatch)
    spec.index.scan_values = np.array([1.8, 1.9, 2.0, 2.1])
    with rt.accelerate_gammapy_fits(joint=True), rt.capture_dispatch() as routes:
        Fit().stat_profile(ds, spec.index)
    assert routes[REF] == 12 and not routes[FAST] and len(calls) == 3

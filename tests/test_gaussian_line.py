"""Differential Gaussian1D profile, analytic Jacobian and full nonlinear fits."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context
from inspect import signature

import numpy as np
import pytest
from astropy import units as u
from astropy.modeling import fitting
from astropy.modeling.models import Gaussian1D as G

import rastropy as rt
from rastropy import _native


def state(a):
    if isinstance(a, (tuple, list)):
        return type(a), [state(v) for v in a]
    if isinstance(a, np.ndarray):
        return (
            type(a),
            a.shape,
            a.strides,
            a.dtype.str,
            a.flags.num,
            a.base is None,
            str(getattr(a, "unit", "")),
            a.tobytes(),
        )
    if isinstance(a, np.generic):
        return type(a), a.tobytes()
    return a


def observe(op):
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        try:
            result = state(op())
        except Exception as exc:
            result = type(exc), exc.args
    return result, [(w.category, str(w.message)) for w in notices]


@pytest.mark.parametrize("kind", ["python", "scalar", "array", "mixed"])
@pytest.mark.parametrize("n", [4096, 4097, 65539])
@pytest.mark.parametrize("amp", [0.0, -0.0, 1.0, -3.7, 1e-308])
@pytest.mark.parametrize("width", [1e-9, 1.1717, 1e9])
def test_nonuniform_profiles(kind, n, amp, width):
    # Deliberately put far tails, the smallest surviving subnormals, zeros
    # and two disjoint line regions in the same irregular wavelength vector.
    x = np.linspace(-150, 150, n)
    x[256:271] = [
        0.0,
        -0.0,
        -40.0,
        40.0,
        -39.0,
        39.0,
        -38.6,
        38.6,
        38.5,
        -38.5,
        37.8,
        -37.8,
        1e-178,
        -1e-178,
        1e-310,
    ]
    x[-257] = np.nextafter(40.0, 0.0)
    x *= width
    x.flags.writeable = False
    params = [amp, -0.0, width]
    if kind == "scalar":
        params = list(map(np.float64, params))
    if kind == "array":
        params = [np.array([v]) for v in params]
    if kind == "mixed":
        params = [np.float64(amp), np.array([-0.0]), width]
    original = state((x, params))

    def call():
        return G.evaluate(x, *params), G.fit_deriv(x, *params)

    expected = observe(call)
    with rt.accelerate_gaussians() as scope:
        assert observe(call) == expected
        assert scope.lines == scope.derivatives == 1
    assert scope.restored and state((x, params)) == original


@pytest.mark.parametrize("n", [4095, 4096, 4097])
@pytest.mark.parametrize("amp", [-2, -0.0, 1, 2.5])
def test_all_tails_and_output_ownership(amp, n):
    x = np.resize(np.array([-1e12, 1e12, 40.0, -40.0]), n)

    def call():
        return [G.evaluate(x, amp, 0, 1), *G.fit_deriv(x, amp, 0, 1)]

    expected = state(call())
    with rt.accelerate_gaussians() as scope:
        values = call()
        assert state(values) == expected
        for i, a in enumerate(values):
            assert a.base is None and a.flags.writeable
            assert all(not np.shares_memory(a, b) for b in [x, *values[i + 1 :]])
            a.fill(11.0)
        assert state(call()) == expected
        assert scope.lines == scope.derivatives == 2 * int(n >= 4096)


@pytest.mark.parametrize(
    "reason",
    [
        "small",
        "rank",
        "strides",
        "float32",
        "endian",
        "nan",
        "inf",
        "over",
        "mask",
        "list",
        "integer",
        "quantity",
        "zero",
        "negative",
        "tiny",
        "wide",
        "modelset",
        "subclass",
        "parameter",
        "amplitude",
        "center",
        "missing",
        "keyword",
        "underflow",
        "seterr",
        "unaligned",
        "metadata",
    ],
)
@pytest.mark.parametrize("method", ["evaluate", "fit_deriv"])
def test_decline_observations(reason, method):
    x = np.linspace(-1e3, 1e3, 8192)
    params = [1.0, 0.0, 1.0]
    kw = {}
    if reason == "rank":
        x = x.reshape(2, -1)
    if reason == "small":
        x = x[:4095]
    if reason == "strides":
        x = x[::2]
    if reason in ("float32", "endian", "integer"):
        x = x.astype(dict(float32="f4", endian=">f8", integer="i8")[reason])
    if reason in ("nan", "inf", "over"):
        x[-1] = dict(nan=np.nan, inf=np.inf, over=np.nextafter(1e12, np.inf))[reason]
    if reason == "mask":
        x = np.ma.array(x, mask=x < 2)
    if reason == "list":
        x = list(x)
    if reason == "quantity":
        x = x * u.AA
        params = [1.0 * u.Jy, 0.0 * u.AA, 1.0 * u.AA]
    if reason in ("zero", "negative", "tiny", "wide"):
        params[-1] = dict(zero=0.0, negative=-1.0, tiny=1e-10, wide=2e9)[reason]
    if reason == "modelset":
        params[0] = np.ones(2)
    if reason == "subclass":
        x = x.view(type("Subclass", (np.ndarray,), {}))
    if reason == "parameter":
        params[-1] = np.float32(1.0)
    if reason == "amplitude":
        params[0] = np.inf
    if reason == "center":
        params[1] = np.nan
    if reason == "missing":
        params.pop()
    if reason == "keyword":
        kw["stddev"] = params.pop()
    if reason == "unaligned":
        temp = np.ndarray(x.shape, buffer=bytearray(x.nbytes + 1), offset=1, dtype="f8")
        temp[:] = x
        x = temp
    if reason == "metadata":
        x = x.view(np.dtype("f8", metadata={"tag": "q"}))

    def op():
        return getattr(G, method)(x, *params, **kw)

    with np.errstate(
        **dict(underflow={"under": "raise"}, seterr={"over": "ignore"}).get(reason, {})
    ):
        expected = observe(op)
        with rt.accelerate_gaussians() as scope:
            assert observe(op) == expected
            assert scope.lines == scope.derivatives == 0 and scope.fallbacks == 1


@pytest.mark.parametrize("fitter", [fitting.TRFLSQFitter, fitting.LevMarLSQFitter])
@pytest.mark.parametrize("fixed", [False, True])
def test_fit_preserves_optimizer_diagnostics(fitter, fixed):
    x = np.linspace(-32.0, 32.0, 8193)
    flux = G(2.7, 1.2, 0.834)(x) + np.random.default_rng(312).normal(0, 0.002, x.size)
    weights = np.linspace(1.0, 2.0, len(x))
    originals = state((x, flux, weights))

    def run(enabled):
        model = G(1.9, 0.45, 1.0, fixed={"stddev": fixed})
        before = state(model.parameters)
        fit = fitter(calc_uncertainties=True)
        with rt.accelerate_gaussians() if enabled else nullcontext() as scope:
            result = fit(model, x, flux, weights=weights)
            residuals = flux - result(x)
            if enabled:
                assert scope.lines >= 2 and scope.derivatives > 0
        assert state(model.parameters) == before and state((x, flux, weights)) == originals
        return (
            state(result.parameters),
            state(residuals),
            {k: state(v) for k, v in fit.fit_info.items()},
        )

    expected = run(False)
    assert run(True) == expected


def test_scope_bindings_and_foreign_replacement(monkeypatch):
    x = np.linspace(-25.0, 25.0, 4096)
    model = G(2.0, 1.0, 1.5)
    before = vars(G)["evaluate"], vars(G)["fit_deriv"]
    prebound = G.evaluate
    saved = np.exp
    expected = model(x).tobytes()
    with rt.capture_dispatch() as trace, rt.accelerate_gaussians() as audit:
        assert signature(G.evaluate) == signature(prebound)
        assert signature(G.fit_deriv) == signature(before[1].__func__)
        assert model(x).tobytes() == expected
        assert Context().run(model, x).tobytes() == expected
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(copy_context().run, model, x).result().tobytes() == expected
        with rt.use_backend("astropy"):
            assert model(x).tobytes() == expected
        with monkeypatch.context() as m:
            m.setattr(np, "exp", lambda *a, **kw: saved(*a, **kw))
            assert model(x).tobytes() == expected
        assert prebound(x, 2.0, 1.0, 1.5).tobytes() == expected
        assert audit.lines == 1 and audit.fallbacks == 4
    assert trace["modeling.Gaussian1D.evaluate", "rust", "spectral line"] == 1
    assert audit.restored and before == (vars(G)["evaluate"], vars(G)["fit_deriv"])
    replacement = staticmethod(lambda: None)
    try:
        with pytest.raises(RuntimeError, match="replaced"), rt.accelerate_gaussians() as audit:
            G.fit_deriv = replacement
        assert vars(G)["fit_deriv"] is replacement and not audit.restored
        assert vars(G)["evaluate"] is before[0]
    finally:
        G.fit_deriv = before[1]


@pytest.mark.parametrize("copy", [False, True])
@pytest.mark.parametrize("mode", ["r", "r+", "c"])
def test_file_backed_spectrum(tmp_path, copy, mode):
    path = tmp_path / "observed.npy"
    values = np.linspace(9387, 24700, 65539)
    np.save(path, values)
    before = path.read_bytes()
    mapped = np.load(path, mmap_mode=mode)
    x = mapped.copy() if copy else mapped
    assert type(x) is np.memmap
    g = G(-0.84, 15233.13, 0.2)

    def call():
        return [g(x), *g.fit_deriv(x, *g.parameters)]

    expected = state(call())
    with rt.accelerate_gaussians() as scope:
        result = call()
        assert state(result) == expected
        for v in result:
            assert not np.shares_memory(v, x) and type(v) is np.ndarray
            v.fill(-1.0)
        assert scope.lines == scope.derivatives == 1
    mapped.flush()
    assert path.read_bytes() == before and x.tobytes() == values.tobytes()


@pytest.mark.parametrize("bad", [np.nan, np.inf, np.nextafter(1e12, np.inf)])
@pytest.mark.parametrize("deriv", [False, True])
def test_broad_line_requires_valid_interior(bad, deriv):
    x = np.linspace(-2.0, 2.0, 8193)
    # Two in-range endpoints guarantee a full span, never interior validity.
    x[len(x) // 2] = bad

    def call():
        return (G.fit_deriv if deriv else G.evaluate)(x, 1.0, 0.0, 2.0)

    expected = observe(call)
    with rt.accelerate_gaussians() as scope:
        assert observe(call) == expected
        assert scope.fallbacks == 1 and scope.lines == scope.derivatives == 0
    assert scope.restored


def test_native_span_guards():
    x = np.arange(4096.0)
    for bad in [(-1, 3), (11, 10), (0, 4097)]:
        with pytest.raises((ValueError, OverflowError)):
            _native.gaussian_line_derivatives(x, x, bad, [1.0] * 4)
    with pytest.raises(ValueError):
        _native.gaussian_line_derivatives(x, x[:-1], (0, 1), [1.0] * 4)
    assert _native.gaussian_line(x, 0.0, 0.0, 1.0, False) is None
    assert _native.gaussian_line(x, 0.0, 1.0, np.inf, True) is None

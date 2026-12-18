"""Behavioral parity for polynomial evaluation, direct bases and linear solvers."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import astropy
import numpy as np
import pytest
from astropy.modeling import fitting, models

import rastropy as rt
from rastropy import _native, _polynomial

FAMILIES = (models.Chebyshev1D, models.Polynomial1D, models.Legendre1D, models.Hermite1D)
ACTIVE = (
    astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and _native.short_stack_fp_supported()
    and _polynomial._SERIES is not None
)


def state(a):
    if isinstance(a, np.ndarray):
        return (type(a), a.shape, a.dtype.str, a.strides, a.flags.num, a.tobytes(), state(a.base))
    if isinstance(a, dict):
        return [(k, state(v)) for k, v in a.items()]
    if isinstance(a, (list, tuple)):
        return type(a), [state(v) for v in a]
    if isinstance(a, (float, np.generic)):
        return type(a), np.asarray(a).tobytes()
    return a


def observe(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            data = state(fn())
        except AssertionError:
            raise
        except Exception as e:
            data = type(e), str(e)
    return data, [(w.category, str(w.message)) for w in seen]


@pytest.mark.parametrize("cls", FAMILIES)
@pytest.mark.parametrize("degree", range(1, 17))
def test_recurrences_against_astropy(cls, degree):
    rng = np.random.default_rng(400 + degree)
    m = cls(degree)
    f = "horner" if cls is models.Polynomial1D else "clenshaw"
    original, basis = getattr(cls, f), m.fit_deriv
    slot = vars(cls)[f]
    with rt.accelerate_polynomial_fits(models=True) as case:
        assert inspect.signature(getattr(cls, f)) == inspect.signature(original)
        assert inspect.signature(m.fit_deriv) == inspect.signature(basis)
        for n in range(256, 264):
            x = rng.uniform(-2.0, 2.0, n)
            x[:9] = [-0.0, 0.0, 1e6, -1e6, 5e-324, -5e-324, 1.0, -1.0, 1e-300]
            x.flags.writeable = False
            p = rng.normal(size=degree + 1)
            p[0] = [-0.0, 1e100, -1e100, 5e-324][n % 4]
            before = state(x), state(p)
            coeffs = (tuple(p), tuple(map(float, p)), tuple(p[i : i + 1] for i in range(len(p))))
            for c in coeffs:
                y = getattr(cls, f)(x, c)
                assert state(y) == state(original(x, c))
                assert not np.shares_memory(y, x) and not np.shares_memory(y, p)
                y.fill(0)
            out = m.fit_deriv(x, *p)
            assert state(out) == state(basis(x, *p))
            assert out.base.flags.owndata and not np.shares_memory(out, x)
            out.base.fill(np.nan)
            assert (state(x), state(p)) == before
        assert case.bases == 8 * ACTIVE and case.evaluations == 24 * ACTIVE
    assert case.restored and vars(cls)[f] is slot


@pytest.mark.parametrize("cls", FAMILIES)
@pytest.mark.parametrize("mode", ["plain", "weights", "mask", "fixed", "inplace", "rank", "bad"])
def test_linear_fit_state(cls, mode):
    x = np.linspace(-1, 1, 4097) if mode != "rank" else np.ones(4097)
    y = np.cos(x) + x * 0.1
    if mode == "mask":
        y = np.ma.array(y, mask=np.arange(len(y)) % 9 == 2)
    weights = np.linspace(1.0, 2.0, len(x)) if mode == "weights" else None
    if mode == "bad":
        weights = np.ones(x.size - 1)

    def fit():
        m = cls(4, domain=(-2.0, 2.0))
        if mode == "fixed":
            m.c1.fixed = True
        solver = fitting.LinearLSQFitter()
        before = state(x), state(y), state(weights)
        try:
            result = solver(m, x, y, weights=weights, inplace=mode == "inplace")
            outcome = (result is m, result.parameters, result(x), result.fixed, result.domain)
        except Exception as e:
            if mode != "bad":
                raise AssertionError(mode) from e
            outcome = (type(e), str(e))
        assert (state(x), state(y), state(weights)) == before
        return outcome, m.parameters, m.fixed, m.domain, solver.fit_info

    ref = observe(fit)
    with rt.accelerate_polynomial_fits(models=True) as case:
        assert observe(fit) == ref
        if mode in ("plain", "weights", "inplace") and ACTIVE:
            assert case.bases and case.evaluations


@pytest.mark.parametrize("cls", FAMILIES)
@pytest.mark.parametrize(
    "mode",
    [
        "empty",
        "small",
        "huge",
        "negstride",
        "rank",
        "f4",
        "nonfinite",
        "invalid",
        "mixed",
        "largecoef",
        "limit",
        "err",
        "zero",
    ],
)
def test_fallbacks(cls, mode):
    x = np.arange(257, dtype=float)
    m = cls({"limit": 17, "zero": 0}.get(mode, 3))
    coeffs = tuple(m.parameters)
    if mode == "small":
        x = x[:255]
    if mode == "empty":
        x = x[:0]
    if mode == "huge":
        x[-1] = np.nextafter(1.0e6, np.inf)
    if mode == "nonfinite":
        x.view("u8")[-1] = 0x7FF0000000000001
    if mode == "negstride":
        x = x[::-1]
    if mode == "f4":
        x = x.astype("f4")
    if mode == "rank":
        x = x[None, :]
    if mode == "invalid":
        coeffs = ()
    if mode == "mixed":
        coeffs = (np.float32(1.0), *coeffs[1:])
    if mode == "largecoef":
        coeffs = (np.nextafter(1e100, np.inf), *coeffs[1:])

    def value():
        return (m.horner if cls is models.Polynomial1D else m.clenshaw)(x, coeffs)

    with np.errstate(invalid="raise" if mode == "err" else "warn"):
        ref = observe(value)
        matrix = observe(lambda: m.fit_deriv(x))
        with rt.accelerate_polynomial_fits(models=True) as case:
            assert observe(value) == ref
            assert observe(lambda: m.fit_deriv(x)) == matrix
            assert case.evaluations == 0
            if mode not in ("mixed", "invalid", "largecoef"):
                assert case.bases == 0


def test_scope_ownership_and_failure(monkeypatch):
    cls = models.Chebyshev1D
    m = cls(3)
    x = np.linspace(-1, 1, 1024)
    slot = vars(cls)["clenshaw"]
    basis = vars(cls)["fit_deriv"]
    ref = state(m(x))
    with (
        pytest.raises(ValueError, match="deliberate"),
        rt.accelerate_polynomial_fits(models=True) as case,
    ):
        retained = cls.clenshaw
        ctx = copy_context()
        assert state(Context().run(m, x)) == ref
        with ThreadPoolExecutor(1) as pool:
            assert state(pool.submit(ctx.run, m, x).result()) == ref
        with rt.use_backend("astropy"):
            assert state(m(x)) == ref
        with monkeypatch.context() as mp:
            mp.setattr(_native, "short_stack_fp_supported", lambda: False)
            assert state(m(x)) == ref
        assert case.evaluations == 0
        assert state(m(x)) == ref
        raise ValueError("deliberate")
    assert vars(cls)["clenshaw"] is slot and vars(cls)["fit_deriv"] is basis
    assert state(ctx.run(retained, x, tuple(m.parameters))) == state(
        cls.clenshaw(x, tuple(m.parameters))
    )
    assert case.evaluations == ACTIVE and case.restored
    with monkeypatch.context() as mp:
        mp.setattr(cls, "clenshaw", slot)
        with (
            pytest.raises(RuntimeError, match="replaced"),
            rt.accelerate_polynomial_fits(models=True) as case,
        ):
            foreign = staticmethod(lambda x, coeffs: x)
            cls.clenshaw = foreign
        assert not case.restored and vars(cls)["clenshaw"] is foreign
        assert vars(cls)["fit_deriv"] is basis


def test_early_decline_and_lengths():
    a = np.ones(257)
    for x in (a[:0], np.ones(17)[::2]):
        for fn, opt in [(_native.polynomial_values, [1.0, 2.0]), (_native.polynomial_basis, 1)]:
            with pytest.raises(ValueError):
                fn(x, 0, opt)
    for k in range(4):
        for n in (0, 17):
            with pytest.raises(ValueError):
                _native.polynomial_values(a, k, [1.0] * (n + 1))
            with pytest.raises(ValueError):
                _native.polynomial_basis(a, k, n)
        assert _native.polynomial_values(a, k, [1.0, np.nan]) is None
        assert _native.polynomial_values(a, k, [1.0, np.inf]) is None
        assert _native.polynomial_values(a, k, [1.0, 1.0e101]) is None

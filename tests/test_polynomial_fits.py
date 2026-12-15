"""Exercise actual Astropy optimizers, model state and the Jacobian boundary."""

import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import astropy
import numpy as np
import pytest
from astropy.modeling import fitting, models

import rastropy as r
from rastropy import _native

MODELS = [models.Chebyshev1D, models.Polynomial1D, models.Legendre1D, models.Hermite1D]
BASE = fitting._NonLinearLSQFitter
native = pytest.mark.skipif(
    astropy.__version__ != "7.2.4" or np.__version__ != "2.5.5" or sys.platform != "linux",
    reason="polynomial fit dispatch profile",
)


def state(obj):
    if isinstance(obj, np.ndarray):
        return (
            type(obj),
            obj.dtype.str,
            obj.shape,
            obj.strides,
            obj.flags.writeable,
            obj.flags.aligned,
            obj.flags.owndata,
            obj.tobytes(),
            None if obj.base is None else (type(obj.base), obj.base.shape, obj.base.strides),
        )
    if isinstance(obj, dict):
        return type(obj), [(key, state(v)) for key, v in obj.items()]
    if isinstance(obj, (list, tuple)):
        return type(obj), list(map(state, obj))
    if isinstance(obj, (np.generic, float)):
        return type(obj), np.asarray(obj).tobytes()
    return obj


def observed(call):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            result = state(call())
        except Exception as error:
            result = ("error", type(error), error.args)
    return result, [(w.category, str(w.message)) for w in seen]


def args(cls, degree, length, weighted):
    rng = np.random.default_rng(20261215268 + degree)
    m = cls(degree)
    m.sync_constraints = False
    x = rng.uniform(-5, 5, length)
    x[:10] = [-0.0, 0.0, -1.0, 1.0, 0.5, -0.5, 1e6, -1e-8, -1e6, 1e-8]
    # The full solar atlas has a sample very close to the scaled origin.
    x[10:15] = [1e-16, -1e-16, float.fromhex("0x1.13bcp-38"), 1e-12, -1e-13]
    y = rng.normal(size=length)
    w = rng.uniform(1, 3, length) if weighted else None
    if weighted:
        w[:6] = [-0.0, 0.0, -1.0, 1.0, 1e-16, 1e6]
        w[10:12] = [1e-16, -1e-16]
        w.flags.writeable = False
    x.flags.writeable = False
    return [m.parameters, m, w, x, y]


@pytest.mark.parametrize("cls", MODELS)
@pytest.mark.parametrize("degree", range(1, 17))
@pytest.mark.parametrize("weighted", [False, True])
def test_all_degrees(cls, degree, weighted):
    params, m, w, x, y = args(cls, degree, 257, weighted)
    ref = BASE._wrap_deriv(params, m, w, x, y)
    owner = _native.polynomial_jacobian(x, MODELS.index(cls), degree, w)
    result = owner.T if weighted else owner
    assert state(ref) == state(result)
    assert owner.flags.owndata and owner.flags.c_contiguous
    assert not np.shares_memory(owner, x)
    if weighted:
        assert state(result.base) == state(ref.base)


@native
@pytest.mark.parametrize("cls", MODELS)
@pytest.mark.parametrize("length", [255, 256, 257, 3827])
@pytest.mark.parametrize("weighted", [False, True])
def test_boundary_and_ownership(cls, length, weighted):
    a = args(cls, 3, length, weighted)
    m = a[1]
    before = state([*a[2:], m.parameters, m._constraints_cache])
    ref = BASE._wrap_deriv(*a)
    with r.capture_dispatch() as calls, r.accelerate_polynomial_fits() as scope:
        first = BASE._wrap_deriv(*a, fit_param_indices=None)
        other = BASE._wrap_deriv(*a)
        assert state(first) == state(other) == state(ref)
        first[:] = -12
        assert state(other) == state(ref)
        assert not np.shares_memory(first, other)
    count = 2 if length >= 256 else 0
    assert calls.get(("modeling.polynomial_fit", "rust", "polynomial Jacobian"), 0) == count
    assert scope.matrices == count and scope.fallbacks == 2 - count
    assert scope.weighted == count * weighted and scope.restored
    assert state([*a[2:], m.parameters, m._constraints_cache]) == before


@native
@pytest.mark.parametrize("cls", MODELS)
@pytest.mark.parametrize(
    "fitter_cls",
    [fitting.TRFLSQFitter, fitting.DogBoxLSQFitter, fitting.LMLSQFitter, fitting.LevMarLSQFitter],
)
@pytest.mark.parametrize("weighted", [False, True])
@pytest.mark.parametrize("inplace", [False, True])
def test_optimizers(cls, fitter_cls, weighted, inplace):
    x = np.linspace(-0.98, 0.98, 520)
    y = 1.1 + x * 0.17 - x * x * 0.2 + 0.01 * np.cos(37 * x)
    weights = np.linspace(0.8, 1, x.size) if weighted else None
    original = state([x, y, weights])
    fitter = fitter_cls(calc_uncertainties=True)
    prebound = fitter.__call__

    def fit():
        m = cls(3, name="continuum")
        result = prebound(m, x, y, weights=weights, inplace=inplace)
        return [
            type(result),
            result is m,
            result.name,
            result.parameters,
            result(x),
            m.parameters,
            result.sync_constraints,
            result._constraints_cache,
            m.sync_constraints,
            result.cov_matrix.cov_matrix,
            result.stds.stds,
            fitter.fit_info,
        ]

    expected, messages = observed(fit)
    assert type(expected) is tuple and expected[0] is list
    with r.accelerate_polynomial_fits() as scope:
        assert observed(fit) == (expected, messages)
    assert scope.matrices > 0 and scope.restored and scope.fallbacks == 0
    assert scope.weighted == scope.matrices * weighted
    assert state([x, y, weights]) == original


@native
@pytest.mark.parametrize(
    "case",
    [
        "length",
        "nan",
        "negative_inf",
        "too_small",
        "too_large",
        "weight_nan",
        "short_weights",
        "wrong_dtype",
        "fortran_slice",
        "non_native",
        "fixed",
        "tied",
        "model_family",
        "kwargs",
        "missing",
        "empty",
        "constraints",
        "shadow",
        "degree",
        "float_weight",
        "bad_parameter_shape",
        "all_keywords",
        "misaligned",
    ],
)
def test_delegation_warnings_and_errors(case):
    a = args(models.Chebyshev1D, 17 if case == "degree" else 3, 320, True)
    opts = {}
    if case == "length":
        a[-1] = a[-1][:10]
    elif case in {"nan", "negative_inf", "too_small", "too_large"}:
        a[3] = a[3].copy()
        a[3][-1] = {"nan": np.nan, "negative_inf": -np.inf, "too_small": 1e-17, "too_large": 1e220}[
            case
        ]
    elif case == "weight_nan":
        a[2] = a[2].copy()
        a[2][3] = np.nan
    elif case == "short_weights":
        a[2] = a[2][1:]
    elif case in {"wrong_dtype", "non_native"}:
        a[3] = a[3].astype("f4" if case == "wrong_dtype" else ">f8")
    elif case == "fortran_slice":
        a[3] = a[3][::-1]
    elif case in {"fixed", "tied"}:
        a[1].sync_constraints = True
        if case == "fixed":
            a[1].c0.fixed = True
        else:
            a[1].c0.tied = lambda m: m.c1.value
        a[1].sync_constraints = False
        a[0] = a[0][1:]
    elif case == "model_family":
        a[1] = models.Gaussian1D()
        a[0] = a[1].parameters
    elif case == "kwargs":
        opts = dict(bad_keyword=True)
    elif case == "missing":
        a.pop()
    elif case == "empty":
        a[3] = a[3][:0]
    elif case == "constraints":
        a[1].sync_constraints = True
    elif case == "shadow":
        a[1].fit_deriv = lambda x, *args: np.zeros((len(x), 4))
    elif case == "float_weight":
        a[2] = 1.0
    elif case == "bad_parameter_shape":
        a[0] = np.zeros(9)
    elif case == "all_keywords":
        opts = dict(zip(("params", "model", "weights", "x", "y"), a, strict=True))
        a = []
    elif case == "misaligned":
        a[3] = np.ndarray((320,), float, buffer=bytearray(320 * 8 + 1), offset=1)
        a[3][:] = 0.5

    def call():
        return BASE._wrap_deriv(*a, **opts)

    expected = observed(call)
    with r.accelerate_polynomial_fits() as scope:
        assert observed(call) == expected
    assert scope.matrices == 0 and scope.restored


@native
def test_restoration_monkeypatch_thread_and_context(monkeypatch):
    a = args(models.Chebyshev1D, 3, 512, False)
    slot = vars(BASE)["_wrap_deriv"]

    def call():
        return state(BASE._wrap_deriv(*a))

    expected = call()
    with pytest.raises(ValueError, match="sentinel"), r.accelerate_polynomial_fits() as ctx:
        with pytest.raises(RuntimeError), r.accelerate_polynomial_fits():
            pass
        assert Context().run(call) == expected
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(copy_context().run, call).result() == expected
            with pytest.raises(RuntimeError):
                pool.submit(r.accelerate_polynomial_fits().__enter__).result()
        with r.use_backend("astropy"):
            assert call() == expected
        with np.errstate(under="warn"):
            assert call() == expected
        with monkeypatch.context() as mp:
            mp.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert call() == expected
        with monkeypatch.context() as mp:
            mp.setattr(astropy, "__version__", "unsupported")
            assert call() == expected
        with monkeypatch.context() as mp:
            fn = models.Chebyshev1D.fit_deriv
            mp.setattr(models.Chebyshev1D, "fit_deriv", lambda m, x, *p: fn(m, x, *p))
            assert call() == expected
        assert ctx.matrices == 0 and call() == expected and ctx.matrices == 1
        raise ValueError("sentinel")
    assert ctx.restored and vars(BASE)["_wrap_deriv"] is slot
    with pytest.raises(RuntimeError), ctx:
        pass
    with monkeypatch.context() as mp:
        mp.setattr(BASE, "_wrap_deriv", slot)
        foreign = staticmethod(lambda *_: 42)
        with pytest.raises(RuntimeError, match="replaced"), r.accelerate_polynomial_fits() as ctx:
            BASE._wrap_deriv = foreign
        assert not ctx.restored and vars(BASE)["_wrap_deriv"] is foreign


def test_private_invalid_shapes_and_values():
    x = np.ones(256)
    for a, family, degree, weights in [
        (x, 4, 3, None),
        (x, 0, 17, None),
        (x, 0, 0, None),
        (x[:0], 0, 3, None),
        (x[::2], 0, 2, None),
        (x, 0, 3, x[:42]),
        (x, 0, 3, x[::-1]),
    ]:
        with pytest.raises(ValueError):
            _native.polynomial_jacobian(a, family, degree, weights)
    for v in [
        np.nextafter(1e-16, 0),
        1e7,
        -1e-17,
        np.nan,
        np.inf,
        -np.inf,
        np.finfo(float).smallest_subnormal,
    ]:
        a = x.copy()
        a[-1] = v
        assert _native.polynomial_jacobian(a, 0, 3, x) is None
        assert _native.polynomial_jacobian(x, 0, 3, a) is None


@native
@pytest.mark.parametrize("cls", MODELS)
@pytest.mark.parametrize("bounded", [False, True])
@pytest.mark.parametrize("valid", [255, 256])
def test_public_fitter_failure_recovery_and_filter_transition(cls, bounded, valid):
    """Reuse both objects across success, failure, filtering and a new fit."""
    x = np.linspace(-1.0, 1.0, valid + 1)
    y = 1.0 + 0.13 * x - 0.5 * x**2 + 0.01 * np.sin(31 * x)
    weights = np.linspace(0.75, 1.25, x.size)
    invalid = y.copy()
    invalid[42] = np.nan
    before = state([x, y, invalid, weights])

    def sequence(scope=None):
        fitter = fitting.TRFLSQFitter()
        m = cls(3, bounds={"c0": (-0.25, 0.25)} if bounded else {})
        snapshots = []
        for step, (signal, options) in enumerate(
            [
                (y, {}),
                (invalid, {}),
                (invalid, {"filter_non_finite": True}),
                (-y, {"maxiter": 1}),
                (y, {"estimate_jacobian": True}),
                (-y, {}),
            ]
        ):
            previous = fitter.fit_info
            start = scope.matrices if scope else 0

            def run():
                result = fitter(m, x, signal, weights=weights, inplace=True, **options)
                return [result is m, result.parameters, result(x)]

            outcome, messages = observed(run)
            if step == 1:
                assert outcome[:2] == ("error", fitting.NonFiniteValueError)
                assert fitter.fit_info is previous
            else:
                assert outcome[0] is list and outcome[1][0] is True
                assert fitter.fit_info is not previous
                assert bool(fitter.fit_info.success) == (step != 3)
                assert fitter.fit_info.jac.shape == (valid if step == 2 else x.size, 4)
                if bounded and step == 0:
                    assert fitter.fit_info.active_mask[0] == 1
            if scope:
                expected_native = step in (0, 3, 5) or (step == 2 and valid == 256)
                assert (scope.matrices > start) == expected_native
            snapshots.append(
                (
                    outcome,
                    messages,
                    state([m.parameters, m.bounds, m.sync_constraints, m._constraints_cache]),
                    state(fitter.fit_info),
                )
            )
        assert state([x, y, invalid, weights]) == before
        return snapshots

    expected = sequence()
    with r.accelerate_polynomial_fits() as scope:
        assert sequence(scope) == expected
    assert scope.restored and scope.matrices == scope.weighted


@native
@pytest.mark.parametrize("cls", MODELS)
@pytest.mark.parametrize("degree", [1, 2, 3, 8, 16])
def test_overlapping_inputs_and_exponent_range(cls, degree):
    """Adjacent slices may share memory across x, y and weights."""
    rng = np.random.default_rng(20261215 + degree)
    magnitudes = np.ldexp(rng.uniform(1.0, 2.0, 2050), rng.integers(-53, 19, 2050))
    values = magnitudes * rng.choice([-1.0, 1.0], size=magnitudes.size)
    values[:8] = [-0.0, 0.0, 1e-16, -1e-16, 1e6, -1e6, 1.0, -1.0]
    values.flags.writeable = False
    before = state(values)
    m = cls(degree)
    m.sync_constraints = False
    inputs = [m.parameters, m, values[1:-1], values[:-2], values[2:]]
    expected = BASE._wrap_deriv(*inputs)
    with r.accelerate_polynomial_fits() as scope:
        actual = BASE._wrap_deriv(*inputs)
    assert scope.matrices == scope.weighted == 1 and scope.restored
    assert state(actual) == state(expected)
    assert state(actual.base) == state(expected.base)
    assert not np.shares_memory(actual, values)
    assert state(values) == before

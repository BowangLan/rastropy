"""Reference comparisons for the integrated Gaussian discretization scope."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.convolution import Gaussian1DKernel, Gaussian2DKernel, discretize_model, utils
from astropy.modeling.models import Gaussian1D, Gaussian2D, Lorentz1D
from scipy import integrate

import rastropy as rt
from rastropy import _native
from rastropy import _quadrature as engine

pytestmark = pytest.mark.skipif(
    not engine._SUPPORTED or not _native.short_stack_fp_supported(),
    reason="requires the pinned SciPy and NumPy wheels and default FP environment",
)


def snapshot(a):
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, a.tobytes()


def bindings():
    return tuple(getattr(utils, key) for key in engine._ORIGINAL)


def observe(fn, active):
    original = bindings()
    with (
        rt.capture_dispatch() as calls,
        warnings.catch_warnings(record=True) as seen,
        rt.accelerate_gaussian_integration() if active else nullcontext(),
    ):
        warnings.simplefilter("always")
        try:
            result = fn()
        except Exception as exc:
            state = type(exc), exc.args
        else:
            if isinstance(result, (Gaussian1DKernel, Gaussian2DKernel)):
                model = result.model
                state = (
                    type(result),
                    snapshot(result.array),
                    result.separable,
                    result.is_bool,
                    result.truncation,
                    snapshot(model.parameters),
                    repr(model),
                )
            else:
                state = snapshot(result)
        messages = [(w.category, str(w.message)) for w in seen]
    assert original == bindings()
    return (state, messages), calls


def compare(fn, native):
    expected, _ = observe(fn, False)
    got, calls = observe(fn, True)
    assert got == expected
    assert sum(v for (_, route, _), v in calls.items() if route == "rust") == int(native)
    return got


@pytest.mark.parametrize("width", [1, 2, 4, 9, 16])
@pytest.mark.parametrize("sigma", [0.7, 1.0, 3.123])
def test_kernel_1d(sigma, width):
    state, _ = compare(lambda: Gaussian1DKernel(sigma, x_size=width, mode="integrate"), True)
    assert state[0] is Gaussian1DKernel


@pytest.mark.parametrize("size", [(1, 1), (2, 3), (3, 4)])
@pytest.mark.parametrize("theta", [0.0, 0.4321])
def test_rotated_kernel(size, theta):
    x, y = size
    state, _ = compare(
        lambda: Gaussian2DKernel(0.97, 1.23, theta, mode="integrate", x_size=x, y_size=y), True
    )
    assert state[0] is Gaussian2DKernel


@pytest.mark.parametrize("origin", [-123.5, -4, 0.0, np.int64(1234), 9999994])
def test_shifted_models(origin):
    g = Gaussian2D(3.7, origin + 0.71, -0.42, 1.39, 0.98, -0.45321)
    before = (snapshot(g.parameters), set(vars(g)))

    def evaluate():
        return discretize_model(g, (origin, origin + 2), (-1, 2), mode="integrate")

    state, _ = compare(evaluate, True)
    assert state[0] is np.ndarray and (snapshot(g.parameters), set(vars(g))) == before


@pytest.mark.parametrize("mode", ["center", "linear_interp", "oversample", "nonsense"])
def test_other_modes_unchanged(mode):
    state, _ = compare(lambda: Gaussian1DKernel(1.1, mode=mode), False)
    assert state[0] is (ValueError if mode == "nonsense" else Gaussian1DKernel)


@pytest.mark.parametrize(
    "fn",
    [
        lambda: discretize_model(Gaussian1D(), (0, 2.25), mode="integrate"),
        lambda: discretize_model(Gaussian1D(), (-1, 2), mode="integrate", factor=1.2),
        lambda: discretize_model(Gaussian2D(), (-1, 2), mode="integrate"),
        lambda: discretize_model(Gaussian1D(), (0, 2), (0, 2), mode="integrate"),
        lambda: Gaussian1DKernel(1, array=np.ones(3), mode="integrate"),
        lambda: Gaussian2DKernel(1, x_size=3.2, mode="integrate"),
        lambda: Gaussian1DKernel(1, mode="integrate", invalid=True),
        lambda: discretize_model(
            Gaussian1D(mean=1 * u.m, stddev=1 * u.m), (0, 1), mode="integrate"
        ),
    ],
)
def test_public_failures(fn):
    state, _ = compare(fn, False)
    assert issubclass(state[0], Exception)


@pytest.mark.parametrize(
    "model,extent",
    [
        (Gaussian1D(stddev=0.03), (-1, 2)),
        (Gaussian1D(amplitude=-1), (-1, 2)),
        (Gaussian1D(amplitude=0), (-1, 2)),
        (Gaussian1D(), (0.25, 2.25)),
        (Gaussian1D(), (0, 0)),
        (Gaussian1D(), (0, 37)),
        (Lorentz1D(), (-1, 2)),
    ],
)
def test_adaptive_or_unsupported(model, extent):
    state, _ = compare(lambda: discretize_model(model, extent, mode="integrate"), False)
    assert state[0] is np.ndarray


def test_rejected_outer_panel_and_restoration():
    # The narrow x profile forces subdivision in the outer integral.
    g = Gaussian2D(1, 0.183, 0, 0.039, 1.1)
    state, _ = compare(lambda: discretize_model(g, (0, 1), (0, 1), mode="integrate"), False)
    assert state[0] is np.ndarray
    original = bindings()
    with pytest.raises(RuntimeError, match="stop"), rt.accelerate_gaussian_integration():
        raise RuntimeError("stop")
    assert bindings() == original
    try:
        with rt.accelerate_gaussian_integration():
            utils.discretize_integrate_1D = lambda *a: "foreign"
        assert utils.discretize_integrate_1D() == "foreign"
    finally:
        utils.discretize_integrate_1D = original[0]
    assert bindings() == original


def test_mutation_nested_context_and_disabled_routes(monkeypatch):
    m = Gaussian1D()

    def call():
        return discretize_model(m, (0, 3), mode="integrate")

    original = bindings()
    expected = call()
    with rt.capture_dispatch() as calls, rt.accelerate_gaussian_integration():
        first = call()
        with rt.accelerate_gaussian_integration():
            second = call()
        first[0] = 12345
        assert second.tobytes() == expected.tobytes()
        m.mean = 1.123
        moved = call()
        assert not np.array_equal(moved, second)
        with ThreadPoolExecutor(1) as executor:
            assert executor.submit(copy_context().run, call).result().tobytes() == moved.tobytes()
        with rt.use_backend("astropy"):
            assert call().tobytes() == moved.tobytes()
        with np.errstate(invalid="raise"):
            assert call().tobytes() == moved.tobytes()
        with monkeypatch.context() as p:
            quad = integrate.quad
            p.setattr(integrate, "quad", lambda *args, **kwargs: quad(*args, **kwargs))
            assert call().tobytes() == moved.tobytes()
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        assert call().tobytes() == moved.tobytes()
    assert calls["convolution.discretize_integrate_1D", "rust", "first panel"] == 3
    assert original == bindings()
    assert moved.tobytes() == call().tobytes()


def test_nodes_and_embedded_sums_against_scipy():
    centers = np.array([-1e7, -0.5, 0, 0.5, 1, 1e7])
    nodes = _native.gaussian_nodes(centers).reshape(-1, 21)
    for mid, row in zip(centers, nodes, strict=True):
        args = []

        def fn(x):
            args.append(x)
            return np.exp(-0.56 * (x - mid) ** 2)

        value, _, info = integrate.quad(fn, mid - 0.5, mid + 0.5, full_output=1)
        assert info["neval"] == 21 and info["last"] == 1
        assert np.sort(row).tobytes() == np.sort(args).tobytes()
        got = _native.gaussian_integrals(np.exp(-0.56 * (row[None, :] - mid) ** 2))
        assert got[0].tobytes() == np.float64(value).tobytes()


def test_adaptive_boundary_against_actual_quadpack():
    # Track both accepted and subdivided integrals. Equal values alone
    # would not show whether a native decision incorrectly skipped refinement.
    accepted = subdivided = 0
    for offset in (0.0, 0.137, 0.48):
        for sigma in np.geomspace(0.022, 0.5, 42):
            g = Gaussian1D(1.7, offset, sigma)
            ref, _, status = integrate.quad(g, -0.5, 0.5, full_output=1)
            got = engine._batch(g, (0, 1))
            if status["last"] > 1:
                subdivided += 1
                assert got is None
            if got is not None:
                accepted += 1
                assert status["last"] == 1 and status["neval"] == 21
                assert got.tobytes() == np.float64(ref).tobytes()
    assert accepted > 20 and subdivided > 20


@pytest.mark.parametrize("narrow", ["x", "y", None])
def test_nested_adaptive_axis_against_actual_quadpack(narrow):
    model = Gaussian2D(
        1.23, 0.17, -0.236, 0.08 if narrow == "x" else 0.87, 0.08 if narrow == "y" else 0.93
    )
    inner = []

    def integrate_y(x):
        value, _, status = integrate.quad(lambda y: model(x, y), -0.5, 0.5, full_output=1)
        inner.append(status["last"])
        return value

    result, _, outer = integrate.quad(integrate_y, -0.5, 0.5, full_output=1)
    assert (outer["last"] > 1) == (narrow == "x")
    assert (max(inner) > 1) == (narrow == "y")
    got = engine._batch(model, (0, 1), (0, 1))
    if narrow is None:
        assert got is not None and got.tobytes() == np.float64(result).tobytes()
    else:
        assert got is None


@pytest.mark.parametrize("bad", [0, -1, np.nan, np.inf, 1e-241, 1e101])
def test_decline_whole_batch(bad):
    v = np.exp(-(_native.gaussian_nodes(np.arange(3.0)) ** 2)).reshape(3, 21)
    assert _native.gaussian_integrals(v) is not None
    v[-1, -1] = bad
    assert _native.gaussian_integrals(v) is None


def test_limits_strides_and_partial_batches():
    for n in (1, 4095, 4096, 4097, 65536):
        assert _native.gaussian_nodes(np.arange(float(n))).size == n * 21
    for v in (
        np.array([]),
        np.array([1.01]),
        np.array([1e7 + 0.5]),
        np.array([np.nan]),
        np.arange(65537.0),
        np.arange(4.0)[::2],
    ):
        assert _native.gaussian_nodes(v) is None
    for n in [0, 1, 20, 22, 440, 442]:
        assert _native.gaussian_integrals(np.ones((1, n))) is None
    assert _native.gaussian_integrals(np.ones((21, 3)).T) is None
    assert _native.gaussian_integrals(np.ones((65537, 21))) is None
    model = Gaussian2D(3.2, 8, 7, 4, 3.5, 0.74)
    block = engine._batch(model, (0, 17), (0, 16))
    assert block.shape == (16, 17)
    for i in [0, 254, 255, 256, 271]:
        y, x = divmod(i, 17)
        ref = discretize_model(model, (x, x + 1), (y, y + 1), mode="integrate")
        assert block[y, x].tobytes() == ref[0, 0].tobytes()

"""Astropy Gaussian2D and private native interface checks."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import astropy
import numpy as np
import pytest
from astropy.modeling.models import Gaussian2D as G

import rastropy as r
from rastropy import _native

PARAMS = (4.5, 3.25, 9.5, 3.125, 1.975, 0.75)


def observation(call):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            a = call()
        except Exception as exc:
            outcome = type(exc), exc.args
        else:
            outcome = (
                type(a),
                a.shape,
                a.dtype.str,
                a.strides,
                a.flags.owndata,
                a.flags.writeable,
                a.flags.aligned,
                a.tobytes(),
            )
        return outcome, [(w.category, str(w.message)) for w in seen]


@pytest.mark.parametrize("shape", [(16, 16), (37, 19), (1, 257), (512, 515)])
@pytest.mark.parametrize("angle", [-np.pi / 2, 0.0, 0.25, 2.7, 100.0])
@pytest.mark.parametrize("form", ["instance", "static", "array"])
def test_grid_exact_and_ownership(shape, angle, form):
    rng = np.random.default_rng(87)
    x, y = rng.uniform(-41, 41, (2, *shape))
    x[0, 0], y[0, 0] = PARAMS[1:3]
    theta = (*PARAMS[:-1], angle)
    model = G(*theta)
    params = tuple(np.array([p]) for p in theta) if form == "array" else theta

    def evaluate():
        return model(x, y) if form == "instance" else G.evaluate(x, y, *params)

    expected = observation(evaluate)
    read = x.tobytes(), y.tobytes(), model.parameters.tobytes()
    x.flags.writeable = False
    with r.capture_dispatch() as trace, r.accelerate_gaussians() as audit:
        assert observation(evaluate) == expected
        a, b = evaluate(), evaluate()
        assert not np.shares_memory(a, b) and not np.shares_memory(a, x)
        assert not np.shares_memory(b, y)
        assert read == (x.tobytes(), y.tobytes(), model.parameters.tobytes())
    assert audit.snapshot() == dict(images=0, grids=3, fallbacks=0, active=False, restored=True)
    assert trace["modeling.Gaussian2D.evaluate", "rust", "Gaussian polynomial"] == 3


@pytest.mark.parametrize("n", [255, 256, 257])
def test_threshold_integer_scalars_and_zero_sign(n):
    y, x = np.indices((1, n), dtype=float)

    def call():
        return G.evaluate(x, y, -0.0, 0, 0, 1, 1, 0)

    before = observation(call)
    with r.accelerate_gaussians() as audit:
        assert observation(call) == before
    assert audit.grids == int(n >= 256)


@pytest.mark.parametrize(
    "kind",
    [
        "float32",
        "strided",
        "different",
        "nan",
        "inf",
        "misaligned",
        "negative",
        "tiny",
        "invalid",
        "missing",
        "empty",
        "non-native",
        "masked",
    ],
)
def test_failure_and_warning_passthrough(kind):
    y, x = np.indices((16, 17), dtype=float)
    params = list(PARAMS)
    if kind == "float32":
        x = x.astype("f4")
    if kind == "strided":
        x = x[:, ::-1]
    if kind == "different":
        y = y[:-1]
    if kind in ("nan", "inf"):
        x[0, 0] = float(kind)
    if kind == "misaligned":
        storage = bytearray(x.nbytes + 1)
        temp = np.ndarray(x.shape, dtype=float, buffer=storage, offset=1)
        temp[:] = x
        x = temp
    if kind == "negative":
        params[3] = -1.0
    if kind == "tiny":
        params[4] = 1.0e-9
    if kind == "invalid":
        params[3] = 0.0
    if kind == "missing":
        params.pop()
    if kind == "empty":
        x, y = x[:0], y[:0]
    if kind == "non-native":
        x = x.astype(">f8")
    if kind == "masked":
        x = np.ma.array(x, mask=x == 2)

    def call():
        return G.evaluate(x, y, *params)

    before = observation(call)
    with r.accelerate_gaussians() as audit:
        assert observation(call) == before
    assert audit.fallbacks == 1 and audit.grids == 0


def test_binding_context_and_environment(monkeypatch):
    y, x = np.indices((20, 21), dtype=float)

    def call():
        return G.evaluate(x, y, *PARAMS)

    original = vars(G)["evaluate"]
    expected = call()
    with r.accelerate_gaussians() as audit, ThreadPoolExecutor(1) as pool:
        assert inspect.signature(G.evaluate) == inspect.signature(original.__func__)
        assert copy_context().run(call).tobytes() == expected.tobytes()
        assert Context().run(call).tobytes() == expected.tobytes()
        assert pool.submit(copy_context().run, call).result().tobytes() == expected.tobytes()
        with pytest.raises(RuntimeError, match="main thread"):
            pool.submit(r.accelerate_gaussians().__enter__).result()
        with r.use_backend("astropy"):
            call()
        with np.errstate(under="raise"):
            call()
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
            call()
        with monkeypatch.context() as m:
            m.setattr(astropy, "__version__", "8")
            call()
        with monkeypatch.context() as m:
            m.setattr(np, "__version__", "2.4.5")
            assert call().tobytes() == expected.tobytes()
        with pytest.raises(RuntimeError, match="in use"):
            with r.accelerate_gaussians():
                pass
    assert audit.restored and vars(G)["evaluate"] is original
    assert (audit.grids, audit.fallbacks) == (1, 7)


def test_exit_and_replacement():
    original = vars(G)["evaluate"]
    with pytest.raises(ValueError, match="sentinel"), r.accelerate_gaussians() as audit:
        raise ValueError("sentinel")
    assert audit.restored and vars(G)["evaluate"] is original
    try:
        with pytest.raises(RuntimeError, match="replaced"), r.accelerate_gaussians() as changed:
            replacement = staticmethod(lambda *args: None)
            G.evaluate = replacement
        assert vars(G)["evaluate"] is replacement and not changed.restored
    finally:
        G.evaluate = original


def test_native_shapes_and_accumulation():
    plan = np.array(
        [[0.0, 2.0, 0.0, 1.0, 0.0, 0.0, 0.5, 0.0, 0.5, a, 0.0] for a in [1e20, -1e20, 3.0]]
    )
    ex = _native.gaussian_stamps(plan, 1, 2)
    assert ex.tobytes() == np.array([-0.0, -0.5] * 3).tobytes()
    image = _native.gaussian_image(plan, np.ones(6), 1, 2)
    assert image.flags.owndata and image.tolist() == [[3.0, 3.0]]
    with pytest.raises(ValueError, match="length"):
        _native.gaussian_image(plan, np.ones(5), 1, 2)
    with pytest.raises(ValueError, match="grid"):
        _native.gaussian_xy(np.ones((2, 3)), np.ones((3, 2)), [1.0] * 5)
    with pytest.raises(ValueError, match="budget"):
        _native.gaussian_stamps(
            np.array([[0.0, 4096.0, 0.0, 4097.0, 0.0, 0.0, 0.5, 0.0, 0.5, 1.0, 0.0]]), 4097, 4096
        )
    with pytest.raises(ValueError, match="layout"):
        _native.gaussian_image(plan, np.ones(6), 2**31, 2**31)
    with pytest.raises(ValueError, match="eleven"):
        _native.gaussian_stamps(np.zeros((3, 10)), 1, 2)


@pytest.mark.parametrize("col,val", [(0, -1), (1, 1.1), (2, 1), (3, 10), (4, np.inf), (8, np.nan)])
def test_native_bad_rows(col, val):
    plan = np.array([[0.0, 2.0, 0.0, 1.0, 0.0, 0.0, 0.5, 0.0, 0.5, 1.0, 0.0]])
    plan[0, col] = val
    with pytest.raises(ValueError, match="footprint"):
        _native.gaussian_stamps(plan, 1, 2)
    with pytest.raises(ValueError, match="footprint"):
        _native.gaussian_image(plan, np.ones(2), 1, 2)

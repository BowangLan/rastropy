"""Compare the boundary between the distance model and the real hierArc sampler."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy.cosmology import FlatLambdaCDM
from scipy.interpolate import interp1d

import rastropy as rt
from rastropy import _native

pytest.importorskip("hierarc")
from hierarc.Likelihood.hierarchy_likelihood import LensLikelihood  # noqa: E402
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp  # noqa: E402

from rastropy import _lens_predictions as impl  # noqa: E402

pytestmark = pytest.mark.skipif(
    not impl._standard() or not _native.short_stack_fp_supported(),
    reason="requires the pinned lensing environment",
)
FAST = (impl._OP, "rust", "flat distance grid")
SLOW = (impl._OP, "hierarc", "reference")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    before = LensLikelihood.lens_log_likelihood
    state = np.random.get_state()
    try:
        yield
    finally:
        np.random.set_state(state)
        assert LensLikelihood.lens_log_likelihood is before


@pytest.fixture(scope="module")
def model():
    return CosmoInterp(FlatLambdaCDM(70, 0.3), z_stop=3.0, num_interp=100)


def make(a=0.35, b=1.25, cls=LensLikelihood):
    return cls(
        a,
        b,
        likelihood_type="DdtGaussian",
        ddt_mean=2000.0,
        ddt_sigma=500.0,
        num_distribution_draws=7,
    )


def bits(v):
    return type(v), np.asarray(v).shape, np.asarray(v).tobytes()


def observe(call):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            result = call()
        except Exception as error:
            result = type(error), str(error)
    return result, [(item.category, str(item.message)) for item in seen]


def oracle(lens, model, pivot=0.1, source=None):
    src = {"z_apparent_m_anchor": pivot} if source is None else source
    params, kin = {"extra": 1}, {}

    def received(*values, **kwargs):
        assert kwargs["kwargs_source"] is src
        assert kwargs["kwargs_lens"] is params and kwargs["kwargs_kin"] is kin
        assert kwargs["cosmo"] is model
        return tuple(map(bits, values))

    lens.hyper_param_likelihood = received
    return lambda: lens.lens_log_likelihood(model, params, kwargs_kin=kin, kwargs_source=src)


def compare(fn, fast=True, extra=nullcontext):
    expected = observe(fn)
    with rt.capture_dispatch() as calls, extra(), rt.accelerate_lens_predictions():
        assert observe(fn) == expected
    assert calls[FAST] == int(fast) and calls[SLOW] == int(not fast), calls
    return expected


@pytest.mark.parametrize("scalar", [float, np.float64])
@pytest.mark.parametrize(
    "a,b,pivot",
    [
        (0.8, 3.0, 0.1),
        (0.3, 1.1, 0.1),
        (0.5, 1.7, 0.1),
        (0.745, 1.789, 0.9),
        (0.311, 1.722, 1.722),
        (0.295, 0.654, 3.0),
        (1e-12, 0.03, 1e-12),
        (0.34, 0.6, np.nextafter(0.75, 1.0)),
    ],
)
def test_all_three_scalar_predictions(model, scalar, a, b, pivot):
    result, notes = compare(oracle(make(scalar(a), scalar(b)), model, scalar(pivot)))
    assert not notes and len(result) == 3 and all(v[0] is np.float64 for v in result)


@pytest.mark.parametrize("n", [2, 3, 16, 4095, 4096, 4097])
def test_mutable_grid_and_fences(model, n, monkeypatch):
    x = np.linspace(0, 12, n)
    y = (1 - np.exp(-x)) * 8500
    f = interp1d(x, y, assume_sorted=True)
    monkeypatch.setattr(model, "_comoving_distance_interpolation_func", f)
    call = oracle(make(0.211, 9.41), model, 12.0)
    before = compare(call, n <= 4096)
    f.y[:] *= 0.9
    after = compare(call, n <= 4096)
    assert before != after
    f.y[:] = 12.0
    compare(call, False)


@pytest.mark.parametrize(
    "left,right,pivot",
    [
        (0.0, 1.0, 0.1),
        (1.0, 1.0, 0.1),
        (2.0, 0.3, 0.2),
        (0.3, 1.2, 0.0),
        (0.3, 3.01, 0.2),
        (0.3, 1.2, np.nextafter(3.0, 4.0)),
        (0.3, 1.2, np.inf),
        (np.nan, 1.0, 0.2),
        (0.3, 1.0, np.nan),
        (np.float32(0.2), 1.0, 0.25),
        (1, 2, 0.2),
        (0.3, 0.4, "0.1"),
        (0.5, np.nextafter(0.5, 1.0), 0.25),
        (0.3, 1.2, np.array([0.1, 0.4])),
    ],
)
def test_delegated_boundaries_warnings_and_exceptions(model, left, right, pivot):
    compare(oracle(make(left, right), model, pivot), False)


def test_knots_and_random_interiors(model):
    axis = model._comoving_distance_interpolation_func.x
    points = np.unique(np.concatenate([np.nextafter(axis, 0.0), axis, np.nextafter(axis, 4.0)]))
    rng = np.random.default_rng(310095)
    queries = [(z / 3, z, 0.1) for z in points if 0.01 < z <= 3.0]
    queries.extend(
        (*sorted(rng.uniform(0.001, 2.999, 2)), rng.uniform(0.001, 2.999)) for _ in range(400)
    )
    with rt.capture_dispatch() as calls, rt.accelerate_lens_predictions():
        for a, b, p in queries:
            call = oracle(make(a, b), model, p)
            with rt.use_backend("astropy"):
                expected = call()
            assert call() == expected
    assert calls[FAST] == len(queries)


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"kwargs_source": {"mu_sne": 2.3, "sigma_sne": 0.1}},
        {"kwargs_lens": {"lambda_mst_sigma": 0.01, "kappa_ext_sigma": 0.03}},
        {"kwargs_kin": {"sigma_v_sys_error": 0.4}},
        {"kwargs_source": {"mu_sne": None}},
        {"kwargs_lens": {"bad_parameter": 1.2}},
    ],
)
def test_actual_likelihood_and_random_stream(model, options):
    lens = make()

    def run():
        np.random.seed(3279)
        return observe(
            lambda: bits(lens.lens_log_likelihood(cosmo=model, **options))
        ), np.random.bytes(16384)

    expected = run()
    with rt.accelerate_lens_predictions(), rt.capture_dispatch() as calls:
        assert run() == expected
    assert calls[FAST] == 1
    if not options:
        assert expected[0][0][0] is np.float64


@pytest.mark.parametrize(
    "variant",
    ["curved", "shadow", "observer", "registry", "seterr", "source", "subclass", "unit", "mode"],
)
def test_foreign_bindings_and_inputs(model, variant, monkeypatch):
    class Custom(LensLikelihood):
        pass

    lens = make(cls=Custom if variant == "subclass" else LensLikelihood)

    class Source(dict):
        def get(self, *args):
            raise RuntimeError("original get")

    source = Source() if variant == "source" else None
    with np.errstate():
        if variant == "curved":
            monkeypatch.setattr(model, "Ok0", 1e-9)
        if variant == "shadow":
            monkeypatch.setattr(model, "angular_diameter_distance", model.angular_diameter_distance)
        if variant == "observer":
            monkeypatch.setattr(lens, "angular_diameter_distances", lambda c: (42.0, 43.0))
        if variant == "registry":
            monkeypatch.setattr(np, "nan_to_num", lambda v: 0.0)
        if variant == "seterr":
            np.seterr(all="raise")
        if variant == "unit":
            model = FlatLambdaCDM(72, 0.27)
        if variant == "mode":
            monkeypatch.setattr(model._comoving_distance_interpolation_func, "bounds_error", False)
        compare(oracle(lens, model, source=source), False)


def test_bad_signatures_and_prebound_method(model):
    lens = make()
    original = lens.lens_log_likelihood
    for args, kwargs in [
        ((), {}),
        ((model,), {"cosmo": model}),
        ((model,), {"extra": None}),
        ((model, 1, 2, 3, 4), {}),
    ]:

        def fn():
            return lens.lens_log_likelihood(*args, **kwargs)

        expected = observe(fn)
        with rt.accelerate_lens_predictions():
            assert observe(fn) == expected
            assert inspect.signature(lens.lens_log_likelihood) == inspect.signature(original)
    with rt.capture_dispatch() as calls, rt.accelerate_lens_predictions():
        original(model)
    assert not calls


def test_bindings_backend_and_nested_scopes(model, monkeypatch):
    call = oracle(make(), model)
    expected = call()
    for left, right in [
        (rt.accelerate_lensing_distances, rt.accelerate_lens_predictions),
        (rt.accelerate_lens_predictions, rt.accelerate_lensing_distances),
    ]:
        with left(), right(), rt.accelerate_lens_predictions(), rt.capture_dispatch() as hits:
            assert call() == expected
            with rt.use_backend("astropy"):
                assert call() == expected
            with monkeypatch.context() as m:
                m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
                assert call() == expected
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert pool.submit(copy_context().run, call).result() == expected
            assert Context().run(call) == expected
            assert hits[FAST] == 1
            assert hits.total() == 1


def test_late_overrides_and_cleanup(model):
    saved = LensLikelihood.lens_log_likelihood

    def replacement(*args):
        return 13

    try:
        with pytest.raises(RuntimeError), rt.accelerate_lens_predictions():
            wrapped = LensLikelihood.lens_log_likelihood
            LensLikelihood.lens_log_likelihood = replacement
            with rt.capture_dispatch() as calls:
                wrapped(make(), model)
            assert not calls
            raise RuntimeError
        assert LensLikelihood.lens_log_likelihood is replacement
    finally:
        LensLikelihood.lens_log_likelihood = saved


def test_native_argument_guards():
    axis = np.array([0.0, 1.0, 3.0])
    assert _native.lens_predictions(axis, axis, 0.3, 1.0, 0.1) is not None
    for data in (
        axis[:2],
        np.array([0.0, 0.0, 1.0]),
        np.array([0.0, np.inf, 3.0]),
        np.array([0.0, -1.0, 3.0]),
    ):
        assert _native.lens_predictions(axis, data, 0.3, 1.0, 0.1) is None
    with pytest.raises(TypeError):
        _native.lens_predictions(axis.astype("f4"), axis, 0.3, 1.0, 0.1)
    with pytest.raises(TypeError, match="not contiguous"):
        _native.lens_predictions(axis, np.empty(6)[::2], 0.3, 1.0, 0.1)
    raw = np.zeros(25, dtype="u1")
    with pytest.raises(ValueError, match="aligned"):
        _native.lens_predictions(axis, raw[1:].view("f8"), 0.3, 1.0, 0.1)


@pytest.mark.parametrize("side", [-1, 0, 1])
@pytest.mark.parametrize("floor", [1e-10, 1e-5])
@pytest.mark.parametrize("field", ["deflector", "anchor", "separation"])
def test_positive_distance_boundaries(model, monkeypatch, field, floor, side):
    # Exact knots with power-of-two angular divisors. The seed grid is
    # replaceable and the candidate reads the same live arrays as SciPy.
    value = np.nextafter(floor, {-1: 0.0, 0: floor, 1: np.inf}[side])
    d = 2 * value if field == "deflector" else 2e-9
    s = d + 4 * value if field == "separation" else 8.0
    a = 8 * value if field == "anchor" else 12.0
    f = interp1d([0.0, 1.0, 3.0, 7.0], [0.0, d, s, a], assume_sorted=True)
    monkeypatch.setattr(model, "_comoving_distance_interpolation_func", f)
    # Use the rounded separation. Adding a small increment to d may
    # map adjacent inputs to the same binary64 knot.
    admitted = min(d / 2, a / 8, (s - d) / 4) >= 1e-10
    result, warnings_seen = compare(oracle(make(1.0, 3.0), model, pivot=7.0), bool(admitted))
    assert not warnings_seen
    assert result[0] == bits(np.float64(max(d * (s / 4) / ((s - d) / 4), 1e-5)))
    assert result[1] == bits(np.float64(max(d / 2, 1e-5)))


def test_user_callback_mutation_and_exception(model):
    failure = LookupError("after receiving predictions")
    lens = make()
    marker = object()
    seen = []

    def callback(*values, kwargs_source, **kwargs):
        seen.append((tuple(map(bits, values)), kwargs_source))
        assert kwargs_source == {}
        kwargs_source["marker"] = marker
        raise failure

    lens.hyper_param_likelihood = callback
    with rt.capture_dispatch() as calls:
        for scope in (nullcontext, rt.accelerate_lens_predictions):
            with pytest.raises(LookupError) as caught, scope():
                lens.lens_log_likelihood(model)
            assert caught.value is failure
    assert seen[0] == seen[1] and seen[0][1] is not seen[1][1]
    assert calls[FAST] == 1

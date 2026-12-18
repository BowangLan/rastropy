"""Differential tests on the real NDData arithmetic and uncertainty APIs."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.nddata import CCDData, NDDataRef, StdDevUncertainty, VarianceUncertainty

import rastropy as r
from rastropy import _native

OPS = ("add", "subtract", "multiply", "divide")
STD = StdDevUncertainty
N = 4096


def array(a):
    if a is None:
        return None
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, type(a.base), a.tobytes()


def state(image):
    unc = image.uncertainty
    return (
        type(image),
        str(image.unit),
        type(image.unit),
        type(image.meta),
        repr(image.meta),
        array(image.data),
        array(image.mask),
        None
        if unc is None
        else (
            type(unc),
            str(unc.unit),
            type(unc.unit),
            unc.parent_nddata is image,
            array(unc.array),
        ),
    )


def observe(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = fn()
        except Exception as exc:
            return (type(exc), str(exc)), [(w.category, str(w.message)) for w in seen]
    return value, [(w.category, str(w.message)) for w in seen]


def planes(kind, op, present, shape, seed=0):
    rng = np.random.default_rng(seed)
    values = rng.uniform(-2.0, 2.0, size=(4, *shape))
    values[1] += 4.0
    values[2:, ...].flat[:4] = [-0.0, 0.0, 2**-100, np.nextafter(2.0**100, 0.0)]
    a, b, sa, sb = [v.copy() for v in values]
    if seed % 2:
        sa.flags.writeable = sb.flags.writeable = False
    unit = u.electron if kind is CCDData else None
    left = kind(
        a,
        uncertainty=STD(sa, copy=False) if present != "right" else None,
        unit=unit,
        meta={"left": [1, 2]},
        mask=a < -1.6,
    )
    if present == "scalar":
        right = 1.193 if unit is None else 1.193 * unit
    else:
        right = kind(
            b,
            uncertainty=STD(sb, copy=False) if present != "left" else None,
            unit=unit,
            meta={"right": True},
            mask=b > 5.8,
        )
    return left, right


@pytest.mark.parametrize("cls", [CCDData, NDDataRef])
@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("present", ["both", "left", "right", "scalar"])
@pytest.mark.parametrize("shape", [(4096,), (61, 73), (1, 17, 241), (8, 16, 33)])
def test_original_arithmetic(cls, op, present, shape):
    left, right = planes(cls, op, present, shape, seed=sum(shape))
    images = [left] if present == "scalar" else [left, right]
    initial = [state(a) for a in images]
    call = getattr(left, op)
    expected, notices = observe(lambda: call(right))
    assert type(expected) is cls and not notices
    assert [state(a) for a in images] == initial
    with r.capture_dispatch() as log, r.accelerate_uncertainties() as scope:
        got, actual = observe(lambda: call(right))
    assert actual == notices
    assert state(got) == state(expected)
    assert log == {("StdDevUncertainty." + op, "rust", ""): 1}
    assert scope.accepted == 1 and scope.declined == 0 and scope.restored
    assert got.uncertainty.array.base is None
    assert not np.shares_memory(got.data, got.uncertainty.array)
    for image in images:
        assert not np.shares_memory(got.uncertainty.array, image.data)
        if image.uncertainty is not None:
            assert not np.shares_memory(got.uncertainty.array, image.uncertainty.array)
    got.uncertainty.array.flat[0] = 99
    assert [state(a) for a in images] == initial


@pytest.mark.parametrize("op", OPS)
def test_direct_propagate_reads_new_values_and_preserves_owning_result(op):
    left, right = planes(CCDData, op, "both", (64, 64))
    operation = getattr(np, op)
    value = operation(left.data * left.unit, right.data * right.unit)
    method = left.uncertainty.propagate
    with r.accelerate_uncertainties() as scope:
        for k in range(5):
            right.uncertainty.array[k, k] += k
            with r.use_backend("astropy"):
                expected = method(operation, right, value, 0)
            got = method(operation, right, value, 0)
            assert array(got.array) == array(expected.array)
            assert got.array.base is None and got.unit is expected.unit
            got.array[:] = 42
            assert got.array.tobytes() != expected.array.tobytes()
    assert scope.accepted == 5 and scope.restored


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize(
    "reason",
    [
        "different_units",
        "conversion",
        "short",
        "nan",
        "subnormal",
        "inf",
        "high",
        "float32",
        "correlation",
        "array_correlation",
        "strided",
        "fortran",
        "metadata",
        "unexpected",
        "mismatch",
        "float32_data",
        "settings",
        "child",
        "variance",
        "unsupported_unit",
    ],
)
def test_fallback_and_public_failures(op, reason):
    n = 4095 if reason == "short" else 4096
    a = np.linspace(0.3, 1.7, n)
    b = np.linspace(1.0, 2.5, n)
    sa, sb = a.copy(), b.copy()
    if reason == "float32":
        sa = sa.astype("f4")
    if reason == "strided":
        sa = sa[::-1]
    if reason == "fortran":
        a, b, sa, sb = (x.reshape(64, 64, order="F") for x in (a, b, sa, sb))
    if reason == "metadata":
        sa = sa.view(np.dtype("f8", metadata={"meaning": "sigma"}))
    if reason in ("nan", "subnormal", "inf", "high"):
        sa[-1] = {"nan": np.nan, "subnormal": 5e-324, "inf": np.inf, "high": 1e200}[reason]
    if reason == "mismatch":
        b, sb = b[:-1], sb[:-1]
    if reason == "float32_data":
        b = b.astype("f4")
    unit = u.m / u.s if reason == "unsupported_unit" else u.m
    other_unit = u.s if reason == "different_units" else u.cm if reason == "conversion" else unit
    kwargs = {}
    if reason == "unexpected":
        kwargs["unknown_key"] = True
    if reason in ("correlation", "array_correlation"):
        kwargs["uncertainty_correlation"] = 0.25 if reason == "correlation" else np.zeros_like(a)

    class Custom(STD):
        pass

    cls = {"child": Custom, "variance": VarianceUncertainty}.get(reason, STD)
    left = CCDData(a, unit=unit, uncertainty=cls(sa, copy=False))
    right = CCDData(b, unit=other_unit, uncertainty=cls(sb, copy=False))

    def call():
        with np.errstate(over="raise" if reason == "settings" else "warn"):
            return state(getattr(left, op)(right, **kwargs))

    expected = observe(call)
    with r.accelerate_uncertainties() as scope:
        actual = observe(call)
    assert expected == actual
    if reason not in ("different_units", "conversion") or op in ("add", "subtract"):
        assert scope.accepted == 0
    assert scope.restored


def test_factor_zero_and_invalid_operations():
    a, _ = planes(CCDData, "divide", "left", (64, 64))
    for b in (0.0, -0.0, 2**-101, 2.0**100, np.nan, np.inf):

        def run():
            return state(a.divide(b * u.s))

        expected = observe(run)
        with r.accelerate_uncertainties() as scope:
            got = observe(run)
        assert scope.accepted == 0 and got == expected
    methods = [
        lambda: a.uncertainty._propagate_add(a.uncertainty),
        lambda: a.uncertainty._propagate_divide(a.uncertainty, a.data, wrong=1),
    ]
    for fn in methods:
        expected = observe(fn)
        with r.accelerate_uncertainties():
            assert observe(fn) == expected


def test_context_binding_and_restoration(monkeypatch):
    before = {k: getattr(STD, "_propagate_" + k) for k in OPS}
    a, b = planes(CCDData, "multiply", "both", (64, 64))
    original = state(a.multiply(b))
    with r.accelerate_uncertainties() as scope:
        assert state(Context().run(a.multiply, b)) == original
        assert state(copy_context().run(a.multiply, b)) == original
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert state(pool.submit(copy_context().run, a.multiply, b).result()) == original
            with pytest.raises(RuntimeError, match="main-thread"):
                pool.submit(r.accelerate_uncertainties().__enter__).result()
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
            assert state(a.multiply(b)) == original
        with pytest.raises(RuntimeError, match="active"):
            with r.accelerate_uncertainties():
                pass
        saved = copy_context()
        assert scope.accepted == 1
    assert scope.restored and state(saved.run(a.multiply, b)) == original
    with pytest.raises(RuntimeError, match="used"):
        with scope:
            pass
    assert before == {k: getattr(STD, "_propagate_" + k) for k in OPS}
    try:
        with pytest.raises(RuntimeError, match="replacement"):
            with r.accelerate_uncertainties() as scope:
                STD._propagate_divide = sentinel = object()
        assert not scope.restored
        assert STD._propagate_divide is sentinel
    finally:
        STD._propagate_divide = before["divide"]


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("cls", [CCDData, NDDataRef])
@pytest.mark.parametrize("kind", ["scalar", "image"])
@pytest.mark.parametrize("pattern", ["ends", "mixed", "all"])
def test_missing_detector_errors(cls, op, kind, pattern):
    left, right = planes(cls, op, "scalar" if kind == "scalar" else "left", (61, 73))
    errors = left.uncertainty.array
    errors.flat[{"ends": [0, -1], "mixed": slice(4, None, 3), "all": slice(None)}[pattern]] = np.nan
    errors.flags.writeable = False
    images = [left, right] if kind == "image" else [left]
    initial = [state(image) for image in images]

    def run():
        return getattr(left, op)(right)

    expected, notices = observe(run)
    assert type(expected) is cls and not notices
    with r.accelerate_uncertainties() as scope, r.capture_dispatch() as log:
        result, actual = observe(run)
    assert (scope.accepted, scope.declined, scope.restored) == (1, 0, True)
    assert log == {("StdDevUncertainty." + op, "rust", ""): 1}
    assert actual == notices and state(result) == state(expected)
    sigma = result.uncertainty.array
    assert sigma.base is None and not np.shares_memory(sigma, errors)
    assert np.array_equal(np.isnan(sigma), np.isnan(errors))
    sigma.fill(1)
    assert [state(image) for image in images] == initial


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("bad", [0x7FF0000000000001, 0xFFF8000000000000, 0x7FF8000000000001])
def test_missing_marker_with_invalid_neighbor_delegates(op, bad):
    left, right = planes(CCDData, op, "left", (64, 64))
    errors = left.uncertainty.array
    errors.flat[0] = np.nan
    errors.view("u8").flat[-1] = bad
    initial = [state(left), state(right)]

    def run():
        return state(getattr(left, op)(right))

    expected = observe(run)
    with r.accelerate_uncertainties() as scope:
        assert observe(run) == expected
    assert (scope.accepted, scope.declined, scope.restored) == (0, 1, True)
    assert [state(left), state(right)] == initial


def test_kernel_rejects_shapes_without_exposing_partial_data():
    a = np.ones(N)
    empty = np.empty(0)

    def kernel(shape, right=empty):
        return _native.independent_stddev(a, right, empty, empty, empty, shape)

    for shape in [[], [1, N, 1, 1], [N + 1], [N // 2], [0], [2**63, 2, 1]]:
        assert kernel(shape) is None
    assert kernel([N], a[:-1]) is None
    assert kernel([N], a[::-1]) is None
    a[-1] = np.nan
    assert kernel([N]).tobytes() == a.tobytes()
    assert kernel([N], np.ones_like(a)) is None
    a.view("u8")[-1] = 0x7FF8000000000001
    assert kernel([N]) is None


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("seed", range(8))
def test_wide_exponents_and_shared_input(op, seed):
    rng = np.random.default_rng(seed)
    mantissa = rng.uniform(1, 2, (4, 73, 101))
    exponent = rng.integers(-100, 100, mantissa.shape)
    a, b, sa, sb = np.ldexp(mantissa, exponent) * rng.choice([-1, 1], mantissa.shape)
    unit = (u.electron / u.adu) * u.adu
    left = CCDData(a, unit=unit, uncertainty=STD(a if seed == 0 else sa, copy=False))
    right = CCDData(b, unit=unit, uncertainty=STD(sb, copy=False))
    method = getattr(left, op)
    before = state(left), state(right)
    expected = method(right)
    with r.accelerate_uncertainties() as scope:
        got = method(right)
    assert scope.accepted == 1
    assert state(got) == state(expected)
    assert (state(left), state(right)) == before


@pytest.mark.parametrize("op", OPS)
def test_detached_and_changed_parent_or_binding(monkeypatch, op):
    left, right = planes(CCDData, op, "both", (N,))
    sigma = left.uncertainty
    value = getattr(np, op)(left.data * left.unit, right.data * right.unit)

    def run():
        return array(sigma.propagate(getattr(np, op), right, value, 0).array)

    expected = observe(run)
    with r.accelerate_uncertainties() as scope, monkeypatch.context() as patch:
        original = np.square
        patch.setattr(np, "square", lambda x: original(x))
        assert observe(run) == expected
    assert scope.accepted == 0 and scope.restored
    left.uncertainty = None
    for parent in [vars(sigma).get("_parent_nddata"), None]:
        vars(sigma)["_parent_nddata"] = parent
        expected = observe(run)
        with r.accelerate_uncertainties() as scope:
            assert observe(run) == expected
        assert scope.accepted == 0 and scope.restored


def test_restore_on_exception_and_no_propagation():
    a, b = planes(CCDData, "multiply", "both", (N,))
    expected = state(a.add(b, propagate_uncertainties=False))

    def incompatible():
        return state(a.multiply(b, propagate_uncertainties=False))

    failed = observe(incompatible)
    assert failed[0][0] is u.UnitConversionError
    before = STD._propagate_multiply
    with pytest.raises(RuntimeError, match="interrupted"):
        with r.accelerate_uncertainties() as scope:
            assert state(a.add(b, propagate_uncertainties=False)) == expected
            assert observe(incompatible) == failed
            assert scope.accepted == scope.declined == 0
            raise RuntimeError("interrupted")
    assert STD._propagate_multiply is before and scope.restored

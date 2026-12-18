"""Differential and state tests for the original-class Quantity collection scope."""

import inspect
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle
from astropy.units import Quantity
from astropy.utils.masked import Masked

import rastropy as r
from rastropy import _native

FUNCTIONS = (Quantity, np.stack, np.concatenate, np.hstack, np.vstack, np.column_stack)


def snapshot(value):
    levels = []
    while isinstance(value, np.ndarray):
        levels.append(
            (
                type(value),
                value.dtype.str,
                value.shape,
                value.strides,
                value.flags.num,
                id(getattr(value, "unit", None)),
                tuple(vars(value)) if hasattr(value, "__dict__") else (),
                np.asarray(value).tobytes(),
            )
        )
        value = value.base
    return levels


def observe(fn, values, *args, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = fn(values, *args, **kwargs)
        except Exception as exc:
            result = (type(exc), str(exc))
        else:
            result = snapshot(value)
    return result, [(w.category, str(w.message)) for w in caught]


def compare(fn, values, *args, **kwargs):
    before = [snapshot(x) for x in values]
    expected = observe(fn, values, *args, **kwargs)
    with r.accelerate_quantities() as scope, r.capture_dispatch() as routes:
        actual = observe(fn, values, *args, **kwargs)
    assert expected == actual
    assert before == [snapshot(x) for x in values]
    assert scope.restored
    return routes


@pytest.mark.parametrize("fn", FUNCTIONS)
@pytest.mark.parametrize("shape", [(), (1,), (4,), (1, 2), (3, 1), (2, 3), (2, 3, 4)])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("unit", [u.m, u.cm])
def test_layout_and_scalar_promotion(fn, shape, dtype, unit):
    data = [
        Quantity(np.full(shape, i + 0.25, dtype=dtype), unit if i % 2 else u.m) for i in range(5)
    ]
    data[0].flags.writeable = False
    routes = compare(fn, tuple(data) if shape else data)
    if fn is not np.concatenate or shape:
        assert any(key[1] == "rust" for key in routes)


@pytest.mark.parametrize(
    "unit,other",
    [
        (u.s, u.min),
        (u.nm, u.AA),
        (u.Hz, u.GHz),
        (u.pc, u.au),
        (u.km, u.cm),
        (u.deg, u.rad),
        (u.arcsec, u.mas),
        (u.Jy, u.mJy),
        (u.J, u.eV),
        (u.one, u.percent),
    ],
)
def test_scale_and_negative_zero(unit, other):
    x = np.array([-0.0, 0.0, -2.345, 2.0**-599, np.nextafter(2.0**599, np.inf)])
    for fn in (Quantity, np.stack, np.concatenate):
        routes = compare(fn, [x * unit, x * other, x * unit, x * other])
        assert any(key[2] == "scaled units" for key in routes)


@pytest.mark.parametrize("fn", [np.stack, Quantity])
@pytest.mark.parametrize(
    "options",
    [
        {"dtype": "f4"},
        {"dtype": float},
        {"dtype": np.int32},
        {"dtype": None},
    ],
)
def test_requested_dtype(fn, options):
    compare(fn, [1.1 * u.km, 23.9 * u.cm], **options)


@pytest.mark.parametrize(
    "options",
    [
        {"unit": "km"},
        {"copy": False},
        {"copy": None},
        {"order": "F"},
        {"ndmin": 4},
        {"subok": True},
        {"unit": "s"},
        {"unit": "BAD_UNIT_219"},
        {"order": "strange"},
        {"ndmin": -1},
    ],
)
def test_constructor_options(options):
    compare(Quantity, [np.arange(3) * u.m, np.arange(3) * u.cm], **options)


@pytest.mark.parametrize("axis", [-3, -2, -1, 0, 1, 2, 3, True, None, "a", np.int64(0)])
@pytest.mark.parametrize("fn", [np.stack, np.concatenate])
def test_axis_positions(fn, axis):
    values = [np.arange(6.0).reshape(2, 3) * u.m, np.arange(6.0).reshape(2, 3) * u.km]
    compare(fn, values, axis)
    compare(fn, values, axis=axis)


def test_out_argument_and_aliasing():
    values = [1 * u.Jy, 500 * u.mJy]
    with r.accelerate_quantities():
        out = np.zeros(2) * u.Jy
        assert np.stack(values, out=out) is out
        assert out.unit is u.Jy and list(out.value) == [1, 0.5]
        first = Quantity(values)
        second = Quantity(values)
        first[0] = 12 * u.Jy
        assert first[0].value == 12 and second[0].value == 1 and values[0].value == 1
        values[1][...] = 3 * u.Jy
        assert second[1].value == 0.5 and Quantity(values)[1].value == 3
        assert not np.shares_memory(first, second)
        assert not any(np.shares_memory(first, x) for x in values)
        restored = pickle.loads(pickle.dumps(first))
        assert type(restored) is Quantity and restored.unit == first.unit
        np.testing.assert_array_equal(first.value, restored.value)


@pytest.mark.parametrize("fn", [np.stack, Quantity, np.column_stack])
def test_nonfinite_and_overflow(fn):
    for bits in (
        0,
        1,
        0x7FF0000000000001,
        0x7FF8000000000003,
        0xFFF0000000000000,
        0x8000000000000000,
        0x7FEFFFFFFFFFFFFF,
        0x0010000000000000,
    ):
        q = Quantity(np.array([bits], dtype="u8").view("f8"), u.km)
        for other in (u.cm, u.km):
            with np.errstate(all="warn"):
                compare(fn, [np.ones(1) * other, q])
            with np.errstate(all="raise"):
                compare(fn, [np.ones(1) * other, q])


@pytest.mark.parametrize("fn", [np.stack, Quantity])
def test_unsupported_late_rows(fn):
    values = [np.arange(3.0) * u.m for _ in range(64)]
    extra = values[0].copy()
    extra.info.name = "signal"
    for last in [
        extra,
        np.arange(2) * u.m,
        np.arange(3) * u.s,
        Quantity([1, 2, 3], u.m, dtype=int),
        Quantity([1, 2, 3], u.m, dtype=">f8"),
        (np.arange(6.0) * u.m)[::2],
        Angle([1, 2, 3], u.deg),
        [1, 2, 3],
        np.arange(3),
        None,
    ]:
        routes = compare(fn, values + [last])
        assert not any(key[1] == "rust" for key in routes)


def test_mask_and_equivalency():
    values = [Masked(np.arange(3.0) * u.m, mask=[True, False, True]), np.arange(3.0) * u.m]
    with r.accelerate_quantities():
        result = np.stack(values)
    expected = np.stack(values)
    assert type(result) is type(expected)
    np.testing.assert_array_equal(result.mask, expected.mask)
    np.testing.assert_array_equal(result.unmasked.value, expected.unmasked.value)
    with u.set_enabled_equivalencies(u.spectral()):
        assert not any(k[1] == "rust" for k in compare(Quantity, [1 * u.Hz, 1 * u.nm]))


def test_composite_and_user_unit():
    for unit in [u.km / u.s, u.def_unit("local_measure_219"), u.one]:
        routes = compare(Quantity, [1 * unit, 2 * unit])
        assert any(k[1] == "rust" for k in routes)


def test_native_layout_declines_and_no_alias():
    a = Quantity(np.ones(4), u.s)
    storage = np.zeros(33, dtype="u1")
    bad = np.ndarray(4, dtype="f8", buffer=storage, offset=1).view(Quantity)
    bad._set_unit(u.s)
    assert not bad.flags.aligned
    for x in [bad, a[::-1], a.astype(">f8"), a.astype("f4"), np.ones(4), a[:0]]:
        assert _native.quantity_collect([a, x], Quantity, False) is None
    assert _native.quantity_collect([a], Quantity, False) is None
    assert _native.quantity_collect([a, a], np.ndarray, False) is None
    assert _native.quantity_collect([np.ones(3)] * 2, np.ndarray, False) is None
    assert _native.quantity_collect(np.ones(3), Quantity, False) is None
    assert _native.quantity_collect([a] * 2_000_001, Quantity, False) is None
    assert (
        _native.quantity_collect(
            [np.ones(1) * u.def_unit(f"custom_{i}") for i in range(33)], Quantity, False
        )
        is None
    )
    data, units, labels = _native.quantity_collect([a, a, a.to(u.ms), a], Quantity, False)
    assert data.flags.owndata and units == [u.s, u.ms] and labels.tolist() == [0, 0, 1, 0]
    data[0] = 12
    assert a[0].value == 1
    compare(Quantity, [a, bad])


def test_scope_state():
    seq = [1 * u.s, 500 * u.ms]
    new = vars(Quantity)["__new__"]
    func = Quantity.__array_function__
    sig = inspect.signature(Quantity)
    with pytest.raises(ArithmeticError), r.accelerate_quantities() as s:
        assert r.units.Quantity is Quantity and inspect.signature(Quantity) == sig
        assert not s.restored and s.used
        with pytest.raises(RuntimeError, match="nested"):
            with r.accelerate_quantities():
                pass
        Context().run(Quantity, seq)
        with ThreadPoolExecutor(1) as pool:
            pool.submit(copy_context().run, Quantity, seq).result()
            with pytest.raises(RuntimeError, match="main-thread"):
                pool.submit(r.accelerate_quantities().__enter__).result()
        assert s.accepted == 0
        copy_context().run(Quantity, seq)
        assert s.accepted == 1
        with pytest.raises(ValueError):
            Context().run(s.__exit__, None, None, None)
        assert s.used and not s.restored
        raise ArithmeticError("test")
    assert s.restored
    assert vars(Quantity)["__new__"] is new and Quantity.__array_function__ is func
    with pytest.raises(RuntimeError, match="reused"):
        with s:
            pass


def test_disabled_and_customized(monkeypatch):
    xs = [1 * u.s, 2 * u.s]
    with r.accelerate_quantities() as s:
        with r.use_backend("astropy"):
            Quantity(xs)
        with monkeypatch.context() as patch:
            patch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            Quantity(xs)
        with monkeypatch.context() as patch:
            patch.setattr(Quantity, "to_value", lambda q, *a, **k: np.full(q.shape, 10.0))
            reference = Context().run(np.stack, xs)
            assert snapshot(np.stack(xs)) == snapshot(reference)
            assert reference.value.tolist() == [10.0, 10.0]
        assert s.accepted == 0
    with monkeypatch.context() as patch:
        patch.setattr(Quantity, "__array_function__", lambda *a, **k: None)
        with pytest.raises(RuntimeError, match="changed"):
            with r.accelerate_quantities():
                pass


@pytest.mark.parametrize("name", ["__new__", "__array_function__"])
def test_foreign_replacement(name):
    original = vars(Quantity)[name]
    other = "__new__" if name == "__array_function__" else "__array_function__"
    retained = vars(Quantity)[other]

    def custom(*args, **kwargs):
        return None

    try:
        with pytest.raises(RuntimeError, match="refusing"):
            with r.accelerate_quantities():
                setattr(Quantity, name, custom)
        assert vars(Quantity)[name] is custom and vars(Quantity)[other] is retained
    finally:
        setattr(Quantity, name, original)


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("fn", [np.stack, np.concatenate, np.hstack, np.vstack, np.column_stack])
def test_nonconstant_axes(dtype, fn):
    values = [
        Quantity((np.arange(12).reshape(2, 2, 3) + i * 0.64).astype(dtype), unit)
        for i, unit in enumerate([u.m, u.cm, u.mm, u.km])
    ]
    axes = range(-3, 3) if fn in (np.stack, np.concatenate) else [None]
    for axis in axes:
        routes = compare(fn, values, **({} if axis is None else {"axis": axis}))
        assert any(k[1] == "rust" for k in routes)


@pytest.mark.parametrize("dtype,exponent", [("f4", 64), ("f8", 600)])
def test_scale_limits(dtype, exponent):
    scalar = np.dtype(dtype).type
    for x, accelerated in [
        (0.0, True),
        (2.0**-exponent, True),
        (np.nextafter(scalar(2.0**-exponent), scalar(0)), False),
        (2.0**exponent, False),
        (np.nextafter(scalar(2.0**exponent), scalar(0)), True),
    ]:
        xs = [Quantity(np.array(x, dtype=dtype), unit) for unit in [u.m, u.cm]]
        routes = compare(Quantity, xs)
        assert any(k[1] == "rust" for k in routes) is accelerated


_EXPLICIT = ("Quantity.__new__", "rust", "collection options")


@pytest.mark.parametrize("dt", [np.float32, np.float64])
@pytest.mark.parametrize("shape", [(), (1,), (2,), (2, 3)])
@pytest.mark.parametrize("target", [None, u.deg, u.rad, "arcmin", u.Hz])
@pytest.mark.parametrize(
    "options",
    [
        {},
        {"copy": True, "ndmin": 3},
        {"copy": False, "dtype": np.float32},
        {"copy": None, "dtype": float, "order": "F"},
    ],
)
def test_explicit_constructor_protocol(dt, shape, target, options):
    items = [
        Quantity(np.full(shape, a, dtype=dt), b)
        for a, b in [(-0.0, u.deg), (0.41, u.arcmin), (93.011, u.deg)]
    ]
    items[-1].flags.writeable = False
    routes = compare(Quantity, items, unit=target, **options)
    assert routes[_EXPLICIT] == 1
    assert compare(Quantity, tuple(items), target, **options)[_EXPLICIT] == 1


@pytest.mark.parametrize("dt", [np.float32, np.float64])
def test_explicit_constructor_precision_and_ownership(dt):
    rows = Quantity(np.array([[12.79, -31.21], [19.34, -26.2]], dtype=dt), u.deg)
    coords = list(rows)
    expected = Quantity(value=coords, unit=u.rad, dtype=np.float64)
    with r.accelerate_quantities() as scope, r.capture_dispatch() as calls:
        actual = Quantity(value=coords, unit=u.rad, dtype=np.float64)
        same = Quantity(coords, "deg", copy=False)
    assert scope.accepted == calls[_EXPLICIT] == 2
    assert snapshot(actual) == snapshot(expected)
    assert snapshot(same) == snapshot(Quantity(coords, "deg", copy=False))
    assert not np.shares_memory(actual, same)
    for value in (actual, same):
        assert not np.shares_memory(value, rows)
        value[0, 1] = 0 * u.deg
    assert rows[0, 1].value == dt(-31.21)
    if dt is np.float32:
        # First narrowing to radians, then widening the result loses information.
        assert actual[0, 0].value != rows.to(u.rad)[0, 0].value


def test_explicit_constructor_equivalency_and_declines():
    data = [10.5 * u.nm, 12.5 * u.nm]
    with u.set_enabled_equivalencies(u.spectral()):
        assert compare(Quantity, data, u.Hz)[_EXPLICIT] == 1
    for options in (
        {"order": "bad"},
        {"ndmin": -1},
        {"ndmin": 65},
        {"unit": "this_unit_is_invalid"},
        {"unit": u.rad, "dtype": np.float32},
    ):
        compare(Quantity, data, **options)
    for options in ({"subok": True}, {"dtype": int}, {"bogus": "bad"}):
        assert not compare(Quantity, data, u.nm, **options)[_EXPLICIT]
    assert not compare(Quantity, data, u.nm, unit=u.nm)[_EXPLICIT]
    assert compare(Quantity, [*data, 1.0 * u.m], unit=u.cm)[_EXPLICIT] == 1
    for last in (np.zeros(3) * u.nm, 1.0 * u.kg, Quantity(1.0, u.nm, dtype="f4")):
        assert not compare(Quantity, [*data, last], unit=u.cm)[_EXPLICIT]


def test_explicit_constructor_unit_before_any_input_callbacks():
    log = []

    class Late(Quantity):
        def __array_function__(self, *args):
            log.append("array")
            raise ArithmeticError("late member")

    xs = [1 * u.m, 2 * u.m, (3 * u.m).view(Late)]
    with r.accelerate_quantities() as scope:
        with pytest.raises(ValueError, match="not a valid unit"):
            Quantity(xs, "not_a_unit_342")
        assert not log
        with pytest.raises(ArithmeticError, match="late member"):
            Quantity(xs, "km")
    assert log == ["array"] and scope.accepted == 0 and scope.restored


def test_native_unit_key_cannot_call_an_untrusted_equality_method():
    class Key:
        def __hash__(self):
            return hash("_unit")

        def __eq__(self, other):
            raise AssertionError("unexpected equality check")

    x = 3.4 * u.s
    x.__dict__ = {Key(): u.s}
    assert _native.quantity_collect([2.1 * u.s, x], Quantity, False) is None


def test_explicit_constructor_preserves_rounding_order():
    # Three conversions would not be interchangeable in float32.
    a = Quantity(np.array(-0.0, dtype="f4"), u.m)
    b = Quantity(np.array(12.31, dtype="f4"), u.cm)
    ref = Quantity([a, b], unit=u.km, dtype=np.float64)
    with r.accelerate_quantities(), r.capture_dispatch() as calls:
        out = Quantity([a, b], unit=u.km, dtype=np.float64)
    assert calls[_EXPLICIT] == 1
    assert out[1].value != b.astype("f8").to_value(u.km)
    assert snapshot(out) == snapshot(ref)

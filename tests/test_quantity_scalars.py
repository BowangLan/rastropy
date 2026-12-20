"""Scalar Quantity parity, including numeric storage, units and scope transitions."""

import copy
import gc
import inspect
import pickle
import warnings
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle
from astropy.units import Quantity

import rastropy as rt
from rastropy import _native
from rastropy import _quantity_scalar as impl

SCALAR = ("Quantity.__new__", "rust", "scalar")
WORD = ("Quantity.__new__", "rust", "scalar unit name")
BASE = Quantity.__new__
SCOPE = rt.accelerate_quantities
F32 = [0, 1, 0x007FFFFF, 0x00800000, 0x7F7FFFFF, 0x7F800000, 0x7F800001, 0x7FC00000, 0x7FFFFFFF]
F64 = [
    0,
    1,
    0x000FFFFFFFFFFFFF,
    0x0010000000000000,
    0x7FEFFFFFFFFFFFFF,
    0x7FF0000000000000,
    0x7FF0000000000001,
    0x7FF8000000000000,
    0x7FFFFFFFFFFFFFFF,
]


def inputs():
    for spec, bits in ((4, F32), (8, F64)):
        signed = [v | (sign << (spec * 8 - 1)) for v in bits for sign in (0, 1)]
        raw = np.array(signed, f"u{spec}")
        floats = raw.view(f"f{spec}")
        yield from floats
        if spec == 8:
            yield from floats.tolist()
        for rotation in (0, 1, 5):
            yield from np.roll(raw, rotation).view(f"c{2 * spec}")


def control():
    return impl._SUPPORTED and impl.acceleration_enabled()


def observe(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        try:
            result = fn(*args, **kwargs)
        except Exception as e:
            state = ("error", type(e), str(e), repr(e.args), getattr(e, "__notes__", None))
        else:
            state = (
                type(result),
                result.dtype.str,
                result.shape,
                result.strides,
                str(result.unit),
                result.view(np.ndarray).tobytes(),
                result.flags.num,
                tuple(vars(result)),
            )
    return state, [(w.category, str(w.message)) for w in notes]


def check_result(c, r):
    assert type(c) is type(r) is Quantity
    assert c.unit is r.unit
    assert list(vars(c)) == list(vars(r)) == ["_unit"]
    assert vars(c)["_unit"] is r.unit
    for x, y in [(c, r), (c.base, r.base)]:
        assert x is not y and type(x) is type(y)
        assert x.dtype is y.dtype
        assert x.shape == y.shape == () and x.strides == y.strides == ()
        assert x.flags.num == y.flags.num
        assert x.view(np.ndarray).tobytes() == y.view(np.ndarray).tobytes()
    assert c.base.base is r.base.base is None
    assert type(c.base) is np.ndarray
    assert not c.flags.owndata and c.base.flags.owndata and c.flags.writeable
    assert np.shares_memory(c, c.base)
    assert not np.shares_memory(c, r)
    assert c.isscalar and type(c.value) is type(r.value)


@pytest.mark.parametrize("unit", [u.deg, u.m, u.km, u.one, u.erg / u.s, None])
def test_signed_floats_complex_and_integers(unit):
    numbers = [*inputs(), 0, 1, -1, 2**53 - 1, -(2**53) + 1, -(2**53), 2**53]
    with np.errstate(all="raise"), warnings.catch_warnings():
        warnings.simplefilter("error")
        expected = [Quantity(x, unit) for x in numbers]
        with SCOPE(scalars=True) as scope, rt.capture_dispatch() as trace:
            actual = [Quantity(x, unit) for x in numbers]
    assert trace[SCALAR] == scope.accepted == (len(numbers) if control() else 0)
    assert scope.restored and Quantity.__new__ is BASE
    assert len({id(v.base) for v in actual}) == len(numbers)
    for c, r in zip(actual, expected, strict=True):
        check_result(c, r)


@pytest.mark.parametrize("dtype", ["f4", "f8", "c8", "c16"])
def test_random_payloads(dtype):
    rng = np.random.default_rng(379)
    values = np.frombuffer(rng.bytes(np.dtype(dtype).itemsize * 2048), dtype)
    expected = [Quantity(x, u.K) for x in values]
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        actual = [Quantity(x, u.K) for x in values]
    assert trace[SCALAR] == (len(values) if control() else 0)
    assert b"".join(q.base.tobytes() for q in actual) == values.tobytes()
    for c, r in zip(actual, expected, strict=True):
        check_result(c, r)


@pytest.mark.parametrize("style", ["default", "pos", "kw"])
def test_metadata_pickle_and_write_through(style):
    def run():
        if style == "pos":
            return Quantity(-0.0, u.m)
        if style == "kw":
            return Quantity(-0.0, unit=u.m)
        return Quantity(-0.0)

    a = run()
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        b = run()
    assert trace[SCALAR] == int(control())
    check_result(b, a)
    for v in (a, b):
        assert "info" not in vars(v)
        v.info.name = "distance"
        v.info.meta = {"test": [1, 2]}
        v.view(np.ndarray)[()] = -5.25
        assert v.base[()] == v.value == -5.25
        v.base[()] = 2.125
        assert v.value == 2.125
        # Astropy's deepcopy drops info, while pickling restores it.
        for keep, other in enumerate((copy.deepcopy(v), pickle.loads(pickle.dumps(v)))):
            assert other.unit == v.unit and other.value == v.value
            assert type(other) is Quantity
            assert other.info.name == ("distance" if keep else None)
            assert other.info.meta == (v.info.meta if keep else None)
            assert not np.shares_memory(v, other)
        v.flags.writeable = False
        with pytest.raises(ValueError):
            v.view(np.ndarray)[()] = 1
    assert a.__reduce__()[0] is b.__reduce__()[0]
    assert pickle.dumps(a) == pickle.dumps(b)


@pytest.mark.parametrize(
    "value",
    [
        -(2**53) - 1,
        2**53 + 1,
        2**63 - 1,
        -(2**63),
        2**64 - 1,
        2**64,
        -(2**64),
        2**2048,
        np.uint64(2**63),
        np.timedelta64(8, "s"),
        np.datetime64("1990-01-01"),
        True,
        np.bool_(False),
        np.float16(-1),
        np.longdouble("1e300"),
        complex(-0.0, 1.0),
        np.array(1.25),
        np.array([1.25, 2.5]),
        np.array([1], dtype=">i4"),
        [],
        (),
        [0.0],
        "12",
        "bad",
        None,
        u.deg,
        object(),
    ],
)
def test_other_numbers_and_containers_delegate(value):
    expected = observe(Quantity, value, u.m)
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        assert observe(Quantity, value, u.m) == expected
    assert not trace[SCALAR] and not trace[WORD]


@pytest.mark.parametrize(
    "args,kw",
    [
        ((), {}),
        ((2.5,), {"unit": "this_is_not_a_physical_unit"}),
        ((2.5,), {"ndmin": 2}),
        ((2.5,), {"ndmin": -1}),
        ((2.5,), {"order": "bad"}),
        ((2.5,), {"copy": False}),
        ((2.5,), {"copy": None}),
        ((2.5,), {"copy": True}),
        ((2.5,), {"dtype": int}),
        ((2.5,), {"dtype": np.float32}),
        ((2.5,), {"subok": True}),
        ((2.5,), {"subok": False}),
        ((2.5, u.deg, None), {}),
        ((2.5, u.deg, np.float64, False), {}),
        ((2.5, u.deg), {"unit": u.s}),
        ((2.5, u.deg), {"policy": "argument"}),
        ((2.5,), {"policy": ()}),
        ((2.5,), {"value": 3.0}),
        ((2.5,), {"kwargs": {}}),
        ((2.5,), {"args": {}}),
        ((2.5,), {"cls": Quantity}),
        ((2.5,), {"xyz": True}),
        ((), {"value": 2.5, "unit": u.deg}),
        ((), {"unit": u.deg}),
        ((2.5, u.dex(u.m)), {}),
        ((2.5, u.StructuredUnit((u.m, u.s))), {}),
        ((2.5, u.UnrecognizedUnit("intentionally_unknown")), {}),
    ],
)
def test_other_signatures_and_errors(args, kw):
    expected = observe(Quantity, *args, **kw)
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        actual = observe(Quantity, *args, **kw)
    assert actual == expected
    assert not trace[SCALAR] and not trace[WORD]


def test_unit_cache_is_populated_only_by_astropy():
    unit = u.kg * u.m / u.s**3
    assert "_physical_type_id" not in vars(unit)
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        x = Quantity(1.0, unit)
        assert not trace[SCALAR]
        assert "_physical_type_id" in vars(unit)
        first_keys = list(vars(unit))
        y = Quantity(1.0, unit)
        assert trace[SCALAR] == int(control())
        assert list(vars(unit)) == first_keys
    check_result(x, y)


def test_subclasses_and_value_callbacks():
    class Twist(Quantity):
        def _set_unit(self, unit):
            if unit is u.m:
                raise ValueError("custom unit check")
            super()._set_unit(unit)

    class Value(float):
        unit = u.cm

    class Error(float):
        @property
        def unit(self):
            raise ArithmeticError("unit lookup")

    calls = [
        (Twist, 1.0, u.m),
        (Twist, 1.0, u.kg),
        (Angle, 1.0, u.deg),
        (Quantity, Value(1.0), u.m),
        (Quantity, Error(1.0), u.m),
    ]
    expect = [observe(*c) for c in calls]
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        assert [observe(*c) for c in calls] == expect
    assert not trace[SCALAR]


@pytest.mark.parametrize("value", [0, 1, None, "true", [], np.bool_(False)])
def test_bool_option_only(value):
    with pytest.raises(TypeError, match="scalars must be a bool"):
        SCOPE(scalars=value)


def test_restore_after_exceptions_pending_aliases_and_threads():
    desc = vars(Quantity)["__new__"]
    signature = inspect.signature(Quantity)
    with rt.capture_dispatch() as trace:
        with pytest.raises(ArithmeticError, match="exit now"):
            with SCOPE(scalars=True) as scope:
                alias = Quantity.__new__
                assert inspect.signature(alias) == inspect.signature(BASE)
                assert inspect.signature(Quantity) == signature
                outside = Context()
                inside = copy_context()
                with pytest.raises(RuntimeError, match="nested"):
                    with SCOPE(scalars=True):
                        pass
                original = BASE(Quantity, 9.0, u.s)
                check_result(outside.run(Quantity, 9.0, u.s), original)
                with ThreadPoolExecutor(max_workers=1) as pool:
                    check_result(pool.submit(inside.run, Quantity, 9.0, u.s).result(), original)
                    with pytest.raises(RuntimeError, match="main-thread"):
                        pool.submit(SCOPE(scalars=True).__enter__).result()
                assert not trace and scope.accepted == 0
                with pytest.raises(ValueError):
                    outside.run(scope.__exit__, None, None, None)
                check_result(inside.run(Quantity, 9.0, u.s), original)
                assert trace[SCALAR] == int(control())
                raise ArithmeticError("exit now")
        assert scope.restored and vars(Quantity)["__new__"] is desc
        with SCOPE(scalars=True):
            check_result(inside.run(alias, Quantity, 9.0, u.s), original)
            check_result(alias(Quantity, 9.0, u.s), original)
        assert trace[SCALAR] == scope.accepted == int(control())
        with pytest.raises(RuntimeError, match="reused"):
            with scope:
                pass
        assert Quantity.__new__ is BASE


@pytest.mark.parametrize("mode", ["absent", "0", "true", "1", "YeS", "false"])
def test_environment_and_backend_are_live(monkeypatch, mode):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    with SCOPE(scalars=True) as scope, rt.capture_dispatch() as trace:
        if mode != "absent":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", mode)
        expected = BASE(Quantity, 8.0, u.s)
        with rt.use_backend("astropy"):
            check_result(Quantity(8.0, u.s), expected)
        assert trace[SCALAR] == 0
        check_result(Quantity(8.0, u.s), expected)
        assert trace[SCALAR] == int(control())
        monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
        check_result(Quantity(8.0, u.s), expected)
    assert trace[SCALAR] == scope.accepted


def test_original_collection_and_iteration_remain_available():
    points = [Quantity(float(i), u.km) for i in range(4)]
    with SCOPE(), rt.capture_dispatch() as trace:
        original = Quantity(3.0, u.km)
        assert not trace[SCALAR]
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        same = Quantity(3.0, u.km)
        grouped = Quantity(points, unit=u.m)
        items = list(grouped)
    check_result(same, original)
    assert trace[SCALAR] == int(control())
    assert grouped.unit is u.m
    np.testing.assert_array_equal(grouped.value, [0.0, 1000.0, 2000.0, 3000.0])
    assert [float(x.value) for x in items] == list(grouped.value)
    if np.__version__ == "2.5.5" and impl.acceleration_enabled():
        assert trace[("Quantity.__new__", "rust", "collection options")] == 1
        assert trace[("Quantity.__iter__", "rust", "measurement")] == 4


def test_binding_changes_while_active(monkeypatch):
    expected = BASE(Quantity, 8.0, u.m)
    targets = [
        (np, "array", np.array),
        (Quantity, "_set_unit", Quantity._set_unit),
        (Quantity, "__array_finalize__", Quantity.__array_finalize__),
        (type(u.Unit), "__call__", type(u.Unit).__call__),
        (_native, "quantity_scalar", _native.quantity_scalar),
    ]
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        for owner, name, original in targets:
            hits = []

            def replacement(*args, **kw):
                hits.append(name)
                return original(*args, **kw)

            with monkeypatch.context() as patch:
                patch.setattr(owner, name, replacement)
                actual = Quantity(8.0, u.m)
            check_result(actual, expected)
            if owner is _native:
                assert not hits
            else:
                assert hits
        assert not trace[SCALAR]
        check_result(Quantity(8.0, u.m), expected)
    assert trace[SCALAR] == int(control())


def test_cannot_replace_external_new():
    descriptor = vars(Quantity)["__new__"]
    scope = SCOPE(scalars=True)
    scope.__enter__()
    alias = Quantity.__new__
    external = staticmethod(lambda *a, **kw: BASE(*a, **kw))
    try:
        Quantity.__new__ = external
        with rt.capture_dispatch() as trace:
            check_result(alias(Quantity, 1.0, u.m), BASE(Quantity, 1.0, u.m))
            assert not trace
        with pytest.raises(RuntimeError, match="replacement"):
            scope.__exit__(None, None, None)
        assert vars(Quantity)["__new__"] is external
    finally:
        Quantity.__new__ = descriptor
    assert not scope.restored


@pytest.mark.parametrize("config", [(), (None,) * 8, (), (1, 2, 3), None, "test"])
def test_native_rejects_invalid_policy_shape(config):
    with pytest.raises(TypeError):
        _native.quantity_scalar(config, Quantity, 1.0, u.deg)


@pytest.mark.parametrize(
    "kind",
    [
        np.byte,
        np.ubyte,
        np.short,
        np.ushort,
        np.intc,
        np.uintc,
        np.int_,
        np.uint,
        np.longlong,
        np.ulonglong,
    ],
)
def test_numpy_integers(kind):
    info = np.iinfo(kind)
    boundaries = {int(info.min), int(info.max), -1, 0, 1}
    for power in (7, 8, 15, 16, 24, 31, 32, 52, 53, 54, 63, 64):
        for delta in (-1, 0, 1):
            edge = (1 << power) + delta
            boundaries.update((edge, -edge))
    values = [kind(n) for n in sorted(boundaries) if int(info.min) <= n <= int(info.max)]
    expected = [Quantity(v, u.s) for v in values]
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        actual = [Quantity(v, u.s) for v in values]
    assert trace[SCALAR] == (sum(abs(int(v)) <= 2**53 for v in values) if control() else 0)
    for candidate, reference in zip(actual, expected, strict=True):
        check_result(candidate, reference)
        assert candidate.dtype == np.float64


@pytest.mark.parametrize(
    "name",
    ["deg", "kpc", "m", "K", "mJy", "TeV", "erg", "microsecond", "cm", "pc", "yr", "percent"],
)
def test_names_are_shortcuts_for_the_exact_registered_unit(name):
    values = (0, 1.25, -0.0, 2**53, np.float32(-0.0), np.uint64(7), np.complex64(2j))
    expected = [Quantity(v, name) for v in values]
    assert all(v.unit is u.Unit(name) for v in expected)
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        positional = [Quantity(v, name) for v in values]
        named = [Quantity(v, unit=name) for v in values]
    assert not trace[SCALAR]
    assert trace[WORD] == (2 * len(values) if control() else 0)
    for a, b, r in zip(positional, named, expected, strict=True):
        check_result(a, r)
        check_result(b, r)


@pytest.mark.parametrize(
    "name",
    [
        "",
        " ",
        "\n",
        "\x00",
        "\ud811",
        "km/s",
        "m2",
        "deg/rad",
        "°",
        "%",
        "µm",
        "Gauss s^(-1/2)",
        "deg ",
        "kpc/yr",
        "mJy/beam",
        "deg_C",
        "mag",
        "dex",
        "dB",
        "km/s/s",
        "kg*m2/(s2)",
        "unknownHz",
        b"m",
        b"\xff",
        np.str_("deg"),
        "UnrecognisedUnitName" * 40,
    ],
)
def test_other_spellings_warnings_and_errors(name):
    expected = observe(Quantity, 2.0, name)
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        actual = observe(Quantity, 2.0, name)
    assert actual == expected
    assert not trace[SCALAR] and not trace[WORD]


def test_names_do_not_cache_registry_or_alias_state():
    name = "localCameraUnit"
    local = u.def_unit(name, u.s)
    other = u.def_unit(name, u.m)
    expected = observe(Quantity, 1, name)
    with u.set_enabled_units([]):
        missing = observe(Quantity, 1, "deg")
    assert expected[0][0] == missing[0][0] == "error"
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        assert observe(Quantity, 1, name) == expected
        with u.add_enabled_units([local]):
            original = dict(vars(local))
            assert Quantity(1, name).unit is local
            assert vars(local) == original
            with u.set_enabled_units([]):
                assert observe(Quantity, 1, "deg") == missing
                assert observe(Quantity, 1, name) == expected
                with u.add_enabled_units([other]):
                    assert Quantity(1, name).unit is other
            assert Quantity(1, name).unit is local
        assert observe(Quantity, 1, name) == expected
        with u.set_enabled_aliases({name: u.s}):
            assert Quantity(1, name).unit is u.s
        assert Quantity(1, "deg").unit is u.deg
    assert trace[WORD] == (4 if control() else 0)
    assert not trace[SCALAR]


@pytest.mark.parametrize("length", [1, 64, 65])
def test_custom_name_length(length):
    unit = u.def_unit("Q" * length, u.m)
    with u.set_enabled_units([unit]):
        expected = Quantity(7.5, unit.name)
        with SCOPE(scalars=True), rt.capture_dispatch() as trace:
            q = Quantity(7.5, unit.name)
        assert trace[WORD] == int(control() and length <= 64)
        check_result(q, expected)


def test_modified_parser_is_called_once(monkeypatch):
    called = []

    def validate(cls, name):
        called.append(name)
        return u.yr

    def replaced():
        called.append("registry")
        return impl.core.get_current_unit_registry()

    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        with monkeypatch.context() as patch:
            patch.setattr(impl.Generic, "_validate_unit", classmethod(validate))
            assert Quantity(2, "deg").unit is u.yr
        with monkeypatch.context() as patch:
            patch.setattr(impl.Generic, "_unit_symbols", {"deg": "s"})
            assert Quantity(2, "deg").unit is u.s
        with monkeypatch.context() as patch:
            patch.setattr(impl.generic, "get_current_unit_registry", replaced)
            assert Quantity(2, "deg").unit is u.deg
        assert called == ["deg", "registry"]
        assert not trace[WORD]
        assert Quantity(2, "deg").unit is u.deg
    assert trace[WORD] == int(control())


def test_stale_backend_and_mutated_constructor_defaults(monkeypatch):
    with SCOPE(scalars=True), rt.capture_dispatch() as trace:
        with monkeypatch.context() as patch:
            patch.setattr(BASE, "__defaults__", (u.s, np.int32, True, None, False, 1))
            assert observe(Quantity, 2.125) == observe(BASE, Quantity, 2.125)
            assert Quantity(2.125).shape == (1,)
        with monkeypatch.context() as patch:
            patch.setattr(np, "inexact", np.float32)
            assert observe(Quantity, 2) == observe(BASE, Quantity, 2)
        assert not trace[SCALAR]
        assert not trace[WORD]


def test_no_retained_constructor_or_value_after_collection():
    def run():
        with SCOPE(scalars=True) as scope:
            return (
                weakref.ref(scope),
                weakref.ref(Quantity.__new__),
                weakref.ref(Quantity(1, "deg")),
            )

    refs = run()
    gc.collect()
    assert all(ref() is None for ref in refs)

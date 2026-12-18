"""Differential checks for the original Quantity iterator in the collection scope."""

import gc
import operator
import pickle
import warnings
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import astropy
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle
from astropy.units import Quantity
from astropy.utils.masked import Masked
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as r
from rastropy import _native

ROW = ("Quantity.__iter__", "rust", "measurement")


def native_rows(count):
    # The locked Python 3.11 environment uses NumPy 2.4.6. Require
    # reference dispatch there while still comparing all row observations.
    if astropy.__version__ == "7.2.4" and np.__version__ == "2.5.5":
        return count
    return 0


def state(item, source, identity=id):
    layers = []
    while isinstance(item, np.ndarray):
        layers.append(
            (
                type(item),
                item.dtype,
                item.strides,
                item.shape,
                item.flags.num,
                np.asarray(item).tobytes(),
                np.shares_memory(item, source),
                identity(getattr(item, "unit", None)),
                tuple(vars(item)) if hasattr(item, "__dict__") else (),
            )
        )
        item = item.base
    return layers, type(item)


def drain(q):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        iterator = iter(q)
        assert type(iterator) is map and iter(iterator) is iterator
        result = []
        for x in iterator:
            result.append((state(x, q), operator.length_hint(iterator, -1)))
        for _ in range(2):
            with pytest.raises(StopIteration):
                next(iterator)
    return result, [(w.category, str(w.message)) for w in caught]


@pytest.mark.parametrize("shape", [(17,), (21, 1), (16, 2), (16, 0), (18, 2, 7), (32, 3, 2, 2)])
@pytest.mark.parametrize(
    "kind", ["normal", "reverse", "stride", "broadcast", "fortran", "readonly"]
)
@pytest.mark.parametrize("dt", ["f4", "f8"])
@pytest.mark.parametrize("unit", [u.mJy, u.rad, u.m / u.s])
def test_view_and_bits(shape, kind, dt, unit):
    bits = (
        [0, 1, 0x80000000, 0x7F800000, 0x7FC01112, 0x7F801111]
        if dt == "f4"
        else [0, 1, 0x8000000000000000, 0x7FF0000000000000, 0x7FF8000000000012, 0x7FF0000000000001]
    )
    arr = np.resize(np.asarray(bits, dtype="u" + dt[1]).view(dt), shape)
    if kind == "reverse":
        arr = arr[::-1, ...]
    if kind == "stride":
        arr = arr[::2, ...]
    if kind == "broadcast":
        arr = np.broadcast_to(arr[0:1], shape)
    if kind == "fortran":
        arr = np.asfortranarray(arr)
    if kind == "readonly":
        arr.flags.writeable = False
    source = Quantity(arr, unit, copy=False)
    initial = state(source, source)
    ref = drain(source)
    with r.capture_dispatch() as events, r.accelerate_quantities():
        actual = drain(source)
    assert events[ROW] == native_rows(len(source))
    assert actual == ref
    assert state(source, source) == initial


@pytest.mark.parametrize("shape", [(24,), (24, 2), (24, 2, 3)])
def test_live_changes_and_storage(shape):
    def observe():
        data = Quantity(np.arange(np.prod(shape), dtype=float).reshape(shape), u.m)
        stream = iter(data)
        old = next(stream)
        old[...] = 24 * u.m
        assert np.all(data[0].value == (0 if data.ndim == 1 else 24))
        data[1] = 18 * u.m
        data <<= u.cm
        second = next(stream)
        assert old.unit is u.m and second.unit is u.cm and np.all(second.value == 1800)
        data.info.name = "after first two"
        data.info.meta = {"flags": [1, 2]}
        third = next(stream)
        # Scalar Quantity elements discard column metadata.
        assert third.info.name == (None if data.ndim == 1 else "after first two")
        assert third.info.meta == (None if data.ndim == 1 else {"flags": [1, 2]})
        data.info.name = "changed"
        fourth = next(stream)
        assert third.info.name != "changed"
        assert fourth.info.name == (None if data.ndim == 1 else "changed")
        return [state(x, data) for x in (old, second, third, fourth, data)]

    expected = observe()
    with r.accelerate_quantities(), r.capture_dispatch() as events:
        assert observe() == expected
    assert events[ROW] == native_rows(2)


def test_iterator_context_lifetime_and_restoration(monkeypatch):
    q = Quantity(np.arange(40.0).reshape(-1, 2), u.deg)
    original = Quantity.__iter__
    outside = iter(q)
    with r.capture_dispatch() as events:
        with r.accelerate_quantities():
            with monkeypatch.context() as patch:
                patch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
                disabled = iter(q)
            it = iter(q)
            assert not events
            assert next(outside)[0].value == next(disabled)[0].value == 0
            with r.use_backend("astropy"):
                assert next(it)[0].value == 0
            assert Context().run(next, it)[0].value == 2
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(copy_context().run, next, it).result()[0].value == 4
            assert not events
            assert copy_context().run(next, it)[0].value == 6
            saved = copy_context()
        assert Quantity.__iter__ is original
        assert saved.run(next, it)[0].value == 8
        with r.accelerate_quantities():
            assert next(it)[0].value == 10
    assert events[ROW] == native_rows(1)


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_pickle_partial_iterator(protocol):
    q = Quantity(np.arange(40.0).reshape(-1, 2), u.mm)

    def serialized():
        iterator = iter(q)
        next(iterator)
        return pickle.dumps(iterator, protocol=protocol)

    ref = serialized()
    with r.accelerate_quantities():
        actual = serialized()
    assert ref == actual
    restored = pickle.loads(actual)
    assert type(restored) is map
    np.testing.assert_array_equal(Quantity(list(restored)).value, q.value[1:])


def test_lazy_failure_advances_once():
    q = Quantity(np.arange(40.0).reshape(-1, 2), u.mm)

    def run():
        it = iter(q)
        next(it)

        class Broken:
            def __str__(self):
                raise ArithmeticError("bad replacement")

        q._unit = Broken()
        with pytest.raises(ArithmeticError, match="bad replacement"):
            next(it)
        q._unit = u.mm
        return state(next(it), q)

    expected = run()
    with r.accelerate_quantities(), r.capture_dispatch() as events:
        assert run() == expected
    assert events[ROW] == native_rows(2)


def test_iterator_does_not_retain_rows():
    q = np.arange(44.0).reshape(-1, 2) * u.K
    with r.accelerate_quantities():
        it = iter(q)
        first = next(it)
        ref = weakref.ref(first)
        del first
        gc.collect()
        assert ref() is None
        last = next(it)
    del it, q
    gc.collect()
    np.testing.assert_array_equal(last.value, [2, 3])


def test_declined_inputs_and_scalar_failure():
    samples = [
        np.arange(20.0) * u.s,
        Quantity(np.arange(20), u.s, dtype=int),
        Quantity(np.arange(20, dtype=">f4"), u.s, dtype=None),
        Quantity(np.arange(20, dtype="c8"), u.s),
        Angle(np.arange(20.0), u.deg),
        Masked(np.arange(20.0) * u.s, mask=np.arange(20) % 2 == 0),
    ]
    samples[0].info.name = "retained"

    def observe():
        with warnings.catch_warnings(record=True) as messages:
            warnings.simplefilter("always")
            rows = [[(type(x), str(x)) for x in seq] for seq in samples]
        return rows, [(w.category, str(w.message)) for w in messages]

    ref = observe()
    with r.accelerate_quantities(), r.capture_dispatch() as events:
        assert observe() == ref
        with pytest.raises(
            TypeError, match="'Quantity' object with a scalar value is not iterable"
        ):
            iter(1 * u.kg)
        assert list(np.empty((0, 2)) * u.m) == []
    assert not events[ROW]


def test_replacement_bindings(monkeypatch):
    builder, dispatch = vars(Quantity)["__new__"], Quantity.__array_function__

    def foreign(self):
        return iter(["custom"])

    with monkeypatch.context() as patch:
        patch.setattr(Quantity, "__iter__", foreign)
        with pytest.raises(RuntimeError, match="changed"), r.accelerate_quantities():
            pass
    original = Quantity.__iter__
    try:
        with pytest.raises(RuntimeError, match="replacement"), r.accelerate_quantities():
            Quantity.__iter__ = foreign
        assert Quantity.__iter__ is foreign
        assert vars(Quantity)["__new__"] is builder and Quantity.__array_function__ is dispatch
    finally:
        Quantity.__iter__ = original


def test_native_declines_unsupported_and_intercepted_state():
    x = np.arange(32.0) * u.s
    row = x.value[:1]
    units = (type(u.s),)
    assert _native.quantity_row(x, row, Quantity, units).unit is u.s
    for arg in [None, x, x[0], np.arange(3), row.astype(">f8")]:
        assert _native.quantity_row(x, arg, Quantity, units) is None
    assert _native.quantity_row(x, row, np.ndarray, units) is None
    assert _native.quantity_row(x, row, Quantity, ()) is None
    x.info.name = "measurements"
    assert _native.quantity_row(x, row, Quantity, units) is None


def test_late_string_unit_requires_astropy_parser():
    q = np.arange(28.0).reshape(-1, 2) * u.rad
    with r.accelerate_quantities(), r.capture_dispatch() as events:
        it = iter(q)
        assert next(it).unit is u.rad
        q._unit = "km"
        assert next(it).unit is u.km
    assert events[ROW] == native_rows(1)


def test_late_unit_hook_uses_original_method(monkeypatch):
    q = np.arange(40.0).reshape(-1, 2) * u.m
    old = Quantity._set_unit
    units = []

    def hook(self, unit):
        units.append(unit)
        old(self, unit)

    with r.accelerate_quantities(), r.capture_dispatch() as events:
        it = iter(q)
        next(it)
        with monkeypatch.context() as patch:
            patch.setattr(Quantity, "_set_unit", hook)
            assert next(it).unit is u.m
        next(it)
    assert units == [u.m] and events[ROW] == native_rows(2)


@settings(max_examples=70, deadline=None, derandomize=True)
@given(
    scalar=st.booleans(),
    actions=st.lists(
        st.sampled_from(
            ("unit", "value", "column", "readonly", "write", "take", "convert", "pickle")
        ),
        min_size=1,
        max_size=31,
    ),
)
def test_quantity_iteration_action_sequences(scalar, actions):
    """Compare observable transitions after an arbitrary bounded prefix."""

    def execute():
        # Unpickling can create a fresh but equivalent unit, even in two
        # stock runs. Compare the full alias relation within each execution.
        units = [None, u.m, u.cm]

        def identity(unit):
            for index, other in enumerate(units):
                if unit is other:
                    return index, type(unit), str(unit)
            units.append(unit)
            return len(units) - 1, type(unit), str(unit)

        values = np.arange(40.0, dtype=np.float32)
        q = Quantity(values if scalar else values.reshape(-1, 2), u.m)
        iterator = iter(q)
        current = next(iterator)
        results = []
        for i, action in enumerate(actions):
            try:
                if action == "unit":
                    q._set_unit(u.cm if q.unit is u.m else u.m)
                elif action == "value":
                    q[1] = (i + 1) * u.m
                elif action == "column":
                    q.info.name = f"column-{i}"
                elif action == "readonly":
                    q.flags.writeable = not q.flags.writeable
                elif action == "write":
                    current[...] = i * u.cm
                elif action == "convert":
                    q <<= u.cm if q.unit is u.m else u.m
                elif action == "take":
                    current = next(iterator)
                    assert current.unit is iterator.__reduce__()[1][0].__self__.unit
                else:
                    payload = pickle.dumps(iterator)
                    results.append(payload)
                    iterator = pickle.loads(payload)
            except (ValueError, TypeError, StopIteration) as exc:
                outcome = (type(exc), str(exc))
            else:
                outcome = None
            info = vars(current).get("info")
            results.append(
                (
                    outcome,
                    state(q, q, identity),
                    state(current, q, identity),
                    None if info is None else info.name,
                )
            )
        return results

    original = execute()
    with r.accelerate_quantities():
        assert execute() == original

"""Parity of Astropy metadata copies, including alias graphs and failure state."""

import copy
import warnings
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.nddata import NDData
from astropy.table import Column, QTable, Table, vstack
from astropy.wcs import WCS

import rastropy as rt
from rastropy import _metadata_copy as impl
from rastropy import _native


def observe(data, native=False, seed=None):
    memo = dict(seed or {})
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            out = _native.metadata_copy(data, memo, copy) if native else copy.deepcopy(data, memo)
        except Exception as exc:
            out = type(exc), str(exc)
    kept = memo.pop(id(memo), ())
    return out, list(memo), [id(x) for x in kept], [(w.category, str(w.message)) for w in log]


@pytest.mark.parametrize("kind", [list, tuple])
@pytest.mark.parametrize("n", [0, 1, 2, 31, 32, 33, 255, 4096, 65537])
def test_atomic_sequences_and_aliases(kind, n):
    parts = (None, True, False, b"", "\N{SNOWMAN}", 2**80, -0.0, 3.25)
    item = kind(parts[i % len(parts)] for i in range(n))
    original = dict(x=item, nested=[item, {"same": item}], empty=())
    expected = observe(original)
    actual = observe(original, True)
    assert actual == expected
    out = actual[0]
    assert out is not original and out["nested"] is not original["nested"]
    assert out["x"] is out["nested"][0] is out["nested"][1]["same"]
    assert (out["x"] is item) is (kind is tuple)
    assert all(a is b for a, b in zip(item, out["x"], strict=True))
    if kind is list:
        out["x"].append(False)
        assert len(item) == n


@pytest.mark.parametrize("depth", [1, 2, 22, 23, 24, 25, 31, 80])
def test_tuple_cycle_and_depth_boundary(depth):
    back = []
    ring = (back, "a")
    back.append(ring)
    obj = {"tuple": ring, "list": back}
    obj["self"] = obj
    for _ in range(depth):
        obj = {"next": obj}
    ref = observe(obj)
    actual = observe(obj, True)
    assert ref[1:] == actual[1:]
    for out in [actual[0], ref[0]]:
        for _ in range(depth):
            out = out["next"]
        assert out["self"] is out and out["tuple"] is not ring
        assert out["tuple"][0] is out["list"] and out["list"] is not back
        assert out["list"][0] is out["tuple"]


def test_ordered_callbacks_seeded_memo_and_exceptions():
    atom = "selected"
    events = []

    class Leaf:
        def __init__(self, name):
            self.name = name

        def __deepcopy__(self, memo):
            events.append(self.name)
            if self.name == "value":
                memo[id(atom)] = "replacement"
            if self.name == "end":
                warnings.warn("partial copy", UserWarning, stacklevel=1)
                raise LookupError("metadata unavailable")
            return self.name

    value, key = Leaf("value"), Leaf("key")
    data = {key: value, "next": [atom], "again": value}
    expected = observe(data)
    assert observe(data, True) == expected
    assert expected[0]["next"] == ["replacement"]
    assert events == ["value", "key"] * 2
    data["error"] = [Leaf("end")]
    expected = observe(data)
    assert expected[0] == (LookupError, "metadata unavailable")
    assert observe(data, True) == expected
    for marker in (None, 0, [], {}, "different"):
        for node in [key, data["next"], atom, data]:
            seed = {id(node): marker}
            assert observe(data, True, seed) == observe(data, False, seed)


def test_subclasses_and_mutation_during_copy():
    class Derived(list):
        def __deepcopy__(self, memo):
            return "custom"

    class Mutator:
        def __deepcopy__(self, memo):
            data["late"] = 42
            return self

    node = Derived([1])
    assert observe({"data": node}, True)[0] == {"data": "custom"}
    data = {"early": Mutator()}
    expected = observe(data)
    del data["late"]
    assert observe(data, True) == expected
    assert expected[0][0] is RuntimeError and data["late"] == 42


@pytest.mark.parametrize("fail", [False, True])
def test_reduction_protocol_rejoins_the_native_graph(fail):
    events = []

    class Record:
        def __reduce_ex__(self, protocol):
            events.append(("reduce", protocol))
            return type(self), (), (self.parent, self.ids)

        def __setstate__(self, state):
            self.parent, self.ids = state
            # Registration precedes copying this field in both traversals.
            events.append(("restore", list(self.parent), self.parent["ids"] is self.ids))
            if fail:
                raise ValueError("invalid run")

    leaf = Record()
    leaf.ids = [1, 2]
    leaf.parent = {"ids": leaf.ids, "record": leaf, "alias": leaf}
    for native in (False, True):
        events.clear()
        out, _, _, log = observe(leaf.parent, native=native)
        assert events == [("reduce", 4), ("restore", ["ids"], True)]
        assert not log
        if fail:
            assert out == (ValueError, "invalid run")
        else:
            assert out["record"] is out["alias"] and out["record"] is not leaf
            assert out["record"].parent is out
            assert out["ids"] is out["record"].ids and out["ids"] is not leaf.ids


def test_original_astropy_leaves_and_sharing():
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    sky = wcs.pixel_to_world(0, 0)
    assert type(sky) is SkyCoord
    q = u.Quantity([1, 2, np.nan], u.m)
    meta = {"tags": ["first"], "wcs": wcs, "sky": sky, "nested": (q, q, u.m)}
    table = Table({"x": [1, 2]}, meta=meta)
    table.meta["wcs"] = table.meta["second"] = wcs
    ref = table.copy()
    with rt.accelerate_metadata_copies() as scope:
        actual = table.copy()
    assert scope.restored and scope.hits == int(impl._SUPPORTED)
    assert actual.meta.keys() == ref.meta.keys()
    for t in [ref, actual]:
        assert t.meta["wcs"] is t.meta["second"] and t.meta["wcs"] is not wcs
        assert t.meta["nested"][0] is t.meta["nested"][1] and t.meta["nested"][2] is u.m
        assert not np.shares_memory(t.meta["nested"][0], table.meta["nested"][0])
        np.testing.assert_equal(t.meta["nested"][0].value, q.value)
        assert t.meta["sky"].separation(sky).value == 0
        t.meta["wcs"].wcs.crpix[0] = 90
        assert wcs.wcs.crpix[0] != 90


@pytest.mark.parametrize("cls", [Table, QTable])
def test_table_copy_and_stack(cls):
    meta = dict(HISTORY=["read", "calibrate"], values=[1, 2])
    t = cls({"flux": [1.0, 2.0]}, meta=meta)
    t["flux"].meta = dict(bands=["r", "g"])
    with rt.accelerate_metadata_copies() as calls, rt.capture_dispatch() as log:
        full = t.copy()
        shallow = t.copy(copy_data=False)
        joined = vstack((t, t))
        deep = copy.deepcopy(t)
    assert calls.hits == log[impl._CALL, "rust", ""]
    assert bool(calls.hits) == impl._SUPPORTED
    for x in (full, deep, joined):
        assert type(x) is cls
        assert not np.shares_memory(x["flux"], t["flux"])
        assert x.meta["HISTORY"] is not t.meta["HISTORY"]
    assert shallow.meta["HISTORY"] is t.meta["HISTORY"]
    assert np.shares_memory(shallow["flux"], t["flux"])
    assert joined.meta["values"] == [1, 2, 1, 2]
    full["flux"].meta["bands"].append("z")
    full.meta["values"].append(3)
    assert t.meta == meta and t["flux"].meta["bands"] == ["r", "g"]


def test_non_dict_and_custom_root():
    class Derived(dict):
        def __deepcopy__(self, memo):
            return {"seen": True}

    with rt.accelerate_metadata_copies() as calls:
        result = NDData(np.arange(5), meta=Derived(), copy=True)
        col = Column([1], meta=OrderedDict([("a", 1)]))
    assert result.meta == {"seen": True} and type(col.meta) is OrderedDict
    assert calls.hits == 0


def test_binding_lifetime_and_context(monkeypatch):
    original = copy.deepcopy
    scope = rt.accelerate_metadata_copies()
    data = {"a": [11, 12]}
    with pytest.raises(ZeroDivisionError), scope:
        retained = impl.table.deepcopy
        assert copy.deepcopy is original
        assert Context().run(retained, data) == data
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(copy_context().run, retained, data).result() == data
        assert scope.hits == scope.fallbacks == 0
        with rt.use_backend("astropy"):
            assert retained(data) == data
        assert scope.fallbacks == 1
        with pytest.raises(RuntimeError), rt.accelerate_metadata_copies():
            pass
        monkeypatch.setitem(copy._deepcopy_dispatch, int, lambda x, memo: x + 10)
        assert retained(data) == {"a": [21, 22]}
        assert not scope.hits
        raise ZeroDivisionError
    assert scope.restored
    assert all(m.deepcopy is original for m in impl._MODULES)
    assert retained(data) == {"a": [21, 22]}
    with pytest.raises(RuntimeError), scope:
        pass
    with pytest.raises(RuntimeError, match="replaced"), rt.accelerate_metadata_copies() as scope:
        impl.table.deepcopy = original
    assert not scope.restored and all(m.deepcopy is original for m in impl._MODULES)


@pytest.mark.parametrize("cls", ["Table", "QTable"])
@pytest.mark.parametrize("n", [1, 127, 128, 129, 4_096])
@pytest.mark.parametrize("typ", [list, tuple, dict])
def test_local_constructor_order(cls, n, typ):
    from rastropy import table as local

    seq = typ(enumerate(range(n))) if typ is dict else typ(range(n))
    t = getattr(local, cls)({"x": [1, 2, 3] * u.s})
    t.meta = {"a": seq, "b": seq}
    with rt.capture_dispatch() as calls:
        full = t.copy()
        shallow = t.copy(False)
    assert type(full) is type(shallow) is type(t)
    assert calls[impl._CALL, "rust", ""] == int(n >= 128 and impl._SUPPORTED)
    assert shallow.meta["a"] is seq
    assert full.meta == t.meta and full.meta["a"] is full.meta["b"]
    assert (full.meta["a"] is seq) is (typ is tuple)
    assert full["x"].unit is u.s and not np.shares_memory(full["x"], t["x"])
    assert np.shares_memory(shallow["x"], t["x"])
    with rt.use_backend("astropy"), rt.capture_dispatch() as calls:
        assert t.copy().meta == t.meta
    assert not calls


def test_local_copy_grouped_and_subclass():
    from rastropy.table import Table as Local

    class Child(Local):
        pass

    meta = dict(large=list(range(1024)))
    x = Local({"a": [1, 1, 2]}, meta=meta).group_by("a")
    y = Child({"a": [1, 1]}, meta=meta)
    with rt.capture_dispatch() as log:
        a, b = x.copy(), y.copy()
    assert a.meta == b.meta == meta
    assert type(b) is Child
    np.testing.assert_array_equal(a.groups.indices, [0, 2, 3])
    assert not log[impl._CALL, "rust", ""]

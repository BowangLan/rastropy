"""Differential checks for indexed requests, including lazy state and failure order."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy.table import Column, QTable, Table, index, sorted_array

import rastropy as r
import rastropy.table as rt
from rastropy.table import _lookup as impl


def signature(value):
    if isinstance(value, Table):
        return (
            type(value).__name__,
            value.masked,
            value.primary_key,
            value.meta.copy(),
            tuple((name, column(value[name])) for name in value.colnames),
            indices(value),
        )
    if isinstance(value, list):
        return type(value), tuple((type(x), int(x)) for x in value)
    return type(value), repr(value)


def column(col):
    a = np.asarray(col)
    return (
        type(col),
        a.dtype.str,
        a.shape,
        a.strides,
        a.flags.num,
        a.tobytes(),
        tuple(sorted(getattr(col, "__dict__", {}))),
        repr(getattr(col, "__dict__", {}).get("_meta")),
    )


def indices(t):
    return tuple(
        (
            idx.original,
            idx._frozen,
            idx.start,
            idx.step,
            idx._stop,
            tuple(c.name for c in idx.columns),
            idx.index.data.unique,
            tuple(column(c) for c in idx.index.data.cols),
            column(idx.index.data.row_index),
        )
        for idx in t.indices
    )


def observe(call):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = call()
        except Exception as exc:
            out = type(exc), exc.args, str(exc)
        else:
            out = signature(value)
    return out, tuple((w.category, str(w.message)) for w in seen)


def hits(counts, width=1):
    return counts["table.index_lookup", "rust", str(width)]


def example(cls=Table):
    t = cls(dict(id=np.arange(127, -1, -1), x=np.arange(128) % 11), meta={"run": [5]})
    t.add_index("id")
    return t


@pytest.mark.parametrize(
    "dtype", ["i1", "u1", "i2", "u2", "i4", "u4", "i8", "u8", ">i2", ">u4", ">u8", ">i8"]
)
@pytest.mark.parametrize("form", ["array", "scalars", "column", "int"])
def test_limits_order_and_representation(dtype, form):
    dt = np.dtype(dtype)
    info = np.iinfo(dt)
    bounds = [info.max, info.min, 1, info.max - 1, info.min + 1, 0]
    if dt == np.dtype("u8") or dtype == ">u8":
        bounds += [2**53, 2**53 + 1, 2**63 - 1, 2**63, 2**63 + 1]
    data = np.array(bounds * 3, dtype=dtype)
    q = np.array(bounds * 7, dtype=dtype)[::-1]
    q.flags.writeable = False
    if form == "scalars":
        q = list(q)
    elif form == "int":
        q = q.tolist()
    elif form == "column":
        q = Column(q, copy=True)
    pairs = []
    for mode in (nullcontext, r.accelerate_index_lookup):
        t = Table(dict(k=data))
        t.add_index("k")
        with mode(), r.capture_dispatch() as counts:
            pairs.append((observe(lambda: t.loc_indices[q]), indices(t)))
    assert pairs[0] == pairs[1]
    assert hits(counts) == int(form != "int" or dt.type is not np.uint64)


@pytest.mark.parametrize("cls", [Table, QTable, rt.Table, rt.QTable])
@pytest.mark.parametrize("width", [1, 2, 3, 4])
@pytest.mark.parametrize("seed", [14, 15, 191])
def test_prefix_ranges_and_real_table_selection(cls, width, seed):
    rng = np.random.default_rng(seed)
    data = {
        f"k{j}": rng.integers(0, 5, size=139, dtype=dtype)
        for j, dtype in enumerate(["i2", "u8", "i4", "u1"][:width])
    }
    if width > 1:
        data["k1"] += np.uint64(2**63)
    indices_to_select = rng.integers(0, 139, size=47)
    req = (
        [tuple(col[i] for col in data.values()) for i in indices_to_select]
        if width > 1
        else data["k0"][indices_to_select]
    )
    results = []
    for kind in (QTable if issubclass(cls, QTable) else Table, cls):
        t = kind(data, meta={"test": [1, 2]})
        t["payload"] = np.arange(len(t))
        t.add_index(list(data))
        t.add_index("payload", unique=True)
        before = tuple(map(id, t.indices))
        active = len(results) == 1 and kind in (QTable, Table)
        with (
            r.accelerate_index_lookup() if active else nullcontext(),
            r.capture_dispatch() as counts,
        ):
            rows = t.loc_indices.with_index(*data)[req]
            selected = t.loc.with_index(tuple(data))[req]
            assert type(selected) is kind
            assert type(rows) is list and all(type(row) is np.int64 for row in rows)
            np.testing.assert_array_equal(selected["payload"], rows)
            assert not np.shares_memory(t["payload"], selected["payload"])
            assert tuple(map(id, t.indices)) == before
            results.append((signature(rows), signature(selected), signature(t)))
    assert hits(counts, width) == 2
    assert results[0] == results[1]


def test_transitions_with_same_proxy():
    def run(scope):
        t = example()
        ids = t.loc_indices
        t.add_index("x")
        alt = t.loc_indices.with_index("x")
        outputs = []

        def record():
            outputs.append(
                (
                    observe(lambda: ids[list(range(48))]),
                    observe(lambda: alt[np.arange(47) % 11]),
                    signature(t),
                )
            )

        with scope(), r.capture_dispatch() as counts:
            record()
            t["id"][0] = 13
            record()
            t.add_row([17, 2])
            record()
            t.remove_rows([1, 8])
            record()
            with t.index_mode("freeze"):
                t["id"][0] = 10
                record()
            record()
            t.sort("x")
            record()
            t.rename_column("id", "source")
            record()
            t.remove_indices("source")
            record()
            t.remove_indices("x")
            record()
            outputs.append(observe(lambda: t.loc_indices[list(range(64))]))
        return outputs, counts

    expected, _ = run(nullcontext)
    actual, counts = run(r.accelerate_index_lookup)
    assert actual == expected
    assert hits(counts) >= 4


@pytest.mark.parametrize(
    "q",
    [
        [],
        [1],
        1,
        np.int64(2),
        np.array(1),
        slice(5, 47),
        slice(None, None, -1),
        list(range(31)),
        [0] * 31 + [200, 201],
        [-1, 201] * 20,
        list(range(34)) + [2**100],
        [True] * 32,
        [2.0] * 32,
        [np.uint64(1)] * 32,
        [np.int32(3)] * 32,
        [(1,)] * 32,
        [None] * 32,
        ["apple"] * 32,
        np.arange(34).astype("O"),
        np.arange(64).reshape(32, 2),
        np.ma.array(np.arange(36), mask=False),
        np.arange(64, dtype="f8"),
        ("bad", list(range(33))),
    ],
)
def test_original_shapes_warnings_and_first_miss(q):
    results = []
    for scope in (nullcontext, r.accelerate_index_lookup):
        t = example()
        with scope(), r.capture_dispatch() as calls:
            results.append((observe(lambda: t.loc_indices[q]), indices(t)))
        assert not hits(calls)
    assert results[0] == results[1]


@pytest.mark.parametrize(
    "q",
    [
        [(1, 1)] * 32 + [(1, 999), (0, 999)],
        [(999, 1)] * 33,
        [(1,)] * 33,
        [[1, 1]] * 33,
        [(1, 1, 1)] * 33,
        [1] * 33,
        [(1, 1)] * 33 + [(1, object())],
    ],
)
def test_composite_failures(q):
    results = []
    for scope in (nullcontext, r.accelerate_index_lookup):
        t = Table(dict(a=np.arange(128) % 3, b=np.arange(128) % 7))
        t.add_index(["a", "b"])
        with scope(), r.capture_dispatch() as counts:
            results.append((observe(lambda: t.loc_indices[q]), indices(t)))
        assert not hits(counts, 2)
    assert results[0] == results[1]


def test_relabelled_table_and_scopes():
    t = example()
    q = np.arange(len(t))
    with (
        r.accelerate_indexed_slicing(),
        r.accelerate_index_lookup(),
        r.capture_dispatch() as counts,
    ):
        x = t.loc[q]
        assert type(x.indices[0].index.data.row_index) is np.ndarray
        assert x.loc_indices[q[::-1]] == list(q[::-1])
    assert hits(counts) == 2


def test_disabled_nested_contexts_and_worker(monkeypatch):
    t = example()
    proxy = t.loc_indices
    saved = index.TableLoc._get_row_idxs_as_list
    q = list(range(32))

    def run():
        with r.capture_dispatch() as counts:
            assert proxy[q] == list(range(127, 95, -1))
        return hits(counts)

    def enter():
        with r.accelerate_index_lookup():
            return run()

    with pytest.raises(ZeroDivisionError), r.accelerate_index_lookup():
        copied = copy_context()
        assert run() == enter() == 1 and Context().run(run) == 0
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(copied.run, run).result() == 0
            with pytest.raises(RuntimeError, match="main thread"):
                pool.submit(enter).result()
        with r.use_backend("astropy"):
            assert run() == 0
        with monkeypatch.context() as mp:
            mp.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
            assert run() == 0
        raise ZeroDivisionError()
    assert saved is index.TableLoc._get_row_idxs_as_list
    assert run() == copied.run(run) == 0
    with r.accelerate_index_lookup():
        assert copied.run(run) == 0 and run() == 1


def test_foreign_bindings_and_native_reference(monkeypatch):
    t = example(rt.Table)
    q = list(range(32))
    saved = index.TableLoc._get_row_idxs_as_list
    with monkeypatch.context() as m:
        m.setattr(index.TableLoc, "_get_row_idxs_as_list", saved)
        with r.accelerate_index_lookup():
            m.setattr(index.TableLoc, "_get_row_idxs_as_list", lambda *args: [123])
        assert t.loc_indices[q] == [123]
        with r.accelerate_index_lookup():
            assert t.loc_indices[q] == [123]
    with monkeypatch.context() as m:
        m.setattr(Table, "loc_indices", property(lambda self: "proxy"))
        assert t.loc_indices == "proxy"
    original = sorted_array.SortedArray.find
    seen = []

    def wrapped(self, key):
        seen.append(key)
        return original(self, key)

    with monkeypatch.context() as m, r.accelerate_index_lookup(), r.capture_dispatch() as counts:
        m.setattr(sorted_array.SortedArray, "find", wrapped)
        assert len(t.loc_indices[q]) == 32
        assert seen == [(i,) for i in q] and not hits(counts)
    with r.accelerate_index_lookup(), r.capture_dispatch() as counts:
        monkeypatch.setattr(impl._native, "index_lookup", lambda *a: pytest.fail("unexpected call"))
        assert len(t.loc_indices[q]) == 32 and not hits(counts)


@pytest.mark.parametrize(
    "kind",
    ["view", "frozen", "masked", "custom", "meta", "sparse", "wide", "dirty", "packed", "units"],
)
def test_delegation(kind):
    class Engine(sorted_array.SortedArray):
        pass

    def run(scope):
        n = 65537 if kind == "sparse" else 129
        t = Table(dict(k=np.arange(n)), masked=kind == "masked")
        q = np.arange(32)
        if kind == "wide":
            for j in range(4):
                t[str(j)] = t["k"].copy()
            q = [(i,) * 5 for i in q]
        if kind == "units":
            t["k"].unit = "s"
        t.add_index(t.colnames, engine=Engine if kind == "custom" else None)
        if kind == "view":
            t = t[::2]
            q *= 2
        if kind == "meta":
            t.indices[0].index.data.cols[0].meta["a"] = 1
        if kind == "dirty":
            c = t.indices[0].index.data.cols[0]
            c[126] = 128
        if kind == "packed":
            q = np.ndarray((32,), dtype="i8", buffer=bytearray(257), offset=1)
            q[:] = np.arange(32)
        with (
            scope(),
            r.capture_dispatch() as calls,
            t.index_mode("freeze") if kind == "frozen" else nullcontext(),
        ):
            out = observe(lambda: t.loc_indices[q])
        assert not hits(calls)
        return out

    assert run(nullcontext) == run(r.accelerate_index_lookup)


def test_kernel_guards_and_ownership():
    rows = np.arange(64)
    keys = rows.reshape(1, 64)
    q = keys[:, :32].copy()
    fn = impl._native.index_lookup
    for k, v in [
        (keys[:, :63], q),
        (keys, np.vstack([q, q])),
        (np.vstack([keys] * 5), np.vstack([q] * 5)),
    ]:
        assert fn(k, rows, v) is None
    assert fn(keys, rows, np.full_like(q, 200)) is None
    assert fn(keys, rows, np.zeros((1, 2000001), dtype="i8")) is None
    with pytest.raises(ValueError):
        fn(keys, rows, q[:, ::-1])
    out = fn(keys, rows, q)
    np.testing.assert_array_equal(out, q[0])
    out[0] = -1
    assert rows[0] == keys[0, 0] == q[0, 0] == 0


def test_legacy_syntax_same_warning_and_threshold():
    t = example()
    t.add_index("x")
    for count in (31, 32, 33):
        q = np.arange(count) % 11
        ref = observe(lambda: t.loc_indices["x", q])
        with r.accelerate_index_lookup(), r.capture_dispatch() as counts:
            assert ref == observe(lambda: t.loc_indices["x", q])
        assert hits(counts) == int(count >= 32)


@pytest.mark.parametrize("dtype", ["S32", "U32"])
@pytest.mark.parametrize("cls", [Table, QTable, rt.Table, rt.QTable])
@pytest.mark.parametrize("form", ["string", "scalar", "unicode", "strided", "decoded", "column"])
def test_text_lookup_records_and_exact_rows(dtype, cls, form):
    names = [
        "",
        " ",
        " !",
        "alpha",
        "alpha ",
        "a",
        "b",
        "beta",
        "\x7f",
        "0",
        "-",
        "abcdefgh12345678",
        "abcdefgh123456780",
        "abcdefgh12345678a",
        "abcdefgh12345678a" + "Q" * 15,
        "abcdefgh12345678a" + "Q" * 14 + "R",
    ]
    rng = np.random.default_rng(335)
    src = rng.permutation(np.array(names * 3, dtype=dtype))
    strings = rng.permutation(np.array(names * 4))
    request = {
        "string": strings.tolist(),
        "scalar": list(strings),
        "unicode": strings,
        "strided": np.repeat(strings, 2)[::-2],
        "decoded": Column(strings.astype("S32")),
        "column": Column(strings),
    }[form]
    if isinstance(request, np.ndarray):
        request.flags.writeable = False
    results = []
    for kind in (QTable if issubclass(cls, QTable) else Table, cls):
        t = kind(dict(name=src, payload=np.arange(len(src))), meta={"band": ["r"]})
        t.add_index("payload", unique=True)
        t.add_index("name")
        with (
            r.accelerate_index_lookup() if results and kind in (QTable, Table) else nullcontext(),
            r.capture_dispatch() as counts,
        ):
            pos = t.loc_indices.with_index("name")[request]
            out = t.loc.with_index("name")[request]
            assert type(out) is kind
            assert type(pos) is list and all(type(v) is np.int64 for v in pos)
            assert len(pos) == 3 * len(request)
            assert not np.shares_memory(out["name"], t["name"])
            np.testing.assert_array_equal(out["payload"], pos)
            results.append((signature(pos), signature(out), signature(t)))
    assert hits(counts, "ascii") == 2
    assert results[0] == results[1]


@pytest.mark.parametrize("width", [1, 2, 7, 8, 9, 15, 16, 17, 19, 24, 25, 31, 32, 33])
@pytest.mark.parametrize("kind", ["S", "U"])
def test_ascii_width_boundaries(kind, width):
    names = ["z" * (width - 1) + tail for tail in "zayb"]
    t = Table(dict(k=np.asarray(names, dtype=f"{kind}{width}")))
    t.add_index("k")
    for requests in (names * 8, np.array(names * 8)):
        ref = observe(lambda: t.loc_indices[requests])
        with r.accelerate_index_lookup(), r.capture_dispatch() as calls:
            assert observe(lambda: t.loc_indices[requests]) == ref
        assert hits(calls, "ascii") == int(width <= 32)


@pytest.mark.parametrize(
    "case",
    [
        "miss",
        "short",
        "bytes",
        "raw",
        "too-long",
        "unicode",
        "bad-index",
        "zero",
        "zero-index",
        "trailing-zero",
        "key-subclass",
        "masked",
        "swapped",
        "other-index",
        "query-meta",
        "foreign",
        "bad-order",
        "utf8",
        "dirty",
    ],
)
def test_text_delegation_warnings_side_effects_and_first_error(case, monkeypatch):
    def run(scope):
        seen = []

        class Special(str):
            def __eq__(self, other):
                seen.append(other)
                return super().__eq__(other)

        keys = np.array(["ab", "cd"] * 16, dtype="S4" if case == "utf8" else "U4")
        q = ["ab", "cd"] * 16
        if case == "miss":
            q[13:15] = ["A", "B"]
        elif case == "short":
            q.pop()
        elif case == "bytes":
            q = [b"ab"] * 32
        elif case == "raw":
            q = np.array(q, dtype="S2")
        elif case == "too-long":
            q[-1] = "abcd0"
        elif case == "unicode":
            q = ["α"] * 32
        elif case == "bad-index":
            keys[0] = "α"
        elif case == "utf8":
            keys[0] = b"\xf1"
        elif case == "zero":
            q = np.array(["a\0b"] * 32)
        elif case == "zero-index":
            keys[2] = "a\0b"
        elif case == "trailing-zero":
            q = ["ab\0"] * 32
        elif case == "key-subclass":
            q[0] = Special("ab")
        elif case == "masked":
            q = np.ma.array(q, mask=False)
        elif case == "swapped":
            q = np.array(q, dtype=">U2")
        elif case == "query-meta":
            q = Column(q, meta={"x": 1})
        t = Table(dict(k=keys, x=np.arange(len(keys))))
        t.add_index(["k", "x"] if case == "other-index" else "k")
        if case == "bad-order":
            t.indices[0].index.data.cols[0][-1] = "aa"
        if case == "dirty":
            t.indices[0].index.data.cols[0].meta["label"] = "source"
        with monkeypatch.context() as patch, scope(), r.capture_dispatch() as calls:
            if case == "foreign":
                patch.setattr(impl._native, "index_lookup_ascii", lambda *a: pytest.fail("foreign"))
            out = observe(lambda: t.loc_indices[q])
        assert not hits(calls, "ascii")
        return out, seen, signature(t)

    assert run(nullcontext) == run(r.accelerate_index_lookup)


@pytest.mark.parametrize("dtype", ["S8", "U8"])
def test_text_mutating_index_and_assignment(dtype):
    def run(scope):
        t = Table(dict(k=np.array(["a", "b", "d"] * 20, dtype=dtype), x=np.arange(60)))
        t.add_index("k")
        proxy = t.loc_indices
        queries = ["a", "b"] * 16
        observations = []

        def capture():
            observations.append((observe(lambda: proxy[queries]), signature(t)))

        with scope(), r.capture_dispatch() as calls:
            capture()
            t["k"][0] = "b"
            capture()
            t.add_row(["b", 70])
            capture()
            t.remove_rows([5, 7])
            capture()
            with t.index_mode("freeze"):
                t["k"][0] = "a"
                capture()
            capture()
            t.sort("x", reverse=True)
            capture()
            observations.append(observe(lambda: t.loc.__setitem__(queries, [])))
            capture()
            t.remove_indices("k")
            capture()
            observations.append(observe(lambda: t.loc_indices[queries]))
        return observations, calls

    expected, _ = run(nullcontext)
    actual, calls = run(r.accelerate_index_lookup)
    assert actual == expected and hits(calls, "ascii") >= 4


def test_ascii_kernel_shape_and_output_guards():
    fn = impl._native.index_lookup_ascii
    rows = np.arange(4)
    keys = np.array(["A", "B", "B", "C"], "S1").view("u1")[:, None]
    q = keys[[1, 0]]
    for k, v in [
        (keys[:3], q),
        (keys, np.empty((4, 0), "u1")),
        (keys, np.ones((2, 9), "u1")),
        (keys, np.array([[255]], "u1")),
        (keys, np.full((2_000_001, 1), 65, "u1")),
    ]:
        assert fn(k, rows, v, False, False) is None
    assert fn(keys, rows, q, True, False) is None
    with pytest.raises(ValueError, match="contiguous"):
        fn(keys[::-1], rows, q, False, False)
    out = fn(keys, rows, q, False, False)
    assert out.tolist() == [1, 2, 0]
    out[:] = -1
    assert rows.tolist() == [0, 1, 2, 3]


@pytest.mark.parametrize("dtype", ["S8", "U8"])
def test_text_assignment_rebuild_and_first_missing_key(dtype):
    def run(scope):
        t = Table(
            dict(name=np.array([f"s{i}" for i in range(40)], dtype=dtype), value=np.arange(40))
        )
        t.add_index("name")
        labels = [f"s{i}" for i in range(31, -1, -1)]
        updated = [f"new{i}" for i in range(32)]
        results = []
        with scope(), r.capture_dispatch() as calls:
            old = t.loc_indices
            replacement = list(zip(updated, range(32), strict=True))
            if dtype == "S8":
                # Astropy 7.2.4 can fail updating a byte index after decoding
                # one scalar to str. Match the exception and post-failure state.
                failure = observe(lambda: t.loc.__setitem__(labels, replacement))
                assert failure[0][0] is ValueError
                return [(failure, signature(t), observe(lambda: old[labels]))], calls
            t.loc[labels] = replacement
            results.append((signature(t), signature(old[updated])))
            missing = updated + ["bad", "other"]
            before = signature(t)
            with pytest.raises(KeyError) as error:
                t.loc[missing] = [("unused", -1)] * len(missing)
            assert error.value.args == ("No matches found for key bad",)
            assert signature(t) == before
            results.append((observe(lambda: t.loc[labels]), signature(t)))
        return results, calls

    expected, _ = run(nullcontext)
    actual, calls = run(r.accelerate_index_lookup)
    assert actual == expected
    assert hits(calls, "ascii") >= (1 if dtype == "S8" else 2)


@pytest.mark.parametrize("width", [2, 3, 4])
@pytest.mark.parametrize("count", [7, 8, 9, 15, 16, 17, 65])
def test_interleaved_first_column_matches_a_full_scan(width, count):
    rng = np.random.default_rng(33512 + count)
    # The second column restarts on every change of the leading key.
    records = sorted(map(tuple, rng.integers(-2, 3, size=(153, width))))
    labels = rng.permutation(len(records)).astype("i8")
    matrix = np.ascontiguousarray(np.array(records, dtype="i8").T)
    query = np.ascontiguousarray(matrix[:, rng.integers(len(records), size=count)])
    find = impl._native.index_lookup
    got = find(matrix, labels, query)
    expected = [
        label
        for key in query.T
        for row, label in zip(records, labels, strict=True)
        if row == tuple(key)
    ]
    np.testing.assert_array_equal(got, expected)
    query[0, -1] = 3
    assert find(matrix, labels, query) is None


_RUNS = ("table.index_lookup.runs", "rust", "ascii")


@pytest.mark.parametrize("dtype", ["S", "U"])
@pytest.mark.parametrize("width", [7, 8, 9, 15, 16, 17, 19, 23, 24, 25, 31, 32])
@pytest.mark.parametrize("form", ["list", "unicode", "bytes_column"])
def test_equal_names_in_ordered_and_dense_indices(dtype, width, form):
    padded = ["", "A", "AB", "a", "a ", "0000000", "~"] + [
        "J" * (width - 3) + f"{i:03}" for i in range(64)
    ]
    order = np.random.default_rng(width).permutation(len(padded) * 3)
    keys = np.asarray(padded * 3, dtype=f"{dtype}{width}")[order]
    names = [padded[i % len(padded)] for i in range(81, -1, -1)]
    requests = {
        "list": names,
        "unicode": np.asarray(names, dtype=f"U{width}"),
        "bytes_column": Column(names, dtype=f"S{width}"),
    }[form]
    if form != "list":
        requests.flags.writeable = False

    def run(scope):
        t = Table(dict(name=keys, seq=np.arange(len(order))))
        t.add_index("name")
        with scope, r.capture_dispatch() as calls:
            pos = t.loc_indices[requests]
            out = t.loc[requests]
            assert type(pos) is list and all(type(x) is np.int64 for x in pos)
            np.testing.assert_array_equal(out["seq"], pos)
            assert not np.shares_memory(t["name"], out["name"])
            state = (signature(t), signature(out), signature(pos))
        return state, calls

    reference, _ = run(nullcontext())
    earlier, counts = run(r.accelerate_index_lookup(dense_names=False))
    candidate, hits = run(r.accelerate_index_lookup())
    assert reference == earlier == candidate
    assert not counts[_RUNS] and hits[_RUNS] == 2 * int(width >= 8)


@pytest.mark.parametrize(("n", "q", "want"), [(64, 63, 0), (64, 64, 1), (512, 64, 1), (513, 64, 0)])
def test_name_lookup_density_boundaries(n, q, want):
    t = Table(dict(key=np.array([f"{i // 8:08}" for i in range(n)], dtype="S8")))
    t.add_index("key")
    request = np.array([f"{i % 8:08}" for i in range(q)])
    expected = observe(lambda: t.loc_indices[request])
    with r.accelerate_index_lookup(), r.capture_dispatch() as calls:
        assert observe(lambda: t.loc_indices[request]) == expected
    assert calls[_RUNS] == want and hits(calls, "ascii") == 1


@pytest.mark.parametrize("bad", ["absent", "ñ", "\ud800", "first\0x"])
def test_dense_name_first_miss_and_late_updates(bad):
    def run(scope):
        t = Table(dict(name=np.array([f"Q{i:08}" for i in range(80)], dtype="U12")))
        t.add_index("name")
        names = np.array([f"Q{i:08}" for i in range(80)], dtype="U12")
        states = []
        with scope, r.capture_dispatch() as calls:
            for action in ("start", "missing", "rename", "refresh", "reorder"):
                if action == "missing":
                    names[71], names[75] = bad, "missed"
                elif action == "rename":
                    names[71], names[75] = "Q00000071", "Q00000075"
                    t["name"][71] = "updated"
                elif action == "refresh":
                    names[71] = "updated"
                elif action == "reorder":
                    # Astropy 7.2.4 can raise after reversing column values on
                    # indexed tables. Preserve the failure and subsequent state.
                    states.append((observe(t.reverse), signature(t)))
                states.append((observe(lambda: t.loc_indices[names]), signature(t)))
        return states, calls

    reference, _ = run(nullcontext())
    fast, counts = run(r.accelerate_index_lookup())
    assert reference == fast and counts[_RUNS] == 3


def test_name_runs_kernel_guard_and_probe_limit():
    f = impl._native.index_lookup_ascii
    labels = np.arange(64)
    k = np.array([f"{i:08}" for i in labels], dtype="S8").view("u1").reshape(-1, 8)

    def probe(keys, requests):
        return f(keys, labels, requests, False, False, runs_only=True)

    assert probe(k, k[:63]) is None
    assert probe(k[1:], k) is None
    assert probe(k[::-1].copy(), k) is None
    for illegal in (0, 128, 255):
        changed = k.copy()
        changed[40, 1] = illegal
        assert probe(changed, k) is None and probe(k, changed) is None
    np.testing.assert_array_equal(probe(k, k), labels)
    with pytest.raises(TypeError, match="dense_names"):
        r.accelerate_index_lookup(dense_names=1)

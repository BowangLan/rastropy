"""hstack parity, including values hidden behind equal rows and failed merges."""

import inspect
import pickle
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.table import Column, MaskedColumn, QTable, Table, hstack, operations
from astropy.table.mixins import registry
from astropy.time import Time
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _native
from rastropy.table import _horizontal as impl
from rastropy.table.operations import hstack as deep

READY = impl._supported()
FAST = ("table.hstack", "rust", "equal rows")
DELEGATED = ("table.hstack", "astropy", "delegated")
CLASSES = (Table, QTable, rt.table.Table, rt.table.QTable)
PATTERN = "{col_name}_{table_name}"


def layout(a):
    if a is None:
        return ()
    if isinstance(a, np.ndarray):
        return (
            type(a),
            a.shape,
            a.dtype.str,
            a.dtype.char,
            a.strides,
            a.flags.num,
            *layout(a.base),
        )
    return (type(a),)


def snapshot(table):
    # Capture lazy keys before asking for any metadata or display text.
    attrs = (tuple(vars(table)), vars(table).get("_first_colname"), table.primary_key)
    states = [(k, tuple(vars(c))) for k, c in table.columns.items()]
    columns = []
    for key, col in table.columns.items():
        info = col.info
        mask = None
        if isinstance(col, MaskedColumn):
            mask = (col.mask.tobytes(), repr(col.fill_value))
        if isinstance(col, Time):
            data = (col.jd1.tobytes(), col.jd2.tobytes(), col.scale, col.format)
        elif col.dtype.hasobject:
            data = repr(col.tolist())
        else:
            data = np.asarray(col).tobytes()
        columns.append(
            (
                key,
                type(col),
                info.name,
                info.parent_table is table,
                str(info.unit),
                repr(info.meta),
                info.description,
                repr(info.format),
                layout(col),
                data,
                mask,
            )
        )
    return type(table), attrs, states, table.masked, repr(table.meta), columns


def compare(factory, *, native=True, method=hstack, mutate=False, **opts):
    def run(active):
        inputs = factory()
        with warnings.catch_warnings(record=True) as caught, rt.capture_dispatch() as calls:
            warnings.simplefilter("always")
            scope = rt.accelerate_hstack if active and method is hstack else nullcontext
            with scope():
                try:
                    result = (method if active else hstack)(inputs, **opts)
                except Exception as exc:
                    answer = (type(exc), str(exc), type(exc.__cause__), type(exc.__context__))
                else:
                    answer = [snapshot(result)]
                    if native:
                        # Ensure identical writable ownership and an independent
                        # copy of each field, even for aliases of the same table.
                        cols = list(result.columns.values())
                        for i, col in enumerate(cols):
                            assert col.flags.writeable
                            assert type(col.base) is np.ndarray and col.base.flags.owndata
                            assert col.info.parent_table is result
                            for t in inputs:
                                for old in t.columns.values():
                                    assert not np.shares_memory(old, col)
                            for prev in cols[:i]:
                                assert not np.shares_memory(prev, col)
                        answer.append(pickle.dumps(result, protocol=5))
                    if mutate:
                        for key in result.colnames:
                            col = result[key]
                            col[0] = col[-1]
                            col.meta.setdefault("visits", []).append(7)
                        result.rename_column(result.colnames[0], "changed")
                        result.meta["new"] = "observed"
                        result.remove_row(1)
                        answer.append(snapshot(result))
        if active and READY:
            assert calls[FAST] == int(native), calls
            assert calls[DELEGATED] == int(not native), calls
        else:
            assert not calls[FAST]
        return (
            answer,
            [snapshot(t) for t in inputs],
            [(w.category, str(w.message)) for w in caught],
        )

    reference = run(False)
    assert run(True) == reference
    return reference


def simple(cls=Table, n=7):
    return [
        cls({"id": np.arange(n), "ra": np.linspace(0, 360, n)}),
        cls({"id": np.arange(n), "dec": np.linspace(-90, 90, n)}),
    ]


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("join_type", ["inner", "outer", "exact"])
@pytest.mark.parametrize("method", [hstack, rt.table.hstack, deep])
def test_equal_lengths_and_ownership(cls, join_type, method):
    assert deep is rt.table.hstack and deep is not hstack
    assert inspect.signature(method) == inspect.signature(hstack)
    assert deep.__wrapped__ is hstack
    assert pickle.loads(pickle.dumps(method)) is method
    compare(
        lambda: simple(cls),
        join_type=join_type,
        table_names=("α", "β"),
        method=method,
        mutate=True,
    )


@pytest.mark.parametrize("code", list("?bBhHiIlLqQefdFD"))
@pytest.mark.parametrize("endian", ["<", ">"])
@pytest.mark.parametrize("stride", [None, 55, 449])
def test_raw_bits_unaligned_endian_and_readonly(code, endian, stride):
    def make():
        dtype = np.dtype(endian + code)
        n = 129
        step = stride or dtype.itemsize
        raw = np.random.default_rng(362).integers(0, 256, size=step * n + 1, dtype=np.uint8)
        # No float conversion. Includes arbitrary NaN payloads and bool bytes.
        values = np.ndarray(n, dtype, raw, offset=1, strides=(step,))
        values.flags.writeable = False
        left = Table({"x": values}, copy=False)
        right = Table({"y": values}, copy=False)
        assert left["x"].strides == (step,)
        assert not left["x"].flags.writeable
        return [left, right]

    compare(make)


@pytest.mark.parametrize("n", [2, 3, 63, 64, 65, 127, 128, 129, 4097])
@pytest.mark.parametrize("cells", [1, 2, 3, 4, 5, 32])
def test_fixed_length_vectors_with_padding(n, cells):
    def make():
        source = np.arange(n * (cells + 1), dtype=">f8").reshape(n, -1)
        source[0, 0] = -0.0
        source[-1, 0] = np.nan
        left = Table({"x": source[:, :cells]}, copy=False)
        right = Table({"x": source[:, 1:]}, copy=False)
        return [left, right]

    compare(make, join_type="exact", mutate=True)


@pytest.mark.parametrize("meta_conflicts", ["silent", "warn", "error", "nonsense"])
@pytest.mark.parametrize("cls", CLASSES)
def test_metadata_links_warnings_and_failures(cls, meta_conflicts):
    def make():
        tables = simple(cls)
        for k, table in enumerate(tables):
            table.meta.update(origin=f"exposure {k}", nested={"key": [k]})
            col = table["id"]
            shared = [k]
            col.meta.update(visits=shared, other=shared)
            col.description = "detector row"
            col.format = "03d"
            if not issubclass(cls, QTable):
                col.unit = u.pix
        return tables

    answer, _, caught = compare(make, metadata_conflicts=meta_conflicts, mutate=True)
    if meta_conflicts == "warn":
        assert caught
    if meta_conflicts == "error":
        assert issubclass(answer[0], Exception)


def test_repeated_tables_and_renamed_columns():
    def make():
        a, b = simple()
        len(a)
        a.rename_column("id", "source")
        b["dec"].unit = u.deg
        return [a, b, a, b]

    compare(make, table_names=("first", "second", "third", "fourth"), mutate=True)


@settings(max_examples=80, deadline=None)
@given(
    st.lists(
        st.lists(
            st.sampled_from(["x", "x_1", "x_2", "_", " ", "{x}", "β", "α", "⛅", "z\x00"]),
            min_size=1,
            max_size=5,
            unique=True,
        ),
        min_size=2,
        max_size=6,
    )
)
def test_names_against_reference(groups):
    def make():
        return [Table({k: [1, 2, 3] for k in keys}) for keys in groups]

    tables = make()
    labels = [str(i + 1) for i in range(len(groups))]
    names = _native.hstack_names(groups, labels)
    try:
        mapping = operations.get_col_name_map(tables, [], table_names=labels)
    except operations.TableMergeError:
        assert names is None
    else:
        flat = [k for ks in groups for k in ks]
        assert [v or k for v, k in zip(names, flat, strict=True)] == list(mapping)
    compare(make, native=names is not None)


@pytest.mark.parametrize("dtype", ["S1", "S3", "S8", "S17", "S256", "<U1", ">U1", "<U6", ">U64"])
def test_fixed_text_with_embedded_nuls_and_invalid_bytes(dtype):
    def make():
        n = 65
        values = np.zeros(n, dtype)
        values[::2] = "xy\0a"
        values[1::2] = "q"
        if values.dtype.kind == "S":
            values.view("u1")[0] = 255
        else:
            values[0] = "λ"
        source = np.zeros(n, dtype=[("pad", "u1"), ("id", dtype), ("sky", "i2")])
        source["id"] = values
        left = Table({"text": source["id"]}, copy=False)
        return [left, Table({"text": values.copy()})]

    compare(make)


@pytest.mark.parametrize("join_type", ["outer", "inner", "exact"])
@pytest.mark.parametrize("a,b", [(0, 0), (0, 1), (0, 7), (1, 1), (1, 5), (7, 3)])
def test_no_synthetic_rows_and_exact_mismatch(a, b, join_type):
    compare(lambda: [simple(n=a)[0], simple(n=b)[1]], native=False, join_type=join_type)


@pytest.mark.parametrize(
    "options",
    [
        {"uniq_col_name": "{table_name}-{col_name}"},
        {"uniq_col_name": None},
        {"uniq_col_name": "{missing}"},
        {"uniq_col_name": "{col_name}"},
        {"table_names": ["a"]},
        {"table_names": []},
        {"table_names": ["a", "a"]},
        {"table_names": ("α", "α")},
        {"table_names": [1, 2]},
        {"table_names": "ab"},
        {"table_names": ["a" * 257, "b"]},
        {"table_names": ["α" * 129, "b"]},
        {"table_names": ["\ud800", "b"]},
    ],
)
def test_naming_fallback(options):
    compare(simple, native=False, **options)


@pytest.mark.parametrize("labels", [None, ["1", "2"]])
def test_duplicate_output_precedes_length_check(labels):
    def make():
        return [Table({"x": [2, 1], "x_1": [3, 4]}), Table({"x": [3, 5, 1]})]

    error, inputs, _ = compare(make, native=False, table_names=labels, join_type="exact")
    assert error[0] is operations.TableMergeError and "duplicates" in error[1]
    assert all("_first_colname" not in state[1][0] for state in inputs)


@pytest.mark.parametrize(
    "kind",
    [
        "time",
        "quantity",
        "mixed",
        "mask",
        "index",
        "subclass",
        "custom_col",
        "column_attr",
        "uncached_unit",
        "dtype_meta",
        "object",
        "struct",
        "reverse",
        "cube",
        "wide",
        "noncontiguous",
        "broadcast",
        "stride",
        "long",
        "unicode",
        "surrogate",
    ],
)
def test_unsupported_tables(kind):
    class Foreign(Table):
        pass

    class Custom(Column):
        pass

    def make():
        a, b = simple(n=5)
        if kind == "time":
            a["t"] = Time(np.arange(5), format="mjd")
        elif kind == "quantity":
            return [QTable([np.arange(5) * u.m], names=["x"]), QTable(b)]
        elif kind == "mixed":
            b = QTable(b)
        elif kind == "mask":
            a["flag"] = MaskedColumn(np.arange(5), mask=[1, 0, 0, 1, 0])
        elif kind == "index":
            a.add_index("id")
        elif kind == "subclass":
            a = Foreign(a)
        elif kind == "custom_col":
            a["marker"] = Custom(np.arange(5))
        elif kind == "column_attr":
            a["ra"].unexpected = "value"
        elif kind == "uncached_unit":
            a["ra"].unit = u.km / u.s
            del vars(a["ra"].unit)["_physical_type_id"]
        elif kind == "dtype_meta":
            a = Table({"x": np.arange(5, dtype=np.dtype("i4", metadata={"a": 2}))})
        elif kind == "object":
            a["column"] = np.array([1] * 5, dtype=object)
        elif kind == "struct":
            a["vector"] = np.zeros(5, dtype=[("field", ">i4")])
        elif kind == "reverse":
            a = a[::-1]
        elif kind == "cube":
            a["samples"] = np.ones((5, 2, 1))
        elif kind == "wide":
            a["samples"] = np.ones((5, 33))
        elif kind == "noncontiguous":
            a = Table({"a": np.ones((5, 6))[:, ::2]}, copy=False)
        elif kind == "broadcast":
            a = Table({"a": np.broadcast_to(27, (5,))}, copy=False)
        elif kind == "stride":
            a = Table({"a": np.zeros((5, 65537), "u1")[:, 0]}, copy=False)
        elif kind == "long":
            a.rename_column("id", "a" * 257)
        elif kind == "unicode":
            a.rename_column("id", "α" * 129)
        elif kind == "surrogate":
            a.rename_column("id", "\ud800")
        return [a, b]

    compare(make, native=False)


@pytest.mark.parametrize(
    "key,limit",
    [
        ("_MAX_ROWS", 7),
        ("_MAX_BYTES", 224),
        ("_MAX_FIELDS", 4),
        ("_MAX_TABLES", 2),
        ("_MAX_WIDTH", 8),
        ("_MAX_STRIDE", 8),
    ],
)
def test_closed_limits(monkeypatch, key, limit):
    monkeypatch.setattr(impl, key, limit)
    compare(simple)
    monkeypatch.setattr(impl, key, limit - 1)
    compare(simple, native=False)


def test_table_names_capacity_and_duplicates():
    names = _native.hstack_names
    assert names([["a"], ["a"], ["a"]], ["", "b", "c"]) == ["a_", "a_b", "a_c"]
    assert names([["a", "a"], ["b"]], ["1", "2"]) is None
    assert names([["a"], ["b"]], ["1"]) is None
    assert names([[""], ["b"]], ["1", "2"]) is None
    assert names([["a"], []], ["1", "2"]) is None
    assert names([["α" * 128], ["b"]], ["1", "2"]) == [None, None]
    assert names([["α" * 129], ["b"]], ["1", "2"]) is None
    assert names([["a"], ["b"]], ["1" * 257, "2"]) is None
    assert names([["x"] for _ in range(513)], list(map(str, range(513)))) is None
    groups = [[f"x{i}" for i in range(8)] for _ in range(512)]
    labels = list(map(str, range(512)))
    assert names(groups, labels) == [f"x{i}_{j}" for j in range(512) for i in range(8)]
    groups[-1].append("z")
    assert names(groups, labels) is None


def test_metadata_callback_order_on_delegation():
    def run(active):
        a, b = simple()
        events = []

        class Hook:
            def __deepcopy__(self, memo):
                events.append((tuple(vars(a)), tuple(vars(b))))
                return self

        a["ra"].meta["callback"] = Hook()
        with rt.capture_dispatch() as calls, rt.accelerate_hstack() if active else nullcontext():
            out = hstack([a, b])
            assert "callback" in out["ra"].meta
        assert not calls[FAST]
        return events

    assert (events := run(False)) and run(True) == events


def test_label_error_keeps_original_exception_and_callback():
    def run(active):
        a, b = simple()
        events = []

        class Label:
            def __format__(self, spec):
                events.append(tuple(vars(a)))
                raise RuntimeError("label formatting failed")

        with (
            rt.capture_dispatch() as calls,
            rt.accelerate_hstack() if active else nullcontext(),
            pytest.raises(RuntimeError, match="label formatting failed"),
        ):
            hstack([a, b], table_names=[Label(), "two"])
        assert not calls[FAST]
        assert "_first_colname" not in vars(a)
        return events

    assert (events := run(False)) and run(True) == events


@pytest.mark.parametrize("obj", [[], (), [1, 2], None, "invalid", 42])
def test_malformed_public_call_unchanged(obj):
    def run(scope):
        with scope():
            try:
                out = hstack(obj)
            except Exception as exc:
                return type(exc), str(exc)
            return snapshot(out)

    assert run(nullcontext) == run(rt.accelerate_hstack)


@pytest.mark.parametrize("typ", CLASSES)
def test_short_circuits_and_invalid_signatures(typ):
    a, b = simple(typ)
    original = operations._hstack
    with rt.accelerate_hstack(), rt.capture_dispatch() as calls:
        assert hstack([a]) is a
        assert hstack(a) is a
        with pytest.raises(TypeError, match="accidentally"):
            hstack(a, b)
        with pytest.raises(ValueError, match="join_type"):
            hstack([a, b], join_type="wrong")
        with pytest.raises(TypeError):
            hstack([a, b], magical=True)
        assert not calls
    assert operations._hstack is original


@pytest.mark.skipif(not READY, reason="native hstack scope on the pinned interpreter")
def test_context_ownership_restores_and_stale_aliases_cannot_reenter(monkeypatch):
    original = operations._hstack
    tables = simple()
    with pytest.raises(ValueError, match="no values"), rt.accelerate_hstack():
        hstack([])
    assert operations._hstack is original
    with rt.capture_dispatch() as calls, rt.accelerate_hstack():
        installed = operations._hstack
        assert installed is not original
        with rt.accelerate_hstack():
            assert operations._hstack is installed
            hstack(tables)
        with rt.use_backend("astropy"):
            assert operations._hstack is installed
            hstack(tables)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(copy_context().run, hstack, tables).result()
        other = Context()

        def call():
            with rt.capture_dispatch() as outside:
                hstack(tables)
            return outside

        assert other.run(call) == {DELEGATED: 1}
        installed(tables, "inner", PATTERN, None)  # private caller
        with monkeypatch.context() as mp:
            mp.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
            hstack(tables)
        hstack(tables)
    assert calls == {FAST: 2, DELEGATED: 4}
    assert operations._hstack is original
    with rt.capture_dispatch() as calls, rt.accelerate_hstack():
        installed(tables, "outer", PATTERN, None)
        hstack(tables)
    assert calls == {FAST: 1, DELEGATED: 1}
    with monkeypatch.context() as mp:
        mp.setattr(operations, "_hstack", original)
        sentinel = object()
        with rt.accelerate_hstack():
            operations._hstack = sentinel
        assert operations._hstack is sentinel
    assert operations._hstack is original


def test_disabled_and_foreign_context(monkeypatch):
    tables = simple()
    original = operations._hstack

    def call():
        with rt.capture_dispatch() as calls, rt.accelerate_hstack():
            assert operations._hstack is original
            result = deep(tables)
        assert not calls
        return snapshot(result)

    expected = snapshot(hstack(tables))
    with ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(call).result() == expected
    with rt.use_backend("astropy"):
        assert call() == expected
    with monkeypatch.context() as mp:
        mp.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        assert call() == expected
    with monkeypatch.context() as mp:
        mp.setattr(sys, "byteorder", "big")
        assert call() == expected
    with monkeypatch.context() as mp:
        mp.setattr(impl.astropy, "__version__", "7.2.3")
        assert call() == expected


def test_registry_and_modified_bindings_fall_back(monkeypatch):
    tables = simple()
    for parent, attr in (
        (operations, "get_col_name_map"),
        (operations, "_get_out_class"),
        (Column, "__getitem__"),
        (Table, "add_column"),
        (_native, "hstack_names"),
        (_native, "hstack_fields"),
    ):
        with monkeypatch.context() as mp, rt.accelerate_hstack(), rt.capture_dispatch() as calls:
            original = getattr(parent, attr)
            mp.setattr(parent, attr, lambda *args, **kw: original(*args, **kw))
            output = hstack(tables)
            assert output.colnames == ["id_1", "ra", "id_2", "dec"]
            assert not calls[FAST]
    events = []

    def hook(c):
        events.append(c.name)
        raise ValueError("registered column override")

    monkeypatch.setitem(registry._handlers, "astropy.table.column.Column", hook)
    with rt.accelerate_hstack(), rt.capture_dispatch() as calls:
        with pytest.raises(ValueError, match="registered column override"):
            hstack(tables)
        assert not calls[FAST] and events == ["id"]


def test_replaced_helper_and_composed_table_scopes(monkeypatch):
    a, b = simple()
    original = operations._hstack
    seen = []

    def proxy(*args, **kw):
        seen.append("called")
        return original(*args, **kw)

    with monkeypatch.context() as mp:
        mp.setattr(operations, "_hstack", proxy)
        with rt.accelerate_hstack(), rt.capture_dispatch() as calls:
            hstack([a, b])
        assert seen == ["called"] and not calls and operations._hstack is proxy
    with (
        rt.accelerate_hstack(),
        rt.accelerate_vstack(),
        rt.accelerate_table_rows(),
        rt.accelerate_metadata_copies(),
        rt.capture_dispatch() as calls,
    ):
        result = hstack([a, b])
        assert calls[FAST] == int(READY)
        assert len(result) == 7
    assert operations._hstack is original


@pytest.mark.parametrize("gather", [_native.hstack_fields, _native.record_fields])
@pytest.mark.parametrize("w", [1, 2, 3, 4, 5, 8, 16, 17, 255, 256])
@pytest.mark.parametrize("n", [2, 63, 64, 65, 129])
def test_native_gather_respects_padding_and_repeated_reads(n, w, gather):
    raw = np.arange(n * (w + 7), dtype=np.uint8).reshape(n, -1)
    src = raw[:, 3 : 3 + w]
    src.flags.writeable = False
    before = raw.copy()
    dense = src.copy(order="C")
    destination = np.full(n * w + 2, 71, dtype=np.uint8)
    other = [np.empty(n * w, dtype=np.uint8) for _ in range(2)]
    targets = [destination[1:-1], *other]
    assert gather([src, dense, src], targets) is None
    assert destination[0] == destination[-1] == 71
    assert all(x.tobytes() == src.tobytes() for x in targets)
    np.testing.assert_array_equal(raw, before)


@pytest.mark.parametrize(
    "kind",
    [
        "rows",
        "missing",
        "negative",
        "inner",
        "overlap",
        "output_overlap",
        "readonly",
        "short",
        "width",
        "stride",
        "no_columns",
        "output_stride",
        "scalar",
        "dtype",
        "shared_tail",
        "single",
        "broadcast",
        "zero",
        "large",
    ],
)
@pytest.mark.parametrize(
    "gather,max_width", [(_native.hstack_fields, 256), (_native.record_fields, 512)]
)
def test_malformed_native_call_never_writes_an_earlier_target(kind, gather, max_width):
    raw = np.arange(64, dtype="u1").reshape(8, 8)
    src = [raw, raw.copy()]
    dst = [np.full(64, 99, dtype="u1"), np.full(64, 11, dtype="u1")]
    if kind == "rows":
        src[-1] = raw[:7]
    elif kind == "missing":
        src.pop()
    elif kind == "negative":
        src[-1] = raw[::-1, :]
    elif kind == "inner":
        src[-1] = raw.T
    elif kind == "overlap":
        dst[-1] = raw.reshape(-1)
    elif kind == "output_overlap":
        dst[-1] = dst[0]
    elif kind == "readonly":
        dst[-1].flags.writeable = False
    elif kind == "short":
        dst[-1] = dst[-1][:63]
    elif kind == "width":
        src[-1] = np.zeros((8, max_width + 1), dtype="u1")
        dst[-1] = np.empty(8 * (max_width + 1), dtype="u1")
    elif kind == "stride":
        src[-1] = np.zeros((8, 65537), dtype="u1")[:, :8]
    elif kind == "no_columns":
        src, dst = [], []
    elif kind == "output_stride":
        dst[-1] = np.zeros(128, dtype="u1")[::2]
    elif kind == "scalar":
        src[-1] = 12
    elif kind == "dtype":
        src[-1] = raw.astype("u2")
    elif kind == "shared_tail":
        buffer = np.full(96, 42, dtype="u1")
        dst = [buffer[:64], buffer[32:]]
    elif kind == "single":
        src = [r[:1] for r in src]
        dst = [d[:8] for d in dst]
    elif kind == "broadcast":
        src[-1] = np.broadcast_to(raw[0], (8, 8))
    elif kind == "zero":
        src[-1] = raw[:, :0]
        dst[-1] = dst[-1][:0]
    elif kind == "large":
        src = [raw] * 4097
        dst = [dst[0]] * 4097
    before = [d.tobytes() for d in dst]
    with pytest.raises((TypeError, ValueError)):
        gather(src, dst)
    assert [d.tobytes() for d in dst] == before


@pytest.mark.parametrize(
    "unit",
    [
        u.m,
        u.km,
        u.mas,
        u.arcsec,
        u.mag,
        u.dimensionless_unscaled,
        u.mas / u.yr,
        u.Unit("1/nanomaggy^2", parse_strict="silent"),
        u.def_unit("horizontal_test_pixel"),
    ],
)
def test_column_unit_identity_and_state(unit):
    a, b = simple()
    a["ra"].unit = unit
    before = tuple(vars(unit))
    with rt.accelerate_hstack(), rt.capture_dispatch() as calls:
        out = hstack([a, b])
    assert calls[FAST] == int(READY)
    assert out["ra"].unit is unit
    assert tuple(vars(unit)) == before


def test_cold_unit_cache_propagates_through_fallback():
    a, b = simple()
    unit = u.Unit("temporary_horizontal_flux", parse_strict="silent")
    a["ra"].unit = unit
    del vars(unit)["_physical_type_id"]
    with rt.accelerate_hstack(), rt.capture_dispatch() as calls:
        delegated = hstack([a, b])
    assert not calls[FAST]
    assert delegated["ra"].unit is unit and "_physical_type_id" in vars(unit)


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("stride", [1, 2, 7])
def test_lazy_meta_after_slicing(cls, stride):
    def make():
        tabs = [t[1::stride] for t in simple(cls, 33)]
        assert all("_meta" not in vars(c) for t in tabs for c in t.columns.values())
        return tabs

    compare(make, mutate=True)
    a, b = make()
    with rt.accelerate_hstack(), pytest.raises(operations.TableMergeError, match="duplicates"):
        hstack([a, b], table_names=["1", "1"])
    assert all("_meta" not in vars(c) for t in (a, b) for c in t.columns.values())
    assert all("_first_colname" not in vars(t) for t in (a, b))

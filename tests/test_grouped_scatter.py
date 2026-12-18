"""Stock Astropy comparison for grouped scatter with missing observations."""

import pickle
import warnings
from contextlib import nullcontext

import astropy
import numpy as np
import pytest
from astropy.table import Column, MaskedColumn, QTable, Table
from astropy.table.groups import ColumnGroups, TableGroups
from test_grouped_missing import fixture
from test_table_scope_group import array_state, input_state, table_state

import rastropy as rt
from rastropy import _native
from rastropy.table import grouped

SUPPORTED = (
    np.__version__ == "2.5.5"
    and np.getbufsize() == 8192
    and _native.short_stack_fp_supported()
    and astropy.__version__ == "7.2.4"
)
CALLS = (np.nanstd, np.nanvar)
EXTREMA = (np.nanmin, np.nanmax)
LENGTHS = (1, 2, 3, 7, 8, 9, 15, 16, 31, 64, 127, 128, 129, 255, 256, 257, 4095, 4096)


def column_state(x):
    return (
        type(x),
        array_state(x),
        x.info.name,
        x.info.description,
        str(x.info.unit),
        x.info.format,
        x.info.meta,
        array_state(x.mask) if hasattr(x, "mask") else None,
    )


def observe(build, fn, scope, *, direct=False, policy="always"):
    table = build()
    before = input_state(table)
    bindings = Table.group_by, TableGroups.aggregate, ColumnGroups.aggregate
    with (
        rt.capture_dispatch() as calls,
        warnings.catch_warnings(record=True) as seen,
        rt.accelerate_tables(columns=direct, aggregate=not direct) if scope else nullcontext(),
    ):
        warnings.simplefilter(policy)
        try:
            target = table["x"] if direct else table
            out = target.groups.aggregate(func=fn)
        except Exception as error:
            result = type(error), error.args, type(error.__cause__), str(error.__cause__)
        else:
            result = column_state(out) if direct else table_state(out)
            if direct or "x" in out.colnames:
                x = out if direct else out["x"]
                assert not np.shares_memory(table["x"], x)
            result = result, pickle.dumps(out, protocol=5)
    assert bindings == (Table.group_by, TableGroups.aggregate, ColumnGroups.aggregate)
    return (
        before,
        input_state(table),
        table_state(table, grouped=True),
        result,
        [(w.category, str(w.message)) for w in seen],
    ), calls


def compare(build, fn, native=True, **kwargs):
    expected, _ = observe(build, fn, False, **kwargs)
    actual, log = observe(build, fn, True, **kwargs)
    assert actual == expected
    op = "column" if kwargs.get("direct") else "table"
    assert log[f"{op}.groups.aggregate", "rust", fn.__name__] == int(native and SUPPORTED), log


@pytest.mark.parametrize("fn", CALLS + EXTREMA)
@pytest.mark.parametrize("dtype", ("f4", "f8", ">f4", ">f8"))
@pytest.mark.parametrize("cls", (Table, QTable))
@pytest.mark.parametrize("direct", [False, True])
def test_bytes_and_exposed_state(fn, dtype, cls, direct):
    compare(lambda: fixture(dtype, cls, "nan", sizes=LENGTHS), fn, direct=direct)


def make(case, dtype="f4"):
    n = 127 if case == "small" else 128
    width = 4097 if case == "long" else 9
    a = np.tile(np.array([-0.0, np.nan, 0.0, 0.5, 3.0, -1.0, np.nan, 2.0, 5.0], dtype), n)
    if width > 9:
        a = np.resize(a, width * n)
    if case in ("empty", "many"):
        a[-width:] = np.nan
        if case == "many":
            a[width : width * 2] = np.nan
    elif case == "snan":
        a.view("u4")[-1] = 0x7F800037
    elif case == "payload":
        a.view("u4")[-1] = 0xFFCA1234
    elif case == "inf":
        a[-1] = np.inf
    elif case == "overflow":
        a[-1] = 1e29
    elif case == "tiny":
        a[-width:] = 0
        a[-1] = 1e-24
    elif case == "constant":
        a[:] = 0.1
    elif case == "masked":
        a = MaskedColumn(a, mask=np.arange(a.size) % 5 == 3)
    elif case == "int":
        a = np.arange(a.size, dtype="i8")
    return Table({"k": np.repeat(np.arange(n), width), "x": a}).group_by("k")


@pytest.mark.parametrize("fn", CALLS)
@pytest.mark.parametrize("direct", [False, True])
@pytest.mark.parametrize(
    "case",
    [
        "payload",
        "constant",
        "small",
        "long",
        "masked",
        "int",
        "inf",
        "snan",
        "tiny",
        "overflow",
        "empty",
        "many",
    ],
)
def test_boundaries_and_whole_column_fallback(fn, direct, case):
    compare(lambda: make(case), fn, native=case in ("payload", "constant"), direct=direct)


@pytest.mark.parametrize("fn", CALLS + EXTREMA)
@pytest.mark.parametrize("direct", [False, True])
def test_warning_as_error_and_errstate(fn, direct):
    compare(lambda: make("many"), fn, False, direct=direct, policy="error")
    with np.errstate(invalid="raise"):
        compare(lambda: make("inf"), fn, False, direct=direct)
    with rt.use_backend("astropy"):
        compare(lambda: make("constant"), fn, False, direct=direct)


@pytest.mark.parametrize("fn", CALLS)
@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_batches_never_split_a_source_or_return_partial_results(fn, dtype):
    x = np.resize(np.array([1.25, -3, np.nan, -0.0, 12, 0, -0.25], dtype), 225)
    edges = np.r_[0, np.resize([5, 6, 7, 8, 9, 10], 30).cumsum()].astype(np.intp)
    expected = np.array([fn(x[i:j]) for i, j in zip(edges[:-1], edges[1:], strict=True)])
    for limit in (10, 13, 24, 100):
        out = grouped._masked_batches(x, edges, None, fn.__name__, limit, 3)
        if _native.short_stack_fp_supported():
            assert out.dtype == expected.dtype and out.tobytes() == expected.tobytes()
        else:
            assert out is None
    x[edges[-2] :] = np.nan
    assert grouped._masked_batches(x, edges, None, fn.__name__, 10, 3) is None


@pytest.mark.parametrize("fn", CALLS + EXTREMA)
def test_saved_aliases_local_classes_and_strided_column(fn):
    from rastropy.table import Table as Local

    a = make("payload")
    if fn in EXTREMA:
        # Mixed zero signs in the original fixture force the separate tie fallback.
        a["x"][a["x"] == 0] = 0.0
    b = Local(a).group_by("k")
    expected = a.groups.aggregate(fn)
    with rt.capture_dispatch() as log:
        actual = b.groups.aggregate(fn)
    assert type(actual) is Local and actual["x"].tobytes() == expected["x"].tobytes()
    assert log["table.groups.aggregate", "rust", fn.__name__] == int(SUPPORTED)
    raw = np.arange(128 * 18.0)[::2]
    raw[1::5] = np.nan
    ids = np.repeat(np.arange(128), 9)
    cols = [Column(raw, copy=False, name="x").group_by(ids) for _ in range(2)]
    first = cols[0].groups.aggregate(fn)
    with rt.accelerate_tables(columns=True):
        second = cols[1].groups.aggregate(fn)
    assert column_state(second) == column_state(first)


@pytest.mark.parametrize("fn", CALLS + EXTREMA)
@pytest.mark.parametrize("repeat", [False, True])
def test_packed_order_scatter_and_repeated_source_fallback(fn, repeat):
    from rastropy.table.lightcurve import LightCurves

    ids = np.arange(128, dtype=np.int64)[::-1]
    if repeat:
        ids[1] = ids[0]
    counts = np.resize(np.array([7, 8, 9, 127, 128, 129], dtype=np.int64), len(ids))
    a = np.random.default_rng(12).normal(17.5, 0.25, counts.sum()).astype("f4")
    a[::4] = np.nan
    curves = LightCurves(ids, counts, a, len(a), int(np.isfinite(a).sum()))
    attrs = dict(unit="mag", description="ZTF", format=".6f", meta={"origin": ["DR24"]})
    expected = curves.to_table(**attrs).group_by("objectid").groups.aggregate(fn)
    with rt.capture_dispatch() as log:
        result = curves.aggregate(fn, **attrs)
    assert table_state(result) == table_state(expected)
    assert not np.shares_memory(a, result["mag"])
    assert log["table.lightcurves.aggregate", "rust", fn.__name__] == int(SUPPORTED and not repeat)


@pytest.mark.parametrize("fn", CALLS + EXTREMA)
def test_real_strides_on_an_existing_partition(fn):
    # group_by returns compact storage. Rebind the validated partition to a
    # strided column to check conversion to native contiguous storage.
    from astropy.table.groups import ColumnGroups

    def build():
        col = Column(np.arange(128 * 18.0)[1::2], name="x", copy=False)
        col[::4] = np.nan
        assert not col.flags.c_contiguous
        return ColumnGroups(col, indices=np.arange(0, len(col) + 1, 9))

    reference = build().aggregate(fn)
    with rt.capture_dispatch() as log, rt.accelerate_tables(columns=True):
        actual = build().aggregate(fn)
    assert column_state(actual) == column_state(reference)
    assert log["column.groups.aggregate", "rust", fn.__name__] == int(SUPPORTED)


@pytest.mark.parametrize("fn", CALLS + EXTREMA)
def test_user_reduceat_is_called_instead_of_native_reduction(monkeypatch, fn):
    def reduction(values, starts):
        return np.full(len(starts), 42.0)

    monkeypatch.setattr(fn, "reduceat", reduction, raising=False)
    for direct in (False, True):
        compare(lambda: make("constant"), fn, native=False, direct=direct)


@pytest.mark.parametrize("fn", EXTREMA)
@pytest.mark.parametrize("direct", [False, True])
@pytest.mark.parametrize(
    "case",
    ["payload", "constant", "small", "long", "masked", "int", "inf", "snan", "empty", "many"],
)
def test_nan_extrema_fallback(fn, direct, case):
    def build():
        table = make(case)
        if case in ("payload", "empty", "many", "inf", "snan"):
            # Leave only one sign of zero. Keep any all-missing groups unchanged.
            x = table["x"]
            x[x == 0] = 0.0
        return table

    compare(build, fn, native=case in ("payload", "constant"), direct=direct)


@pytest.mark.parametrize("fn", EXTREMA)
@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("direct", [False, True])
def test_nan_extrema_tie_and_sign(fn, dtype, direct):
    def build(last):
        values = np.resize(np.array([-0.0, np.nan, -0.0], dtype), 128 * 3)
        values[-1] = last
        return Table({"k": np.repeat(np.arange(128), 3), "x": values}).group_by("k")

    compare(lambda: build(-0.0), fn, direct=direct)
    compare(lambda: build(0.0), fn, False, direct=direct)


@pytest.mark.parametrize("fn", EXTREMA)
@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_nan_extrema_batches(fn, dtype):
    x = np.resize(np.array([1, 2, np.nan, -1, 5, 0, 7, 3, 1], dtype), 270)
    edges = np.arange(0, 271, 9, dtype=np.intp)
    expected = fn(x.reshape(-1, 9), axis=1)
    for limit in (9, 10, 26, 36):
        out = grouped._masked_batches(x, edges, None, fn.__name__, limit, 3)
        if _native.short_stack_fp_supported():
            assert out.dtype == expected.dtype and out.tobytes() == expected.tobytes()
        else:
            assert out is None
    x[-9:] = np.nan
    assert grouped._masked_batches(x, edges, None, fn.__name__, 10, 3) is None

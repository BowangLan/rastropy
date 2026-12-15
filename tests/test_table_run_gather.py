"""Differentials for compact stable integer grouping and direct unique selection."""

import pickle
import sys
from contextlib import contextmanager, nullcontext

import astropy
import numpy as np
import pytest
from astropy import table as at
from astropy.table import Column, MaskedColumn
from astropy.table.groups import TableGroups
from hypothesis import given, settings
from hypothesis import strategies as st
from test_table_scope_group import array_state, input_state, table_state

import rastropy
from rastropy import _native
from rastropy import table as rt

PINNED = astropy.__version__ == "7.2.4" and np.__version__ == "2.5.5"


@contextmanager
def calls():
    counts = dict.fromkeys(
        (
            "table_group_runs",
            "table_gather_runs",
            "table_group_indices",
            "table_group_indices_multi",
        ),
        0,
    )
    funcs = {getattr(_native, k): k for k in counts}
    previous = sys.getprofile()

    def profile(frame, event, arg):
        if event == "c_call" and arg in funcs:
            counts[funcs[arg]] += 1

    sys.setprofile(profile)
    try:
        yield counts
    finally:
        sys.setprofile(previous)


def plan(x):
    return _native.table_group_runs(
        x.view(np.uint8), x.itemsize, x.dtype.kind == "i", x.dtype.str[0] == ">"
    )


def expanded(s, offsets, groups):
    assert s.dtype == offsets.dtype == groups.dtype == np.intp
    assert len(s) + 1 == len(offsets)
    assert groups[0] == offsets[0] == 0 and groups[-1] == len(s)
    assert np.all(np.diff(offsets) > 0) and np.all(np.diff(groups) > 0)
    order = np.concatenate(
        [np.arange(start, start + n) for start, n in zip(s, np.diff(offsets), strict=True)]
    )
    return order, offsets[groups]


@given(
    st.lists(st.tuples(st.integers(-7, 7), st.integers(16, 240)), min_size=16, max_size=72),
    st.sampled_from(["i1", "u1", ">i2", "<u2", ">i4", "<u4", ">u8", "<i8"]),
)
@settings(max_examples=60, deadline=None)
def test_random_clusters(rows, dtype):
    x = np.repeat(np.array([v for v, _ in rows]).astype(dtype), [n for _, n in rows])
    x.flags.writeable = False
    src, offsets, groups = plan(x)
    order, edges = expanded(src, offsets, groups)
    oracle = np.array(sorted(range(len(x)), key=lambda i: int(x[i])), np.intp)
    assert np.array_equal(oracle, order)
    assert np.array_equal(np.flatnonzero(np.r_[True, x[oracle[:-1]] != x[oracle[1:]], True]), edges)
    # Odd row widths exercise the byte-wise copy independently of the key.
    y = np.arange(7 * len(x), dtype=np.uint8).reshape(-1, 7)
    y.flags.writeable = False
    out = np.zeros_like(y)
    _native.table_gather_runs(y.ravel(), src, offsets, out.ravel())
    assert out.tobytes() == y[oracle].tobytes()


def catalog(cls=at.Table, dtype="i8", size=8192):
    bounds = np.iinfo(dtype)
    # Include separated equal groups, a unique singleton and a pair formed
    # from two nonadjacent singletons.
    keys = np.array([bounds.max, 4, 2, 4, bounds.min, 7, 3, 2, 5], dtype=dtype)
    n = [2000, 510, 1, 540, 100, 1, 901, 1, size - 4054]
    x = np.repeat(keys, n)
    y = np.arange(size, dtype=">f4")
    y[[1, 321, 1234]] = np.array([-0.0, np.nan, np.inf], dtype=">f4")
    y.view(">u4")[777] = 0x7FC01234
    col = Column(
        y, name="mag", description="ZTF magnitude", format=".5g", meta={"source": ["calibrated"]}
    )
    if cls in (at.Table, rt.Table):
        col.unit = "mag"
    t = cls(
        [
            col,
            Column(x, name="id"),
            Column(np.arange(size, dtype=">u8"), name="sequence"),
            Column(np.arange(6 * size, dtype="<f8").reshape(-1, 2, 3), name="tensor"),
        ],
        meta={"survey": {"bands": [1, 2]}},
    )
    for c in t.columns.values():
        c.flags.writeable = False
    vars(t).pop("_first_colname", None)
    return t


def check_output(source, result, grouped):
    # Capture lazy state before observers materialize it.
    before = input_state(result), input_state(source)
    binary = pickle.dumps(result, protocol=5)
    each = table_state(result, grouped=grouped)
    if grouped:
        assert result.groups.parent_table is result
        assert not np.shares_memory(result["id"], result.groups.keys["id"])
        assert result.groups.indices.base.shape == (len(result.groups.indices), 1)
    for c in result.columns.values():
        assert c.flags.writeable and c.info.parent_table is result
        assert not np.shares_memory(c, source[c.name])
    result.meta["survey"]["bands"].append(3)
    result["mag"].meta["source"].append("changed")
    if len(result):
        result["tensor"][0] = 0.5
        result["id"][0] = 1
    return before, binary, each, table_state(source), table_state(result, grouped=grouped)


@pytest.mark.parametrize("cls", [at.Table, at.QTable, rt.Table, rt.QTable])
@pytest.mark.parametrize(
    "dtype", ["i1", "u1", ">i2", "<u2", "<i4", ">u4", ">i8", "<i8", "<u8", ">u8"]
)
@pytest.mark.parametrize("mode", ["group", "first", "last", "none"])
def test_original_and_local_table_state_and_storage(cls, dtype, mode):
    a = catalog(cls, dtype)
    with rastropy.use_backend("astropy"):
        ref = a.group_by("id") if mode == "group" else at.unique(a, "id", keep=mode)
    expected = check_output(a, ref, mode == "group")
    b = catalog(cls, dtype)
    scope = rastropy.accelerate_tables() if cls in (at.Table, at.QTable) else nullcontext()
    with scope, calls() as hits:
        got = b.group_by("id") if mode == "group" else rt.unique(b, "id", keep=mode)
    assert expected == check_output(b, got, mode == "group")
    if PINNED:
        assert hits["table_group_runs"] == 1
        assert hits["table_gather_runs"] == (4 if mode == "group" else 0)
        assert hits["table_group_indices"] == hits["table_group_indices_multi"] == 0


@pytest.mark.parametrize("n", [4095, 4096, 4097, 8192])
def test_threshold_sizes(n):
    t = catalog(size=n)
    old = t.group_by("id")
    with rastropy.accelerate_tables(), calls() as c:
        new = t.group_by(keys=["id"])
    assert table_state(new, True) == table_state(old, True)
    assert c["table_gather_runs"] == (4 if PINNED and n >= 4096 else 0)


@pytest.mark.parametrize(
    "kind",
    [
        "masked",
        "quantity",
        "custom",
        "strided",
        "strings",
        "object",
        "dtype",
        "format",
        "multi",
        "shuffled",
    ],
)
def test_grouping_routes_with_mixed_columns(kind):
    def make():
        t = catalog(at.QTable if kind == "quantity" else at.Table)
        n = len(t)
        if kind == "masked":
            t["mag"] = MaskedColumn(t["mag"], mask=np.arange(n) % 23 == 1)
        if kind == "quantity":
            t["mag"].unit = "mag"
        if kind == "custom":

            class Custom(list):
                pass

            t["mag"].meta["extra"] = Custom([1, 2])
        if kind == "strided":
            t.replace_column("sequence", Column(np.arange(2 * n)[::2], copy=False), copy=False)
        if kind == "strings":
            t["mag"] = np.full(n, "F")
        if kind == "object":
            t["mag"] = np.full(n, 1, dtype=object)
        if kind == "dtype":
            t["mag"] = np.zeros(n, dtype=np.dtype("i8", metadata={"x": 3}))
        if kind == "format":
            t["mag"].format = str
        if kind == "shuffled":
            t["id"] = np.arange(n) % 71
        return t

    a, b = make(), make()
    key = ["id", "sequence"] if kind == "multi" else "id"
    old = a.group_by(key)
    with rastropy.accelerate_tables(), calls() as c:
        new = b.group_by(key)
    assert table_state(new, True) == table_state(old, True)
    assert c["table_gather_runs"] == (5 if kind == "masked" and PINNED else 0)


def test_singletons_merged_runs_and_disabled_context():
    x = catalog(rt.Table)
    with rastropy.use_backend("astropy"), calls() as c:
        old = rt.unique(x, "id", keep="none")
    assert not any(c.values())
    assert old["id"].tolist() == [7] and old["sequence"].tolist() == [3151]
    y = rt.unique(x, "id", keep="none")
    assert array_state(old["sequence"]) == array_state(y["sequence"])
    t = rt.Table({"id": np.ones(4096, dtype="i8")})
    assert len(rt.unique(t, keep="none")) == 0
    assert len(rt.unique(t, keep="first")) == 1


@pytest.mark.parametrize(
    "s,o",
    [
        ([], [0]),
        ([0], [0]),
        ([0], [1, 2]),
        ([0], [0, -1]),
        ([2, -1], [0, 2, 4]),
        ([2, 3], [0, 2, 4]),
        ([0, 2], [0, 0, 4]),
        ([0, 4], [0, 2, 2]),
        ([0, 0], [0, np.iinfo(np.intp).min, 4]),
        ([0, 0], [0, np.iinfo(np.intp).max, 4]),
        ([0], [0, 3]),
        ([np.iinfo(np.intp).max], [0, 4]),
    ],
)
def test_invalid_plan_no_partial_write(s, o):
    output = np.full(32, 173, dtype=np.uint8)
    with pytest.raises(ValueError, match="row spans"):
        _native.table_gather_runs(
            np.arange(32, dtype=np.uint8),
            np.asarray(s, dtype=np.intp),
            np.asarray(o, dtype=np.intp),
            output,
        )
    assert np.all(output == 173)


def test_invalid_buffers_and_partial_alias():
    data = np.arange(256, dtype=np.uint8)
    for arr, width in [(data, 0), (data, 5), (data[:-1], 4), (data[::2], 1)]:
        with pytest.raises(ValueError, match="integer key"):
            _native.table_group_runs(arr, width, False, False)
    assert plan(data) is None
    s = np.array([16, 0], dtype=np.intp)
    o = np.array([0, 16, 32], dtype=np.intp)
    for src, dst in [(data, data[::2]), (data[::2], data), (data, data[:-1])]:
        with pytest.raises(ValueError, match="span buffers"):
            _native.table_gather_runs(src, s, o, dst)
    # Independent buffer wrappers can have different Python base identities.
    storage = bytearray(257)
    a = np.frombuffer(storage, dtype=np.uint8, count=256)
    b = np.frombuffer(storage, dtype=np.uint8, count=256, offset=1)
    with pytest.raises(ValueError, match="overlaps"):
        _native.table_gather_runs(a, s, o, b)
    assert not any(storage)
    with pytest.raises(ValueError, match="overlaps"):
        _native.table_gather_runs(data, s, o, data)
    readonly = data.copy()
    readonly.flags.writeable = False
    with pytest.raises(ValueError, match="writable"):
        _native.table_gather_runs(data, s, o, readonly)
    assert readonly.tobytes() == data.tobytes()


def test_native_binding_guard_and_exception_restore(monkeypatch):
    old = at.Table.group_by, TableGroups.aggregate
    with pytest.raises(RuntimeError, match="native grouping binding drift"):
        with rastropy.accelerate_tables() as scope, monkeypatch.context() as m:
            m.setattr(_native, "table_gather_runs", lambda *args: None)
            catalog().group_by("id")
    assert scope.restored and (at.Table.group_by, TableGroups.aggregate) == old


@pytest.mark.parametrize("cls", [at.Table, at.QTable, rt.Table, rt.QTable])
@pytest.mark.parametrize("how", ["group", "first", "last", "none"])
@pytest.mark.parametrize("multi", [True, False])
def test_dense_plan_matches_reference(cls, how, multi):
    def make():
        t = catalog(cls, ">u8")
        rng = np.random.default_rng(247)
        n = len(t)
        t["filter"] = (np.arange(n) % 3 - 1).astype(">i2")
        t["id"] = rng.integers(0, 1024, n, dtype=np.uint64)
        t["id"][::125] = np.arange(len(t["id"][::125]), dtype="u8") + np.uint64(2**63)
        t["complex"] = (rng.normal(size=n) + 1j * rng.normal(size=n)).astype(">c16")
        vars(t).pop("_first_colname", None)
        return t

    keys = ["filter", "id"] if multi else "id"
    a, b = make(), make()
    with rastropy.use_backend("astropy"):
        ref = a.group_by(keys) if how == "group" else at.unique(a, keys, keep=how)
    with rastropy.accelerate_tables(), calls() as hits:
        out = b.group_by(keys) if how == "group" else rt.unique(b, keys, keep=how)
    assert check_output(a, ref, how == "group") == check_output(b, out, how == "group")
    if PINNED:
        assert hits["table_gather_runs"] == 0
        assert hits["table_group_indices_multi"] == 1
        assert hits["table_group_runs"] == int(not multi)


def test_span_count_guard_and_nonadjacent_duplicates():
    x = np.repeat(np.arange(512, dtype="i4"), 8)
    assert plan(x) is not None
    x[2048] = -1
    assert plan(x) is None
    x = np.arange(4096, dtype=">u8")
    x[:33] = 4
    step = (len(x) - 17) // 3
    for k in range(4):
        x[k * step : k * step + 17] = 4
    assert plan(x) is None


def test_original_unique_alias_remains_compatible():
    before = at.unique
    x = catalog()
    ref = before(x, keys="id", keep="last")
    with rastropy.accelerate_tables(), calls() as hits:
        y = before(catalog(), keys="id", keep="last")
    assert table_state(ref) == table_state(y)
    assert before is at.unique
    if PINNED:
        # Unchanged aliases invoke Astropy's own unique algorithm, which
        # in turn calls the scoped group_by. The direct shortcut is local.
        assert hits["table_gather_runs"] == 4


def masked_catalog(cls, kind, dense):
    t = catalog(cls)
    n = len(t)
    if dense:
        t["id"] = np.arange(n) % 137
    a = np.arange(n, dtype="f4")
    a.view("u4")[::41] = 0x7FC0FA57
    a.view("u4")[1::41] = 0x80000000
    mask = np.arange(n) % 41 < 2
    if kind == "none":
        mask.fill(False)
    if kind == "all":
        mask.fill(True)
    x = MaskedColumn(
        a,
        mask=mask,
        name="mag",
        description="measurement",
        format=".4f",
        meta={"source": ["g"]},
    )
    if cls in (at.Table, rt.Table):
        x.unit = "mag"
    if kind == "fill":
        x.fill_value = -71.25
    t["mag"] = x
    t["flags"] = MaskedColumn(np.arange(n, dtype=">i4"), mask=~mask, fill_value=-1)
    t["mag"].info.serialize_method["ecsv"] = "data_mask"
    for key in ("mag", "flags"):
        t[key].flags.writeable = False
        t[key]._mask.flags.writeable = False
    vars(t).pop("_first_colname", None)
    return t


@pytest.mark.parametrize("cls", [at.Table, at.QTable, rt.Table, rt.QTable])
@pytest.mark.parametrize("kind", ["ordinary", "all", "none", "fill"])
@pytest.mark.parametrize("dense", [True, False])
def test_direct_masked_payload_gather(cls, kind, dense):
    def observe(t, x):
        state = check_output(t, x, True)
        for key in ("mag", "flags"):
            assert not np.shares_memory(x[key].mask, t[key].mask)
            x[key].mask[1::3] = True
            x[key][0] = 42
        info = x["mag"].info.serialize_method.copy()
        x["mag"].info.serialize_method["ecsv"] = "null_value"
        x["mag"].fill_value = 77
        return (
            state,
            info,
            t["mag"].info.serialize_method.copy(),
            input_state(t),
            table_state(x, True),
            pickle.dumps(x, protocol=5),
        )

    a, b = (masked_catalog(cls, kind, dense) for _ in range(2))
    with rastropy.use_backend("astropy"):
        expected = observe(a, a.group_by("id"))
    ctx = rastropy.accelerate_tables() if cls in (at.Table, at.QTable) else nullcontext()
    with ctx, calls() as hits:
        out = b.group_by("id")
    actual = observe(b, out)
    assert actual == expected
    if PINNED and not dense:
        assert hits["table_gather_runs"] == 7
        assert hits["table_group_indices"] == 0


@pytest.mark.parametrize("mode", ["first", "last", "none"])
def test_direct_unique_with_masked_payload(mode):
    a, b = (masked_catalog(at.Table, "fill", False) for _ in range(2))
    ref = at.unique(a, keys="id", keep=mode)
    with calls() as hits:
        got = rt.unique(b, keys="id", keep=mode)
    assert check_output(a, ref, False) == check_output(b, got, False)
    if PINNED:
        assert hits["table_group_runs"] == 1


@pytest.mark.parametrize("kind", ["hard", "strided", "vector", "masked_key"])
def test_direct_masked_declines(kind):
    def make():
        t = masked_catalog(at.Table, "ordinary", False)
        if kind == "hard":
            t["mag"].harden_mask()
        if kind == "strided":
            t["mag"]._mask = np.repeat(t["mag"].mask, 2)[::2]
        if kind == "vector":
            t["vector"] = MaskedColumn(np.ones((len(t), 2)), mask=False)
        if kind == "masked_key":
            t["id"] = MaskedColumn(t["id"], mask=False)
        return t

    ref = make().group_by("id")
    with rastropy.accelerate_tables(), calls() as hits:
        got = make().group_by("id")
    assert hits["table_gather_runs"] == 0
    assert table_state(got, True) == table_state(ref, True)

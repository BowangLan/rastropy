"""Compare Astropy's structured sort, mutable updates, cache and fallback semantics."""

import inspect
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context

import numpy as np
import pytest
from astropy import table as ref
from astropy import units as u

import rastropy as r
from rastropy import _native, table

KINDS = (None, "quicksort", "mergesort", "stable", "heapsort")
TYPES = (
    "i1",
    "u1",
    "?",
    "i2",
    ">i2",
    "u2",
    ">u2",
    "i4",
    ">i4",
    "u4",
    ">u4",
    "i8",
    ">i8",
    "u8",
    ">u8",
    "f4",
    ">f4",
    "f8",
    ">f8",
)


def data(dtype, n, seed):
    dt = np.dtype(dtype)
    rng = np.random.default_rng(seed)
    if dt.kind == "b":
        return rng.integers(2, size=n).astype(dt)
    if dt.kind in "iu":
        info = np.iinfo(dt)
        return rng.choice(np.array([info.min, info.max, 0, 1, 2, 4], dtype=dt), size=n).astype(dt)
    hi = np.finfo(dt)
    sample = np.array(
        [
            -np.inf,
            -hi.max,
            -1.0,
            -hi.smallest_subnormal,
            -0.0,
            0.0,
            hi.smallest_subnormal,
            1.0,
            np.nextafter(dt.type(1), dt.type(2)),
            hi.max,
            np.inf,
            np.nan,
            -np.nan,
        ],
        dtype=dt,
    )
    return rng.choice(sample, size=n).astype(dt)


def state(t):
    return (
        tuple(vars(t)),
        vars(t).get("_first_colname"),
        t.colnames,
        dict(t.meta),
        t.primary_key,
        [
            (
                name,
                type(c).__name__,
                c.dtype,
                c.shape,
                c.strides,
                c.flags.num,
                str(c.info.unit),
                c.info.description,
                c.info.meta,
                # Object buffers contain addresses. Compare the actual payload.
                np.asarray(c).tolist() if c.dtype.hasobject else np.asarray(c).tobytes(),
                None if not hasattr(c, "mask") else np.asarray(c.mask).tobytes(),
            )
            for name, c in t.columns.items()
        ],
    )


def compare(a, b):
    assert type(a) is type(b)
    assert a.dtype == b.dtype and a.strides == b.strides and a.flags.num == b.flags.num
    assert type(a.base) is type(b.base)
    assert a.tobytes() == b.tobytes()
    if type(a) is np.ndarray:
        assert pickle.dumps(a, 5) == pickle.dumps(b, 5)
        if a.base is not None:
            assert a.base.flags.num == b.base.flags.num
            assert a.base.tobytes() == b.base.tobytes()


@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("reverse", [False, True])
def test_numeric_keys(dtype, kind, reverse):
    n = 4113
    x = data(dtype, 2 * n, 245)[::2]
    y = data(">f8", n, 201)
    z = np.arange(n)
    x.flags.writeable = y.flags.writeable = False
    args = dict(visit=x, time=y, row=z)
    a = ref.Table(args, copy=False)
    b = table.Table(args, copy=False)
    keys = ("time", "visit") if reverse else ["visit", "time"]
    for t in a, b:
        vars(t).pop("_first_colname", None)
    expected = a.argsort(keys, kind=kind, reverse=reverse)
    with r.capture_dispatch() as routes:
        actual = b.argsort(keys, kind, reverse)
    compare(actual, expected)
    assert state(b) == state(a)
    assert routes == {
        ("table.argsort", "rust", "radix" if kind in ("stable", "mergesort") else "ranked"): 1
    }
    assert not np.shares_memory(x, actual)
    actual[0] = -1
    assert b.argsort(keys, kind=kind, reverse=reverse)[0] == expected[0]


@pytest.mark.parametrize("count", range(1, 9))
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("keys", [None, [], ()])
def test_all_fields_as_records(count, kind, keys):
    fields = {f"k{j}": data(TYPES[(j + 10) % len(TYPES)], 4113, 246 + j) for j in range(count)}
    a, b = ref.Table(fields), table.Table(fields)
    with r.capture_dispatch() as calls:
        got = b.argsort(keys, kind=kind)
    compare(got, a.argsort(keys, kind=kind))
    assert len(calls) == 1 and next(iter(calls))[1] == "rust"


def catalog(cls, n=513, depth=12):
    obj = np.random.default_rng(n).permutation(n).astype(">i8")
    t = cls(
        dict(
            id=np.repeat(obj, depth),
            mjd=np.tile(np.arange(depth, dtype=float), n) * u.day,
            seq=np.arange(n * depth),
            extra=np.arange(2 * n * depth).reshape(-1, 2),
        )
    )
    t.meta["name"] = "Sky survey"
    t["seq"].info.meta = {"flag": 1}
    t["seq"].info.description = "source row"
    return t


@pytest.mark.parametrize("quantity", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("kind", KINDS)
def test_inplace_and_original_scope(quantity, reverse, kind):
    cls, local = (ref.QTable, table.QTable) if quantity else (ref.Table, table.Table)
    a, b, c = map(catalog, (cls, local, cls))
    keys = ["id", "mjd"]
    sort_opts = dict(reverse=reverse, kind=kind)
    expected = a.argsort(keys, **sort_opts)
    originals = tuple(c.columns.values())
    assert a.sort(keys, **sort_opts) is None
    with r.capture_dispatch() as calls:
        compare(b.argsort(keys, **sort_opts), expected)
        assert b.sort(keys, **sort_opts) is None
        with r.accelerate_table_sort() as run:
            compare(c.argsort(keys=keys, **sort_opts), expected)
            assert c.sort(keys, **sort_opts) is None
            assert run.accepted == 2
    assert calls == {("table.argsort", "rust", "runs"): 4}
    assert run.restored and state(a) == state(b) == state(c)
    assert all(x is y for x, y in zip(originals, c.columns.values(), strict=True))
    c["id"][2] = 10**8
    assert originals[0][2] == 10**8
    with r.accelerate_table_sort() as second:
        out = c.argsort(keys)
    compare(out, c.argsort(keys))
    assert second.accepted == 1


@pytest.mark.parametrize(
    "case",
    [
        "plain",
        "small",
        "mixed",
        "masked",
        "keymask",
        "index",
        "empty",
        "badkind",
        "duplicate",
        "missing",
        "badreverse",
        "subclass",
        "datatype",
        "nd",
        "object",
        "scalar",
        "disable",
        "disabled_env",
        "error",
        "custom",
        "missing_info",
        "unsupported",
        "tiny",
        "metadata",
        "many",
    ],
)
@pytest.mark.parametrize("operation", ["sort", "argsort"])
def test_reference_fallback(case, operation, monkeypatch):
    class Child(ref.Table):
        pass

    def setup():
        t = catalog(Child if case == "subclass" else ref.Table)
        kw = dict(keys=["id", "mjd"])
        if case == "plain":
            kw["keys"] = "mjd"
        elif case == "small":
            t = t[:4095]
        elif case == "mixed":
            t["mjd"] = np.full(len(t), "text")
        elif case == "masked":
            t["seq"] = ref.MaskedColumn(t["seq"])
        elif case == "keymask":
            t["mjd"] = ref.MaskedColumn(t["mjd"])
            t["mjd"].mask[0] = True
        elif case == "index":
            t.add_index(["id", "mjd"])
        elif case == "empty":
            t = t[:0]
        elif case == "badkind":
            kw["kind"] = "no"
        elif case == "duplicate":
            kw["keys"] = ["id", "id"]
        elif case == "missing":
            kw["keys"] = ["id", "absent"]
        elif case == "badreverse":
            kw["reverse"] = np.array([True, False])
        elif case == "datatype":
            t["mjd"] = np.array(t["mjd"], "f2")
        elif case == "nd":
            kw["keys"] = ["id", "extra"]
        elif case == "object":
            t["mjd"] = np.array(t["mjd"], object)
        elif case == "scalar":
            kw["keys"] = 42
        elif case == "disabled_env":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
        elif case == "error":
            kw["extra"] = 42
        elif case == "custom":

            class Custom(ref.Column):
                pass

            t["mjd"] = Custom(t["mjd"])
        elif case == "missing_info":
            vars(t["mjd"]).pop("info", None)
        elif case == "unsupported":
            kw["kind"] = "quicksort-extra"
        elif case == "tiny":
            t = t[:1]
        elif case == "metadata":
            t["mjd"] = np.array(t["mjd"], dtype=np.dtype("i4", metadata={"flag": 2}))
        elif case == "many":
            for k in range(10):
                t["x" + str(k)] = np.arange(len(t))
            kw["keys"] = t.colnames[-10:]
        return t, kw

    def execute(t, kw):
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            try:
                result = getattr(t, operation)(**kw)
            except Exception as e:
                result = (type(e), str(e))
            else:
                if result is not None:
                    result = (type(result), result.tobytes(), result.strides, result.dtype)
            return result, [(x.category, str(x.message)) for x in seen], state(t)

    a, kw = setup()
    b, _ = setup()
    expected = execute(a, kw)
    with (
        r.accelerate_table_sort() as run,
        r.use_backend("astropy" if case == "disable" else "auto"),
    ):
        assert execute(b, kw) == expected
        assert run.accepted == 0


@pytest.mark.parametrize(
    "case", ["unstable", "boundary", "different", "shuffled", "subkey", "first"]
)
@pytest.mark.parametrize("kind", KINDS)
def test_runs_repeated_and_unsorted(case, kind):
    x = np.repeat(np.arange(512)[::-1], 12).copy()
    y = np.tile(np.arange(12), 512)
    if case == "unstable":
        y[-1] = y[-2]
    elif case == "boundary":
        x[-12:] = x[0]
    elif case == "different":
        x[-12:] = x[0]
        y[-12:] += 12
    elif case == "shuffled":
        x[::2] = x[::-2]
    elif case == "subkey":
        y[-2:] = [11, 10]
    elif case == "first":
        x[:] = 0
        y[:] = np.arange(len(x))
    a = ref.Table([x, y])
    b = table.Table([x, y])
    with r.capture_dispatch() as routes:
        compare(b.argsort(kind=kind), a.argsort(kind=kind))
    assert sum(routes.values()) == 1
    path = next(iter(routes))[2]
    if case in ("first", "different"):
        assert path == "runs"
    if case in ("boundary", "subkey", "shuffled"):
        assert path != "runs"


def test_scope_lifetime_and_signature():
    obj = catalog(ref.Table)
    keys = ["id", "mjd"]
    old = ref.Table.argsort
    earlier = obj.argsort
    expected = earlier(keys)
    with r.accelerate_table_sort() as scope:
        assert inspect.signature(ref.Table.argsort) == inspect.signature(old)
        saved = obj.argsort
        with pytest.raises(RuntimeError, match="nested"):
            with r.accelerate_table_sort():
                pass
        with ThreadPoolExecutor(1) as pool:
            compare(pool.submit(saved, keys).result(), expected)
        compare(Context().run(saved, keys), expected)
        compare(earlier(keys), expected)
        assert scope.accepted == 0
        compare(saved(keys), expected)
    assert scope.restored and ref.Table.argsort is old
    compare(saved(keys), expected)
    assert scope.accepted == 1
    with pytest.raises(RuntimeError, match="reused"):
        with scope:
            pass


def test_foreign_replacement():
    old = ref.Table.argsort
    try:
        with pytest.raises(RuntimeError, match="replacement"), r.accelerate_table_sort():
            ref.Table.argsort = lambda self: 64
        assert ref.Table.argsort(None) == 64
    finally:
        ref.Table.argsort = old


def test_raw_buffers():
    f = _native.table_argsort
    a = np.arange(8192, dtype="u1")
    for bad in (
        [],
        [(a, "<f2")],
        [(a, "<i8")] * 9,
        [(a, "|u1"), (a, "<u2")],
        [(a[::2], "|i1")],
        [(a[:-1], ">i4")],
        [(a, "<u1")],
    ):
        with pytest.raises(ValueError):
            f(bad, "stable")
    with pytest.raises(ValueError):
        f([(a, "|u1")], "other")
    # Every byte offset is valid for the native binding. Unaligned typed
    # loads must not be used on these views.
    a.flags.writeable = False
    for offset in range(8):
        b = a[offset : offset + 4096]
        idx, _ = f([(b, ">i8")], "stable")
        compare(idx, b.view(">i8").argsort(kind="stable"))
    assert f([(a, "|b1")], "stable") is None
    s = np.full(4096, 0x7FF0000000000001, dtype="u8")
    assert f([(s.view("u1"), "<f8")], "stable") is None


@pytest.mark.parametrize("n", [0, 1, 15, 16, 17, 18, 31, 32, 33, 4096, 4097, 65536])
def test_structured_heap_dispatch(n):
    a = np.zeros(n, dtype="u1")
    both = [(a, "|u1")] * 2
    rec = np.zeros(n, dtype=[("x", "u1"), ("y", "u1")])
    expected = np.argsort(rec, kind="heapsort", order=["x", "y"])
    compare(expected, np.argsort(rec, kind="quicksort", order=["x", "y"]))
    actual, _ = _native.table_argsort(both, "heapsort")
    compare(actual, expected)
    if n > 16:
        assert not np.array_equal(actual, np.arange(n))


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("dtype", ["<i8", "<u8"])
@pytest.mark.parametrize(
    "shape",
    [
        "distinct",
        "ascending",
        "split",
        "out_of_order",
        "near",
        "negative",
        "negative_zero",
        "quiet",
        "equal",
        "swapped",
        "infinite",
    ],
)
def test_epoch_paths(dtype, shape, kind):
    # Use the upper half of the unsigned range, plus both signed limits.
    ids = np.arange(512, dtype="u8") + np.uint64(2**63 - 256)
    ids[[1, 2]] = [0, np.iinfo("u8").max]
    ids = ids.view(dtype)
    if shape == "ascending":
        ids.sort()
    times = np.tile(np.arange(8, dtype="f8"), len(ids))
    if shape == "split":
        ids[-1] = ids[0]
        times[-8:] += 8
    elif shape == "out_of_order":
        ids[-1] = ids[0]
    elif shape == "near":
        times[1] = np.nextafter(0.0, 1.0)
    elif shape == "negative":
        times[-8] = -1
    elif shape == "negative_zero":
        times[-8] = -0.0
    elif shape == "quiet":
        times[-1] = np.nan
    elif shape == "equal":
        times[-1] = times[-2]
    elif shape == "swapped":
        times[-2:] = [7.0, 6.0]
    elif shape == "infinite":
        times[-1] = np.inf
    t = ref.Table(dict(obj=np.repeat(ids, 8), time=times))
    expected = t.argsort(["obj", "time"], kind=kind)
    with r.capture_dispatch() as routes, r.accelerate_table_sort() as handle:
        compare(t.argsort(["obj", "time"], kind=kind), expected)
    assert handle.accepted == 1
    fast = shape in ("distinct", "ascending", "split", "near") or (
        shape == "equal" and kind in ("stable", "mergesort")
    )
    assert (next(iter(routes))[2] == "chronological") == fast


def test_epoch_invalid_late():
    arrays = [np.repeat(np.arange(512), 8), np.tile(np.arange(8, dtype="f8"), 512)]
    arrays[1].view("u8")[-1] = 0x7FF0000000000001
    t = ref.Table(arrays)
    with r.accelerate_table_sort() as handle:
        actual = t.argsort()
    assert handle.accepted == 0
    compare(actual, t.argsort())


@pytest.mark.parametrize("readonly", [True, False])
def test_shared_columns_and_replacement(readonly):
    def execute():
        source = np.arange(4103)[::-1].copy()
        source.flags.writeable = not readonly
        t = ref.Table(dict(x=source, y=source, z=source[::-1]), copy=False)
        original = tuple(t.columns.values())
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            assert t.sort(["x", "y"]) is None
        return (
            source.tobytes(),
            [a is b for a, b in zip(t.columns.values(), original, strict=True)],
            [np.shares_memory(c, source) for c in t.columns.values()],
            [(w.category, str(w.message)) for w in seen],
            state(t),
        )

    expected = execute()
    with r.accelerate_table_sort() as handle:
        assert execute() == expected
        assert handle.accepted == 1


@pytest.mark.parametrize("case", ["epochs", "radix", "ranked", "decline"])
@pytest.mark.parametrize("errno", [0, 33, 1234])
def test_real_errno(case, errno):
    # ctypes.get_errno() would read a ctypes copy, not thread-local C errno.
    import ctypes

    if not _native._pnm_state_supported():
        pytest.skip("requires the supported glibc ABI")
    location = ctypes.CDLL(None, use_errno=False).__errno_location
    location.argtypes, location.restype = [], ctypes.POINTER(ctypes.c_int)
    ptr = location()
    x = np.repeat(np.arange(512)[::-1], 8)
    y = np.tile(np.arange(8, dtype="f8"), 512)
    if case == "radix":
        y[0], y[1] = 1, 0
    elif case == "ranked":
        y[0] = y[1]
    elif case == "decline":
        x, y = x[:-1], y[:-1]
    stock = ref.Table([x, y], names=["x", "y"])
    local = table.Table(stock)
    keys = ["x", "y"]

    def observe(t):
        saved = ptr[0]
        try:
            ptr[0] = errno
            idx = t.argsort(keys)
            after = ptr[0]
        finally:
            ptr[0] = saved
        return after, idx

    expected, a = observe(stock)
    after, b = observe(local)
    with r.accelerate_table_sort() as handle:
        scoped, c = observe(stock)
    assert handle.accepted == int(case != "decline")
    assert after == scoped == expected == errno
    compare(a, b)
    compare(a, c)

"""Bitwise differentials for ragged light curves, stacked images and backgrounds."""

import functools
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import astropy
import numpy as np
import pytest
from astropy import stats as a
from astropy.table import Column, QTable, Table
from astropy.table.groups import ColumnGroups
from test_grouped_mad import catalog, pair
from test_table_scope_group import array_state, evaluate, input_state, table_state

import rastropy as r
from rastropy import _native, stats
from rastropy.stats import _biweight as b
from rastropy.table import QTable as LocalQ
from rastropy.table import Table as Local
from rastropy.table.lightcurve import LightCurves

NAMES = ("biweight_location", "biweight_midvariance", "biweight_scale")
pytestmark = pytest.mark.skipif(
    astropy.__version__ != "7.2.4"
    or np.__version__ != "2.5.5"
    or not _native.short_stack_fp_supported()
    or np.getbufsize() != 8192,
    reason="outside the audited floating point profile",
)


def eligible(name):
    return name == "biweight_location" or not np._core._multiarray_umath.__cpu_features__["AVX512F"]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize(
    "cls", [Table, QTable, Local, LocalQ], ids=["ref", "refq", "local", "localq"]
)
@pytest.mark.parametrize("module", [a, stats])
@pytest.mark.parametrize("dtype", ["f4", "f8", ">f4", ">f8"])
def test_grouped(name, cls, module, dtype):
    pair(lambda: catalog(cls, dtype), getattr(module, name), eligible(name))


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize(
    "variant",
    [
        "nan",
        "inf",
        "large",
        "tiny",
        "ties",
        "adjacent",
        "limit",
        "extra",
        "mask",
        "quantity",
        "readonly",
        "max",
        "oversized",
        "integer",
    ],
)
def test_variants(name, variant):
    pair(
        lambda: catalog(QTable if variant == "quantity" else Table, "f8", variant=variant),
        getattr(a, name),
        # The limit fixture has a >1e20 normalized outlier in a small-MAD group.
        eligible(name) and variant in {"ties", "adjacent", "extra", "readonly", "max"},
    )


def irregular(dtype, n=128):
    rng = np.random.default_rng(20261214)
    widths = np.resize([1, 2, 3, 7, 8, 9, 15, 16, 17, 63, 64, 127, 128, 129, 138, 4095, 4096], n)
    indices = np.repeat(np.arange(n), widths)
    data = rng.integers(1, 100, len(indices)).astype(dtype)
    t = Table({"objectid": indices, "flux": data})
    t["flux"].unit = "Jy"
    t["flux"].meta = {"history": [5]}
    return t.group_by("objectid")


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("dtype", ["u1", "i2", ">i4", "u4", "f4", "f8", ">f8", "i8", "u8"])
def test_column(name, dtype):
    old = ColumnGroups.aggregate

    def result(scope):
        t = irregular(dtype)
        col = t["flux"]
        before = input_state(t)
        with r.capture_dispatch() as calls, scope:
            y = col.groups.aggregate(getattr(a, name))
        assert y is not col and not np.shares_memory(y, col)
        assert y.unit == col.unit
        y.meta["history"].append(6)
        return (before, array_state(y), y.meta, input_state(t)), calls

    reference, _ = result(nullcontext())
    got, d = result(r.accelerate_tables(aggregate=True, columns=True))
    assert got == reference
    assert ColumnGroups.aggregate is old
    assert d["column.groups.aggregate", "rust", name] == int(
        eligible(name) and dtype not in ("u8", "i8")
    )


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("mode", ["duplicate", "short", "raw", "disabled", "custom", "readonly"])
def test_packed(name, mode):
    rng = np.random.default_rng(18)
    n = 127 if mode == "short" else 160
    ids = rng.permutation(np.arange(n, dtype=np.int64))
    if mode == "duplicate":
        ids[-1] = ids[-2]
    sizes = rng.integers(7, 170, n, dtype=np.int64)
    values = rng.normal(17, 0.1, sizes.sum()).astype("f4")
    if mode == "readonly":
        values.flags.writeable = False
    curves = LightCurves(ids, sizes, values, len(values), len(values))

    def call():
        fn = getattr(a, name)
        if mode == "custom":
            fn = functools.partial(fn, c=8.0)
        return curves.aggregate(
            fn, unit="mag", meta={"field": [1]}, format=".5f", description="ZTF"
        )

    before = [array_state(x) for x in curves[:3]]
    with r.use_backend("astropy"):
        ref = call()
    with r.capture_dispatch() as routes, r.use_backend("astropy" if mode == "disabled" else "auto"):
        out = call()
    assert table_state(ref) == table_state(out)
    assert routes["table.lightcurves.aggregate", "rust", name] == int(
        eligible(name) and mode in ("raw", "readonly")
    )
    assert before == [array_state(x) for x in curves[:3]]


def sample(shape, dtype):
    x = np.random.default_rng(256).normal(13, 6, shape)
    if np.dtype(dtype).kind in "iu":
        x = np.clip(x, 0, 100)
    return x.astype(dtype)


def compare(name, data, axis, *, hit=True, scope=False, options=None):
    orig = getattr(a, name)
    args = dict(axis=axis, **(options or {}))
    first = array_state(data) if type(data) is np.ndarray else None
    expected, error, log = evaluate(lambda: orig(data, **args))
    with r.capture_dispatch() as counts, r.accelerate_biweight() if scope else nullcontext():
        fn = getattr(a if scope else stats, name)
        out, failed, notices = evaluate(lambda: fn(data, **args))
    assert getattr(a, name) is orig
    assert (failed, notices) == (error, log)
    assert counts["stats." + name, "rust", "axis"] == int(hit and eligible(name)), counts
    if first is not None:
        assert array_state(data) == first
    if not failed:
        assert type(expected) is type(out)
        if type(out) is np.ndarray:
            assert not np.shares_memory(data, out)
            assert array_state(out) == array_state(expected)
        else:
            np.testing.assert_equal(out, expected)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("dtype", ["u2", "i4", "f4", ">f4", "f8", ">f8"])
@pytest.mark.parametrize(
    "shape,axis",
    [
        ((10, 30), -1),
        ((32, 80), 0),
        ((35, 129), 1),
        ((7, 8, 31), 1),
        ((8, 7, 31), -3),
        ((8, 12, 16), (1, 2)),
        ((6, 20, 13, 5), (-2, -1)),
        ((2, 4096), -1),
        ((512, 1), 1),
        ((4, 1, 65), 0),
        ((6, 7, 18, 9), 1),
        ((100, 128), -1),
    ],
)
def test_dense_axis(name, dtype, shape, axis):
    compare(name, sample(shape, dtype), axis, scope=dtype in ("u2", ">f4", "f8"))


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("axis", [0, -1, 1, (1, 2)])
@pytest.mark.parametrize("dtype", ["f4", "f8", ">f4", ">f8"])
def test_nan_rows(name, axis, dtype):
    x = sample((11, 17, 73), dtype)
    x.ravel()[::19] = np.nan
    x[2:8, 7:11, 8:55] = np.nan
    x.flags.writeable = False
    compare(
        name, x, axis, options=dict(ignore_nan=True), scope=True, hit=not b._funcs.HAS_BOTTLENECK
    )


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize(
    "option",
    [
        "allnan",
        "nan",
        "masked",
        "noaxis",
        "custom",
        "partial",
        "badtype",
        "column",
        "f16",
        "extended",
        "none",
        "strided",
        "wide",
        "one",
        "tiny",
        "huge",
        "inf",
        "integer",
        "bad",
        "duplicate",
        "list",
        "tupleall",
        "buf",
        "policy",
        "disabled",
        "empty",
        "signaling",
        "readonly",
        "unaligned",
    ],
)
def test_axis_failures_and_retreat(name, option, monkeypatch):
    x = sample((91, 33), "f8")
    axis = -1
    kw = {}
    ctx = nullcontext()
    if option == "nan":
        x[1, 4] = np.nan
    elif option == "allnan":
        x[1] = np.nan
        kw["ignore_nan"] = True
    elif option == "masked":
        x = np.ma.array(x, mask=x < 2)
    elif option == "noaxis":
        axis = ()
    elif option == "custom":
        kw["c"] = 3.0
    elif option == "partial":
        kw["M"] = x[:, 0]
    elif option == "badtype":
        kw["ignore_nan"] = np.bool_(False)
    elif option == "column":
        x = Column(x)
    elif option == "f16":
        x = x.astype("f2")
    elif option == "extended":
        x = x.astype(np.longdouble)
    elif option == "none":
        axis = None
    elif option == "strided":
        x = x[:, ::-1]
    elif option == "wide":
        x = sample((2, 4097), "f8")
    elif option == "one":
        x = x[:1]
    elif option == "tiny":
        x[-1, -1] = 1e-31
    elif option == "huge":
        x[0, 0] = 1e40
    elif option == "inf":
        x[0, 0] = np.inf
    elif option == "integer":
        x = x.astype("i8")
    elif option == "bad":
        axis = 2
    elif option == "duplicate":
        axis = (1, 1)
    elif option == "list":
        axis = [1]
    elif option == "tupleall":
        axis = (0, 1)
    elif option == "buf":
        ctx = np.errstate()
    elif option == "policy":
        ctx = np.errstate(divide="raise")
    elif option == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
    elif option == "empty":
        x = x[:0]
    elif option == "signaling":
        x = x.astype("f4")
        x.view("u4")[0, 0] = 0x7F800001
        kw["ignore_nan"] = True
    elif option == "readonly":
        x.flags.writeable = False
    elif option == "unaligned":
        x = np.ndarray(x.shape, dtype=x.dtype, buffer=bytearray(b"!" + x.tobytes()), offset=1)
    with ctx:
        if option == "buf":
            np.setbufsize(4096)
        compare(name, x, axis, hit=option in ("readonly", "unaligned"), options=kw, scope=True)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("modified", [False, True])
def test_cutoff_lanes(name, modified):
    t = 6.0 if name == "biweight_location" else 9.0
    left, right = np.nextafter(t, 0.0), np.nextafter(t, np.inf)
    data = np.tile(
        [0.0, 1.0, -1.0, 0.0, -0.0, 1.0, -1.0, t, -t, left, -left, right, -right], (32, 1)
    )
    data[1, :] = -0.0
    data[2, :] = 1.0
    data[3, 2:] = 1.0
    data[4:, :] += np.arange(28)[:, None] / 8
    options = {} if name == "biweight_location" else {"modify_sample_size": modified}
    compare(name, data, -1, options=options)


@pytest.mark.parametrize(
    "case",
    ["kw", "defaults", "reduceat", "wrapped", "module", "local", "shape", "numpy", "mad", "code"],
)
def test_altered_callbacks(case, monkeypatch):
    fn = a.biweight_location
    if case == "kw":
        monkeypatch.setitem(fn.__kwdefaults__, "ignore_nan", True)
    elif case == "defaults":
        monkeypatch.setattr(fn, "__defaults__", (3.0, None, None))
    elif case == "reduceat":
        monkeypatch.setattr(fn, "reduceat", np.add.reduceat, raising=False)
    elif case == "wrapped":
        fn = functools.partial(fn, c=4.0)
    elif case == "module":
        monkeypatch.setattr(a, "biweight_location", lambda x: 0.0)
    elif case == "local":
        fn = stats.biweight_location
        monkeypatch.setitem(fn.__kwdefaults__, "ignore_nan", True)
    elif case == "shape":
        monkeypatch.setattr(b._MODULE, "_stat_functions", lambda *a, **k: (np.median, np.sum))
    elif case == "numpy":
        orig = np.sum
        monkeypatch.setattr(np, "sum", lambda *args, **kw: orig(*args, **kw))
    elif case == "mad":
        monkeypatch.setattr(b._MODULE, "median_absolute_deviation", lambda *a, **kw: 1.0)
    else:

        def alternative(data, c=None, M=None, axis=None, *, ignore_nan=False):
            return 1.0

        monkeypatch.setattr(fn, "__code__", alternative.__code__)
    assert b.operation(fn, stats) is None


def test_binding_and_context_lifetime():
    orig = a.biweight_location
    x = sample((80, 40), "f8")

    def probe():
        with r.capture_dispatch() as trace:
            y = a.biweight_location(x, axis=-1)
        np.testing.assert_equal(y, orig(x, axis=-1))
        return trace["stats.biweight_location", "rust", "axis"]

    with pytest.raises(RuntimeError), r.accelerate_biweight():
        saved = copy_context()
        late = a.biweight_location
        with r.accelerate_biweight():
            assert probe() == 1
        assert Context().run(probe) == 0
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(saved.run, probe).result() == 0
        with r.use_backend("astropy"):
            assert probe() == 0
        raise RuntimeError
    assert orig is a.biweight_location
    with r.capture_dispatch() as trace:
        saved.run(late, x, axis=-1)
    assert not trace


def test_foreign_replacement():
    orig = a.biweight_location

    def standin(*args, **kw):
        return 7.0

    try:
        with r.accelerate_biweight():
            a.biweight_location = standin
        assert a.biweight_location is standin
    finally:
        a.biweight_location = orig


@pytest.mark.parametrize(
    "bounds", [[], [0], [0, 1, 1, 5], [-1, 0, 5], [0, 2, 6], [0, 4, 3, 5], [0, 4], [0, 1, -1, 5]]
)
def test_reject_bad_offsets(bounds):
    with pytest.raises(ValueError, match="partition"):
        _native.segmented_biweight(
            np.arange(5.0), np.array(bounds, dtype=np.intp), "groups", False, False, False
        )


def test_failure_late_group():
    data = np.arange(10.0)
    data[-1] = np.inf
    before = data.tobytes()
    assert (
        _native.segmented_biweight(
            data, np.array([0, 4, 10], dtype=np.intp), "groups", True, False, False
        )
        is None
    )
    assert data.tobytes() == before
    with pytest.raises(ValueError, match="order"):
        _native.segmented_biweight(
            data, np.array([0, 10], dtype=np.intp), "bad", False, False, False
        )

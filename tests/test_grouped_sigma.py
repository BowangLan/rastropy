"""Default no-axis clipping on ragged, independently iterated Astropy groups."""

import contextvars
import functools
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import astropy
import numpy as np
import pytest
from astropy import stats as ref
from astropy.stats import sigma_clipping as sc
from astropy.table import Column, MaskedColumn, QTable, Table
from astropy.table.groups import ColumnGroups, TableGroups
from astropy.utils.exceptions import AstropyUserWarning
from test_table_scope_group import array_state, evaluate, input_state, table_state

import rastropy as rt
from rastropy import _native, stats
from rastropy.table import QTable as LocalQ
from rastropy.table import Table as Local

CALL = ref.sigma_clipped_stats
ORIGINAL = ColumnGroups.aggregate, TableGroups.aggregate, Table.group_by
ADMITTED = (
    astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and np.getbufsize() == 8192
    and _native.short_stack_fp_supported()
    and all(getattr(sc, name) is getattr(np, name) for name in ("nanmean", "nanmedian", "nanstd"))
)
NATIVE = pytest.mark.skipif(not ADMITTED, reason="requires the qualified NumPy and Astropy runtime")


def clipper(dtype):
    return _native.segmented_sigma_f32 if dtype == np.float32 else _native.segmented_sigma_f64


def limits(dtype):
    return (2.0**-20, 2.0**48) if dtype == np.float32 else (1e-110, 1e130)


class Trace(ref.SigmaClip):
    def _compute_bounds(self, data, axis=None):
        super()._compute_bounds(data, axis)
        lo, hi = self._min_value, self._max_value
        self.bounds.append((lo, hi, np.count_nonzero((data >= lo) & (data <= hi))))


def groups_for_trace(dtype):
    rng = np.random.default_rng(246)
    low, high = limits(dtype)
    for n in [*range(1, 133), 191, 255, 256, 257, 511, 512, 513, 1023, 2048, 4095, 4096]:
        x = rng.normal(17.0, 0.03, n).astype(dtype)
        x[::19] += 0.5
        yield x
    for n in [1, 2, 7, 8, 127, 128, 129, 4096]:
        yield np.full(n, -0.0, dtype)
        yield np.full(n, dtype(0.1), dtype)
        yield np.resize(np.array([-high, -low, 0.0, -0.0, low, high], dtype), n)
        yield np.resize(np.array([low, np.nextafter(dtype(low), dtype(high))], dtype), n)
    for x in [dtype(3), np.nextafter(dtype(3), dtype(0)), np.nextafter(dtype(3), dtype(4))]:
        yield np.array([-3.0, *([0.0] * 16), x], dtype)
    yield np.array([0] * 64 + [1, 10, 100, 1000, 10000, 100000], dtype)


@NATIVE
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_every_bound_and_count_against_astropy(dtype):
    parts = list(groups_for_trace(dtype))
    x = np.concatenate(parts)
    b = np.cumsum([0] + list(map(len, parts)), dtype=np.intp)
    before = x.tobytes(), b.tobytes()
    x.flags.writeable = b.flags.writeable = False
    values, history = clipper(dtype)(x, b, audit=True)
    plain, nothing = clipper(dtype)(x, b)
    assert nothing is None and plain.tobytes() == values.tobytes()
    assert values.flags.owndata and history.flags.owndata
    assert values.dtype == history.dtype == dtype
    assert history.shape == (len(parts), 5, 3)
    assert values.shape == (len(parts), 3)
    for k, row in enumerate(parts):
        trace = Trace()
        trace.bounds = []
        kept = trace(Column(row), masked=False, copy=True)
        assert len(trace.bounds) == trace._niterations
        current = row
        for i, step in enumerate(trace.bounds):
            assert history[k, i].tobytes() == np.asarray(step, dtype=dtype).tobytes(), (k, i)
            lo, hi, count = history[k, i]
            current = current[(current >= lo) & (current <= hi)]
            assert len(current) == count
        assert np.isnan(history[k, len(trace.bounds) :]).all()
        assert current.tobytes() == kept.tobytes()
        assert values[k].tobytes() == np.asarray(CALL(Column(row))).tobytes(), k
    assert history[-4, 0].tolist() == [-3, 3, 18]
    assert history[-1, :, 2].tolist() == [69, 68, 67, 66, 65]
    assert before == (x.tobytes(), b.tobytes())


@NATIVE
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_private_declines_and_malformed_partitions(dtype):
    fn = clipper(dtype)
    x = np.ones(4098, dtype)
    for indices in [[], [0], [1, len(x)], [0, 4097], [0, 1, 1, len(x)], [0, 5, -3, len(x)]]:
        with pytest.raises(ValueError, match="partition"):
            fn(x, np.array(indices, dtype=np.intp))
    assert fn(x, np.array([0, 1, len(x)], np.intp)) is None
    b = np.array([0, 2, len(x)], np.intp)
    assert fn(x, b) is not None
    with pytest.raises(ValueError, match="aligned"):
        fn(x[::2], b)
    with pytest.raises(ValueError, match="aligned"):
        fn(x, np.repeat(b, 2)[::2])
    lo, hi = map(dtype, limits(dtype))
    for val in [
        np.nan,
        np.inf,
        -np.inf,
        np.nextafter(lo, dtype(0)),
        np.nextafter(hi, dtype(np.inf)),
    ]:
        x[-1] = val
        assert fn(x, b, audit=True) is None
    assert fn(np.ones(131073, dtype), np.arange(131074, dtype=np.intp), audit=True) is None


def series(cls=Table, dtype="f4", count=128, length=31):
    rng = np.random.default_rng(67)
    sizes = np.resize([1, 2, 5, 7, 8, 18, 33, 128, 129], count)
    sizes[-1] = length
    ids = np.repeat(np.arange(count), sizes)
    if np.dtype(dtype).kind in "iu":
        info = np.iinfo(dtype)
        mag = rng.integers(info.min, info.max, ids.size, endpoint=True).astype(dtype)
        mag[:2] = [info.min, info.max]
    else:
        mag = rng.normal(19, 0.05, ids.size).astype(dtype)
        mag[::19] -= 2.0
        mag[0] = -0.0
    p = rng.permutation(len(ids))
    t = cls({"id": ids[p], "mag": mag[p]}, meta={"catalog": ["ZTF"]})
    col = t["mag"]
    if cls in (Local, Table):
        col.unit = "mag"
    col.format = ".3f"
    col.description = "instrumental magnitude"
    col.meta = {"origin": ["dr24"]}
    return t.group_by("id")


def snapshot(t, callback):
    before = input_state(t)
    out, error, notices = evaluate(lambda: t.groups.aggregate(func=callback))
    result = [before, input_state(t), table_state(t, grouped=True), error, notices]
    if out is not None:
        result.append(table_state(out))
        if "mag" in out.colnames:
            assert not np.shares_memory(out["mag"], t["mag"])
            out["mag"][0] = out["mag"][-1]
            if "origin" in (out["mag"].info.meta or {}):
                out["mag"].info.meta["origin"].append("changed")
            result.extend([table_state(out), table_state(t, grouped=True)])
    return result


def paired(factory, callback=CALL, expect=True):
    with rt.use_backend("astropy"):
        old = snapshot(factory(), callback)
    obj = factory()
    scope = rt.accelerate_tables(aggregate=True) if type(obj) in (Table, QTable) else nullcontext()
    with rt.capture_dispatch() as calls, scope:
        new = snapshot(obj, callback)
    assert ORIGINAL == (ColumnGroups.aggregate, TableGroups.aggregate, Table.group_by)
    assert new == old
    assert calls["table.groups.aggregate", "rust", "sigma_clipped_stats"] == int(
        expect and ADMITTED
    )
    return old


@pytest.mark.parametrize("cls", [Table, QTable, Local, LocalQ])
@pytest.mark.parametrize("name", ["original", "local"])
@pytest.mark.parametrize("dtype", ["f4", ">f8", "i4"])
def test_grouped_table_state(cls, name, dtype):
    fn = CALL if name == "original" else stats.sigma_clipped_stats
    obs = paired(lambda: series(cls, dtype, length=4096), fn)
    assert obs[3:5] == [None, []]


@pytest.mark.parametrize("dtype", [">f4", "f8", "i1", "u1", ">i2", "<u2", ">u4"])
def test_integer_widening_and_endianness(dtype):
    assert paired(lambda: series(Table, dtype))[3] is None


def column_sample(kind):
    t = series()
    if kind == "attached":
        return t, t["mag"]
    base = np.array(t["mag"])
    if kind == "unaligned":
        z = np.ndarray(base.shape, base.dtype, buffer=bytearray(1 + base.nbytes), offset=1)
        z[:] = base
    else:
        z = np.repeat(base, 2)[::-2]
    col = Column(z, name="mag", unit="mag", copy=False, meta={"origin": ["ztf"]})
    col.groups._indices = t.groups.indices
    col.flags.writeable = False
    return None, col


@pytest.mark.parametrize("kind", ["attached", "strided", "unaligned"])
def test_column_storage_metadata_and_restore(kind):
    def act():
        parent, col = column_sample(kind)
        b = array_state(col), array_state(col.groups.indices)
        out = col.groups.aggregate(func=CALL)
        assert b == (array_state(col), array_state(col.groups.indices))
        assert not np.shares_memory(out, col)
        old = pickle.dumps(out, protocol=5), array_state(out), sorted(vars(col))
        out[0, 1] = 33
        out.meta["origin"].append("post")
        return old, out.meta, col.meta, array_state(col), parent is None

    old = act()
    with rt.capture_dispatch() as calls, rt.accelerate_tables(columns=True) as s:
        result = act()
    assert old == result and s.restored and s.column_calls == 1
    assert calls["column.groups.aggregate", "rust", "sigma_clipped_stats"] == int(ADMITTED)


@pytest.mark.parametrize(
    "variant",
    [
        "nan",
        "inf",
        "mask",
        "integer64",
        "tiny",
        "huge",
        "matrix",
        "strings",
        "few",
        "oversize",
        "dtypemeta",
        "partial",
        "quantity",
    ],
)
def test_unsupported_inputs_and_warnings(variant):
    def make():
        cls = QTable if variant == "quantity" else Table
        t = series(
            cls,
            count=127 if variant == "few" else 128,
            length=4097 if variant == "oversize" else 33,
        )
        if variant in ("nan", "inf", "tiny", "huge"):
            t["mag"][-1] = dict(nan=np.nan, inf=np.inf, tiny=2.0**-21, huge=2.0**49)[variant]
        elif variant == "mask":
            t["mag"] = MaskedColumn(t["mag"], mask=np.arange(len(t)) % 6 == 2)
            # A completely masked singleton requires Astropy's tuple of
            # masked constants, including any warning during assembly.
            assert np.logical_and.reduceat(t["mag"].mask, t.groups.indices[:-1]).any()
        elif variant == "integer64":
            t["mag"] = np.arange(len(t), dtype=np.int64)
        elif variant == "strings":
            t["mag"] = np.full(len(t), "text")
        elif variant == "matrix":
            t["mag"] = np.ones((len(t), 2))
        elif variant == "quantity":
            t["mag"].unit = "mag"
        elif variant == "dtypemeta":
            t["mag"] = np.ones(len(t), dtype=np.dtype("f8", metadata={"meta": 7}))
        return t

    fn = functools.partial(CALL, sigma=2.0) if variant == "partial" else CALL
    paired(make, fn, False)


def test_warning_as_error_and_partial_failure():
    def act():
        t = series()
        t["mag"][-1] = np.nan
        with warnings.catch_warnings():
            warnings.simplefilter("error", AstropyUserWarning)
            with pytest.raises(TypeError) as caught:
                t["mag"].groups.aggregate(CALL)
            return type(caught.value.__cause__), str(caught.value)

    before = act()
    with rt.accelerate_tables(columns=True):
        assert act() == before
    assert before[0] is AstropyUserWarning


def test_identity_drift_falls_back(monkeypatch):
    col = series()["mag"]
    with rt.capture_dispatch() as calls, rt.accelerate_tables(columns=True):
        with monkeypatch.context() as m:
            m.setattr(CALL, "reduceat", lambda x, i: np.zeros(len(i)), raising=False)
            assert np.all(col.groups.aggregate(CALL) == 0)
        with monkeypatch.context() as m:
            m.setattr(sc, "nanmean", lambda *a, **k: np.float32(-7))
            assert np.all(col.groups.aggregate(CALL)[:, 0] == -7)
        with monkeypatch.context() as m:
            d = list(CALL.__defaults__)
            d[2] = 4.0
            m.setattr(CALL, "__defaults__", tuple(d))
            value = col.groups.aggregate(CALL)
            assert value.tobytes() == ORIGINAL[0](col.groups, CALL).tobytes()
        with np.errstate(over="raise"):
            col.groups.aggregate(CALL)
        with rt.use_backend("astropy"):
            col.groups.aggregate(CALL)
    assert not calls["column.groups.aggregate", "rust", "sigma_clipped_stats"]


def test_disabled_alias_context_thread_and_exception_restoration():
    with pytest.raises(TypeError, match="bool"):
        rt.accelerate_tables(columns=1)
    with rt.accelerate_tables(aggregate=True):
        assert ColumnGroups.aggregate is ORIGINAL[0]
    parent, col = column_sample("attached")
    alias = col.groups.aggregate
    before = alias(CALL)
    ctx = contextvars.copy_context()
    with rt.capture_dispatch() as calls:
        with pytest.raises(LookupError), rt.accelerate_tables(columns=True) as scope:
            late = col.groups.aggregate
            with ThreadPoolExecutor(1) as pool:
                for actual in (pool.submit(late, CALL).result(), ctx.run(late, CALL), alias(CALL)):
                    assert before.tobytes() == actual.tobytes()
            with pytest.raises(TypeError):
                late()
            raise LookupError
        assert scope.restored and scope.column_calls == 1
        assert late(CALL).tobytes() == before.tobytes()
    assert not calls["column.groups.aggregate", "rust", "sigma_clipped_stats"]
    assert parent is not None and ORIGINAL == (
        ColumnGroups.aggregate,
        TableGroups.aggregate,
        Table.group_by,
    )


def test_mixed_reduction_fallback_preserves_warning_order():
    def make():
        t = series()
        t["bad"] = np.full(len(t), "x")
        t["late"] = np.ones(len(t))
        t["late"][-1] = np.nan
        return t

    obs = paired(make)
    assert obs[3] is None and len(obs[4]) == 2


def test_column_descriptor_drift_propagates_and_restores():
    with pytest.raises(RuntimeError, match="descriptor"), rt.accelerate_tables(columns=True) as s:
        ColumnGroups.aggregate = lambda *args: None
    assert s.restored and s.issues
    assert ORIGINAL == (ColumnGroups.aggregate, TableGroups.aggregate, Table.group_by)


def test_disjoint_columns_unmodified_and_recomputed():
    t = series()
    col = t["mag"]
    with rt.capture_dispatch() as calls, rt.accelerate_tables(columns=True):
        a = col.groups.aggregate(CALL)
        saved = a.tobytes()
        col[0] = 123.5
        b = col.groups.aggregate(CALL)
        assert b[0, 0] == 123.5 and a.tobytes() == saved != b.tobytes()
        assert not np.shares_memory(a, b)
    assert calls["column.groups.aggregate", "rust", "sigma_clipped_stats"] == 2 * int(ADMITTED)

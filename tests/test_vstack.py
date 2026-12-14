"""Differential stacking on original public APIs and rastropy imports."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import EarthLocation
from astropy.table import Column, MaskedColumn, QTable, Table, operations, vstack
from astropy.time import Time

import rastropy
from rastropy import _native, accelerate_vstack, capture_dispatch, use_backend
from rastropy.table import _stack
from rastropy.table.operations import vstack as deep

ROUTE = ("table.vstack", "rust", "homogeneous")


def array(x):
    return x.dtype.str, x.strides, x.shape, x.flags.num, type(x.base), np.asarray(x).tobytes()


def state(t):
    cols = []
    for c in t.columns.values():
        initial = sorted(vars(c))
        if type(c) is Time:
            cache = vars(c).get("cache", {})
            extra = (
                c.scale,
                c.format,
                c.in_subfmt,
                c.out_subfmt,
                c.precision,
                c.writeable,
                sorted(cache),
                tuple((k, v is c) for k, v in cache.get("scale", {}).items()),
                array(c._time.jd1),
                array(c._time.jd2),
                array(c.mask) if c.masked else None,
            )
        else:
            extra = (array(c), str(c.info.unit), getattr(c, "format", None))
            if isinstance(c, MaskedColumn):
                extra += (array(c.mask),)
        cols.append(
            (
                type(c),
                initial,
                c.info.name,
                c.info.description,
                repr(c.info.meta),
                c.info.parent_table is t,
                extra,
            )
        )
    return (
        type(t),
        t.masked,
        vars(t).get("_first_colname"),
        sorted(vars(t)),
        repr(t.meta),
        t.colnames,
        cols,
    )


def compare(factory, *, native=True, change=False, method=vstack, **kw):
    def run(accel):
        inputs = factory()
        with warnings.catch_warnings(record=True) as caught, capture_dispatch() as calls:
            warnings.simplefilter("always")
            with accelerate_vstack() if accel and method is vstack else nullcontext():
                try:
                    out = (method if accel else vstack)(inputs, **kw)
                except Exception as e:
                    result = (type(e), str(e), type(e.__cause__), type(e.__context__))
                else:
                    result = [state(out)]
                    if change:
                        for name in out.colnames:
                            col = out[name]
                            for t in inputs:
                                other = t[name]
                                if type(col) is Time:
                                    for part in ("jd1", "jd2"):
                                        assert not np.shares_memory(
                                            getattr(col, part), getattr(other, part)
                                        )
                                else:
                                    assert not np.shares_memory(col, other)
                            if type(col) is Time:
                                _ = col.tai
                                col[0] = col[-1]
                                result.append(array(col.mjd))
                            else:
                                col[0] = col[-1]
                            if col.info.meta is None:
                                col.info.meta = {}
                            col.info.meta["changed"] = 1
                        out.meta["output"] = 1
                        result.append(state(out))
            records = [(w.category, str(w.message), w.filename, w.lineno) for w in caught]
        return (result, records, [state(t) for t in inputs]), calls

    expected, _ = run(False)
    actual, routes = run(True)
    assert expected == actual
    assert routes[ROUTE] == int(native)


@pytest.mark.parametrize(
    "dtype",
    [
        "?",
        "i1",
        "u1",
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
        "f2",
        ">f2",
        "f4",
        ">f4",
        "f8",
        ">f8",
        "c8",
        ">c8",
        "c16",
        ">c16",
    ],
)
@pytest.mark.parametrize("shape", [(), (2,), (2, 3)])
@pytest.mark.parametrize("kind", ["inner", "outer", "exact"])
def test_all_physical_bits_and_shapes(dtype, shape, kind):
    def make():
        rng = np.random.default_rng(90)
        out = []
        for n in (0, 19, 4069, 0, 8):
            data = np.empty((n, *shape), dtype=dtype)
            data.reshape(-1).view(np.uint8)[:] = np.frombuffer(rng.bytes(data.nbytes), np.uint8)
            if dtype == "?":
                data[...] = data != 0
            x = Table([data], names=["a"], copy=False)
            x["a"].flags.writeable = False
            out.append(x)
        return out

    compare(make, join_type=kind, change=True)


def observations(n=4096, scale="tt", fmt="mjd", cls=Table):
    out = []
    for k, size in enumerate((n // 2, 0, n - n // 2)):
        t = cls()
        tm = Time(57_753.0 + k + np.arange(size) / 10000, format="mjd", scale=scale, precision=8)
        tm.format = fmt
        tm.info.description = "event epoch"
        tm.info.meta = {"origin": [k]}
        t["time"] = tm
        t["x"] = np.arange(size, dtype=">i4")
        t.meta = {"data": [k], "nested": {"target": "alpha"}}
        t["x"].meta = {"order": [k]}
        if k == 2:
            t = t[["x", "time"]]
            t["time"].format = "jd"
        t["time"]._time.jd2.flags.writeable = False
        _ = t["time"].mjd
        out.append(t)
    return out


@pytest.mark.parametrize("fmt", ["mjd", "jd", "iso", "isot", "fits", "yday"])
@pytest.mark.parametrize("scale", ["utc", "tt", "tai", "tdb", "tcg", "tcb"])
def test_time_state_and_future_writes(fmt, scale):
    compare(lambda: observations(scale=scale, fmt=fmt), change=True)


@pytest.mark.parametrize("cls", [Table, rastropy.table.Table, QTable, rastropy.table.QTable])
@pytest.mark.parametrize("method", [vstack, rastropy.table.vstack, deep])
def test_imports_and_duplicate_sources(cls, method):
    assert deep is rastropy.table.vstack
    assert inspect.signature(method) == inspect.signature(vstack)

    def make():
        data = observations(cls=cls)
        return [data[0], *data]

    compare(make, method=method, change=True)


@pytest.mark.parametrize("n", [0, 1, 4095, 4096, 4097, 16513])
def test_row_threshold(n):
    compare(lambda: observations(n), native=n >= 4096)


@pytest.mark.parametrize("policy", ["warn", "error", "silent", "unknown"])
@pytest.mark.parametrize("attr", ["description", "meta", "unit", "time", "table"])
def test_conflicting_info_and_warnings(policy, attr):
    def make():
        x = observations()
        for i, t in enumerate(x):
            if attr == "table":
                t.meta["name"] = str(i)
            elif attr == "time":
                t["time"].info.description = str(i)
            elif attr == "meta":
                t["x"].meta["target"] = i
            elif attr == "description":
                t["x"].description = str(i)
            else:
                t["x"].unit = u.m if i == 0 else u.s
        return x

    compare(
        make,
        native=policy in ("warn", "silent") or (attr == "table" and policy == "error"),
        metadata_conflicts=policy,
    )


@pytest.mark.parametrize(
    "scenario",
    [
        "different",
        "missing",
        "shape",
        "mask",
        "time_mask",
        "time_scale",
        "location",
        "strided",
        "object",
        "structured",
        "unicode",
        "index",
        "formatted",
        "table_subclass",
        "column_subclass",
        "quantity",
        "time_location_mismatch",
        "mix_table",
    ],
)
def test_reference_paths_and_failures(scenario):
    class UserTable(Table):
        pass

    class UserColumn(Column):
        pass

    def make():
        data = observations()
        t = data[0]
        if scenario == "different":
            t.replace_column("x", t["x"].astype(float))
        elif scenario == "missing":
            t.remove_column("x")
        elif scenario == "shape":
            t.replace_column("x", np.zeros((len(t), 2), dtype=">i4"))
        elif scenario == "mask":
            t.replace_column("x", MaskedColumn(t["x"]))
            t["x"].mask[0] = True
        elif scenario == "time_mask":
            t["time"].writeable = True
            t["time"][0] = np.ma.masked
        elif scenario == "time_scale":
            t.replace_column("time", t["time"].tai)
        elif scenario in ("location", "time_location_mismatch"):
            loc = EarthLocation.from_geocentric(0, 0, 0, unit=u.m)
            for a in data if scenario == "location" else [t]:
                a.replace_column("time", Time(a["time"].mjd, format="mjd", location=loc))
        elif scenario == "strided":
            return [t[::-1], data[-1]]
        elif scenario in ("object", "structured", "unicode"):
            dt = dict(object=object, structured=[("key", "i8")], unicode="U4")[scenario]
            return [Table([np.zeros(2100, dtype=dt)], names=["x"]) for _ in range(2)]
        elif scenario == "index":
            t.add_index("x")
        elif scenario == "formatted":
            t["x"].format = "08d"
        elif scenario == "table_subclass":
            return list(map(UserTable, data))
        elif scenario == "column_subclass":
            t.replace_column("x", UserColumn(t["x"]))
        elif scenario == "quantity":
            return [QTable(dict(q=np.ones(2100) * u.m)) for _ in range(2)]
        elif scenario == "mix_table":
            data[0] = QTable(t)
        return data

    compare(make, native=False, join_type="exact")


def test_exception_restoration_and_other_contexts(monkeypatch):
    before = operations._vstack
    tables = observations()
    with pytest.raises(ValueError), accelerate_vstack():
        assert operations._vstack is not before
        vstack([])
    assert operations._vstack is before
    with accelerate_vstack(), capture_dispatch() as calls:
        installed = operations._vstack
        with accelerate_vstack():
            vstack(tables)
        with use_backend("astropy"):
            vstack(tables)
        with ThreadPoolExecutor(1) as pool:
            pool.submit(copy_context().run, vstack, tables).result()
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        vstack(tables)
    assert calls[ROUTE] == 1
    assert operations._vstack is before
    with capture_dispatch() as off:
        installed(tables, "outer", "warn")
        rastropy.table.vstack(tables)
    assert not off[ROUTE]


def test_external_patch_is_retained(monkeypatch):
    def other(*args):
        raise LookupError

    with monkeypatch.context() as ctx:
        ctx.setattr(operations, "_vstack", operations._vstack)
        with accelerate_vstack():
            operations._vstack = other
        assert operations._vstack is other


def test_memory_guard(monkeypatch):
    monkeypatch.setattr(_stack, "_MAX_BYTES", 4096 * 20 - 1)
    compare(observations, native=False)
    monkeypatch.setattr(_stack, "_MAX_BYTES", 4096 * 20)
    compare(observations)


@pytest.mark.parametrize("swap", [1, 2, 4, 8])
def test_native_unaligned_readonly_repeated_chunks(swap):
    x = np.arange(257, dtype="u1")[1:]
    x.flags.writeable = False
    y = _native.stack_bytes([x, x[:0], x], swap)
    expected = np.tile(x.reshape(-1, swap)[:, ::-1].ravel(), 2)
    assert y.tobytes() == expected.tobytes()
    assert not np.shares_memory(y, x)
    with pytest.raises((TypeError, ValueError)):
        _native.stack_bytes([x, x[::2]], swap)


def test_native_invalid():
    x = np.arange(8, dtype="u1")
    for data, width in (([], 1), ([x], 1), ([x, x], 0), ([x, x], 3), ([x[:3], x[:1]], 4)):
        with pytest.raises(ValueError):
            _native.stack_bytes(data, width)
    with pytest.raises(TypeError):
        _native.stack_bytes([x, x.view("u2")], 1)


def test_identity_and_validation():
    table = observations()[0]
    with accelerate_vstack():
        assert vstack(table) is table
        assert vstack([table]) is table
        with pytest.raises(TypeError, match="accidentally"):
            vstack(table, table)
        with pytest.raises(ValueError, match="join_type"):
            vstack([table, table], "invalid")


def test_leap_second_with_repeated_boundaries():
    def make():
        labels = ["2016-12-31T23:59:59", "2016-12-31T23:59:60", "2017-01-01T00:00:00"]
        t = Table({"t": Time(labels * 1400, format="isot", scale="utc")})
        return [t[:2], t[2:223], t[223:]]

    compare(make, change=True)


def test_unaligned_and_zero_width_columns():
    def make():
        raw = np.arange(4096 * 4 + 1, dtype="u1")
        a = raw[1:].view(">i4")
        assert not a.flags.aligned
        t = Table(dict(a=a, z=np.empty((4096, 0))), copy=False)
        return [t[:1], t[1:]]

    compare(make, change=True)


def test_little_endian_extremes():
    def make():
        bits = np.array(
            [
                0,
                1 << 63,
                0x7FF0000000000000,
                0xFFF0000000000000,
                0x7FF8000000000012,
                0x7FF0000000000024,
                1,
            ],
            dtype=np.uint64,
        )
        t = Table({"x": np.tile(bits.view(np.float64), 601)})
        return [t[:2111], t[2111:]]

    compare(make)


def test_pickle_public_and_reference_aliases():
    import pickle

    assert deep.__module__ == "rastropy.table"
    assert deep.__wrapped__ is vstack
    for fn in (deep, rastropy.table.vstack, vstack):
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            assert pickle.loads(pickle.dumps(fn, protocol=protocol)) is fn


@pytest.mark.parametrize("code", list("hHiIlLqQefdFD"))
@pytest.mark.parametrize("order", ["<", ">"])
@pytest.mark.parametrize("shape", [(), (2, 3)])
def test_per_chunk_endianness_bits_and_parent(code, order, shape):
    def make():
        rng = np.random.default_rng(102)
        other = ">" if order == "<" else "<"
        tables = []
        for native, n in [(order, 1), (other, 0), (other, 4094), (order, 3)]:
            dt = np.dtype(native + code)
            raw = rng.bytes(1 + n * dt.itemsize * int(np.prod(shape)))
            array = np.frombuffer(raw, offset=1, dtype=dt).reshape(n, *shape)
            tables.append(Table(dict(a=array), copy=False))
        return tables

    compare(make, change=True)
    inputs = make()
    ref = vstack(inputs)
    out = deep(inputs)
    assert out["a"].dtype.char == ref["a"].dtype.char == code
    assert array(out["a"].base) == array(ref["a"].base)
    assert out["a"].base.flags.owndata


@pytest.mark.parametrize("unit", [None, u.deg, u.MeV])
@pytest.mark.parametrize("cls", [Table, rastropy.table.Table, QTable, rastropy.table.QTable])
def test_numeric_array_is_the_final_owner(monkeypatch, unit, cls):
    def make():
        tables = [cls({"flux": np.ones(2100, dtype=order + "f4")}) for order in (">", "<")]
        for t in tables:
            t["flux"].unit = unit
        return tables

    # QTable upgrades a Column to Quantity when its unit is set.
    quantity = unit is not None and issubclass(cls, QTable)
    assert isinstance(make()[0]["flux"], u.Quantity) == quantity
    compare(make, change=True, native=not quantity)
    produced = []
    native = _native.stack_array

    def record(*args):
        data = native(*args)
        produced.append(data)
        return data

    monkeypatch.setattr(_stack, "_ARRAY", record)
    monkeypatch.setattr(_native, "stack_array", record)
    inputs = make()
    result = deep(inputs)
    assert len(produced) == int(not quantity)
    if not quantity:
        assert result["flux"].base is produced[0]
        result["flux"][0] = 72
        assert produced[0][0] == 72 and inputs[0]["flux"][0] == 1


@pytest.mark.parametrize("codes", [("l", "q"), ("L", "Q"), ("f", "i"), ("d", "F")])
def test_same_width_different_types_delegate(codes):
    compare(lambda: [Table(dict(a=np.zeros(2050, dtype=d))) for d in codes], native=False)


def test_mixed_endian_merges_and_exceptions():
    def make():
        tables = []
        for idx, order in enumerate(("<", ">", "<")):
            t = Table(dict(a=np.zeros(1400, dtype=order + "f8")))
            t["a"].unit = [u.MeV, u.GeV, u.MeV][idx]
            t["a"].meta = {"telescope": idx, "history": [idx]}
            t["a"].description = str(idx)
            tables.append(t)
        return tables

    for policy in ("warn", "silent", "error"):
        compare(make, change=True, metadata_conflicts=policy, native=policy != "error")


def test_native_direct_array_contract():
    data = np.arange(33, dtype="B")[1:]
    data.flags.writeable = False
    out = _native.stack_array([data, data], [True, False], "D", (2, 2))
    assert out.base is None and out.flags.owndata
    assert out.tobytes() == data.reshape(-1, 8)[:, ::-1].tobytes() + data.tobytes()
    assert not np.shares_memory(out, data)
    # Disallow incomplete complex pairs, even when total bytes look valid.
    for chunks, flags, code, shape in [
        ([data], [False], "d", (4,)),
        ([data] * 2, [False], "d", (8,)),
        ([data] * 2, [False] * 2, "O", (8,)),
        ([data] * 2, [False] * 2, "d", (7,)),
        ([data] * 2, [False] * 2, "d", (2**62, 4)),
        ([data[:8], data[8:]], [True] * 2, "D", (2,)),
        ([data[::2], data], [True] * 2, "d", (6,)),
        ([data] * 2, [True] * 2, "d", (8, *([1] * 64))),
        ([data] * 65537, [True] * 65537, "B", (65537 * 32,)),
    ]:
        with pytest.raises(ValueError):
            _native.stack_array(chunks, flags, code, shape)
    with pytest.raises(TypeError):
        _native.stack_array([data, data.view("i4")], [True, False], "d", (8,))


def test_replaced_allocator_bypasses_scope(monkeypatch):
    monkeypatch.setattr(_native, "stack_array", None)
    compare(observations, native=False)

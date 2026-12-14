"""ECSV exports use the same Astropy header, metadata and stream contract."""

from __future__ import annotations

import io
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.io import ascii
from astropy.io.ascii.ecsv import Ecsv, EcsvData
from astropy.table import MaskedColumn, QTable, Table
from astropy.time import Time
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy
from rastropy import _native
from rastropy.table import QTable as FastQTable
from rastropy.table import Table as FastTable

N = 4096
ACCEPT = ("table.write.ecsv", "rust", "scalar rows")
DECLINE = ("table.write.ecsv", "astropy", "reference")


class Stream(io.StringIO):
    def __init__(self, fail=None):
        super().__init__("original prefix\n")
        self.seek(0, 2)
        self.fail = fail
        self.events = []

    def write(self, payload):
        self.events.append((self.tell(), type(payload), payload))
        if len(self.events) == self.fail:
            raise OSError("observed stream failure")
        return super().write(payload)


def state(table):
    parts = []
    for k in table.colnames:
        col = table[k]
        mask = getattr(col, "mask", None)
        parts.append(
            (
                type(col),
                id(col),
                col.dtype.str,
                col.strides,
                col.flags.num,
                np.asarray(col).tobytes(),
                None if mask is None else mask.tobytes(),
                str(col.unit),
                col.description,
                col.format,
                repr(col.meta),
                tuple(col.indices),
                hasattr(col, "str_vals"),
            )
        )
        assert col.parent_table is table
    return table.colnames, repr(table.meta), parts


def exercise(t, scope=False, fail=None, **kwargs):
    before = state(t)
    out = Stream(fail)
    with warnings.catch_warnings(record=True) as seen, rastropy.capture_dispatch() as calls:
        warnings.simplefilter("always")
        try:
            with rastropy.accelerate_ecsv() if scope else nullcontext():
                ret = t.write(out, **kwargs)
        except (ValueError, TypeError, OSError, RuntimeError) as e:
            result = (type(e), str(e))
        else:
            assert ret is None
            result = None
    assert state(t) == before
    return (
        out.events,
        out.getvalue(),
        out.tell(),
        out.closed,
        result,
        [(w.category, str(w.message)) for w in seen],
    ), calls


def compare(data, expected=ACCEPT, *, fail=None, **kw):
    kw.setdefault("format", "ascii.ecsv")
    oracle = Table(data, copy=False)
    native = FastTable(data, copy=False)
    ref, off = exercise(oracle, fail=fail, **kw)
    assert not off
    for t, scope in [(native, False), (oracle, True)]:
        got, counts = exercise(t, scope=scope, fail=fail, **kw)
        assert got == ref
        assert counts == ({expected: 1} if expected is not None else {})
    assert "write" not in vars(EcsvData)
    return ref


@pytest.mark.parametrize(
    "code",
    [
        "i1",
        "u1",
        "<i2",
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
        "?",
    ],
)
@pytest.mark.parametrize("sep", [" ", ","])
def test_integer_limits(code, sep):
    if code == "?":
        a = np.resize([False, True, False], N)
    else:
        info = np.iinfo(code)
        a = np.resize(
            np.array([info.min, info.max, 0, 1, info.max - 1, info.min + 1], dtype=code), N
        )
    a.flags.writeable = False
    result = compare({"run": a}, delimiter=sep)
    assert result[4] is None and len(result[0]) == 2


@pytest.mark.parametrize("code", ["f4", ">f4", "f8", ">f8"])
@pytest.mark.parametrize("order", ["plain", "negative", "sliced", "unaligned", "constant"])
def test_float_storage_and_notation(code, order):
    d = np.dtype(code)
    rng = np.random.default_rng(82)
    v = rng.standard_normal(2 * N + 3).astype(d)
    f = np.finfo(d)
    v[:15] = [
        0.0,
        -0.0,
        np.nan,
        -np.nan,
        np.inf,
        -np.inf,
        f.smallest_subnormal,
        f.tiny,
        f.max,
        1e-4,
        1e-5,
        1e6,
        1e16,
        1.005,
        0.00009999999999999,
    ]
    if order == "negative":
        v = v[::-1]
    if order == "sliced":
        v = v[::2]
    if order == "constant":
        v = np.broadcast_to(v[2:3], (N,))
    if order == "unaligned":
        b = np.ndarray(v.shape, dtype=d, buffer=bytearray(v.nbytes + 1), offset=1)
        b[:] = v
        v = b
    v.flags.writeable = False
    compare({"flux": v})


@pytest.mark.parametrize("code", ["S26", "U26"])
@pytest.mark.parametrize("sep", [" ", ","])
@pytest.mark.parametrize("masked", [False, True])
def test_string_quoting_and_mask(code, sep, masked):
    values = [
        "",
        " ",
        " \ta\t ",
        "#test",
        "a b",
        'abc"d',
        ",",
        "a\rb",
        "\nx",
        "tab\tx",
        "z\0q",
        '""',
    ]
    if code.startswith("U"):
        values += ["α Cen A", "Δλ", "北极星", "🪐", "π\u2003"]
    a = np.resize(np.array(values, dtype=code), N + 3)
    c = MaskedColumn(a, mask=np.arange(a.size) % 7 == 3) if masked else a
    # A single comma-delimited empty field also needs quotes.
    compare({"label": c}, delimiter=sep)
    compare({"label": c, "row": np.arange(len(c))}, delimiter=sep)


@pytest.mark.parametrize("sep", [" ", ","])
@pytest.mark.parametrize("mode", ["some", "all", "none", "combined"])
def test_catalog_with_metadata(mode, sep):
    a = np.arange(N, dtype="f4")
    mask = {"some": a % 17 == 0, "all": a >= 0, "none": a < 0, "combined": a % 3 == 0}[mode]
    c = MaskedColumn(
        a, mask=mask, unit=u.mJy, description="Gaia α", format="%.3g", meta={"field": [0, 1]}
    )
    t = Table(
        {"#source": np.arange(N, dtype="u8"), "measured flux": c, "flag": a % 3 == 0},
        meta={"observer": "S. 蔡", "comments": ["original data"]},
    )
    result = compare(t, delimiter=sep, exclude_names=["flag"], formats={"ignored": "%.3f"})
    assert result[-1] and result[4] is None
    restored = Table.read(result[0][0][2] + "\n", format="ascii.ecsv")
    assert len(restored) == N and restored["measured flux"].unit == u.mJy
    np.testing.assert_array_equal(np.ma.getmaskarray(restored["measured flux"]), mask)


@pytest.mark.parametrize(
    "mode",
    [
        "small",
        "empty",
        "float16",
        "object",
        "matrix",
        "legacy",
        "custom_quote",
        "preserve_spaces",
        "removed",
        "sentinel",
        "signal32",
        "signal64",
        "nonascii",
    ],
)
def test_guarded_delegation(mode, monkeypatch):
    size = {"small": N - 1, "empty": 0}.get(mode, N)
    a = np.arange(size, dtype="f8")
    kw = {}
    if mode == "float16":
        a = a.astype("f2")
    if mode == "object":
        a = a.astype(object)
    if mode == "matrix":
        a = a.reshape(-1, 1)
    if mode == "custom_quote":
        kw["quotechar"] = "'"
    if mode == "preserve_spaces":
        kw["strip_whitespace"] = False
    if mode == "removed":
        monkeypatch.setattr(_native, "ecsv_rows", None)
    if mode == "sentinel":
        a = np.full(N, "row", dtype="U20")
        a[-1] = "2b=48Av%0-V3p>bX"
    if mode == "signal32":
        a = a.astype("f4")
        a.view("u4")[-1] = 0x7F800023
    if mode == "signal64":
        a.view("u8")[-1] = 0x7FF0000000000023
    if mode == "nonascii":
        a = np.full(N, b"abc")
        a[-1] = b"\xff"
    with np.printoptions(legacy="1.25") if mode == "legacy" else nullcontext():
        compare({"value": a}, DECLINE, **kw)


@pytest.mark.parametrize("number", [1, 2])
def test_stream_failure_order(number):
    result = compare({"a": np.arange(N)}, fail=number)
    assert result[4] == (OSError, "observed stream failure")
    assert len(result[0]) == number and result[3] is False


@pytest.mark.parametrize(
    "kw", [{"delimiter": "\t"}, {"delimiter": ";"}, {"writer_cls": Ecsv}, {"bad_keyword": 1}]
)
def test_early_failure(kw):
    result = compare({"i": np.arange(N)}, None, **kw)
    assert result[4] and not result[0]


@pytest.mark.parametrize("fmt", ["ascii.ecsv", "ecsv", None])
@pytest.mark.parametrize("classes", [(Table, FastTable), (QTable, FastQTable)])
def test_disk_roundtrip_and_refusal(tmp_path, fmt, classes):
    cols = {"mjd": np.linspace(58123, 58124, N) * u.day, "flux": np.arange(N) * u.mJy}
    path = tmp_path / "visits.ecsv"
    kwargs = {"format": fmt} if fmt else {}
    ref, local = [cls(cols) for cls in classes]
    ref.write(path, **kwargs)
    expected = path.read_bytes()
    with pytest.raises(OSError) as exc:
        ref.write(path, **kwargs)
    with pytest.raises(OSError) as got:
        local.write(path, **kwargs)
    assert str(exc.value) == str(got.value) and path.read_bytes() == expected
    with rastropy.capture_dispatch() as log:
        local.write(path, overwrite=True, **kwargs)
    assert path.read_bytes() == expected and log == {ACCEPT: 1}
    assert classes[0].read(path, format="ascii.ecsv")["flux"].unit == u.mJy


@pytest.mark.parametrize("kind", ["sky", "time", "data_mask"])
def test_original_mixin_encoding(kind):
    values = np.linspace(0.0, 1.0, N)
    a = {
        "sky": lambda: SkyCoord(values, values, unit="deg"),
        "time": lambda: Time(values + 59000, format="mjd"),
        "data_mask": lambda: MaskedColumn(values, mask=values < 0.2),
    }[kind]()
    t = QTable({"sample": a})
    kw = {"serialize_method": "data_mask"} if kind == "data_mask" else {}
    out = io.StringIO()
    t.write(out, format="ascii.ecsv", **kw)
    result = io.StringIO()
    with rastropy.capture_dispatch() as log, rastropy.accelerate_ecsv():
        t.write(result, format="ascii.ecsv", **kw)
    assert out.getvalue() == result.getvalue() and log
    assert type(QTable.read(result.getvalue(), format="ascii.ecsv")["sample"]) is type(a)


def test_retained_writer_and_scope_restoration():
    t = Table({"value": np.arange(N)})
    writer = ascii.get_writer(writer_cls=Ecsv)
    with (
        pytest.raises(RuntimeError, match="exit check"),
        rastropy.accelerate_ecsv(),
        rastropy.capture_dispatch() as log,
    ):
        lines = writer.write(t.copy())
        assert len(lines) > N and writer.data.cols[0].str_vals[-1] == str(N - 1)
        assert writer.data.splitter.csv_writer is not None and not log
        with rastropy.accelerate_ecsv():
            ascii.write(t, io.StringIO(), format="ecsv")
        assert log == {ACCEPT: 1}
        raise RuntimeError("exit check")
    assert "write" not in vars(EcsvData)


def test_original_alias_and_context_isolation(monkeypatch):
    t = Table({"value": np.arange(N)})
    saved = t.write

    def call():
        with rastropy.capture_dispatch() as counts:
            saved(io.StringIO(), format="ascii.ecsv")
        return counts

    assert not call()
    with rastropy.accelerate_ecsv():
        assert call() == {ACCEPT: 1}
        assert not Context().run(call)
        with ThreadPoolExecutor(1) as worker:
            assert not worker.submit(copy_context().run, call).result()
        with rastropy.use_backend("astropy"):
            assert not call()
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        assert not call()
    assert not call()


@pytest.mark.parametrize(
    "case",
    [
        "length",
        "shape",
        "stride",
        "width",
        "negative",
        "mask",
        "kind",
        "dtype",
        "count",
        "delimiter",
    ],
)
def test_private_bad_buffer(case):
    a = np.arange(32, dtype="u1")
    mask = np.zeros(4, dtype="u1")
    spec = ["f", 8, a, mask]
    n = 4
    if case == "length":
        spec[2] = a[:-1]
    if case == "shape":
        spec[2] = a.reshape(4, 8)
    if case == "stride":
        spec[2] = a[::-1]
    if case == "width":
        spec[1] = 2
    if case == "negative":
        spec[1] = -1
    if case == "mask":
        spec[3] = mask[1:]
    if case == "kind":
        spec[0] = "i4"
    if case == "dtype":
        spec[2] = a.view("i1")
    if case == "count":
        n = 0
    for v in (a, mask):
        v.flags.writeable = False
    with pytest.raises((TypeError, ValueError, OverflowError)):
        _native.ecsv_rows([tuple(spec)], n, ";" if case == "delimiter" else " ")
    assert a.tobytes() == bytes(range(32)) and not mask.any()


@given(st.binary(min_size=32, max_size=2048), st.sampled_from([4, 8]))
@settings(max_examples=120, deadline=None)
def test_floating_fields(bits, width):
    a = np.frombuffer(bits, dtype="u1", count=len(bits) // width * width)
    actual = _native.ecsv_rows([("f", width, a, None)], len(a) // width, " ")
    if actual is not None:
        assert actual == "\n".join(map(str, a.view("f" + str(width))))

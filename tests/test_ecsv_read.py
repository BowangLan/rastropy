"""Observe public ASCII reader behavior including masks, stream and registry state."""

from __future__ import annotations

import csv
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
from astropy.io.ascii.ecsv import Ecsv
from astropy.table import MaskedColumn, QTable, Table
from astropy.time import Time
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy
from rastropy import _native
from rastropy.table import QTable as FastQTable
from rastropy.table import Table as FastTable

N = 4096
RUST = {("table.read.ecsv", "rust", "scalar columns"): 1}
REF = {("table.read.ecsv", "astropy", "reference"): 1}


def text_for(table, **kw):
    output = io.StringIO()
    table.write(output, format="ascii.ecsv", **kw)
    return output.getvalue()


def document(dtype, items, n=N):
    header = f"# %ECSV 1.0\n# ---\n# datatype:\n# - {{name: flux, datatype: {dtype}}}\nflux\n"
    return header + "".join(items[i % len(items)] + "\n" for i in range(n))


def snapshot(t):
    columns = []
    for name, c in t.columns.items():
        # SkyCoord and Time carry an independent representation. Compare
        # component bytes rather than pointers in their object arrays.
        if isinstance(c, Time):
            values = (c.jd1.tobytes(), c.jd2.tobytes(), c.scale, c.format, c.precision)
        elif isinstance(c, SkyCoord):
            values = (c.frame.name, c.ra.deg.tobytes(), c.dec.deg.tobytes())
        else:
            arr = np.asarray(c)
            values = (
                arr.dtype.str,
                arr.shape,
                arr.strides,
                arr.flags.num,
                arr.tobytes() if not arr.dtype.hasobject else repr(arr.tolist()),
            )
        if hasattr(c, "parent_table"):
            assert c.parent_table is t
        columns.append(
            (
                name,
                type(c),
                values,
                str(c.info.unit),
                c.info.name,
                c.info.format,
                c.info.description,
                repr(c.info.meta),
                np.ma.getmaskarray(c).tobytes(),
                repr(getattr(c, "fill_value", None)),
                repr(getattr(c, "hardmask", None)),
                getattr(c, "_sharedmask", None),
            )
        )
    return repr(t.meta), t.colnames, len(t), t.masked, len(t.indices), columns


def run(cls, source, scope, kw):
    with rastropy.capture_dispatch() as calls, warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        with rastropy.accelerate_ecsv() if scope else nullcontext():
            try:
                got = cls.read(source, **kw)
            except Exception as exc:
                value = ("error", type(exc), str(exc))
            else:
                assert type(got) is cls
                value = ("ok", snapshot(got))
        trace = ascii.get_read_trace()
        for row in trace:
            if "dt" in row:
                assert row.pop("dt").endswith(" ms")
    assert "read" not in vars(Ecsv)
    return (value, [(w.category, str(w.message)) for w in seen], trace), calls


def compare(text, expected=RUST, classes=(Table, FastTable), **kw):
    kw.setdefault("format", "ascii.ecsv")
    ref, calls = run(classes[0], text, False, kw)
    assert not calls
    for cls, scope in ((classes[0], True), (classes[1], False)):
        result, log = run(cls, text, scope, kw)
        assert result == ref
        assert log == expected
    return ref[0]


@pytest.mark.parametrize("code", ["i1", "i2", "i4", "i8", "u1", "u2", "u4", "u8", "f4", "f8", "?"])
@pytest.mark.parametrize("sep", [" ", ","])
@pytest.mark.parametrize("mask", [False, True])
def test_scalar_range(code, sep, mask):
    if code == "?":
        vals = [True, False]
    elif code[0] == "f":
        f = np.finfo(code)
        vals = [0.0, -0.0, -np.inf, np.inf, np.nan, 0.0001, 1.00012, 1e6, -1.55, 1.2e-20]
        if code == "f8":
            vals.extend([f.tiny, f.smallest_subnormal, f.max])
    else:
        f = np.iinfo(code)
        vals = [f.min, f.max, f.min + 1, f.max - 1, 0, 1]
    a = np.resize(np.array(vals, dtype=code), N + 2)
    if mask:
        a = MaskedColumn(
            a,
            mask=np.arange(len(a)) % 17 == 2,
            description="source brightness",
            meta={"origin": "ZTF"},
        )
    t = Table({"id": np.arange(len(a)), "flux": a}, meta={"observer": "S. 蔡", "seq": [1, 2]})
    assert compare(text_for(t, delimiter=sep))[0] == "ok"


@pytest.mark.parametrize("sep", [" ", ","])
@pytest.mark.parametrize("mask_style", ["data_mask", "null_value"])
@pytest.mark.parametrize("layout", ["lf", "crlf", "no_final_lf", "extra_comments"])
def test_labels_and_mask_modes(sep, mask_style, layout):
    labels = ["A", "α Centauri", "北极星", "", '"a"b', ",", " #x", "a\tb", "🪐", "x \t"]
    col = MaskedColumn(np.resize(labels, N), mask=np.arange(N) % 9 == 1)
    t = Table({"#source name": np.arange(N), "label": col, "flag": np.arange(N) % 3 == 2})
    text = text_for(t, delimiter=sep, serialize_method=mask_style)
    if layout == "crlf":
        text = text.replace("\n", "\r\n")
    if layout == "no_final_lf":
        text = text.rstrip("\n")
    if layout == "extra_comments":
        text = text.replace("\n71" + sep, "\n  \n # comment\n71" + sep)
    assert compare(text)[0] == "ok"


@pytest.mark.parametrize("cls", [True, False])
@pytest.mark.parametrize("mixin", ["time", "sky", "unit", "masked", "integer"])
def test_mixin_and_column_info(mixin, cls):
    x = np.linspace(1, 2, N)
    col = {
        "time": lambda: Time(x + 59000, format="mjd"),
        "sky": lambda: SkyCoord(x, x, unit="deg"),
        "unit": lambda: x * u.mJy,
        "masked": lambda: MaskedColumn(x, mask=x < 1.4, unit="mag"),
        "integer": lambda: np.arange(N),
    }[mixin]()
    t = QTable({"obj": col}, meta={"purpose": "photometry"})
    assert (
        compare(text_for(t), classes=(QTable, FastQTable) if cls else (Table, FastTable))[0] == "ok"
    )


@pytest.mark.parametrize(
    "items,dtype",
    [
        (["1.00000005960464477539062501", "-nan", "inf", "-inf", "-0", "-0.0"], "float32"),
        (["+2", "0", "-0", "-30"], "int32"),
        (["True", "False", "1", "0", '""'], "bool"),
        (['"a a"', '""', '"""q"""'], "string"),
        (["3.5e-14", "-0.00", "14.01", "-1.25e+32"], "float64"),
        (["000000000000000000123456", "-001"], "int64"),
        (["-0", "-0.125", "1.00000000000001", "-0.00000000000001"], "float64"),
    ],
)
def test_original_scalar_spellings(items, dtype):
    assert compare(document(dtype, items))[0] == "ok"


@pytest.mark.parametrize(
    "dtype,final",
    [
        ("float32", "bad"),
        ("float64", "1 2"),
        ("int8", "128"),
        ("uint16", "-1"),
        ("int64", "12345678901234567890"),
        ("int64", "1" * 4500),
        ("bool", "false"),
        ("float64", "1_2.3"),
        ("float32", "1e89"),
        ("float32", "1.4e-45"),
        ("float16", "1.5"),
        ("string", '"two\nlines"'),
        ("string", '"unterminated'),
        ("int32", "1\x852"),
        ("float64", "1\v2"),
        ("float32", "1\u20282"),
    ],
)
def test_decline_at_end_without_losing_rows(dtype, final):
    start = "True" if dtype == "bool" else "3"
    result = compare(document(dtype, [start]) + final + "\n", expected=REF)
    if final in ("bad", "128", "-1", "false", "1 2"):
        assert result[0] == "error"


@pytest.mark.parametrize(
    "n,enabled", [(0, False), (1, False), (4095, False), (4096, True), (4097, True)]
)
def test_threshold(n, enabled):
    text = document("int32", ["123"], n)
    expected = RUST if enabled else (REF if len(text) >= 8192 else {})
    assert compare(text, expected)[0] == "ok"


@pytest.mark.parametrize(
    "option",
    [
        "names",
        "include_names",
        "exclude_names",
        "fill_values",
        "data_start",
        "data_end",
        "delimiter",
    ],
)
def test_custom_read_options(option):
    t = Table({"row": np.arange(N), "flag": np.arange(N) % 2 == 1, "z": np.arange(N) * 0.1})
    opts = dict(
        names=["i", "b", "f"],
        include_names=["flag", "z"],
        exclude_names=["row"],
        fill_values=[("1", "0")],
        data_start=3,
        data_end=203,
        delimiter=" ",
    )
    expected = {} if option in ("fill_values", "data_start", "data_end") else RUST
    compare(text_for(t), expected, **{option: opts[option]})


def test_projected_mask_failure_is_preserved():
    t = Table({"row": np.arange(N), "flux": MaskedColumn(np.ones(N), mask=np.arange(N) == 2)})
    out = compare(text_for(t), REF, include_names=["flux"])
    assert out[0] == "error" and "failed to convert" in out[2]


@pytest.mark.parametrize("fmt", ["ascii.ecsv", None])
@pytest.mark.parametrize("zipped", [False, True])
def test_registry_and_files(fmt, zipped, tmp_path):
    path = tmp_path / ("file.ecsv.gz" if zipped else "file.ecsv")
    t = Table({"row": np.arange(N), "flux": np.arange(N) * u.mJy})
    t.write(path, format="ascii.ecsv")
    before = path.read_bytes()
    if zipped and fmt is None:
        from astropy.io.registry import IORegistryError

        result = compare(path, {}, format=None)
        assert result[:2] == ("error", IORegistryError)
        assert path.read_bytes() == before
        return
    assert compare(path, format=fmt)[0] == "ok"
    assert path.read_bytes() == before
    assert compare(path, {}, guess=False, format=fmt)[0] == "ok"


def test_embedded_null_fails_during_filename_probe():
    text = document("string", ["a\0b"])
    assert compare(text, {}) == ("error", ValueError, "embedded null byte")
    assert compare(text, RUST, guess=False)[0] == "ok"


@pytest.mark.parametrize("mode", ["malformed", "normal", "early", "disabled", "surrogate"])
def test_stream_position_and_dispatch(mode):
    text = document("int64", ["123", "-9"])
    if mode == "malformed":
        text += "1.0e-3\n"
    elif mode == "early":
        text = text.replace("flux\n", "unknown\n", 1)
    elif mode == "surrogate":
        text = document("string", ["a\ud801z"])

    def exercise(enabled):
        stream = io.BytesIO(text.encode("utf8", errors="surrogatepass"))
        result, log = run(Table, stream, enabled, {"format": "ascii.ecsv"})
        return (result, stream.tell(), stream.closed, stream.getvalue()), log

    with rastropy.use_backend("astropy") if mode == "disabled" else nullcontext():
        baseline, _ = exercise(False)
        result, log = exercise(True)
    assert result == baseline
    assert log == {"normal": RUST, "malformed": REF}.get(mode, {})


def test_explicit_string_surrogate():
    assert compare(document("string", ["a\ud801z"]), REF, guess=False)[0] == "ok"


def test_retained_reader_and_alias_isolation(monkeypatch):
    text = document("float32", ["1.25", '""'])
    reader = ascii.get_reader(reader_cls=Ecsv, fill_values=[("", "0")])
    call = Table.read

    def invoke():
        with rastropy.capture_dispatch() as log:
            assert len(call(text, format="ascii.ecsv")) == N
        return log

    assert invoke() == {}
    with pytest.raises(RuntimeError, match="restore"), rastropy.accelerate_ecsv():
        with rastropy.capture_dispatch() as retained:
            assert len(reader.read(text)) == N
        assert not retained and len(reader.lines) == N + 5
        assert reader.data.data_lines == text.splitlines()[5:]
        assert reader.cols[0].str_vals[:2] == ["1.25", "0"]
        with rastropy.accelerate_ecsv():
            assert invoke() == RUST
        with ThreadPoolExecutor(1) as worker:
            assert worker.submit(copy_context().run, invoke).result() == {}
        assert Context().run(invoke) == {}
        with rastropy.use_backend("astropy"):
            assert invoke() == {}
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        assert invoke() == {}
        raise RuntimeError("restore")
    assert "read" not in vars(Ecsv)


def test_csv_size_limit_and_custom_splitter():
    text = document("int64", ["123456"])
    old = csv.field_size_limit(5)
    try:
        assert compare(text, REF)[0] == "error"
    finally:
        csv.field_size_limit(old)

    class Splitter(ascii.core.DefaultSplitter):
        def process_val(self, val):
            return "11" if val == "123456" else val

    assert compare(text, {}, data_splitter_cls=Splitter)[0] == "ok"


@pytest.mark.parametrize("pos", [0, 1, 2, 127, 4094, 4095])
@pytest.mark.parametrize("dtype", ["float64", "float32", "int16", "uint8", "bool"])
def test_sparse_mask_first_and_last(pos, dtype):
    value = "True" if dtype == "bool" else "7"
    cells = [value] * N
    cells[pos] = '""'
    assert compare(document(dtype, cells))[0] == "ok"


@pytest.mark.parametrize("typ", ["float32", "float64"])
@given(
    st.lists(
        st.tuples(st.integers(-(10**14), 10**14), st.integers(0, 14)), min_size=3, max_size=100
    )
)
@settings(max_examples=40, deadline=None)
def test_shortest_decimal_and_generic_parser_agree(typ, pairs):
    # Up to 15 decimal digits including leading zeros. Use both scanner paths.
    tokens = [f"{v / 10**scale:.{scale}f}" for v, scale in pairs]
    a = [tokens[i % len(tokens)] for i in range(N)]
    expected = np.array(a, dtype=typ)
    for end in ("\n", ""):
        result = _native.ecsv_columns("\n".join(a) + end, 0, [typ], " ", 131072, True)
        values, mask = result[0]
        assert values.dtype == expected.dtype and values.tobytes() == expected.tobytes()
        assert mask is None


@pytest.mark.parametrize(
    "offset,types,sep,limit",
    [
        (0, [], " ", 80),
        (0, ["int8"] * 257, " ", 80),
        (0, ["foobar"], " ", 80),
        (0, ["int8"], "\t", 80),
        (0, ["int8"], "Ġ", 80),
        (0, ["int8"], " ", 0),
        (10**8, ["int8"], " ", 80),
        (1, ["int8"], " ", 80),
    ],
)
def test_private_guard(offset, types, sep, limit):
    assert _native.ecsv_columns("π1\n" * N, offset, types, sep, limit, True) is None


def test_retained_reader_uses_its_own_fill_policy():
    text = document("float32", ["1.25", '""'])
    for ctx in (nullcontext(), rastropy.accelerate_ecsv()):
        with ctx, rastropy.capture_dispatch() as log:
            reader = ascii.get_reader(reader_cls=Ecsv)
            with pytest.raises(ValueError, match="column 'flux' failed to convert"):
                reader.read(text)
            assert reader.cols[0].str_vals[:2] == ["1.25", ""]
            assert not log

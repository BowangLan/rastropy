"""Reference reader differentials for fixed-width numeric Parquet list columns."""

import pickle
import warnings

import astropy
import numpy as np
import pytest
from astropy.io.misc import parquet
from astropy.table import Table as Original
from test_table_scope_group import input_state, table_state

import rastropy
from rastropy import _native
from rastropy.table import QTable, Table

pa = pytest.importorskip("pyarrow")
pq = pytest.importorskip("pyarrow.parquet")
PINNED = astropy.__version__ == "7.2.4" and np.__version__ == "2.5.5" and pa.__version__ == "23.0.0"
requires_pandas = pytest.mark.skipif(
    not parquet.HAS_PANDAS, reason="Astropy requires pandas to read Parquet"
)


def make_file(path, n=4096, width=5, kind="f4", **options):
    rng = np.random.default_rng(248)
    data = rng.integers(-60, 60, n * width).astype(kind)
    if data.dtype.kind == "f":
        data[:4] = [np.nan, np.inf, -np.inf, -0.0]
        data.view("u" + kind[-1])[5] = 0x7FC00102 if kind == "f4" else 0x7FF8000431233821
    else:
        data[:2] = np.iinfo(kind).min, np.iinfo(kind).max
    values = pa.FixedSizeListArray.from_arrays(pa.array(data), width)
    table = pa.table(
        {"id": np.arange(n, dtype="i8"), "flux": values, "x": np.arange(n, dtype="f8")}
    )
    pq.write_table(table, path, **options)
    return data


def observe(cls, source, backend, **kwargs):
    with (
        rastropy.use_backend(backend),
        rastropy.capture_dispatch() as calls,
        warnings.catch_warnings(record=True) as caught,
    ):
        warnings.simplefilter("always")
        try:
            out = cls.read(source, format="parquet", **kwargs)
        except Exception as exc:
            state = ("error", type(exc), str(exc), type(exc.__cause__))
        else:
            initial = input_state(out)
            size = len(out)
            after = input_state(out)
            payload = pickle.dumps(out, protocol=5)
            final = table_state(out)
            if size and "flux" in out.colnames:
                out["flux"][0] = out["flux"][-1]
            out.meta["origin"] = "changed"
            state = ("ok", initial, size, after, payload, final, table_state(out))
    return state, [(w.category, str(w.message)) for w in caught], calls


def compare(cls, source, expected, **kwargs):
    a, w, _ = observe(cls, source, "astropy", **kwargs)
    b, u, hits = observe(cls, source, "auto", **kwargs)
    assert a[0] == b[0] and w == u
    for x, y in zip(a, b, strict=True):
        assert x == y
    if PINNED:
        assert bool(hits.get(("table.read", "rust", "parquet numeric vectors"))) == expected
    return a


@pytest.mark.parametrize("width", [1, 2, 3, 8, 17, 64])
@pytest.mark.parametrize("dtype", ["f4", "f8", "i4", "i8"])
@pytest.mark.parametrize("dictionary", [True, False])
@pytest.mark.parametrize("compression", ["snappy", "none"])
def test_decode_fixed_vectors_bitwise(tmp_path, width, dtype, dictionary, compression):
    p = tmp_path / "v.parquet"
    data = make_file(
        p,
        4113,
        width,
        dtype,
        compression=compression,
        use_dictionary=dictionary,
        data_page_size=4096,
        dictionary_pagesize_limit=512,
        write_batch_size=61,
    )
    with pq.ParquetFile(p) as reader:
        c = reader.metadata.row_group(0).column(1)
        offset = c.dictionary_page_offset if c.has_dictionary_page else c.data_page_offset
        raw = p.read_bytes()[offset : offset + c.total_compressed_size]
        args = (
            compression == "snappy",
            np.dtype(dtype).itemsize,
            len(data),
            reader.schema.column(1).max_definition_level,
            c.total_uncompressed_size,
        )
        lens = np.full(4113, width, dtype="i8")
        actual = _native.parquet_leaf(raw, *args, lens)
        if pa.__version__ == "23.0.0":
            assert actual is not None
        if actual is not None:
            assert actual.tobytes() == data.tobytes()
        for cut in (0, 1, 3, len(raw) // 2, len(raw) - 1):
            assert _native.parquet_leaf(raw[:cut], *args, lens) is None
        assert _native.parquet_leaf(raw + b"\0", *args, lens) is None
        lens[0] -= 1
        lens[-1] += 1
        assert _native.parquet_leaf(raw, *args, lens) is None


@requires_pandas
@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("n", [4095, 4096, 4101])
@pytest.mark.parametrize("dtype", ["f4", "f8", "i4", "i8"])
@pytest.mark.parametrize("projection", [False, True])
def test_table_read_projection(cls, n, dtype, projection, tmp_path):
    path = tmp_path / "data.parquet"
    make_file(path, n, 7, dtype, row_group_size=2001)
    kw = (
        dict(include_names=["x", "flux", "id", "x", "other"], exclude_names=["x"])
        if projection
        else {}
    )
    result = compare(cls, path, n >= 4096, **kw)
    assert result[0] == "ok" and result[2] == n


@requires_pandas
@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("fmt", [None, ".3f"])
def test_astropy_round_trip(tmp_path, cls, fmt):
    path = tmp_path / "vectors.parquet"
    t = Original(
        {"key": np.arange(5000), "flux": np.arange(15000, dtype="f4").reshape(-1, 3)},
        meta={"origin": {"obs": ["IR"]}},
    )
    t["flux"].unit = "Jy"
    t["flux"].description = "calibrated"
    t["flux"].meta = {"order": [1, 2, 3]}
    t["flux"].format = fmt
    t.write(path, format="parquet")
    assert compare(cls, str(path), True)[0] == "ok"


@requires_pandas
@pytest.mark.parametrize(
    "options",
    [
        {"filters": [("id", "<", 123)]},
        {"schema_only": True},
        {"include_names": ["id", "x"]},
        {"include_names": ["missing"]},
        {"exclude_names": ["flux"]},
        {"units": {"x": "m"}},
        {"unexpected_option": 1},
        {"include_names": "not a sequence"},
    ],
)
def test_argument_and_error_precedence(tmp_path, options):
    path = tmp_path / "vectors.parquet"
    make_file(path)
    compare(Table, path, "units" in options, **options)


@requires_pandas
@pytest.mark.parametrize(
    "mode", ["gzip", "v2", "checksums", "nulls", "truncated", "missing", "custom"]
)
def test_unsupported_read_goes_through_original(tmp_path, mode):
    path = tmp_path / "vectors.parquet"
    make_file(
        path,
        compression="gzip" if mode == "gzip" else "snappy",
        data_page_version="2.0" if mode == "v2" else "1.0",
        write_page_checksum=mode == "checksums",
    )
    cls = Table
    if mode == "truncated":
        path.write_bytes(path.read_bytes()[:-15])
    if mode == "missing":
        path.unlink()
    if mode == "custom":

        class Custom(Table):
            pass

        cls = Custom
    if mode == "nulls":
        values = pa.array([None, 1, 2, 3] * 2048, type=pa.int32())
        pq.write_table(pa.table({"x": pa.FixedSizeListArray.from_arrays(values, 2)}), path)
    if mode == "custom":
        with rastropy.capture_dispatch() as calls:
            result = cls.read(path, format="parquet")
        assert type(result) is cls and not calls
    else:
        compare(cls, path, False)


def test_optional_reader_dependency(tmp_path, monkeypatch):
    path = tmp_path / "vectors.parquet"
    make_file(path)
    monkeypatch.setattr(parquet, "HAS_PANDAS", False)
    result = compare(Table, path, False)
    assert result[:2] == ("error", ModuleNotFoundError)


def test_native_malformed_chunk_guards():
    for n in (0, 16_000_001, 2**40):
        assert _native.parquet_leaf(b"x", True, 4, n, 1, 1) is None
    for w in (0, 1, 2, 3, 16):
        assert _native.parquet_leaf(b"x", True, w, 1, 1, 1) is None
    for n in range(256):
        assert _native.parquet_leaf(bytes([n]) * 33, False, 8, 12, 1, 97) is None

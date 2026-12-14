"""Astropy registry behavior, storage and state for accelerated reads."""

import io
import os
import pickle
import sys
import warnings

import astropy
import numpy as np
import pytest
from astropy.io.misc import parquet
from astropy.io.registry.compat import default_registry
from astropy.table import Table as Stock
from test_table_parquet import make_file

from rastropy import capture_dispatch, use_backend
from rastropy.table import QTable, Table

pa = pytest.importorskip("pyarrow")
pytestmark = pytest.mark.skipif(not parquet.HAS_PANDAS, reason="Astropy requires pandas")
SUPPORTED = (
    astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and pa.__version__ == "23.0.0"
    and sys.byteorder == "little"
    and hasattr(os, "pread")
)


def storage(col):
    result = []
    while isinstance(col, np.ndarray):
        result.append((type(col), col.dtype, col.shape, col.strides, col.flags.num))
        col = col.base
    return result, type(col)


def run(cls, source, backend, /, **options):
    with (
        warnings.catch_warnings(record=True) as seen,
        use_backend(backend),
        capture_dispatch() as hits,
    ):
        warnings.simplefilter("always")
        try:
            table = cls.read(source, **options)
        except Exception as exc:
            value = "failed", type(exc), str(exc), type(exc.__cause__)
        else:
            assert type(table) is cls
            initial = sorted(vars(table))
            n = len(table)
            later = sorted(vars(table))
            payload = pickle.dumps(table, protocol=5)
            columns = [
                (
                    key,
                    storage(c),
                    np.asarray(c).tobytes(),
                    str(getattr(c, "unit", None)),
                    c.info.description,
                )
                for key, c in table.columns.items()
            ]
            if n and "flux" in table.colnames:
                table["flux"][0] = table["flux"][-1]
            table.meta["new"] = 42
            value = "ok", initial, n, later, payload, columns, pickle.dumps(table, protocol=5)
    return (value, [(w.category, str(w.message)) for w in seen]), hits


def compare(cls, path, expected, **options):
    a, off = run(cls, path, "astropy", **options)
    b, on = run(cls, path, "auto", **options)
    assert a == b
    key = ("table.read", "rust", "parquet numeric vectors")
    assert not off[key]
    if SUPPORTED:
        assert on[key] == expected
    return a[0]


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("suffix", [".parquet", ".parq", ".PARQUET"])
@pytest.mark.parametrize("rows", [4095, 4096, 4139])
@pytest.mark.parametrize("groupsize", [157, 8192])
@pytest.mark.parametrize(
    "opts",
    [
        {},
        {"format": None, "include_names": ["flux", "x"]},
        {"units": {"x": "m"}, "descriptions": {"flux": "survey intensity"}},
        {"format": "parquet", "descriptions": ["source", "measurements", "angle"]},
    ],
)
def test_automatic_format_and_storage(tmp_path, cls, suffix, rows, groupsize, opts):
    path = tmp_path / ("vectors" + suffix)
    make_file(path, rows, kind="f8", row_group_size=groupsize)
    before = path.read_bytes()
    result = compare(cls, path if rows % 2 else str(path), rows >= 4096, **opts)
    assert result[0] == "ok" and path.read_bytes() == before


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize(
    "options",
    [
        {"units": ["m", "s"]},
        {"descriptions": 3},
        {"units": {"bad": "jy"}},
        {"format": "parquet", "unknown": True},
        {"source": None},
        {"input": "wrong.parquet"},
        {"include_names": []},
        {"filters": [("id", "<", 5)]},
        {"schema_only": True},
        {"include_names": ["id"]},
    ],
)
def test_registry_arguments(tmp_path, cls, options):
    path = tmp_path / "data.parquet"
    make_file(path)
    compare(cls, path, "units" in options or "descriptions" in options, **options)


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("mode", ["custom", "priority", "ambiguous", "failure", "pass", "replaced"])
def test_registry_callbacks_and_priorities(tmp_path, cls, mode, monkeypatch):
    path = tmp_path / "measurements.parquet"
    make_file(path)
    events = []
    registry = default_registry
    monkeypatch.setattr(registry, "_readers", registry._readers.copy())
    monkeypatch.setattr(registry, "_identifiers", registry._identifiers.copy())
    old = registry.get_reader("parquet", cls)

    def identify(origin, source, stream, *args, **kw):
        events.append(
            ("identify", origin, source, stream.tell(), registry.get_reader("parquet", cls) is old)
        )
        if mode == "failure":
            raise LookupError("identifier failed")
        return mode not in ("pass", "replaced")

    def read(stream, **kw):
        events.append(("selected", stream.tell(), kw))
        return Stock({"chosen": [42]})

    if mode == "replaced":
        registry._readers["parquet", Stock] = (read, 200)
    elif mode == "custom":
        registry._readers["parquet", cls] = (read, 200)
    else:
        # Astropy consults priorities on the exact requested class.
        registration = cls if mode == "priority" else Stock
        registry._readers["test-catalog", registration] = (read, 200)
        registry._identifiers["test-catalog", Stock] = identify
    baseline = registry._readers.copy(), registry._identifiers.copy()
    a, _ = run(cls, path, "astropy")
    first = events.copy()
    events.clear()
    b, hits = run(cls, path, "auto")
    assert a == b and events == first and events
    assert baseline == (registry._readers, registry._identifiers)
    assert "get_reader" not in vars(registry)
    if SUPPORTED:
        assert hits["table.read", "rust", "parquet numeric vectors"] == int(mode == "pass")
    if mode in ("failure", "ambiguous"):
        assert b[0][0] == "failed"
    if mode in ("custom", "priority", "replaced"):
        assert b[0][2] == 1 and events[-1][0] == "selected"


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize(
    "mode", ["name_only", "truncated", "gzip", "file", "buffer", "missing", "foreign"]
)
def test_format_declines(tmp_path, cls, mode):
    path = tmp_path / "data.parquet"
    if mode != "missing":
        make_file(path, compression="gzip" if mode == "gzip" else "snappy")
    if mode == "truncated":
        path.write_bytes(path.read_bytes()[:-15])
    if mode == "name_only":
        path.write_text("x,y\n10,20\n")
    if mode == "foreign":
        Stock({"x": [1, 2, 3]}).write(path, format="fits", overwrite=True)
    if mode in ("file", "buffer"):
        results = []
        for backend in ("astropy", "auto"):
            with path.open("rb") if mode == "file" else io.BytesIO(path.read_bytes()) as source:
                state, hits = run(cls, source, backend)
                results.append((state, source.closed, None if source.closed else source.tell()))
                assert not hits["table.read", "rust", "parquet numeric vectors"]
        assert results[0] == results[1]
    else:
        compare(cls, path, False)

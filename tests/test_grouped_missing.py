"""Exact differentials against unpatched Astropy on independently constructed groups."""

import json
import pickle

import numpy as np
import pytest
from astropy.table import Column, MaskedColumn, QTable, Table
from astropy.table.groups import TableGroups
from test_table_scope_group import evaluate, input_state, table_state

from benchmarks.parity_artifacts import save_gate_outputs
from benchmarks.run import assert_parity
from rastropy import _native, accelerate_tables, capture_dispatch, use_backend

ADMITTED = np.__version__ == "2.5.5" and np.getbufsize() == 8192
MASKED = (
    np.ma.median,
    np.ma.mean,
    np.ma.sum,
    np.ma.min,
    np.ma.max,
    np.mean,
    np.sum,
    np.min,
    np.max,
)
NAN = (np.nanmedian, np.nanmean)
LENGTHS = (1, 2, 3, 4, 7, 8, 9, 16, 31, 64, 127, 128, 129, 255, 256, 257, 4095, 4096)


def fixture(dtype="f8", cls=Table, missing="masked", count=128, sizes=LENGTHS, seed=23):
    rng = np.random.default_rng(seed)
    sizes = np.resize(sizes, count)
    row = np.repeat(np.arange(count), sizes)
    data = rng.normal(1, 5, len(row)).astype(dtype)
    invalid = rng.random(len(row)) < 0.37
    invalid[np.cumsum(sizes) - 1] = False
    order = rng.permutation(len(row))
    if missing == "masked":
        # The underlying slots contain exceptional values, even though every
        # group has a usable observation. These are not NaN-aware callbacks.
        data[invalid] = np.resize([np.nan, np.inf, -np.inf], invalid.sum())
        col = MaskedColumn(data[order], mask=invalid[order], fill_value=-43)
    else:
        if missing == "nan":
            data[invalid] = np.nan
        col = Column(data[order])
    table = cls({"src": row[order], "x": col}, meta={"survey": ["epochs"]})
    if cls is not QTable:
        table["x"].unit = "Jy"
    table["x"].format = ".7f"
    table["x"].description = "observed flux"
    table["x"].meta = {"calibration": {"run": [2]}}
    return table.group_by("src")


def paired(func, first, second, native=True):
    original = TableGroups.aggregate
    with use_backend("astropy"):
        expected, ee, ew = evaluate(lambda: first.groups.aggregate(func))
    with accelerate_tables(aggregate=True) as scope, capture_dispatch() as routes:
        result, err, notices = evaluate(lambda: second.groups.aggregate(func=func))
    assert scope.restored and original is TableGroups.aggregate
    assert (err, notices) == (ee, ew)
    assert input_state(first) == input_state(second)
    assert table_state(first, grouped=True) == table_state(second, grouped=True)
    assert bool(sum(c for (_, backend, _), c in routes.items() if backend == "rust")) == (
        native and ADMITTED
    ), routes
    if ee is not None:
        return None
    assert table_state(result) == table_state(expected)
    assert pickle.dumps(result, protocol=5) == pickle.dumps(expected, protocol=5)
    for key in result.colnames:
        assert not np.shares_memory(result[key], second[key])
        if isinstance(result[key], MaskedColumn):
            assert not np.shares_memory(result[key].mask, second[key].mask)
            assert result[key].hardmask == expected[key].hardmask
    return result


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("dtype", ["f4", "f8", ">f4", ">f8"])
@pytest.mark.parametrize("func", MASKED + NAN)
def test_grouped_under_original_class_exact_values_state_and_storage(cls, dtype, func):
    kind = "nan" if func in NAN else "masked"
    a, b = (fixture(dtype, cls, kind) for _ in range(2))
    result = paired(func, a, b)
    dt = np.dtype(dtype).newbyteorder("=")
    assert result["x"].dtype == (np.dtype("f8") if func in (np.ma.mean, np.mean) else dt)
    if kind == "masked":
        assert not result["x"].mask.any()
        assert result["x"].fill_value != -43


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("func", MASKED[:5])
def test_unmasked_part_of_mixed_callback(dtype, func):
    a, b = (fixture(dtype, missing="plain") for _ in range(2))
    paired(func, a, b)


@pytest.mark.parametrize("func", MASKED + NAN)
@pytest.mark.parametrize("position", [0, 63, 127])
def test_one_empty_group_delegates_whole_column_including_output_and_warnings(position, func):
    a, b = (fixture("f4", missing="nan" if func in NAN else "masked", sizes=(5,)) for _ in range(2))
    for table in (a, b):
        sl = slice(position * 5, position * 5 + 5)
        if func in NAN:
            table["x"][sl] = np.nan
        else:
            table["x"].mask[sl] = True
    out = paired(func, a, b, False)
    if func not in NAN:
        assert out["x"].dtype == np.dtype("f8")
        assert out["x"].mask[position]
        assert np.isnan(np.asarray(out["x"])[position])


@pytest.mark.parametrize("func", MASKED + NAN)
def test_one_nonfinite_valid_value_preserves_callback_behavior(func):
    a, b = (fixture(missing="nan" if func in NAN else "masked", sizes=(8,)) for _ in range(2))
    for table in (a, b):
        table["x"][30] = np.inf
    paired(func, a, b, False)


@pytest.mark.parametrize("func", [np.ma.median, np.ma.sum, np.ma.mean, np.nanmean, np.nanmedian])
@pytest.mark.parametrize("size,count,admit", [(1, 128, True), (8, 127, False), (4097, 128, False)])
def test_boundary_and_signed_zero(size, count, admit, func):
    def make():
        x = np.full(count * size, -0.0, dtype="f4")
        if func not in NAN:
            x = MaskedColumn(x, mask=np.zeros(x.shape, dtype=bool))
        return Table({"src": np.repeat(np.arange(count), size), "x": x}).group_by("src")

    paired(func, make(), make(), admit)


def test_read_fresh_masks_group_boundaries_payloads_and_independent_meta():
    a, b = (fixture(sizes=(8,)) for _ in range(2))
    first = paired(np.ma.median, a, b)
    first["x"].mask[:] = True
    first["x"].meta["calibration"]["run"].append(98)
    for g in (a, b):
        g["x"].mask[:16] = False
        g["x"][:16] = np.arange(16, dtype=float)
        g.groups.indices[1] = 6
    again = paired(np.ma.median, a, b)
    assert again["x"][0] == 2.5
    assert again["x"].meta["calibration"]["run"] == [2]


@pytest.mark.parametrize("func", [np.median, np.nanmedian, np.nanmean, np.std, np.var])
def test_masked_ordinary_or_nan_callback_keeps_reference_warnings(func):
    paired(func, fixture(sizes=(4,)), fixture(sizes=(4,)), False)


@pytest.mark.parametrize("func", [np.ma.median, np.ma.mean, np.nanmedian, np.nanmean])
@pytest.mark.parametrize("change", ["buffer", "backend", "version", "errors"])
def test_fallback_controls(func, change, monkeypatch):
    from contextlib import nullcontext

    mode = "nan" if func in NAN else "masked"
    a, b = (fixture(missing=mode, sizes=(4,)) for _ in range(2))
    manager = nullcontext()
    original = np.getbufsize()
    try:
        if change == "buffer":
            np.setbufsize(64)
        elif change == "version":
            monkeypatch.setattr(np, "__version__", "0.0")
        elif change == "errors":
            manager = np.errstate(all="raise")
        else:
            manager = use_backend("astropy")
        with manager:
            paired(func, a, b, False)
    finally:
        np.setbufsize(original)


@pytest.mark.parametrize("fn", [np.ma.min, np.ma.max, np.min, np.max])
def test_zero_extremum_defers_for_sign(fn):
    a, b = (fixture(sizes=(8,)) for _ in range(2))
    for table in (a, b):
        table["x"][:8] = np.resize([-0.0, 0.0], 8)
    paired(fn, a, b, False)


@pytest.mark.parametrize("name", ["median", "mean", "sum", "max", "min"])
def test_guard_against_masked_reducer_rebinding(name, monkeypatch):
    original = TableGroups.aggregate
    with pytest.raises(RuntimeError, match="function guard drift"):
        monkeypatch.setattr(np.ma, name, lambda x: 17)
        with accelerate_tables(aggregate=True):
            pytest.fail("foreign callback admitted")
    assert TableGroups.aggregate is original


@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_masked_binding_boundaries_readonly_and_rejections(dtype):
    data = np.array([np.inf, 1, 3, 6, 7], dtype=dtype)
    flags = np.array([1, 0, 0, 1, 0], dtype="u1")
    starts = np.array([0, 3], dtype=np.intp)
    for x in data, flags, starts:
        x.flags.writeable = False
    op = _native.segmented_masked_reduce
    np.testing.assert_array_equal(op(data, starts, flags, "median"), [2, 7])
    for bad in ([1], [0, 0], [0, -1], [0, 5], [0, 4, 3]):
        assert op(data, np.asarray(bad, dtype=np.intp), flags, "median") is None
    for bad in (flags[:-1], np.zeros(10, dtype="u1")[::2]):
        with pytest.raises(ValueError, match="mask"):
            op(data, starts, bad, "sum")
    for bad in ([1, 1, 1, 0, 0], [2, 0, 0, 0, 0], [0] * 5):
        assert op(data, starts, np.asarray(bad, dtype="u1"), "sum") is None
    with pytest.raises(ValueError, match="operation"):
        op(data, starts, flags, "unknown")
    with pytest.raises(ValueError):
        op(data[::-1], starts, flags, "median")
    assert op(np.ones(4097, dtype=dtype), starts[:1], np.zeros(4097, dtype="u1"), "mean") is None


def test_masked_catalog_artifacts_preserve_hidden_payload_and_gate_rejects_corruption(tmp_path):
    source = fixture(sizes=(8,))
    table = source.groups.aggregate(np.ma.median)
    table["x"].mask[3] = True
    raw = np.asarray(table["x"])
    raw[3] = -0.0
    receipt = save_gate_outputs(tmp_path / "out", {"original": table}, {})
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text())
    assert receipt["blob_count"] >= 4
    col = manifest["outputs"]["original"]["columns"][1]
    for name, expected in (("mask", table["x"].mask), ("data", raw)):
        info = manifest["blobs"][col[name]["blob"]]
        assert (
            np.load(tmp_path / "out" / info["path"], allow_pickle=False).tobytes()
            == expected.tobytes()
        )
    for kind in "hidden", "fill", "hard", "mask":
        corrupted = table.copy()
        if kind == "hidden":
            np.asarray(corrupted["x"])[3] = 0.0
        elif kind == "fill":
            corrupted["x"].fill_value = -20
        elif kind == "mask":
            corrupted["x"].mask[3] = False
        else:
            corrupted["x"].harden_mask()
        with pytest.raises(AssertionError):
            assert_parity(corrupted, table, 0, 0)

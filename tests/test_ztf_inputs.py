"""Small local Parquet input contracts; no network or required observations."""

import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import numpy as np
import pytest
from numpy.testing import assert_array_equal

from benchmarks import ztf

pa = pytest.importorskip("pyarrow", reason="optional benchmark-data extra is not installed")
pq = pytest.importorskip("pyarrow.parquet")


def schema(**overrides):
    types = {
        "objectid": pa.int64(),
        "filterid": pa.int8(),
        "fieldid": pa.int16(),
        "rcid": pa.int8(),
        "objra": pa.float32(),
        "objdec": pa.float32(),
        "nepochs": pa.int64(),
        "lightcurve": pa.struct(
            [
                pa.field("hmjd", pa.list_(pa.float64())),
                pa.field("mag", pa.list_(pa.float32())),
                pa.field("magerr", pa.list_(pa.float32())),
                pa.field("clrcoeff", pa.list_(pa.float32())),
                pa.field("catflags", pa.list_(pa.int32())),
            ]
        ),
    }
    types.update(overrides)
    return pa.schema([pa.field(name, dtype) for name, dtype in types.items()])


def object_row(objectid=2**53 + 1, times=(1.5, 1.5, 2.5), **overrides):
    count = len(times)
    out = {
        "objectid": objectid,
        "filterid": 1,
        "fieldid": 200,
        "rcid": 3,
        "objra": 12.0,
        "objdec": -20.0,
        "nepochs": count,
        "lightcurve": {
            "hmjd": list(times),
            "mag": [-2.0 + i for i in range(count)],
            "magerr": [0.125] * count,
            "clrcoeff": [0.25] * count,
            "catflags": [0] * count,
        },
    }
    for key, value in overrides.items():
        if key in ztf._LEAF_DTYPES:
            out["lightcurve"][key] = value
        else:
            out[key] = value
    return out


def parquet(tmp_path, rows=None, file_schema=None, row_group_size=2, **options):
    if rows is None:
        rows = [
            object_row(),
            object_row(2**63 - 1, times=(3.5, 4.5), filterid=2),
            object_row(17, times=(5.5,)),
        ]
    table = pa.Table.from_pylist(rows, schema=schema() if file_schema is None else file_schema)
    path = tmp_path / "toy.parquet"
    pq.write_table(table, path, row_group_size=row_group_size, **options)
    return path


def test_metadata_layout_counts_schema_and_resource_bounds_without_payload_reads(
    tmp_path, monkeypatch
):
    path = parquet(tmp_path)

    def forbidden(*args, **kwargs):
        raise AssertionError("metadata inspection must not decode or expand observations")

    monkeypatch.setattr(pq.ParquetFile, "read_row_group", forbidden)
    monkeypatch.setattr(pq.ParquetFile, "read", forbidden)
    monkeypatch.setattr(np, "repeat", forbidden)
    layout = ztf.ztf_layout(path)
    assert layout["row_groups"] == [0, 1]
    assert layout["object_rows"] == layout["file_object_rows"] == 3
    assert layout["raw_observations"] == 6
    assert layout["file_bytes"] == path.stat().st_size
    assert layout["groups"][1]["object_row_start"] == 3
    assert layout["array_bytes_per_observation"] == 49
    assert layout["decoded_arrays_bytes_upper_bound"] >= 6 * 24
    assert layout["full_file_sha256"] is None and layout["full_file_hash_verified"] is False
    assert layout["pinned_status"] == "unpinned input"
    assert "not official" in layout["valid_predicate_status"]
    assert layout["official_exposure_ids"] is False
    json.dumps(layout, allow_nan=False)


@pytest.mark.parametrize("batch_objects", [1, 2, 65536])
def test_raw_arrays_exact_wide_ids_dtype_times_ordinals_and_no_dedup(tmp_path, batch_objects):
    path = parquet(tmp_path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    batches = list(ztf.iter_ztf_batches(path, batch_objects=batch_objects))
    arrays = {
        name: np.concatenate([batch.arrays[name] for batch in batches])
        for name in batches[0].arrays
    }
    expected_dtypes = {
        "objectid": "int64",
        "filterid": "int8",
        "fieldid": "int16",
        "rcid": "int8",
        "object_row": "int64",
        "point_row": "int32",
        "hmjd": "float64",
        "mag": "float32",
        "magerr": "float32",
        "clrcoeff": "float32",
        "catflags": "int32",
        "valid": "bool",
    }
    assert set(arrays) == set(expected_dtypes)
    for name, array in arrays.items():
        assert type(array) is np.ndarray
        assert array.shape == (6,) and array.dtype == np.dtype(expected_dtypes[name])
        assert array.flags.c_contiguous
    assert_array_equal(arrays["objectid"], [2**53 + 1] * 3 + [2**63 - 1] * 2 + [17])
    assert_array_equal(arrays["filterid"], [1, 1, 1, 2, 2, 1])
    assert_array_equal(arrays["object_row"], [1, 1, 1, 2, 2, 3])
    assert_array_equal(arrays["point_row"], [1, 2, 3, 1, 2, 1])
    assert_array_equal(arrays["hmjd"], [1.5, 1.5, 2.5, 3.5, 4.5, 5.5])
    assert arrays["valid"].all()
    for batch in batches:
        assert batch.metadata["object_rows"] <= batch_objects
        assert batch.metadata["raw_observations"] == len(batch.arrays["hmjd"])
        assert batch.metadata["time_scale"] is None
        assert batch.metadata["official_exposure_ids"] is False
        json.dumps(batch.metadata, allow_nan=False)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_proposed_validity_keeps_negative_sentinel_like_magnitudes_and_all_raw_points(tmp_path):
    row = object_row(
        times=(1, 1, np.nan, 3, 4, 5, 6, 7),
        mag=[-99.99, -1, 1, np.inf, 1, 1, 1, 1],
        magerr=[0.1, 0.2, 0.2, 0.2, -1, np.inf, 0.2, 0],
        catflags=[0, 0, 0, 0, 0, 0, 32768, 0],
    )
    path = parquet(tmp_path, [row])
    batch = next(ztf.iter_ztf_batches(path))
    assert_array_equal(
        batch.arrays["valid"], [True, True, False, False, False, False, False, False]
    )
    assert_array_equal(batch.arrays["mag"], np.asarray(row["lightcurve"]["mag"], dtype=np.float32))
    assert len(batch.arrays["hmjd"]) == 8
    assert batch.metadata["valid_observations"] == 2
    assert np.isnan(batch.arrays["hmjd"][2]) and np.isinf(batch.arrays["magerr"][5])


def test_original_row_group_selection_does_not_renumber_or_hash_whole_file(tmp_path, monkeypatch):
    path = parquet(tmp_path)
    footer_calls = []
    original_footer = ztf._footer

    def footer(*args):
        footer_calls.append(True)
        return original_footer(*args)

    monkeypatch.setattr(ztf, "_footer", footer)
    out = list(ztf.iter_ztf_batches(path, row_groups=[np.int64(1)], batch_objects=1))
    assert len(footer_calls) == 1 and len(out) == 1
    assert_array_equal(out[0].arrays["object_row"], [3])
    assert_array_equal(out[0].arrays["point_row"], [1])
    assert out[0].metadata["row_group"] == 1
    assert ztf.ztf_layout(path, row_groups=[1])["raw_observations"] == 1


def test_repeated_object_ids_are_preserved_with_distinct_original_row_keys(tmp_path):
    path = parquet(tmp_path, [object_row(42), object_row(42)])
    arrays = next(ztf.iter_ztf_batches(path)).arrays
    assert_array_equal(arrays["objectid"], [42] * 6)
    assert_array_equal(arrays["object_row"], [1, 1, 1, 2, 2, 2])


def test_retained_batch_survives_iterator_advance_close_and_metadata_mutation(tmp_path):
    path = parquet(tmp_path)
    iterator = ztf.iter_ztf_batches(path, batch_objects=1)
    first = next(iterator)
    saved = {name: column.copy() for name, column in first.arrays.items()}
    first.metadata["identity"]["consumer_note"] = "must not mutate reader identity"
    assert len(list(iterator)) == 2
    iterator.close()
    for name in saved:
        assert_array_equal(first.arrays[name], saved[name])


def test_changed_file_snapshot_rejects_further_batches(tmp_path):
    path = parquet(tmp_path)
    iterator = ztf.iter_ztf_batches(path, batch_objects=1)
    next(iterator)
    with path.open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="changed during"):
        next(iterator)


@pytest.mark.parametrize("selection", [[-1], [2], [0, 0], [1, 0]])
def test_invalid_or_repeated_row_group_selection_rejected(tmp_path, selection):
    path = parquet(tmp_path)
    with pytest.raises(ValueError, match="row-group"):
        ztf.ztf_layout(path, row_groups=selection)


@pytest.mark.parametrize("selection", ["0", [True], [0.0]])
def test_row_group_selection_never_coerces_ambiguous_types(tmp_path, selection):
    path = parquet(tmp_path)
    with pytest.raises(TypeError, match="integer row-group"):
        list(ztf.iter_ztf_batches(path, row_groups=selection))


@pytest.mark.parametrize("batch_objects", [0, -1, 65537, True, 1.5])
def test_batch_object_limit_validated_before_open(tmp_path, batch_objects):
    with pytest.raises(ValueError, match="batch_objects"):
        list(ztf.iter_ztf_batches(tmp_path / "not-opened.parquet", batch_objects=batch_objects))


def test_empty_row_group_selection_and_empty_typed_file(tmp_path):
    path = parquet(tmp_path)
    assert ztf.ztf_layout(path, row_groups=[])["raw_observations"] == 0
    assert list(ztf.iter_ztf_batches(path, row_groups=[])) == []
    empty = parquet(tmp_path, rows=[])
    assert ztf.ztf_layout(empty)["object_rows"] == 0
    assert list(ztf.iter_ztf_batches(empty)) == []


@pytest.mark.parametrize(
    "field,bad_type",
    [("objectid", pa.float64()), ("filterid", pa.int64()), ("nepochs", pa.int32())],
)
def test_required_scalar_dtypes_not_silently_cast(tmp_path, field, bad_type):
    path = parquet(
        tmp_path, rows=[object_row(17), object_row(18)], file_schema=schema(**{field: bad_type})
    )
    with pytest.raises(ValueError, match="schema mismatch"):
        ztf.ztf_layout(path)


def test_float32_photometry_schema_is_required(tmp_path):
    original = schema().field("lightcurve").type
    changed = pa.struct(
        [
            pa.field(name, pa.list_(pa.float64())) if name == "mag" else original.field(name)
            for name in original.names
        ]
    )
    path = parquet(tmp_path, file_schema=schema(lightcurve=changed))
    with pytest.raises(ValueError, match="mag must be list<float32>"):
        ztf.ztf_layout(path)


@pytest.mark.parametrize("field", ["objectid", "lightcurve", "mag", "magerr"])
def test_null_scalar_struct_list_or_element_is_rejected(tmp_path, field):
    row = object_row()
    if field in {"objectid", "lightcurve"}:
        row[field] = None
    elif field == "mag":
        row["lightcurve"][field] = None
    else:
        row["lightcurve"][field][0] = None
    path = parquet(tmp_path, [row])
    with pytest.raises(ValueError, match="null"):
        list(ztf.iter_ztf_batches(path))


def test_metadata_equal_leaf_totals_cannot_hide_different_per_object_lengths(tmp_path):
    rows = [object_row(times=(1, 2), mag=[1]), object_row(17, times=(3, 4), mag=[2, 3, 4])]
    path = parquet(tmp_path, rows)
    assert ztf.ztf_layout(path)["raw_observations"] == 4
    with pytest.raises(ValueError, match="list lengths disagree"):
        list(ztf.iter_ztf_batches(path))


def test_different_total_leaf_lengths_rejected_from_metadata(tmp_path):
    path = parquet(tmp_path, [object_row(mag=[1])])
    with pytest.raises(ValueError, match="element counts disagree"):
        ztf.ztf_layout(path)


def test_nepochs_disagreement_rejected(tmp_path):
    path = parquet(tmp_path, [object_row(nepochs=2)])
    with pytest.raises(ValueError, match="epoch|nepochs"):
        list(ztf.iter_ztf_batches(path))


@pytest.mark.parametrize(
    "field,value",
    [("filterid", 0), ("filterid", 4), ("fieldid", 0), ("rcid", 64), ("objectid", -1)],
)
def test_invalid_instrument_identifiers_rejected(tmp_path, field, value):
    path = parquet(tmp_path, [object_row(**{field: value})])
    with pytest.raises(ValueError, match="identifiers"):
        list(ztf.iter_ztf_batches(path))


@pytest.mark.parametrize("flag", [-1, 65536])
def test_invalid_quality_flag_range_rejected(tmp_path, flag):
    path = parquet(tmp_path, [object_row(catflags=[flag] * 3)])
    with pytest.raises(ValueError, match="quality flags"):
        list(ztf.iter_ztf_batches(path))


def test_missing_footer_statistics_rejected_before_decode(tmp_path, monkeypatch):
    path = parquet(tmp_path, write_statistics=False)
    monkeypatch.setattr(
        pq.ParquetFile, "read_row_group", lambda *a, **k: pytest.fail("payload read")
    )
    with pytest.raises(ValueError, match="statistics"):
        list(ztf.iter_ztf_batches(path))


@pytest.mark.parametrize(
    "limit,value,reason",
    [
        ("MAX_FILE_BYTES", 1, "file byte"),
        ("MAX_FOOTER_BYTES", 1, "metadata byte"),
        ("MAX_ROW_GROUPS", 0, "row-group"),
        ("MAX_OBJECT_ROWS", 1, "object-row"),
        ("MAX_ROW_GROUP_OBJECTS", 1, "object-row"),
        ("MAX_ROW_GROUP_OBSERVATIONS", 4, "observation limit"),
        ("MAX_ROW_GROUP_UNCOMPRESSED_BYTES", 1, "payload byte"),
        ("MAX_EPOCHS_PER_OBJECT", 2, "epoch count"),
    ],
)
def test_safety_limits_precede_payload_allocations(tmp_path, monkeypatch, limit, value, reason):
    path = parquet(tmp_path)
    monkeypatch.setattr(ztf, limit, value)
    monkeypatch.setattr(
        pq.ParquetFile, "read_row_group", lambda *a, **k: pytest.fail("payload read")
    )
    with pytest.raises(ValueError, match=reason):
        list(ztf.iter_ztf_batches(path))


def test_observation_limit_exact_boundary_accepted(tmp_path, monkeypatch):
    path = parquet(tmp_path)
    monkeypatch.setattr(ztf, "MAX_ROW_GROUP_OBSERVATIONS", 5)
    assert ztf.ztf_layout(path)["max_row_group_observations"] == 5
    assert sum(len(b.arrays["hmjd"]) for b in ztf.iter_ztf_batches(path)) == 6


@pytest.mark.parametrize(
    "payload",
    [b"bad", b"PAR1" + b"\x00" * 4 + b"NOPE", b"PAR1" + struct.pack("<I", 2**31) + b"PAR1"],
)
def test_bad_magic_or_unbounded_footer_rejected_before_arrow(tmp_path, monkeypatch, payload):
    path = tmp_path / "bad.parquet"
    path.write_bytes(payload)
    monkeypatch.setattr(ztf, "_parquet", lambda *a, **k: pytest.fail("Arrow parser called"))
    with pytest.raises(ValueError, match="ZTF"):
        ztf.ztf_layout(path)


@pytest.mark.parametrize("path", ["https://example.org/file.parquet", "s3://bucket/file.parquet"])
def test_network_input_paths_are_not_opened(path):
    with pytest.raises(ValueError, match="local filesystem"):
        ztf.ztf_layout(path)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes are POSIX-only")
def test_nonregular_input_rejected_without_blocking_on_a_pipe(tmp_path):
    path = tmp_path / "pipe.parquet"
    os.mkfifo(path)
    with pytest.raises(ValueError, match="regular local file"):
        ztf.ztf_layout(path)


def test_optional_dependency_failure_is_actionable(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "pyarrow", None)
    with pytest.raises(ImportError, match="benchmark-data extra"):
        ztf.ztf_layout(tmp_path / "not-opened.parquet")


def test_different_arrow_version_is_not_silently_accepted(tmp_path, monkeypatch):
    monkeypatch.setattr(pa, "__version__", "99.0.0")
    with pytest.raises(RuntimeError, match="require pyarrow==23.0.0"):
        ztf.ztf_layout(tmp_path / "not-opened.parquet")


def test_optional_actual_pinned_shard_streamed_counts_and_quality():
    path = Path("benchmark-results/inputs/ztf-dr24-npix558.parquet")
    if not path.is_file():
        pytest.skip("external observed file is not bundled or downloaded by tests")
    layout = ztf.ztf_layout(path)
    assert layout["object_rows"] == 899259
    assert layout["raw_observations"] == 18700759
    assert layout["full_file_hash_verified"] is False
    first_four = ztf.ztf_layout(path, row_groups=[0, 1, 2, 3])
    assert first_four["object_rows"] == 524288
    assert first_four["raw_observations"] == 10647549
    observed = valid = objects = 0
    for batch in ztf.iter_ztf_batches(path):
        observed += len(batch.arrays["hmjd"])
        valid += int(batch.arrays["valid"].sum())
        objects += batch.metadata["object_rows"]
        assert batch.arrays["mag"].dtype == np.dtype("float32")
        assert batch.arrays["magerr"].dtype == np.dtype("float32")
    assert (objects, observed, valid) == (899259, 18700759, 16417450)


def test_optional_actual_pinned_shard_bounded_full_ztf_8192_streamed_counts_and_quality():
    """Separate full-input profile; a pass does not clear the default profile."""
    path = Path("benchmark-results/inputs/ztf-dr24-npix558.parquet")
    if not path.is_file():
        pytest.skip("external observed file is not bundled or downloaded by tests")
    layout = ztf.ztf_layout(path)
    assert layout["object_rows"] == 899259
    assert layout["raw_observations"] == 18700759
    assert layout["full_file_hash_verified"] is False
    first_four = ztf.ztf_layout(path, row_groups=[0, 1, 2, 3])
    assert first_four["object_rows"] == 524288
    assert first_four["raw_observations"] == 10647549
    observed = valid = objects = 0
    for batch in ztf.iter_ztf_batches(path, batch_objects=8192):
        observed += len(batch.arrays["hmjd"])
        valid += int(batch.arrays["valid"].sum())
        objects += batch.metadata["object_rows"]
        assert batch.metadata["object_rows"] <= 8192
        assert batch.arrays["mag"].dtype == np.dtype("float32")
        assert batch.arrays["magerr"].dtype == np.dtype("float32")
    assert (objects, observed, valid) == (899259, 18700759, 16417450)

"""Independent typed lexsort and bounded ragged controls for catalog workflows."""

import warnings

import astropy.table as astropy_table
import astropy.units as u
import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.testing import assert_allclose, assert_array_equal

from benchmarks import workloads
from benchmarks.run import assert_parity
from benchmarks.workloads import _numpy_group_by, _NumpyPaddedReduction, build
from rastropy import _native, capture_dispatch, use_backend
from rastropy.table import QTable, Table


def assert_grouped(actual, expected):
    assert_parity(actual, expected, 0, 0)
    assert actual.colnames == expected.colnames
    assert actual.groups.indices.dtype == expected.groups.indices.dtype
    assert_array_equal(actual.groups.indices, expected.groups.indices)
    assert_parity(actual.groups.keys, expected.groups.keys, 0, 0)
    assert actual.groups.keys.colnames == expected.groups.keys.colnames
    for name in expected.groups.keys.colnames:
        assert actual.groups.keys[name].dtype == expected.groups.keys[name].dtype
        assert_array_equal(actual.groups.keys[name], expected.groups.keys[name])
    for name in actual.colnames:
        assert not np.shares_memory(actual[name], expected[name])


def mixed_keys(cls=Table, endian=False):
    table = cls(
        {
            "signed": np.array([-128, 0, -1, 127, -1, 0], dtype=">i2" if endian else "i2"),
            "unsigned": np.array(
                [2**64 - 1, 2**63, 2**63 + 1, 0, 2**63 + 1, 2**63], dtype=">u8" if endian else "u8"
            ),
            "flag": [True, False, True, False, True, False],
            "row": np.arange(6, dtype=np.int64),
            "flux": np.array([10.0, -0.0, 11.0, 4.0, 12.0, 0.0]),
        },
        meta={"survey": ["fixture"], "grouped_by_table_cols": "parent marker"},
    )
    table["signed"].description = "Signed key with small-width extrema"
    table["signed"].meta = {"key": "first"}
    table["unsigned"].format = "d"
    table["flux"] = np.asarray(table["flux"]) * u.Jy
    return table


@pytest.mark.parametrize("keys", [["signed", "unsigned", "flag"], ("unsigned", "signed", "flag")])
@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("endian", [False, True])
def test_lexsort_control_preserves_typed_keys_order_metadata_and_units(keys, cls, endian):
    table = mixed_keys(cls, endian)
    saved = table.copy()
    expected = astropy_table.Table.group_by(table, keys)
    with use_backend("auto"), capture_dispatch() as routes:
        actual = _numpy_group_by(table, keys)
    assert not any(backend == "rust" for operation, backend, reason in routes)
    assert_grouped(actual, expected)
    assert_parity(table, saved, 0, 0)
    assert actual.groups.keys.meta == {"grouped_by_table_cols": True}
    expected_order = [0, 2, 4, 1, 5, 3] if keys[0] == "signed" else [3, 1, 5, 2, 4, 0]
    assert_array_equal(actual["row"], expected_order)
    assert_array_equal(actual.groups.indices, [0, 1, 3, 5, 6])


def test_full_uint64_precision_is_not_lost_to_common_float_dtype():
    table = Table(
        {
            "signed": np.array([-1, -1, 0, 0], dtype=np.int64),
            "unsigned": np.array([2**63, 2**63 + 1, 2**64 - 2, 2**64 - 1], dtype=np.uint64),
            "row": np.arange(4),
        }
    )
    actual = _numpy_group_by(table, ["signed", "unsigned"])
    expected = astropy_table.Table.group_by(table, ["signed", "unsigned"])
    assert_grouped(actual, expected)
    assert len(actual.groups.keys) == 4
    assert_array_equal(actual.groups.indices, np.arange(5))


def test_lexsort_control_empty_table_and_noncanonical_bool_values():
    empty = mixed_keys()[:0]
    assert_grouped(
        _numpy_group_by(empty, ["unsigned", "flag"]),
        astropy_table.Table.group_by(empty, ["unsigned", "flag"]),
    )
    raw = np.frombuffer(bytes([2, 1, 255, 0, 1, 2]), dtype=np.bool_)
    table = Table([raw, np.arange(6)], names=["flag", "row"], copy=False)
    actual = _numpy_group_by(table, "flag")
    expected = astropy_table.Table.group_by(table, "flag")
    assert_grouped(actual, expected)
    assert_array_equal(actual["row"], [3, 0, 1, 2, 4, 5])
    assert_array_equal(
        actual.groups.keys["flag"].view(np.uint8), expected.groups.keys["flag"].view(np.uint8)
    )


@given(seed=st.integers(0, 2**32 - 1), reverse=st.booleans())
@settings(max_examples=20, deadline=None)
def test_lexsort_control_random_mixed_integer_tuples(seed, reverse):
    rng = np.random.default_rng(seed)
    n = 192
    table = Table(
        {
            "signed": rng.integers(-10, 10, n, dtype=np.int16),
            "unsigned": rng.integers(0, 20, n, dtype=np.uint64) + np.uint64(2**63),
            "flag": rng.integers(0, 2, n).astype(bool),
            "row": np.arange(n),
        }
    )
    keys = ["unsigned", "flag", "signed"] if reverse else ["signed", "unsigned", "flag"]
    actual = _numpy_group_by(table, keys)
    assert_grouped(actual, astropy_table.Table.group_by(table, keys))
    for start, stop in zip(actual.groups.indices[:-1], actual.groups.indices[1:]):
        assert np.all(np.diff(actual["row"][start:stop]) > 0)


@pytest.mark.parametrize("function,reference", [(np.nanmedian, np.median), (np.nanstd, np.std)])
@pytest.mark.parametrize("lengths", [[1], [2, 3, 1, 5, 4], [8, 2, 1, 1, 1, 1, 1, 1], [31, 32, 29]])
def test_padded_reduction_finite_ragged_samples_match_per_group_reference(
    function, reference, lengths
):
    rng = np.random.default_rng(11)
    values = rng.normal(17, 0.2, sum(lengths)).astype(np.float64)
    starts = np.r_[0, np.cumsum(lengths)[:-1]].astype(np.intp)
    saved_values, saved_starts = values.copy(), starts.copy()
    values.flags.writeable = starts.flags.writeable = False
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        actual = _NumpyPaddedReduction(function).reduceat(values, starts)
    expected = np.array(
        [reference(values[start : start + length]) for start, length in zip(starts, lengths)]
    )
    assert not caught
    assert actual.dtype == expected.dtype == np.dtype("float64")
    if reference is np.median:
        assert_array_equal(actual, expected)
    else:
        assert_allclose(actual, expected, rtol=2e-12, atol=2e-12)
    assert_array_equal(values, saved_values)
    assert_array_equal(starts, saved_starts)


@pytest.mark.parametrize(
    "starts",
    [
        [],
        [1, 4],
        [0, 0, 4],
        [0, 5, 4],
        [-1, 4],
        [0, -1],
        [0, 8],
        [0, 9],
        [np.iinfo(np.intp).min],
        [0, np.iinfo(np.intp).min],
        np.array([0, 2**63], dtype=np.uint64),
        np.array([0, 2**64 - 1], dtype=np.uint64),
        np.array([0.0, 4.0]),
        np.array([False, True]),
        np.array([[0, 4]]),
    ],
)
def test_padded_reduction_rejects_malformed_incomplete_negative_or_overflow_starts(starts):
    with pytest.raises(ValueError):
        _NumpyPaddedReduction(np.nanmedian).reduceat(np.arange(8.0), np.asarray(starts))


@pytest.mark.parametrize(
    "values",
    [
        np.array([]),
        np.array([1.0, np.nan]),
        np.array([1.0, np.inf]),
        np.array([1.0, -np.inf]),
        np.array([1.0, 2.0], dtype=np.float32),
        np.array([1, 2], dtype=np.int64),
        np.ones((2, 2)),
    ],
)
def test_padded_reduction_rejects_empty_nonfinite_nonfloat64_or_multidimensional_values(values):
    with pytest.raises(ValueError):
        _NumpyPaddedReduction(np.nanstd).reduceat(values, np.array([0], dtype=np.intp))


def test_padded_reduction_hard_cap_rejects_before_calling_algorithm():
    calls = []

    def algorithm(values, axis):
        calls.append(values.shape)
        return np.nanmedian(values, axis=axis)

    # Eight groups, sixteen values: max length eight exactly reaches 4N.
    starts = np.r_[0, np.cumsum([8, 2, 1, 1, 1, 1, 1, 1])[:-1]].astype(np.intp)
    _NumpyPaddedReduction(algorithm).reduceat(np.arange(16.0), starts)
    assert calls == [(8, 8)]
    calls.clear()
    # Increasing the longest group to nine exceeds the same 4N cap.
    starts = np.r_[0, np.cumsum([9, 1, 1, 1, 1, 1, 1, 1])[:-1]].astype(np.intp)
    with pytest.raises(ValueError, match="four times"):
        _NumpyPaddedReduction(algorithm).reduceat(np.arange(16.0), starts)
    assert calls == []


CASES = {
    "epoch_catalog_multikey": "numpy_lexsort_regular_pipeline",
    "epoch_catalog_multikey_wide": "numpy_lexsort_regular_pipeline",
    "table_group_multi": "numpy_lexsort",
    "table_unique_multi": "numpy_lexsort",
    "table_group_u64": "numpy_lexsort",
    "table_unique_u64": "numpy_lexsort",
}


@pytest.mark.parametrize("case,label", list(CASES.items()))
@pytest.mark.parametrize("rows", [128, 4096])
def test_new_workflows_reference_candidate_and_independent_controls(case, label, rows):
    if rows >= 4096 and not hasattr(_native, "table_group_indices_multi"):
        pytest.skip("shared multikey release build is not yet available")
    workload = build(case, "smoke", seed=35, rows=rows, epochs_per_source=4)
    assert workload.elements == rows
    assert set(workload.controls or {}) == {label}
    with use_backend("auto"), capture_dispatch() as reference_routes:
        expected = workload.reference()
    with use_backend("auto"), capture_dispatch() as candidate_routes:
        actual = workload.candidate()
    with use_backend("auto"), capture_dispatch() as control_routes:
        control = workload.controls[label]()
    assert not any(backend == "rust" for _, backend, _ in reference_routes)
    assert not any(backend == "rust" for _, backend, _ in control_routes)
    if rows >= 4096:
        assert any(backend == "rust" for _, backend, _ in candidate_routes)
    assert_parity(actual, expected, workload.rtol, workload.atol)
    assert_parity(control, expected, workload.rtol, workload.atol)
    if "group" in case:
        assert_grouped(actual["table"], expected["table"])
        assert_grouped(control["table"], expected["table"])
    table = actual["table"] if isinstance(actual, dict) else actual
    if case.endswith("_u64"):
        assert table["source_id"].dtype == np.dtype("uint64")
        assert table["source_id"].max() > np.uint64(2**63)
    else:
        assert "band" in table.colnames and table["band"].dtype == np.dtype("uint8")


def observed_fixture(monkeypatch, lengths):
    def observed(path, band, table_class):
        assert path == "fixture-only" and band == "all"
        ids = np.repeat(np.arange(len(lengths), dtype=np.int64), lengths)
        table = table_class(
            {
                "source_id": ids // 2,
                "band": (ids % 2).astype(np.uint8),
                "magnitude": np.linspace(15.0, 20.0, ids.size),
                "magnitude_error": np.linspace(0.01, 0.1, ids.size),
            },
            meta={"observed_fixture": {"selection": "finite"}},
        )
        table["magnitude"].unit = table["magnitude_error"].unit = "mag"
        return table, ["source_id", "band"], "observed-control-test-only"

    monkeypatch.setattr(workloads, "_observed_photometry_table", observed)


def test_observed_ragged_pipeline_control_rebuilds_and_preserves_classes_units_and_context(
    monkeypatch,
):
    observed_fixture(monkeypatch, [2, 3, 1, 5, 4])
    workload = build(
        "epoch_catalog", "smoke", photometry_archive="fixture-only", photometry_band="all"
    )
    assert set(workload.controls) == {"numpy_lexsort_padded_pipeline"}
    with capture_dispatch() as routes:
        actual = workload.controls["numpy_lexsort_padded_pipeline"]()
    expected = workload.reference()
    assert not any(backend == "rust" for _, backend, _ in routes)
    assert_parity(actual, expected, workload.rtol, workload.atol)
    assert actual.meta == {"observed_fixture": {"selection": "finite"}}
    assert actual["magnitude"].unit == u.mag and actual["magnitude_scatter"].unit == u.mag
    assert actual["band"].dtype == np.dtype("uint8")
    # The control must rebuild the grouping every call, not reuse its setup preview.
    original_group = workloads._numpy_group_by
    calls = []

    def group_spy(*args):
        calls.append(True)
        return original_group(*args)

    monkeypatch.setattr(workloads, "_numpy_group_by", group_spy)
    assert_parity(
        workload.controls["numpy_lexsort_padded_pipeline"](), expected, workload.rtol, workload.atol
    )
    assert calls == [True]


def test_observed_pipeline_does_not_advertise_an_over_budget_padded_control(monkeypatch):
    observed_fixture(monkeypatch, [9, 1, 1, 1, 1, 1, 1, 1])
    workload = build(
        "epoch_catalog", "smoke", photometry_archive="fixture-only", photometry_band="all"
    )
    assert workload.controls is None

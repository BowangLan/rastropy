"""Validate the domains and output parity of existing NumPy grouped controls."""

import numpy as np
import pytest

from benchmarks import run, workloads
from benchmarks.workloads import _NumpyRegularReduction, build
from rastropy import capture_dispatch


@pytest.mark.parametrize("function", [np.median, np.std, np.var])
@pytest.mark.parametrize("width,size", [(4, 12), (4, 14), (4, 13), (8, 3), (1, 5)])
def test_regular_reduction_full_groups_and_short_tail(function, width, size):
    values = np.random.default_rng(21).normal(size=size)
    before = values.copy()
    starts = np.arange(0, size, width, dtype=np.intp)
    starts_before = starts.copy()
    control = _NumpyRegularReduction(function, width)
    expected = np.array([function(values[start : start + width]) for start in starts])
    actual = control.reduceat(values, starts)
    assert actual.dtype == expected.dtype and actual.shape == expected.shape
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(control(values), function(values))
    np.testing.assert_array_equal(values, before)
    np.testing.assert_array_equal(starts, starts_before)


@pytest.mark.parametrize(
    "starts",
    [
        np.array([1, 4, 8]),
        np.array([0, 3, 8]),
        np.array([0, 4]),
        np.array([0, 4, 8, 10]),
        np.array([0, 8, 4]),
        np.array([0, 4, 4, 8]),
        np.array([-4, 0, 4, 8]),
        np.array([[0, 4, 8]]),
        np.array([]),
        np.array([0.0, np.nan, 8.0]),
        np.array([0.0, np.inf, 8.0]),
    ],
)
def test_regular_reduction_rejects_nonregular_or_malformed_starts(starts):
    with pytest.raises(ValueError, match="requires equally spaced groups"):
        _NumpyRegularReduction(np.median, 4).reduceat(np.arange(10.0), starts)


def verify_controls(workload, expected_label):
    assert set(workload.controls or {}) == {expected_label}
    expected = workload.reference()
    with capture_dispatch() as control_routes:
        actual = workload.controls[expected_label]()
    assert not any(backend == "rust" for _, backend, _ in control_routes)
    run.assert_parity(actual, expected, workload.rtol, workload.atol)
    return actual, expected


@pytest.mark.parametrize("case", ["grouped_median", "grouped_std", "grouped_var"])
@pytest.mark.parametrize("rows", [256, 259])
def test_balanced_reduction_workloads_offer_regular_full_and_tail_control(case, rows):
    workload = build(case, "smoke", rows=rows, epochs_per_source=4)
    assert workload.elements == rows
    verify_controls(workload, "numpy_regular_cadence_reduction")


@pytest.mark.parametrize("case", ["epoch_catalog", "epoch_catalog_wide", "epoch_catalog_string"])
def test_balanced_full_pipeline_control_has_reference_parity(case):
    workload = build(case, "smoke", rows=256, epochs_per_source=4)
    verify_controls(workload, "numpy_regular_cadence_pipeline")


@pytest.mark.parametrize("case", ["epoch_catalog", "epoch_catalog_wide", "epoch_catalog_string"])
def test_short_tail_pipeline_does_not_assume_final_position_after_key_sort(case):
    # Wide/string ordering can move the incomplete group into the middle.
    # The builder conservatively keeps the pipeline control to complete cadence.
    workload = build(case, "smoke", rows=259, epochs_per_source=4)
    assert not workload.controls


@pytest.mark.parametrize(
    "case",
    [
        "grouped_median",
        "grouped_std",
        "grouped_var",
        "epoch_catalog",
        "epoch_catalog_wide",
        "epoch_catalog_string",
    ],
)
def test_geometric_cadence_does_not_offer_regular_reshape_control(case):
    workload = build(case, "smoke", rows=257, epochs_per_source=4, group_distribution="geometric")
    assert not workload.controls
    assert "geometric cadence" in workload.description


def install_observed_fixture(monkeypatch):
    def observed(path, band, table_class):
        assert path == "observed-test-only" and band == "g"
        table = table_class(
            {
                "source_id": np.repeat([5, 8, 12, 21], [2, 4, 1, 3]),
                "magnitude": np.linspace(20.0, 21.0, 10),
                "magnitude_error": np.linspace(0.01, 0.03, 10),
            },
            meta={"observational_provenance": {"test_fixture": True}},
        )
        for name in ("magnitude", "magnitude_error"):
            table[name].unit = "mag"
        return table, "source_id", "observed test fixture, irregular visits"

    monkeypatch.setattr(workloads, "_observed_photometry_table", observed)


@pytest.mark.parametrize("case", ["grouped_median", "grouped_std", "grouped_var", "epoch_catalog"])
def test_observed_inputs_never_offer_synthetic_regular_cadence_control(monkeypatch, case):
    install_observed_fixture(monkeypatch)
    workload = build(case, "smoke", photometry_archive="observed-test-only")
    assert workload.elements == 10
    assert "numpy_regular_cadence_pipeline" not in (workload.controls or {})
    if case == "epoch_catalog":
        verify_controls(workload, "numpy_lexsort_padded_pipeline")
    else:
        assert not workload.controls
    assert "observed test fixture" in workload.description


@pytest.mark.parametrize("case", ["grouped_min", "grouped_max"])
@pytest.mark.parametrize("distribution", ["balanced", "geometric"])
def test_extrema_ufunc_control_is_exact_for_regular_and_irregular_groups(case, distribution):
    workload = build(case, "smoke", rows=259, epochs_per_source=4, group_distribution=distribution)
    assert workload.rtol == workload.atol == 0
    actual, expected = verify_controls(workload, "astropy_ufunc_reduceat")
    run.assert_parity(actual, expected, rtol=0, atol=0)


@pytest.mark.parametrize("case", ["grouped_min", "grouped_max"])
def test_extrema_ufunc_control_remains_valid_for_observed_irregular_groups(monkeypatch, case):
    install_observed_fixture(monkeypatch)
    workload = build(case, "smoke", photometry_archive="observed-test-only")
    actual, expected = verify_controls(workload, "astropy_ufunc_reduceat")
    run.assert_parity(actual, expected, rtol=0, atol=0)

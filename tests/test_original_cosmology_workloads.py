"""Benchmark genuine prebound objects, whole scope cost and complete FITS inputs."""

import astropy.cosmology as reference
import numpy as np
import pytest
from astropy.io import fits
from rastropy_cosmology_test_runtime import SCOPE_RUNTIME_SUPPORTED, SCOPE_SUCCESS_SKIP_REASON

from benchmarks.run import assert_parity
from benchmarks.workloads import build
from rastropy import capture_dispatch, use_backend

pytestmark = pytest.mark.skipif(not SCOPE_RUNTIME_SUPPORTED, reason=SCOPE_SUCCESS_SKIP_REASON)
CASES = ("cosmology_original_column_distance", "cosmology_original_age_distance")


def check(workload, n):
    with use_backend("auto"), capture_dispatch() as baseline_dispatch:
        expected = workload.reference()
    assert not baseline_dispatch
    with use_backend("auto"), capture_dispatch() as dispatch:
        actual = workload.candidate()
    assert_parity(actual, expected, workload.rtol, workload.atol)
    expected_methods = (
        ("comoving_distance",)
        if workload.name.endswith("column_distance")
        else ("age", "comoving_distance")
    )
    assert {
        "cosmology.original.FlatLambdaCDM." + name for name in expected_methods
    } <= {operation for operation, backend, _ in dispatch if backend == "rust"}
    leaves = actual.values() if isinstance(actual, dict) else (actual,)
    assert all(value.shape == (n,) for value in leaves)
    assert workload.elements == workload.fixture_metadata["rows"] == n
    assert workload.fixture_metadata["same_prebound_original_public_methods"]
    assert workload.fixture_metadata["scope_constructor_entry_call_exit_inside_candidate_clock"]
    assert workload.fixture_metadata["project_votes"] == 0
    from rastropy import _cosmology_scope

    assert _cosmology_scope._ACTIVE is None
    assert all(
        name not in vars(reference.FlatLambdaCDM) for name in _cosmology_scope._METHODS.values()
    )


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("rows", [37, 4096])
def test_original_objects_have_unaccelerated_baseline_and_real_native_candidate(name, rows):
    workload = build(name, "smoke", rows=rows)
    check(workload, rows)
    assert workload.fixture_metadata["observations"] is False


@pytest.mark.parametrize("name", CASES)
def test_supplied_FITS_redshifts_keep_all_rows_even_with_smaller_rows_option(tmp_path, name):
    path = tmp_path / "catalog.fits"
    values = np.linspace(0.02, 0.98, 67)
    fits.BinTableHDU.from_columns([fits.Column(name="z", format="D", array=values)]).writeto(path)
    workload = build(name, "smoke", rows=5, catalog_fits=path)
    check(workload, 67)
    assert workload.fixture_metadata["all_FITS_rows_retained"]
    assert workload.fixture_metadata["source_FITS"] == str(path.resolve())
    assert workload.fixture_metadata["observations"] is None
    assert workload.fixture_metadata["observational_provenance_verified"] is False

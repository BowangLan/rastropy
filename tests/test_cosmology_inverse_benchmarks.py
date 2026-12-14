"""Benchmark contracts: preserve targets, disclose scope, and compare full calls."""

import hashlib

import astropy.cosmology as reference
import numpy as np
import pytest

from benchmarks.cosmology_inverse import INVERSE_CASES, build_inverse_workload


@pytest.mark.parametrize("name", INVERSE_CASES)
def test_inverse_workload_uses_full_public_calls_and_identical_readonly_targets(name, monkeypatch):
    from rastropy import cosmology as candidate

    calls = []

    def observe(api):
        def observed(function, values, **options):
            calls.append((function, values, options, values.value.tobytes(), api))
            return np.arange(len(values))

        return observed

    monkeypatch.setattr(reference, "z_at_value", observe("astropy.cosmology.z_at_value"))
    monkeypatch.setattr(
        candidate, "z_at_value_batch", observe("rastropy.cosmology.z_at_value_batch")
    )
    monkeypatch.setattr(candidate, "z_at_value", observe("rastropy.cosmology.z_at_value"))
    workload = build_inverse_workload(name, 37, 20261209)
    workload.reference()
    workload.candidate()
    a, b = calls
    assert a[1] is b[1] and a[3] == b[3]
    assert a[1].shape == (37,) and not a[1].flags.writeable
    public_brent = name.startswith("cosmology_inverse_brent_")
    expected_api = "z_at_value" if public_brent else "z_at_value_batch"
    expected_options = {"zmin": 1e-8, "zmax": 1000 if public_brent else 4.0, "ztol": 1e-8}
    assert a[2] == b[2] == expected_options
    method = "age" if name.endswith("_age") else "luminosity_distance"
    assert a[0].__self__ is reference.Planck18
    original_model = "_original_" in name
    assert b[0].__self__ is (reference.Planck18 if original_model else candidate.Planck18)
    if original_model:
        assert a[0] is b[0]
    assert a[0].__name__ == b[0].__name__ == method
    metadata = workload.fixture_metadata
    assert metadata["rows"] == workload.elements == 37
    assert metadata["observations"] is False
    assert metadata["source_redshifts_observed"] is False
    assert metadata["inverse_targets_observed"] is False
    assert metadata["same_original_bound_method"] is original_model
    assert metadata["candidate_forward_model"] == (
        "astropy.cosmology.Planck18" if original_model else "rastropy.cosmology.Planck18"
    )
    assert metadata["drop_in_coverage_vote"] is False and metadata["project_votes"] == 0
    assert metadata["comparison_kind"] == (
        "same-Brent-algorithm-forward-budget"
        if public_brent
        else "numerical-budget-different-solvers"
    )
    assert metadata["candidate_api"] == "rastropy.cosmology." + expected_api
    assert metadata["reference_api"] == "astropy.cosmology.z_at_value"
    assert a[4] == metadata["reference_api"] and b[4] == metadata["candidate_api"]
    assert metadata["target_method"] == "Planck18." + method
    assert metadata["solver_arguments"] == expected_options
    assert (workload.rtol, workload.atol) == ((2e-8, 2e-10) if public_brent else (4e-8, 4e-10))
    if public_brent:
        assert metadata["drop_in_api"] is True
    else:
        assert "drop_in_api" not in metadata
    source_redshifts = np.random.default_rng(20261209).uniform(0.02, 3.98, 37)
    assert np.all((source_redshifts > 0.02) & (source_redshifts < 3.98))
    np.testing.assert_array_equal(a[1], getattr(reference.Planck18, method)(source_redshifts))
    assert metadata["input_kind"] == "generated-derived-targets"
    assert metadata["source_redshift_interval"] == [0.02, 3.98]
    assert (
        metadata["source_redshift_sha256"] == hashlib.sha256(source_redshifts.tobytes()).hexdigest()
    )
    assert metadata["targets_sha256"] == hashlib.sha256(a[1].value.tobytes()).hexdigest()


@pytest.mark.parametrize("rows", [0, -1, True, 1.5, "32"])
def test_invalid_inverse_size_fails_before_target_generation(rows):
    with pytest.raises(ValueError, match="positive integer"):
        build_inverse_workload("cosmology_inverse_age", rows, 7)


def test_unknown_inverse_workload_is_rejected():
    with pytest.raises(ValueError, match="unknown"):
        build_inverse_workload("unknown", 32, 7)


@pytest.mark.parametrize("name", INVERSE_CASES)
def test_inverse_benchmarks_retain_standard_tiers_and_mark_expensive_reference(name):
    from benchmarks.run import _estimate

    medium_memory, medium_expensive = _estimate(name, "medium")
    large_memory, large_expensive = _estimate(name, "large")
    super_memory, super_expensive = _estimate(name, "super")
    assert medium_expensive and large_expensive and super_expensive
    assert 160 < medium_memory < large_memory < super_memory


@pytest.mark.parametrize("option", ["image_fits", "photometry_archive", "ztf_parquet"])
@pytest.mark.parametrize("name", INVERSE_CASES)
def test_inverse_benchmarks_reject_unimplemented_observed_target_modes(name, option):
    from benchmarks.workloads import build

    with pytest.raises(ValueError, match="generated derived targets"):
        build(name, "smoke", **{option: "not-opened"})


@pytest.mark.parametrize("name", ["cosmology_inverse_luminosity", "cosmology_inverse_age"])
def test_explicit_helpers_reject_catalog_mode_without_opening_input(name):
    from benchmarks.workloads import build

    with pytest.raises(
        ValueError, match="explicit inverse helpers require generated derived targets"
    ):
        build(name, "smoke", catalog_fits="not-opened")

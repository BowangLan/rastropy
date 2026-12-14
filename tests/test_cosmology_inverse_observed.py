"""Observed inverse fixtures retain every supplied row; no timing evidence is collected."""

import hashlib
import os
import warnings

import astropy.cosmology as reference
import numpy as np
import pytest
from astropy.cosmology import units as cosmology_units
from astropy.io import fits

from benchmarks.cosmology_inverse import INVERSE_CASES, _observed_redshifts
from benchmarks.workloads import build

PUBLIC_CASES = [name for name in INVERSE_CASES if name.startswith("cosmology_inverse_brent_")]


def catalog(tmp_path, redshifts, *, checksum=True):
    path = tmp_path / "redshifts.fits"
    column = fits.Column(name="z", format="E", array=np.asarray(redshifts, dtype=np.float32))
    fits.HDUList([fits.PrimaryHDU(), fits.BinTableHDU.from_columns([column])]).writeto(
        path, checksum=checksum
    )
    return path


@pytest.mark.parametrize("name", PUBLIC_CASES)
def test_observed_public_inverse_uses_full_original_catalog_and_resident_derived_targets(
    tmp_path, monkeypatch, name
):
    from rastropy import cosmology as candidate

    # Deliberately unsorted, with original precision and rows above the former
    # helper's zmax=4. Neither tier nor --rows may trim or replicate this input.
    z = np.array([5.4608, 0.0645, 3.98, 1.4937, 4.2, 0.1, 1.4937], dtype=np.float32)
    path = catalog(tmp_path, z)
    with fits.open(path) as hdus:
        original = np.array(hdus[1].data["z"], copy=True)
    calls = []

    def observe(api):
        def observed(function, values, **options):
            calls.append((api, function, values, options, values.value.tobytes()))
            return np.arange(len(values))

        return observed

    monkeypatch.setattr(reference, "z_at_value", observe("reference"))
    monkeypatch.setattr(candidate, "z_at_value", observe("candidate"))
    workload = build(name, "super", seed=47, rows=1, catalog_fits=path)
    method = "age" if name.endswith("_age") else "luminosity_distance"
    expected = getattr(reference.Planck18, method)(original)
    # Source preparation and target derivation have already finished.
    path.unlink()
    workload.reference()
    workload.candidate()
    first, second = calls
    assert [first[0], second[0]] == ["reference", "candidate"]
    assert first[2] is second[2]
    assert first[4] == second[4] == expected.value.tobytes()
    np.testing.assert_array_equal(first[2], expected)
    assert not first[2].flags.writeable
    assert first[3] == second[3] == {"zmin": 1e-8, "zmax": 1000, "ztol": 1e-8}
    assert first[1].__self__ is reference.Planck18
    original_model = "_original_" in name
    assert second[1].__self__ is (reference.Planck18 if original_model else candidate.Planck18)
    if original_model:
        assert first[1] is second[1]
    metadata = workload.fixture_metadata
    assert workload.elements == metadata["rows"] == len(original)
    assert metadata["input_kind"] == "observed-derived-targets"
    assert metadata["observations"] is True
    assert metadata["source_redshifts_observed"] is True
    assert metadata["inverse_targets_observed"] is False
    assert metadata["source_selection"] == "none; every original row in order; no replication"
    assert "every observed catalog redshift outside the clock" in metadata["target_derivation"]
    assert metadata["source_redshift_dtype"] == original.dtype.str == ">f4"
    assert metadata["source_redshift_shape"] == metadata["target_shape"] == [len(original)]
    assert metadata["source_redshift_sha256"] == hashlib.sha256(original.tobytes()).hexdigest()
    assert metadata["target_dtype"] == expected.dtype.str
    assert metadata["targets_sha256"] == hashlib.sha256(expected.value.tobytes()).hexdigest()
    assert metadata["source_catalog"]["hdu"] == 1
    assert metadata["source_catalog"]["column"] == "z"
    assert metadata["source_catalog"]["path"] == str(path.resolve())
    assert set(metadata["source_catalog"]["fits_checksums"].values()) == {"verified"}
    assert "seed" not in metadata and "source_redshift_interval" not in metadata
    assert metadata["drop_in_coverage_vote"] is False and metadata["project_votes"] == 0
    assert metadata["same_original_bound_method"] is original_model


def test_observed_source_metadata_binds_exact_file_and_data(tmp_path):
    path = catalog(tmp_path, [0.5, 4.5, 0.2])
    content = path.read_bytes()
    redshifts, source = _observed_redshifts(path)
    assert source["sha256"] == hashlib.sha256(content).hexdigest()
    assert source["bytes"] == len(content)
    assert source["path"] == str(path.resolve())
    assert redshifts.dtype.str == ">f4" and not redshifts.flags.writeable
    np.testing.assert_array_equal(redshifts, np.array([0.5, 4.5, 0.2], dtype=np.float32))


@pytest.mark.parametrize("name", PUBLIC_CASES)
def test_observed_catalog_public_calls_match_reference_and_accelerate(tmp_path, name):
    from benchmarks.run import _evaluate, assert_parity
    from rastropy import capture_dispatch

    redshifts = np.linspace(0.0645, 5.4608, 37, dtype=np.float32)
    np.random.default_rng(19).shuffle(redshifts)
    path = catalog(tmp_path, redshifts)
    before = path.read_bytes()
    workload = build(name, "smoke", catalog_fits=path)
    expected, reference_warnings = _evaluate(workload.reference)
    with capture_dispatch() as dispatch:
        actual, candidate_warnings = _evaluate(workload.candidate)
    assert_parity(actual, expected, workload.rtol, workload.atol)
    assert candidate_warnings == reference_warnings
    assert actual.shape == expected.shape == redshifts.shape
    assert path.read_bytes() == before
    assert dispatch[("cosmology.z_at_value", "rust", "batched reference Brent algorithm")] == 1


@pytest.mark.parametrize("method", ["luminosity_distance", "age"])
def test_exact_bit_unique_scalar_reference_expands_to_full_reference_values(method):
    # This qualifies a separate correctness oracle for pure, warning-free
    # canonical methods. It does not reproduce full-call order, warning counts,
    # callback/cache state, output storage or timing.
    function = getattr(reference.Planck18, method)
    redshifts = np.array([4.5, 0.0645, 1.4937, 0.0645, 5.4608, 4.5], dtype=np.float32)
    targets = function(redshifts)
    targets.value[2] = np.nextafter(targets.value[1], np.inf)
    targets.flags.writeable = False
    before = targets.value.tobytes()
    keys, first, inverse = np.unique(
        targets.value.view(np.uint64), return_index=True, return_inverse=True
    )
    assert targets.dtype == np.dtype(np.float64) and targets.ndim == 1
    assert len(keys) == 4  # Exact duplicates merge; adjacent target bits remain distinct.
    assert targets.value[first][inverse].tobytes() == before
    options = {"zmin": 1e-8, "zmax": 1000, "ztol": 1e-8}
    with warnings.catch_warnings(record=True) as full_warnings:
        warnings.simplefilter("always")
        full = reference.z_at_value(function, targets, **options)
    answers = np.empty(len(first), dtype=np.float64)
    for index, value in enumerate(targets.value[first]):
        scalar_target = np.float64(value) * targets.unit
        assert scalar_target.dtype == targets.dtype and scalar_target.shape == ()
        with warnings.catch_warnings(record=True) as scalar_warnings:
            warnings.simplefilter("always")
            answer = reference.z_at_value(function, scalar_target, **options)
        assert not scalar_warnings
        assert answer.dtype == full.dtype == np.dtype(np.float64)
        assert answer.unit is full.unit is cosmology_units.redshift
        answers[index] = answer.value
    assert not full_warnings
    assert answers[inverse].shape == full.shape == targets.shape
    assert answers[inverse].tobytes() == full.value.tobytes()
    assert targets.value.tobytes() == before and not targets.flags.writeable


@pytest.mark.parametrize("invalid", [np.nan, np.inf, -np.inf])
def test_observed_inverse_rejects_nonfinite_rows_instead_of_selecting(tmp_path, invalid):
    path = catalog(tmp_path, [0.5, invalid, 4.5])
    with pytest.raises(ValueError, match="must be finite"):
        build("cosmology_inverse_brent_age", "smoke", catalog_fits=path)


def test_observed_inverse_rejects_empty_catalog(tmp_path):
    path = catalog(tmp_path, [])
    with pytest.raises(ValueError, match="at least one row"):
        build("cosmology_inverse_brent_age", "smoke", catalog_fits=path)


def test_observed_inverse_rejects_vector_catalog_before_target_derivation(tmp_path):
    path = tmp_path / "vector.fits"
    column = fits.Column(name="z", format="2E", array=np.ones((3, 2), dtype=np.float32))
    fits.BinTableHDU.from_columns([column]).writeto(path)
    with pytest.raises(ValueError, match="scalar numeric"):
        build("cosmology_inverse_brent_age", "smoke", catalog_fits=path)


def test_observed_inverse_rejects_corrupt_recorded_data_checksum(tmp_path):
    path = catalog(tmp_path, [0.5, 4.5, 0.2])
    with fits.open(path) as hdus:
        offset = hdus[1].fileinfo()["datLoc"]
    content = bytearray(path.read_bytes())
    content[offset + 3] ^= 1
    path.write_bytes(content)
    with pytest.raises(ValueError, match="verification failed"):
        build("cosmology_inverse_brent_age", "smoke", catalog_fits=path)


def test_observed_inverse_rejects_catalog_change_during_loading(tmp_path, monkeypatch):
    from benchmarks import workloads

    path = catalog(tmp_path, [0.5, 4.5, 0.2])
    original = workloads.catalog_layout

    def changed(source):
        layout = original(source)
        status = source.stat()
        os.utime(source, ns=(status.st_atime_ns, status.st_mtime_ns + 1_000_000_000))
        return layout

    monkeypatch.setattr(workloads, "catalog_layout", changed)
    with pytest.raises(RuntimeError, match="catalog changed"):
        _observed_redshifts(path)


@pytest.mark.parametrize("name", PUBLIC_CASES)
def test_observed_inverse_estimate_uses_catalog_rows_and_remains_expensive(tmp_path, name):
    from benchmarks.run import _estimate

    # Header-only resource estimation must retain all 105783 rows even when a
    # smoke tier and smaller explicit generated-row override are requested.
    path = catalog(tmp_path, np.ones(105783, dtype=np.float32))
    memory, expensive = _estimate(name, "smoke", catalog_fits=path, rows=1)
    assert memory == pytest.approx(160 + 105783 * (160 + 4) / 2**20)
    assert expensive

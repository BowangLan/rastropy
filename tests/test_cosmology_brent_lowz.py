"""Low-redshift inversion motivated by the pinned Bilby distance-array fixture."""

import warnings

import astropy.cosmology as reference
import astropy.units as u
import numpy as np
import pytest

import rastropy.cosmology as fast
from rastropy import capture_dispatch


@pytest.mark.parametrize("name", ["Planck18", "WMAP9"])
@pytest.mark.parametrize("original_model", [False, True])
def test_complete_bilby_distance_array_matches_original_api(name, original_model):
    model = getattr(reference if original_model else fast, name)
    distances = np.linspace(1, 1000, 100) * u.Mpc
    before = distances.value.tobytes()
    with warnings.catch_warnings(record=True) as captured, capture_dispatch() as audit:
        warnings.simplefilter("always")
        actual = fast.z_at_value(model.luminosity_distance, distances)
    expected = reference.z_at_value(getattr(reference, name).luminosity_distance, distances)
    assert not captured
    assert np.min(expected.value) < 0.01
    assert audit[("cosmology.z_at_value", "rust", "batched reference Brent algorithm")] == 1
    assert type(actual) is type(expected) and actual.unit is expected.unit
    assert actual.dtype == expected.dtype and actual.strides == expected.strides
    for flag in ["C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED"]:
        assert actual.flags[flag] == expected.flags[flag]
    np.testing.assert_allclose(actual.value, expected.value, rtol=2e-8, atol=2e-10)
    assert distances.value.tobytes() == before


@pytest.mark.parametrize(
    "method",
    [
        "comoving_distance",
        "luminosity_distance",
        "age",
        "lookback_time",
        "distmod",
        "comoving_volume",
    ],
)
@pytest.mark.parametrize("native_fit", [False, True])
def test_low_redshift_domain_default_solver_and_native_threshold(method, native_fit):
    roots = np.geomspace(1.001e-6, 0.02, 32)
    seed_targets = getattr(reference.Planck18, method)(roots)
    if native_fit:
        targets = np.tile(seed_targets.value, 128) * seed_targets.unit
    else:
        targets = seed_targets
    with capture_dispatch() as audit:
        actual = fast.z_at_value(getattr(fast.Planck18, method), targets)
    scalar = reference.z_at_value(getattr(reference.Planck18, method), seed_targets)
    expected = np.tile(scalar.value, 128) if native_fit else scalar.value
    assert audit[("cosmology.z_at_value", "rust", "batched reference Brent algorithm")] == 1
    np.testing.assert_allclose(actual.value, expected, rtol=2e-8, atol=2e-10)


@pytest.mark.parametrize("root", [1e-7, 1e-6])
def test_lower_admission_boundary_keeps_exact_reference_path(root):
    targets = reference.Planck18.luminosity_distance(np.full(32, root))
    expected = reference.z_at_value(reference.Planck18.luminosity_distance, targets)
    with capture_dispatch() as audit:
        actual = fast.z_at_value(fast.Planck18.luminosity_distance, targets)
    assert np.array_equal(actual.value, expected.value)
    assert audit[("cosmology.z_at_value", "astropy", "outside batched Brent domain")] == 1

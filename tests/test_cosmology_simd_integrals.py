"""Focused integration sources for 0.11; require its separately built native.

Portable assertions distinguish detected hardware from actual vector rows.
Existing 52 realization tests and Buffer46 remain unchanged alongside this file.
"""

import astropy.cosmology as reference
import numpy as np
import pytest
from numpy.testing import assert_allclose, assert_array_equal

from rastropy import _native
from rastropy import cosmology as fast

N = 4096
OLD_KEYS = {
    "rows",
    "supported_physics_key",
    "setup_attempts",
    "setup_integrand_samples",
    "transform_terms",
    "setup_failed",
    "chebyshev_rows",
    "quadrature_rows",
    "equal_rows",
    "tiny_interval_rows",
    "nonfinite_or_wrong_sign_rows",
}
NEW_KEYS = {
    "zero_anchor_setups",
    "simd_detection_attempted",
    "avx2_detected",
    "simd_vector_blocks",
    "simd_candidate_rows",
    "scalar_candidate_rows",
}


def native_arguments(model, left, right, lookback):
    info = model._nu_info
    if info.has_massive_nu:
        gamma = float(model.Ogamma0)
        neff, massless = float(info.neff_per_nu), int(info.n_massless_nu)
        nu_y = np.array(info.nu_y, dtype=np.float64, copy=True)
    else:
        gamma, neff, massless = float(model.Ogamma0 + model.Onu0), 0.0, 0
        nu_y = np.empty(0, dtype=np.float64)
    key = [
        float(model.H0.value),
        float(model.Om0),
        float(model.Tcmb0.value),
        float(model.Neff),
        *(float(v) for v in model.m_nu.value),
    ]
    args = (
        np.require(left, dtype=np.float64, requirements=["C", "A"]),
        np.require(right, dtype=np.float64, requirements=["C", "A"]),
        float(model.Om0),
        float(model.Ode0),
        gamma,
        neff,
        massless,
        nu_y,
        fast._NODES,
        fast._WEIGHTS,
        lookback,
    )
    return args, key


def assert_count_contract(count, rows):
    assert set(count) == OLD_KEYS | NEW_KEYS
    assert count["rows"] == rows
    assert count["supported_physics_key"]
    assert count["chebyshev_rows"] + count["quadrature_rows"] + count["equal_rows"] == rows
    assert count["simd_candidate_rows"] == 4 * count["simd_vector_blocks"]
    assert count["simd_candidate_rows"] + count["scalar_candidate_rows"] == (
        count["chebyshev_rows"] + count["nonfinite_or_wrong_sign_rows"]
    )


def assert_old_quadrature_control(args, key):
    raw_old = _native.flcdm_integrals(*args)
    control, count = _native.flcdm_realization_integrals(*args, key, False)
    equal = args[0] == args[1]
    assert_array_equal(control[~equal].view(np.uint64), raw_old[~equal].view(np.uint64))
    # The existing 13-argument wrapper returns positive zero for equality,
    # including opposite signed zeros; the raw old11 expression may return -0.
    assert_array_equal(control[equal].view(np.uint64), np.zeros(equal.sum()).view(np.uint64))
    assert count["zero_anchor_setups"] == count["setup_attempts"] == 0
    assert not count["simd_detection_attempted"] and not count["avx2_detected"]
    assert count["simd_vector_blocks"] == count["simd_candidate_rows"] == 0
    assert count["scalar_candidate_rows"] == count["chebyshev_rows"] == 0
    # Without a fitted polynomial, old semantics do not classify tiny rows.
    assert count["tiny_interval_rows"] == 0
    old = raw_old.copy()
    old[equal] = 0.0
    return old


@pytest.mark.parametrize("name", ["Planck18", "WMAP9"])
@pytest.mark.parametrize("lookback", [False, True])
@pytest.mark.parametrize("size", [4096, 4097, 4098, 4099])
def test_native_vector_blocks_remainders_and_old_11arg_control(name, lookback, size):
    model = getattr(fast, name)
    left, right = np.zeros(size), np.linspace(0.001, 4.0, size)
    args, key = native_arguments(model, left, right, lookback)
    before = [x.tobytes() for x in args if isinstance(x, np.ndarray)]
    values, count = _native.flcdm_realization_integrals(*args, key, True)
    assert_count_contract(count, size)
    assert count["setup_attempts"] == count["zero_anchor_setups"] == 1
    assert count["setup_integrand_samples"] == 49 and count["transform_terms"] == 2401
    assert count["simd_detection_attempted"] and not count["setup_failed"]
    blocks = size // 4 if count["avx2_detected"] else 0
    assert count["simd_vector_blocks"] == blocks
    assert count["scalar_candidate_rows"] == size - blocks * 4
    assert count["chebyshev_rows"] == size
    assert count["quadrature_rows"] == count["equal_rows"] == count["tiny_interval_rows"] == 0
    assert count["nonfinite_or_wrong_sign_rows"] == 0
    old = assert_old_quadrature_control(args, key)
    scale = model.hubble_time.value if lookback else model.hubble_distance.value
    assert_allclose(values * scale, old * scale, rtol=2e-11, atol=2e-8)
    assert [x.tobytes() for x in args if isinstance(x, np.ndarray)] == before


@pytest.mark.parametrize("name", ["Planck18", "WMAP9"])
@pytest.mark.parametrize("lookback", [False, True])
@pytest.mark.parametrize("layout", ["generic", "equal", "tiny", "mixed"])
def test_native_generic_equal_tiny_and_mixed_blocks_keep_counter_meanings(name, lookback, layout):
    model = getattr(fast, name)
    if layout == "generic":
        left, right = np.linspace(0.1, 0.5, N), np.linspace(1.0, 4.0, N)
        expected = (0, 0, N)
    elif layout == "equal":
        left, right = np.zeros(N), np.full(N, -0.0)
        expected = (N, 0, 0)
    elif layout == "tiny":
        left, right = np.full(N, np.nextafter(0.0, 1.0)), np.zeros(N)
        expected = (0, N, 0)
    else:
        threshold = 64 * np.finfo(np.float64).eps
        left = np.resize([0.0, 4.0, 0.0, -0.0, 0.0, 0.0, 1.0, 2.0], N)
        right = np.resize(
            [4.0, 0.0, 0.0, 0.0, np.nextafter(0.0, 1.0), np.nextafter(threshold, np.inf), 2.0, 1.0],
            N,
        )
        expected = (N // 4, N // 8, N * 5 // 8)
    args, key = native_arguments(model, left, right, lookback)
    values, count = _native.flcdm_realization_integrals(*args, key, True)
    assert_count_contract(count, N)
    equal, tiny, cheb = expected
    assert count["equal_rows"] == equal
    assert count["tiny_interval_rows"] == count["quadrature_rows"] == tiny
    assert count["chebyshev_rows"] == count["scalar_candidate_rows"] == cheb
    assert count["simd_vector_blocks"] == count["simd_candidate_rows"] == 0
    old = assert_old_quadrature_control(args, key)
    width = np.abs(right - left)
    exact = (left == right) | (
        width <= 64 * np.finfo(np.float64).eps * np.maximum(1, np.maximum(abs(left), abs(right)))
    )
    assert_array_equal(values[exact].view(np.uint64), old[exact].view(np.uint64))
    assert_array_equal(np.signbit(values), np.signbit(old))
    scale = model.hubble_time.value if lookback else model.hubble_distance.value
    assert_allclose(values * scale, old * scale, rtol=2e-11, atol=2e-8)


@pytest.mark.parametrize("method", ["comoving_distance", "lookback_time", "age"])
def test_public_broadcast_and_strided_quantity_paths_report_actual_native_counts(
    method, monkeypatch
):
    from rastropy._config import capture_dispatch

    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    original = _native.flcdm_realization_integrals
    calls = []

    def observed(*args):
        result, count = original(*args)
        calls.append(dict(count))
        return result, count

    monkeypatch.setattr(_native, "flcdm_realization_integrals", observed)
    left = np.zeros((64, 1))
    right = np.linspace(0.001, 4.0, 64)[None, :]
    z = np.broadcast_to(right, (64, 64))
    before = [x.tobytes() for x in (left, right, z)]
    if method == "comoving_distance":
        actual = fast.Planck18.comoving_distance(left, right)
        expected = reference.Planck18.comoving_distance(left, right)
    else:
        actual = getattr(fast.Planck18, method)(z)
        expected = getattr(reference.Planck18, method)(z)
    assert type(actual) is type(expected) and actual.unit == expected.unit
    assert actual.shape == expected.shape == (64, 64)
    assert actual.dtype == expected.dtype == np.dtype(np.float64)
    assert_allclose(actual.value, expected.value, rtol=2e-11, atol=2e-8)
    assert [x.tobytes() for x in (left, right, z)] == before
    assert not z.flags.writeable
    assert not calls
    assert_array_equal(actual.value.view(np.uint64), expected.value.view(np.uint64))
    assert actual.value.strides == expected.value.strides
    assert all(
        actual.value.flags[name] == expected.value.flags[name]
        for name in (
            "C_CONTIGUOUS",
            "F_CONTIGUOUS",
            "OWNDATA",
            "WRITEABLE",
            "ALIGNED",
            "WRITEBACKIFCOPY",
        )
    )
    with capture_dispatch() as dispatch:
        fallback = getattr(fast.Planck18, method)(z)
    assert_array_equal(fallback.value.view(np.uint64), expected.value.view(np.uint64))
    assert dispatch and all(key[1] == "astropy" for key in dispatch)
    assert not calls
    one_dimensional = np.linspace(0.001, 4.0, N * 2)[::2]
    assert not one_dimensional.flags.c_contiguous
    original_bits = one_dimensional.tobytes()
    with capture_dispatch() as one_dimensional_dispatch:
        actual = getattr(fast.Planck18, method)(one_dimensional)
    expected = getattr(reference.Planck18, method)(one_dimensional)
    assert type(actual) is type(expected) and actual.unit == expected.unit
    assert actual.dtype == expected.dtype == np.dtype(np.float64)
    assert actual.shape == expected.shape == (N,)
    assert_allclose(actual.value, expected.value, rtol=2e-11, atol=2e-8)
    assert one_dimensional.tobytes() == original_bits
    assert any(key[1] == "rust" for key in one_dimensional_dispatch)
    assert len(calls) == 1
    assert_count_contract(calls[0], N)
    blocks = N // 4 if calls[0]["avx2_detected"] else 0
    assert calls[0]["simd_vector_blocks"] == blocks
    assert calls[0]["chebyshev_rows"] == N


@pytest.mark.parametrize("failure", ["length", "node_weight_length", "domain", "node_domain"])
def test_native_validation_failures_keep_existing_messages_before_simd_setup(failure):
    args, key = native_arguments(fast.Planck18, np.zeros(N), np.linspace(0.001, 4.0, N), False)
    invalid = list(args)
    message = "outside native FlatLambdaCDM quadrature domain"
    if failure == "length":
        invalid[1] = invalid[1][:-1].copy()
        message = "incompatible quadrature arrays"
    elif failure == "node_weight_length":
        invalid[8] = invalid[8][:-1].copy()
        message = "incompatible quadrature arrays"
    elif failure == "domain":
        invalid[1] = np.full(N, np.nextafter(4.0, np.inf))
    else:
        invalid[8] = np.full(48, np.nextafter(1.0, np.inf))
    with pytest.raises(ValueError) as raised:
        _native.flcdm_realization_integrals(*invalid, key, True)
    assert str(raised.value) == message

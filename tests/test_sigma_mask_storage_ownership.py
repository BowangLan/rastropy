"""Raw mask storage and alias behavior, with Astropy as an independent oracle."""

import numpy as np
import pytest
from astropy.stats import sigma_clip as reference_clip
from rastropy_storage_test_helpers import (
    backend_count,
    base_chain,
    outcome,
    resize_outcome,
    same_array,
    snapshot,
    storage_runtime,  # noqa: F401
)

from rastropy import _native, capture_dispatch, stats, use_backend


def clip_input(kind, *, clipped=True, size=512):
    data = np.linspace(-1.0, 1.0, size)
    if clipped:
        data[-1] = 20.0
    if kind == "C1":
        return data
    data = data.reshape(16, 32)
    if kind == "F2":
        return np.asfortranarray(data)
    if kind == "stride2":
        return np.repeat(data, 2, axis=1)[:, ::2]
    if kind == "readonly2":
        data.flags.writeable = False
    if kind == "endian2":
        return data.astype(">f8")
    if kind == "metadata2":
        return data.astype(np.dtype("f8", metadata={"observation": "flux"}))
    if kind == "float32":
        return data.astype("f4")
    if kind == "integer":
        return (data * 100).astype("i8")
    if kind == "nonfinite":
        data[0, :3] = [np.nan, np.inf, -np.inf]
    if kind == "masked":
        return np.ma.array(data, mask=np.arange(512).reshape(16, 32) % 11 == 0)
    return data


def same_masked(actual, expected, data, reference_data=None):
    assert type(actual) is type(expected) is np.ma.MaskedArray
    same_array(actual, expected)
    same_array(actual.data, expected.data)
    raw_actual, raw_expected = np.ma.getmask(actual), np.ma.getmask(expected)
    assert type(raw_actual) is type(raw_expected) is np.ndarray
    same_array(raw_actual, raw_expected)
    same_array(actual.mask, expected.mask)
    assert actual.fill_value == expected.fill_value
    assert actual.hardmask == expected.hardmask
    assert actual._sharedmask == expected._sharedmask
    assert getattr(actual, "unit", None) == getattr(expected, "unit", None)
    reference_data = data if reference_data is None else reference_data
    assert np.shares_memory(actual, data) == np.shares_memory(expected, reference_data)
    assert not np.shares_memory(raw_actual, data)
    assert np.shares_memory(actual.mask, raw_actual)
    assert np.shares_memory(expected.mask, raw_expected)
    # In the reference these are reshape views of NumPy-owned roots, for BOTH copy modes.
    assert raw_actual.base is not None and not raw_actual.flags.owndata
    assert base_chain(raw_actual)[1] is type(None)
    root = raw_actual
    while isinstance(root.base, np.ndarray):
        root = root.base
    assert root.flags.owndata and root.base is None


@pytest.mark.parametrize("kind", ["C1", "C2", "readonly2", "endian2", "metadata2"])
@pytest.mark.parametrize("copy", [False, True])
@pytest.mark.parametrize("clipped", [False, True])
@pytest.mark.parametrize("center,spread", [("mean", "std"), ("median", "mad_std")])
def test_native_mask_storage_copy_aliases_and_bounds(kind, copy, clipped, center, spread):
    data = clip_input(kind, clipped=clipped)
    before = snapshot(data)
    kwargs = dict(
        copy=copy, masked=True, return_bounds=True, cenfunc=center, stdfunc=spread, sigma=3.0
    )
    expected, expected_error, expected_warnings = outcome(lambda: reference_clip(data, **kwargs))
    before_policy = np.geterr()
    with capture_dispatch() as routes:
        actual, error, warnings = outcome(lambda: stats.sigma_clip(data, **kwargs))
    assert error == expected_error is None
    assert warnings == expected_warnings
    assert np.geterr() == before_policy
    result, low, high = actual
    reference_result, reference_low, reference_high = expected
    assert type(low) is type(reference_low) and type(high) is type(reference_high)
    np.testing.assert_allclose((low, high), (reference_low, reference_high), rtol=2e-12, atol=2e-12)
    same_masked(result, reference_result, data)
    assert backend_count(routes, "stats.sigma_clip", "rust") == 1
    assert backend_count(routes, "stats.sigma_clip", "astropy") == 0
    assert np.shares_memory(result.data, data) is (not copy)
    assert np.any(np.ma.getmask(result)) == clipped
    assert snapshot(data) == before

    raw_actual, raw_expected = np.ma.getmask(result), np.ma.getmask(reference_result)
    # The historical copy=True result incorrectly allowed resizing its raw mask.
    error_actual, error_expected = resize_outcome(raw_actual), resize_outcome(raw_expected)
    assert error_actual == error_expected and error_actual is not None
    raw_actual.flat[0] = raw_expected.flat[0] = True
    assert result.mask.flat[0] and reference_result.mask.flat[0]
    same_masked(result, reference_result, data)
    assert snapshot(data) == before


@pytest.mark.parametrize("copy", [False, True])
def test_native_copy_mode_mutation_has_same_effect_on_separate_inputs(copy):
    data = clip_input("C1")
    reference_data = clip_input("C1")
    assert not np.shares_memory(data, reference_data)
    with capture_dispatch() as routes:
        actual = stats.sigma_clip(data, copy=copy, cenfunc="mean")
    expected = reference_clip(reference_data, copy=copy, cenfunc="mean")
    same_masked(actual, expected, data, reference_data)
    assert backend_count(routes, "stats.sigma_clip", "rust") == 1
    original = float(data[0])
    actual.data[0] = expected.data[0] = 123.0
    assert data[0] == reference_data[0] == (original if copy else 123.0)
    data[1] = reference_data[1] = 321.0
    assert actual.data[1] == expected.data[1]
    assert bool(actual.data[1] == 321.0) is (not copy)
    np.testing.assert_array_equal(data, reference_data)


@pytest.mark.parametrize("size", [255, 256, 257])
@pytest.mark.parametrize("copy", [False, True])
def test_mask_storage_at_existing_native_admission_boundary(size, copy):
    data = clip_input("C1", size=size)
    expected = reference_clip(data, copy=copy, cenfunc="mean")
    with capture_dispatch() as routes:
        actual = stats.sigma_clip(data, copy=copy, cenfunc="mean")
    same_masked(actual, expected, data)
    assert backend_count(routes, "stats.sigma_clip", "rust") == int(size >= 256)


@pytest.mark.parametrize("kind", ["F2", "stride2", "float32", "integer", "nonfinite", "masked"])
@pytest.mark.parametrize("copy", [False, True])
def test_typed_and_reference_domains_retain_raw_mask_and_warnings(kind, copy):
    data = clip_input(kind)
    reference_data = clip_input(kind)
    assert not np.shares_memory(data, reference_data)
    same_array(data, reference_data)
    before, reference_before = snapshot(data), snapshot(reference_data)
    input_mask = snapshot(np.ma.getmask(data)) if kind == "masked" else None
    reference_mask = snapshot(np.ma.getmask(reference_data)) if kind == "masked" else None
    assert input_mask == reference_mask
    if input_mask is not None:
        assert not np.shares_memory(np.ma.getmask(data), np.ma.getmask(reference_data))
        assert not np.ma.getmask(data).flat[-1]
    expected, expected_error, expected_warnings = outcome(
        lambda: reference_clip(reference_data, copy=copy, cenfunc="mean")
    )
    if input_mask is not None:
        assert snapshot(np.ma.getmask(data)) == input_mask
    with capture_dispatch() as routes:
        actual, error, warnings = outcome(lambda: stats.sigma_clip(data, copy=copy, cenfunc="mean"))
    assert error == expected_error is None
    assert warnings == expected_warnings
    same_masked(actual, expected, data, reference_data)
    native = int(kind == "float32")
    assert backend_count(routes, "stats.sigma_clip", "rust") == native
    assert backend_count(routes, "stats.sigma_clip", "astropy") == 1 - native
    # Data storage and values stay unchanged; input MASK transitions follow Astropy.
    assert snapshot(data) == before
    assert snapshot(reference_data) == reference_before
    same_array(data, reference_data)
    if input_mask is not None:
        actual_input_mask = np.ma.getmask(data)
        expected_input_mask = np.ma.getmask(reference_data)
        same_array(actual_input_mask, expected_input_mask)
        assert data._sharedmask == reference_data._sharedmask
        assert data.hardmask == reference_data.hardmask
        assert data.fill_value == reference_data.fill_value
        assert np.shares_memory(np.ma.getmask(actual), actual_input_mask) == np.shares_memory(
            np.ma.getmask(expected), expected_input_mask
        )
        if copy:
            assert snapshot(actual_input_mask) == input_mask
            assert snapshot(expected_input_mask) == reference_mask
        else:
            # The fixture's previously unmasked final outlier is clipped in place.
            assert snapshot(expected_input_mask) != reference_mask
            assert snapshot(actual_input_mask) != input_mask
            assert actual_input_mask.flat[-1] and expected_input_mask.flat[-1]


@pytest.mark.parametrize("copy", [False, True])
@pytest.mark.parametrize("masked", [False, True])
def test_explicit_backend_and_unmasked_branch_are_unchanged(copy, masked):
    data = clip_input("C2")
    expected = reference_clip(data, copy=copy, masked=masked, cenfunc="mean")
    with use_backend("astropy"), capture_dispatch() as routes:
        actual = stats.sigma_clip(data, copy=copy, masked=masked, cenfunc="mean")
    if masked:
        same_masked(actual, expected, data)
    else:
        same_array(actual, expected)
    assert backend_count(routes, "stats.sigma_clip", "rust") == 0
    if not masked:
        with capture_dispatch() as native_routes:
            native = stats.sigma_clip(data, copy=copy, masked=False, cenfunc="mean")
        same_array(native, expected)
        assert backend_count(native_routes, "stats.sigma_clip", "rust") == 1


@pytest.mark.parametrize("copy", [False, True])
def test_native_decline_retains_reference_mask_construction(copy, monkeypatch):
    calls = []

    def decline(*args):
        calls.append(True)
        return None

    monkeypatch.setattr(_native, "sigma_clip_mean", decline)
    data = clip_input("C2")
    expected = reference_clip(data, copy=copy, cenfunc="mean")
    with capture_dispatch() as routes:
        actual = stats.sigma_clip(data, copy=copy, cenfunc="mean")
    same_masked(actual, expected, data)
    assert calls == [True]
    assert backend_count(routes, "stats.sigma_clip", "astropy") == 1
    assert backend_count(routes, "stats.sigma_clip", "rust") == 0


@pytest.mark.parametrize("kwargs", [{"axis": 9}, {"stdfunc": "missing"}, {"maxiters": "bad"}])
def test_unsupported_failures_preserve_inputs_and_error_policy(kwargs):
    data = clip_input("C2")
    before, policy = snapshot(data), np.geterr()
    expected, expected_error, expected_warnings = outcome(lambda: reference_clip(data, **kwargs))
    actual, error, warnings = outcome(lambda: stats.sigma_clip(data, **kwargs))
    assert expected is actual is None
    assert error == expected_error and error is not None
    assert warnings == expected_warnings
    assert snapshot(data) == before and np.geterr() == policy

"""WCSLIB plate distortions can hide behind ordinary TAN public metadata."""

import copy
import warnings
from pathlib import Path

import astropy.wcs as reference
import numpy as np
import pytest
from astropy.io import fits

from rastropy import capture_dispatch
from rastropy.wcs import WCS

HEADER = Path(__file__).parent / "data/dss-plate-wcs.cards"


def header_pair(serialized):
    header = fits.Header.fromstring(HEADER.read_text(), sep="")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", reference.FITSFixedWarning)
        ref = reference.WCS(header)
        if serialized:
            header = fits.Header.fromstring(ref.wcs.to_header(relax=True), sep="")
            ref = reference.WCS(header)
        candidate = WCS(header)
    return candidate, ref


@pytest.mark.parametrize("serialized", [False, True], ids=["DSS-plate", "serialized-TPD"])
@pytest.mark.parametrize("origin", [0, 1])
@pytest.mark.parametrize("inverse", [False, True])
def test_wcslib_internal_plate_distortions_use_reference(serialized, origin, inverse):
    candidate, ref = header_pair(serialized)
    assert list(ref.wcs.ctype) == ["RA---TAN", "DEC--TAN"]
    assert not ref.has_distortion and ref.wcs.get_pv() == [] and ref.wcs.get_ps() == []
    # Those public flags are insufficient: WCSLIB serializes the hidden model.
    header = fits.Header.fromstring(ref.wcs.to_header(relax=True), sep="")
    assert header["CQDIS1"] == "TPD"
    pixels = np.column_stack((np.linspace(30, 70, 8192), np.linspace(30, 70, 8192)))
    coordinates = ref.all_pix2world(pixels.copy(), origin) if inverse else pixels
    original_inputs, candidate_inputs = coordinates.copy(), coordinates.copy()
    name = "all_world2pix" if inverse else "all_pix2world"
    expected = getattr(ref, name)(original_inputs, origin)
    with capture_dispatch() as routes:
        actual = getattr(candidate, name)(candidate_inputs, origin)
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(candidate_inputs, original_inputs)
    assert not any(backend == "rust" for _, backend, _ in routes)
    assert any(backend == "astropy" for _, backend, _ in routes)


def ordinary_pair():
    models = []
    for cls in (WCS, reference.WCS):
        model = cls(naxis=2)
        model.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        model.wcs.crpix = [256.25, 255.75]
        model.wcs.crval = [180, 45]
        model.wcs.cdelt = [-0.01, 0.01]
        model.wcs.set()
        models.append(model)
    return models


@pytest.mark.parametrize("field", ["crder", "csyer", "obsgeo", "mjdref"])
@pytest.mark.parametrize("bits", [0xFFF8000000001234, 0x7FF0000000000001, 0x565AEA1D6E56E1C8])
def test_admission_preserves_clean_metadata_payloads(field, bits):
    candidate, ref = ordinary_pair()
    for model in (candidate, ref):
        getattr(model.wcs, field).view(np.uint64)[0] = bits
    pixels = np.full((8192, 2), 256.0)
    with warnings.catch_warnings(record=True) as original_warnings:
        warnings.simplefilter("always")
        expected = ref.all_pix2world(pixels.copy(), 0)
    with warnings.catch_warnings(record=True) as candidate_warnings, capture_dispatch() as routes:
        warnings.simplefilter("always")
        actual = candidate.all_pix2world(pixels.copy(), 0)
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(
        getattr(candidate.wcs, field).view(np.uint64), getattr(ref.wcs, field).view(np.uint64)
    )
    assert [(w.category, str(w.message)) for w in candidate_warnings] == [
        (w.category, str(w.message)) for w in original_warnings
    ]
    assert not any(backend == "rust" for _, backend, _ in routes)


def test_next_call_rechecks_replaced_wcsprm():
    candidate, _ = ordinary_pair()
    pixels = np.full((8192, 2), 50.0)
    with capture_dispatch() as routes:
        candidate.all_pix2world(pixels.copy(), 0)
    assert any(backend == "rust" for _, backend, _ in routes)
    _, distorted = header_pair(False)
    candidate.wcs = copy.deepcopy(distorted.wcs)
    expected = distorted.all_pix2world(pixels.copy(), 0)
    with capture_dispatch() as routes:
        actual = candidate.all_pix2world(pixels.copy(), 0)
    np.testing.assert_array_equal(actual, expected)
    assert not any(backend == "rust" for _, backend, _ in routes)


def test_distortion_words_in_metadata_values_do_not_disable_plain_tan():
    candidate, ref = ordinary_pair()
    candidate.wcs.name = ref.wcs.name = "CQDIS DP DSS TPD describes no active model"
    pixels = np.full((8192, 2), 256.0)
    with capture_dispatch() as routes:
        actual = candidate.all_pix2world(pixels.copy(), 0)
    np.testing.assert_allclose(actual, ref.all_pix2world(pixels.copy(), 0), rtol=0, atol=1e-10)
    assert any(backend == "rust" for _, backend, _ in routes)


@pytest.mark.parametrize("inverse", [False, True])
def test_native_wcs_return_buffer_matches_reference_ownership(inverse):
    candidate, ref = ordinary_pair()
    pixels = np.full((8192, 2), 256.0)
    coordinates = ref.all_pix2world(pixels.copy(), 0) if inverse else pixels
    method = "all_world2pix" if inverse else "all_pix2world"
    expected = getattr(ref, method)(coordinates.copy(), 0)
    with capture_dispatch() as routes:
        actual = getattr(candidate, method)(coordinates.copy(), 0)
    assert actual.shape == expected.shape and actual.dtype == expected.dtype
    assert actual.strides == expected.strides
    assert actual.flags.owndata == expected.flags.owndata
    assert actual.base is None and expected.base is None
    assert any(backend == "rust" for _, backend, _ in routes)


@pytest.mark.parametrize("origin", [0.0, np.array([0]), np.array([0, 1]), np.int64(0), False])
def test_private_origin_types_keep_original_result_or_failure(origin):
    candidate, ref = ordinary_pair()
    pixels = np.full((8192, 2), 256.0)
    outcomes = []
    for model in (ref, candidate):
        try:
            value = model._all_pix2world(pixels.copy(), origin)
        except Exception as error:
            outcomes.append((type(error), str(error), error.args))
        else:
            outcomes.append(value)
    if type(outcomes[0]) is np.ndarray:
        np.testing.assert_allclose(outcomes[1], outcomes[0], rtol=0, atol=1e-10)
    else:
        assert outcomes[1] == outcomes[0]


@pytest.mark.parametrize("use_cd", [False, True])
def test_admission_does_not_invalidate_existing_warning_registry(use_cd):
    candidate, ref = ordinary_pair()
    if use_cd:
        for model in (candidate, ref):
            model.wcs.cd = [[-0.01, 0], [0, 0.01]]
            model.wcs.set()

    def emit():
        warnings.warn("same source line before and after WCS", UserWarning, stacklevel=1)

    observed = []
    for model in (ref, candidate):
        with warnings.catch_warnings(record=True) as records:
            warnings.simplefilter("default", UserWarning)
            emit()
            model.all_pix2world(np.full((8192, 2), 256.0), 0)
            emit()
        observed.append([(w.category, str(w.message), w.filename, w.lineno) for w in records])
    assert len(observed[0]) == 1
    assert observed[1] == observed[0]

"""Differential TAN projection, mutable WCSLIB state and failure contracts."""

import copy
import pickle
import warnings

import astropy.wcs as reference
import numpy as np
import pytest
from astropy import units as u
from hypothesis import given, settings
from hypothesis import strategies as st

from rastropy import capture_dispatch, use_backend
from rastropy.wcs import WCS

FORWARD_ATOL = 1e-10  # raw observable degrees, including wrapping presentation
INVERSE_ATOL = 2e-7  # pixels; no relative tolerance hides large coordinate values
N = 8192


def pair(matrix="pc", lat=45.0, ra=180.0, scale=0.01):
    models = []
    for cls in [WCS, reference.WCS]:
        w = cls(naxis=2)
        w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        w.wcs.crpix = [256.25, 255.75]
        w.wcs.crval = [ra, lat]
        if matrix == "cd":
            w.wcs.cd = [[-scale, scale * 0.13], [scale * 0.2, scale]]
        else:
            w.wcs.cdelt = [-scale, scale]
            w.wcs.pc = [[0.98, -0.12], [0.12, 0.98]]
        w.wcs.set()
        models.append(w)
    return models


def pixels(seed=123, n=N):
    return np.random.default_rng(seed).uniform(128, 384, (n, 2))


def equal(actual, expected, inverse=False):
    assert type(actual) is type(expected)
    if isinstance(actual, (tuple, list)):
        assert len(actual) == len(expected)
        for a, e in zip(actual, expected):
            equal(a, e, inverse)
    else:
        assert actual.shape == expected.shape
        assert actual.dtype == expected.dtype
        np.testing.assert_allclose(
            actual, expected, rtol=0, atol=INVERSE_ATOL if inverse else FORWARD_ATOL, equal_nan=True
        )


@pytest.mark.parametrize("matrix", ["pc", "cd"])
@pytest.mark.parametrize("origin", [0, 1])
@pytest.mark.parametrize("inverse", [False, True])
def test_native_projection_and_inverse_dispatch(matrix, origin, inverse):
    c, r = pair(matrix=matrix)
    inputs = r.all_pix2world(pixels(), origin) if inverse else pixels()
    reference_inputs = inputs.copy()
    method = "all_world2pix" if inverse else "all_pix2world"
    with capture_dispatch() as audit:
        got = getattr(c, method)(inputs, origin)
    equal(got, getattr(r, method)(reference_inputs, origin), inverse)
    assert any(backend == "rust" for (_, backend, _) in audit)
    np.testing.assert_array_equal(inputs, reference_inputs)


@pytest.mark.parametrize("origin", [0, 1])
def test_origin_rounding_precedes_large_reference_pixel_subtraction(origin):
    """Origin0's add rounds at an exponent boundary before WCSLIB subtracts CRPIX."""
    # Stay outside the zero-output fallback so both origins exercise Rust.
    candidate, original = pair(lat=45, scale=0.25)
    reference_pixel = float(2**26)
    for model in (candidate, original):
        model.wcs.crpix = [reference_pixel, reference_pixel]
        model.wcs.pc = np.eye(2)
        model.wcs.set()
    below = np.nextafter(reference_pixel, -np.inf)
    coordinates = np.full((N, 2), below)
    expected_coordinates = coordinates.copy()
    expected = original.all_pix2world(expected_coordinates, origin)
    with capture_dispatch() as audit:
        actual = candidate.all_pix2world(coordinates, origin)
    assert any(backend == "rust" for (_, backend, _) in audit)
    equal(actual, expected)
    np.testing.assert_array_equal(coordinates.view(np.uint64), expected_coordinates.view(np.uint64))


@pytest.mark.parametrize("shape", [(N,), (64, 128), (8, 16, 64)])
@pytest.mark.parametrize("inverse", [False, True])
def test_public_broadcast_forms_and_ra_dec_order(shape, inverse):
    c, r = pair()
    inputs = r.all_pix2world(pixels(), 0) if inverse else pixels()
    x, y = inputs[:, 0].reshape(shape), inputs[:, 1].reshape(shape)
    method = "all_world2pix" if inverse else "all_pix2world"
    for options in [{}, {"ra_dec_order": True}]:
        equal(
            getattr(c, method)(x, y, 0, **options), getattr(r, method)(x, y, 0, **options), inverse
        )
    # One scalar broadcasts against a catalog on the second axis.
    equal(
        getattr(c, method)(float(x.flat[0]), y, 0),
        getattr(r, method)(float(x.flat[0]), y, 0),
        inverse,
    )


@given(
    seed=st.integers(0, 2**32 - 1),
    ra=st.floats(20, 340, allow_nan=False, allow_infinity=False),
    dec=st.floats(-75, 75, allow_nan=False, allow_infinity=False),
    scale=st.floats(0.0003, 0.03, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=25, deadline=None)
def test_seeded_random_header_parameters(seed, ra, dec, scale):
    c, r = pair(lat=dec, ra=ra, scale=scale)
    p = pixels(seed)
    expected = r.all_pix2world(p, 0)
    equal(c.all_pix2world(p, 0), expected)
    equal(c.all_world2pix(expected, 0), r.all_world2pix(expected, 0), True)


@pytest.mark.parametrize("change", ["crpix", "crval", "cdelt", "pc", "cd"])
def test_mutable_parameter_arrays_are_resnapshotted(change):
    c, r = pair(matrix="cd" if change == "cd" else "pc")
    p = pixels()
    c.all_pix2world(p, 0)
    before = c.to_header_string()
    for w in [c, r]:
        if change == "crpix":
            w.wcs.crpix[:] += [3.25, -2.5]
        elif change == "crval":
            w.wcs.crval[:] += [0.75, -0.5]
        elif change == "cdelt":
            w.wcs.cdelt[:] *= [1.1, 0.9]
        elif change == "pc":
            w.wcs.pc[0, 1] += 0.02
        else:
            w.wcs.cd = [[-0.012, 0.001], [0.002, 0.013]]
        w.wcs.set()
    equal(c.all_pix2world(p, 0), r.all_pix2world(p, 0))
    world = r.all_pix2world(p, 0)
    equal(c.all_world2pix(world, 0), r.all_world2pix(world, 0), True)
    assert c.to_header_string() == r.to_header_string()
    assert c.to_header_string() != before


@pytest.mark.parametrize(
    "change",
    [
        "projection",
        "swapped",
        "sip",
        "pv",
        "lonpole",
        "pole",
        "tiny_scale",
        "radians",
        "nan",
        "small",
        "integer",
        "badpoint",
        "wrap",
        "errstate",
        "origin",
    ],
)
def test_reference_domain_and_failure_warning_details(change):
    c, r = pair()
    p = pixels()
    origin = 0
    for w in [c, r]:
        if change == "projection":
            w.wcs.ctype = ["RA---SIN", "DEC--SIN"]
        elif change == "swapped":
            w.wcs.ctype = ["DEC--TAN", "RA---TAN"]
            w.wcs.crval = [45, 180]
        elif change == "sip":
            a, b = np.zeros((3, 3)), np.zeros((3, 3))
            a[2, 0], b[0, 2] = 1e-5, -1e-5
            w.sip = reference.Sip(a, b, None, None, w.wcs.crpix)
        elif change == "pv":
            w.wcs.set_pv([(2, 1, 0.0)])
        elif change == "lonpole":
            w.wcs.lonpole = 170
        elif change == "pole":
            w.wcs.crval = [180, 89.999]
        elif change == "tiny_scale":
            w.wcs.cdelt = [-1e-6, 1e-6]
        elif change == "radians":
            w.wcs.cunit = ["rad", "rad"]
            w.wcs.crval = np.deg2rad([180, 45])
            w.wcs.cdelt = np.deg2rad([-0.01, 0.01])
    if change == "nan":
        p[0, 0] = np.nan
    elif change == "small":
        p = p[:3]
    elif change == "integer":
        p = p.astype(np.int64)
    elif change == "badpoint":
        p[0] = [1e20, -1e20]
    elif change == "wrap":
        for w in [c, r]:
            w.wcs.pc = np.eye(2)
            w.wcs.crval = [0, 45]
        p[0] = c.wcs.crpix - 1
    elif change == "origin":
        origin = 2

    def outcome(w):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with np.errstate(divide="raise" if change == "errstate" else "warn"):
                try:
                    value, failure = w.all_pix2world(p, origin), None
                except Exception as exc:
                    value, failure = None, (type(exc), str(exc))
        return value, failure, [(w.category, str(w.message)) for w in caught]

    with capture_dispatch() as audit:
        got, failure, warns = outcome(c)
    wanted, expected_failure, expected_warns = outcome(r)
    assert failure == expected_failure
    assert warns == expected_warns
    if failure is None:
        equal(got, wanted)
    if change != "radians":  # WCSLIB normalizes its state to degrees in-place.
        assert not any(backend == "rust" for (_, backend, _) in audit)


@pytest.mark.parametrize("inverse", [False, True])
@pytest.mark.parametrize(
    "args",
    [
        (),
        (1,),
        (np.ones((4, 3)), 0),
        (np.ones(3), np.ones(4), 0),
        (np.ones((N, 2)), "bad"),
        (np.ones((N, 2)), None),
    ],
)
def test_public_argument_failures(inverse, args):
    c, r = pair()
    outcomes = []
    for w in [c, r]:
        try:
            getattr(w, "all_world2pix" if inverse else "all_pix2world")(*args)
        except Exception as exc:
            outcomes.append((type(exc), str(exc)))
        else:
            raise AssertionError("malformed arguments unexpectedly accepted")
    assert outcomes[0] == outcomes[1]


def test_inverse_invalid_hemisphere_nan_and_distortion_iteration_failures():
    c, r = pair()
    world = r.all_pix2world(pixels(), 0)
    for bad in [[0, -45], [180, 100], [np.nan, 45], [np.inf, 45]]:
        inputs = world.copy()
        inputs[0] = bad
        with capture_dispatch() as audit:
            equal(c.all_world2pix(inputs, 0), r.all_world2pix(inputs, 0), True)
        assert all(backend == "astropy" for (_, backend, _) in audit)
    for w in [c, r]:
        a, b = np.zeros((3, 3)), np.zeros((3, 3))
        a[2, 0], b[0, 2] = 0.01, -0.01
        w.sip = reference.Sip(a, b, None, None, w.wcs.crpix)
    outcomes = []
    for w in [c, r]:
        try:
            w.all_world2pix(world, 0, maxiter=1, tolerance=1e-16, quiet=False)
        except reference.NoConvergence as exc:
            outcomes.append(exc)
        else:
            raise AssertionError("expected nonconvergence")
    assert str(outcomes[0]) == str(outcomes[1])
    np.testing.assert_array_equal(outcomes[0].divergent, outcomes[1].divergent)
    np.testing.assert_array_equal(outcomes[0].slow_conv, outcomes[1].slow_conv)
    equal(outcomes[0].best_solution, outcomes[1].best_solution, True)


def test_pickle_copy_header_views_and_derived_high_level_calls():
    c, r = pair()
    p = pixels()
    for clone in [copy.copy(c), copy.deepcopy(c), pickle.loads(pickle.dumps(c)), c.celestial]:
        assert type(clone) is WCS
        equal(clone.all_pix2world(p, 0), r.all_pix2world(p, 0))
        assert clone.to_header_string() == r.to_header_string()
    np.testing.assert_array_equal(c.to_fits()[0].data, r.to_fits()[0].data)
    sky, refsky = c.pixel_to_world(p[:, 0], p[:, 1]), r.pixel_to_world(p[:, 0], p[:, 1])
    assert type(sky) is type(refsky)
    np.testing.assert_allclose(
        sky.ra.to_value(u.deg), refsky.ra.to_value(u.deg), rtol=0, atol=FORWARD_ATOL
    )
    equal(c.world_to_pixel(refsky), r.world_to_pixel(refsky), True)
    # Legacy low-level calls intentionally retain the compiled reference path.
    np.testing.assert_array_equal(c.wcs_pix2world(p, 0), r.wcs_pix2world(p, 0))


def test_subclass_disabled_backend_readonly_strides_and_unaligned_storage():
    c, r = pair()
    p = pixels(n=N * 2)[::2]
    p.flags.writeable = False
    with capture_dispatch() as audit:
        equal(c.all_pix2world(p, 0), r.all_pix2world(p, 0))
    assert any(backend == "rust" for (_, backend, _) in audit)
    buffer = bytearray(p.size * 8 + 1)
    unaligned = np.ndarray(p.shape, dtype="float64", buffer=buffer, offset=1)
    unaligned[:] = p
    equal(c.all_pix2world(unaligned, 0), r.all_pix2world(unaligned, 0))
    with use_backend("astropy"), capture_dispatch() as disabled:
        np.testing.assert_array_equal(c.all_pix2world(p, 0), r.all_pix2world(p, 0))
    assert all(backend == "astropy" for (_, backend, _) in disabled)

    class Custom(WCS):
        pass

    custom = Custom(r.to_header())
    with capture_dispatch() as subclass_dispatch:
        np.testing.assert_array_equal(custom.all_pix2world(p, 0), r.all_pix2world(p, 0))
    assert all(backend == "astropy" for (_, backend, _) in subclass_dispatch)


@pytest.mark.parametrize("kind", ["C", "readonly", "F", "strided", "unaligned", "bigendian"])
@pytest.mark.parametrize("origin", [0, 1])
def test_reference_origin_shift_observable_input_state(kind, origin):
    c, r = pair()
    values = pixels()
    values[0, :] = np.nextafter(255.0, np.inf)
    values[1, :] = -0.0

    def storage():
        if kind == "F":
            result = np.asfortranarray(values)
        elif kind == "strided":
            backing = np.empty((len(values), 4), dtype="float64")
            backing[:, ::2] = values
            result = backing[:, ::2]
        elif kind == "unaligned":
            result = np.ndarray(
                values.shape, dtype="f8", buffer=bytearray(values.nbytes + 1), offset=1
            )
            result[:] = values
        elif kind == "bigendian":
            result = values.astype(">f8")
        else:
            result = values.copy()
        if kind == "readonly":
            result.flags.writeable = False
        return result

    left, right = storage(), storage()
    equal(c.all_pix2world(left, origin), r.all_pix2world(right, origin))
    np.testing.assert_array_equal(left, right)
    np.testing.assert_array_equal(np.signbit(left), np.signbit(right))
    if kind == "C" and origin == 0:
        assert np.any(left != values)
    else:
        np.testing.assert_array_equal(left, values)


@pytest.mark.parametrize("ra", [0.0, 1e-10, 359.9999999999, 360.0])
@pytest.mark.parametrize("dec", [-80.0, 0.0, 80.0])
def test_reference_longitude_presentation_and_declination_boundaries(ra, dec):
    c, r = pair(ra=ra, lat=dec)
    p = pixels()
    reference_inputs = p.copy()
    equal(c.all_pix2world(p, 0), r.all_pix2world(reference_inputs, 0))
    np.testing.assert_array_equal(p, reference_inputs)
    world = r.all_pix2world(p.copy(), 0)
    equal(c.all_world2pix(world, 0), r.all_world2pix(world, 0), True)


def test_singular_mutation_exact_reference_error_and_state():
    c, r = pair()
    for w in (c, r):
        w.wcs.pc[:] = 0
    outcomes = []
    for w in (c, r):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                w.all_pix2world(pixels(), 0)
            except Exception as exc:
                failure = (type(exc), str(exc))
            else:
                raise AssertionError("singular linear map unexpectedly accepted")
        outcomes.append((failure, [(w.category, str(w.message)) for w in caught]))
    assert outcomes[0] == outcomes[1]
    np.testing.assert_array_equal(c.wcs.pc, r.wcs.pc)


def test_three_dimensional_cube_and_unset_celestial_frame_delegate():
    c, r = WCS(naxis=3), reference.WCS(naxis=3)
    for w in (c, r):
        w.wcs.ctype = ["RA---TAN", "DEC--TAN", "FREQ"]
        w.wcs.crval = [180, 45, 1.42e9]
        w.wcs.crpix = [256, 256, 1]
        w.wcs.cdelt = [-0.01, 0.01, 1e6]
    p = np.column_stack((pixels(), np.arange(N) % 10))
    with capture_dispatch() as audit:
        equal(c.all_pix2world(p.copy(), 0), r.all_pix2world(p.copy(), 0))
    assert all(backend == "astropy" for (_, backend, _) in audit)
    np.testing.assert_array_equal(
        WCS(naxis=2).all_pix2world(p[:, :2].copy(), 0),
        reference.WCS(naxis=2).all_pix2world(p[:, :2].copy(), 0),
    )


def test_inverse_controls_without_distortion_retain_reference_acceptance():
    c, r = pair()
    world = r.all_pix2world(pixels(), 0)
    # With no distortion Astropy returns the direct WCSLIB result before
    # consulting iteration controls. Do not add validation that changes that.
    kwargs = {
        "tolerance": "unused",
        "maxiter": "unused",
        "adaptive": "unused",
        "detect_divergence": None,
        "quiet": "unused",
    }
    equal(c.all_world2pix(world, 0, **kwargs), r.all_world2pix(world, 0, **kwargs), True)


def test_empty_public_arrays_preserve_reference_identity_and_no_native_dispatch():
    c, r = pair()
    for method in ["all_pix2world", "all_world2pix"]:
        array = np.empty((0, 2), dtype="float64")
        with capture_dispatch() as audit:
            assert getattr(c, method)(array, 0) is array
        assert getattr(r, method)(array, 0) is array
        assert not audit


def test_native_state_dimension_and_alignment_failures_are_checked():
    from rastropy import _native

    c, _ = pair()
    array, state = c._tan_snapshot(pixels(), 0, False)
    with pytest.raises(ValueError, match="state"):
        _native.tan_transform(array, state[:-1], 0, False)
    with pytest.raises(ValueError, match="shape"):
        _native.tan_transform(np.ones((3, 3)), state, 0, False)
    raw = np.ndarray((3, 2), dtype="float64", buffer=bytearray(49), offset=1)
    raw[:] = 1
    with pytest.raises(ValueError, match="aligned"):
        _native.tan_transform(raw, state, 0, False)

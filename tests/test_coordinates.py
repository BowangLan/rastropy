"""Differential coordinates, frame state, boundary, and failure contracts."""

import importlib
import pickle
import warnings

import astropy.coordinates as ref
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import ICRS, Galactic
from astropy.coordinates import SkyCoord as ReferenceSkyCoord
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy.coordinates as fast
from rastropy import capture_dispatch, use_backend


def equal(actual, expected, atol=2e-12):
    assert type(actual) is type(expected)
    if isinstance(expected, u.Quantity):
        assert actual.unit == expected.unit
        actual, expected = actual.value, expected.value
    assert np.shape(actual) == np.shape(expected)
    assert np.asarray(actual).dtype == np.asarray(expected).dtype
    np.testing.assert_allclose(actual, expected, rtol=0, atol=atol, equal_nan=True)


@pytest.mark.parametrize("quantity", [False, True])
@pytest.mark.parametrize("position", [False, True])
@pytest.mark.parametrize("shape", [(512,), (32, 16), (4, 8, 16)])
def test_angle_catalog_numeric_and_unit_parity(quantity, position, shape):
    rng = np.random.default_rng(122)
    arrays = [
        rng.uniform(-3, 3, shape),
        rng.uniform(-1.5, 1.5, shape),
        rng.uniform(-3, 3, shape),
        rng.uniform(-1.5, 1.5, shape),
    ]
    if quantity:
        arrays = [v * u.rad for v in arrays]
        arrays[0] = arrays[0].to(u.deg)
    name = "position_angle" if position else "angular_separation"
    snapshots = [v.copy() for v in arrays]
    with capture_dispatch() as dispatch:
        actual = getattr(fast, name)(*arrays)
    expected = getattr(ref, name)(*arrays)
    equal(actual, expected, 5e-13)
    assert any(key[1] == "rust" for key in dispatch)
    for original, snapshot in zip(arrays, snapshots):
        np.testing.assert_array_equal(original, snapshot)


@pytest.mark.parametrize("name", ["angular_separation", "position_angle"])
def test_broadcast_strided_and_readonly(name):
    rng = np.random.default_rng(3)
    a, b = rng.uniform(0.1, 1, (2, 512))
    a.flags.writeable = False
    args = (a[::2], 0.2, b[::2], 0.4)
    with capture_dispatch() as dispatch:
        actual = getattr(fast, name)(*args)
    equal(actual, getattr(ref, name)(*args))
    assert any(key[1] == "rust" for key in dispatch)


@pytest.mark.parametrize("name", ["angular_separation", "position_angle"])
@pytest.mark.parametrize(
    "change",
    ["small", "float32", "nan", "masked", "units", "latitude", "shape", "errstate", "coincidence"],
)
def test_angle_fallback_and_failure_contracts(name, change):
    args = [
        np.linspace(0.2, 1, 512),
        np.full(512, 0.3),
        np.linspace(0.5, 1.3, 512),
        np.full(512, 0.4),
    ]
    if change == "small":
        args = [v[:3] for v in args]
    elif change == "float32":
        args = [v.astype("float32") for v in args]
    elif change == "nan":
        args[0][10] = np.nan
    elif change == "masked":
        args[0] = np.ma.array(args[0], mask=np.arange(512) % 2 == 0)
    elif change == "units":
        args[0] = args[0] * u.m
    elif change == "latitude":
        args[1][0] = 2.0
    elif change == "shape":
        args[2] = np.ones(7)
    elif change == "coincidence":
        args[2:] = args[:2]

    def outcome(function):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                with np.errstate(divide="raise" if change == "errstate" else "warn"):
                    value = function(*args)
                failure = None
            except Exception as exc:
                value, failure = None, (type(exc), str(exc))
        return value, failure, [(w.category, str(w.message)) for w in caught]

    with capture_dispatch() as dispatch:
        actual, error, warns = outcome(getattr(fast, name))
    expected, ref_error, ref_warns = outcome(getattr(ref, name))
    assert error == ref_error
    assert warns == ref_warns
    if error is None:
        equal(actual, expected)
    if change != "coincidence" or name == "position_angle":
        assert all(key[1] == "astropy" for key in dispatch)


@given(st.integers(0, 2**32 - 1))
@settings(max_examples=20, deadline=None)
def test_random_rotation_and_separation(seed):
    rng = np.random.default_rng(seed)
    ra, dec = rng.uniform(0, 360, 8192), rng.uniform(-89.9, 89.9, 8192)
    expected = ReferenceSkyCoord(ra, dec, unit="deg")
    actual = fast.SkyCoord(ra, dec, unit="deg")
    with capture_dispatch() as dispatch:
        output = actual.galactic
    assert type(output) is fast.SkyCoord
    assert type(output.data) is type(expected.galactic.data)
    equal(output.l, expected.galactic.l, 1e-10)
    equal(output.b, expected.galactic.b, 1e-11)
    equal(actual.separation(actual[0]), expected.separation(expected[0]), 2e-12)
    equal(actual.position_angle(actual[0]), expected.position_angle(expected[0]), 2e-12)
    assert any(key[1] == "rust" for key in dispatch)
    np.testing.assert_allclose(output.icrs.ra.deg, ra, atol=2e-10, rtol=0)


@pytest.mark.parametrize("target", ["icrs", "galactic", Galactic, ICRS, Galactic(), ICRS()])
def test_transform_directions_state_and_backend(target):
    rng = np.random.default_rng(12)
    lon, lat = rng.uniform(10, 300, (2, 8192))
    lat = lat / 4 - 40
    actual = fast.SkyCoord(lon, lat, unit="deg", frame="galactic")
    expected = ReferenceSkyCoord(lon, lat, unit="deg", frame="galactic")
    input_before = actual.data.copy()
    with capture_dispatch() as dispatch:
        output = actual.transform_to(target)
    reference = expected.transform_to(target)
    equal(output.spherical.lon, reference.spherical.lon)
    equal(output.spherical.lat, reference.spherical.lat)
    assert output.shape == actual.shape
    assert output.frame.is_equivalent_frame(reference.frame)
    np.testing.assert_array_equal(actual.data.lon, input_before.lon)
    with use_backend("astropy"), capture_dispatch() as disabled:
        unaccelerated = actual.transform_to(target)
    equal(unaccelerated.spherical.lon, reference.spherical.lon, atol=0)
    assert all(key[1] == "astropy" for key in disabled)
    if type(output.frame) is not type(actual.frame):
        assert any(key[1] == "rust" for key in dispatch)


@pytest.mark.parametrize(
    "kind",
    [
        "distance",
        "motion",
        "obstime",
        "float32",
        "masked",
        "custom",
        "pole",
        "graph",
        "nan",
        "small",
    ],
)
def test_skycoord_reference_domain_preserves_state(kind, monkeypatch):
    ra, dec = np.linspace(1, 350, 512), np.linspace(-80, 80, 512)
    args, kwargs = (ra, dec), {"unit": "deg"}
    cls = fast.SkyCoord
    if kind == "distance":
        kwargs["distance"] = np.ones(512) * u.kpc
        kwargs["unit"] = (u.deg, u.deg, u.kpc)
    elif kind == "motion":
        kwargs.update(pm_ra_cosdec=np.ones(512) * u.mas / u.yr, pm_dec=np.ones(512) * u.mas / u.yr)
    elif kind == "obstime":
        kwargs["obstime"] = "J2000"
    elif kind == "float32":
        args = (ra.astype("float32"), dec.astype("float32"))
    elif kind == "masked":
        from astropy.utils.masked import Masked

        args = (Masked(ra * u.deg, mask=np.arange(512) == 0), dec * u.deg)
        kwargs = {}
    elif kind == "custom":

        class Custom(fast.SkyCoord):
            pass

        cls = Custom
    elif kind == "pole":
        pole = ReferenceSkyCoord(
            l=np.zeros(512) * u.deg, b=np.full(512, 90) * u.deg, frame="galactic"
        ).icrs
        args = (pole.ra, pole.dec)
    elif kind == "graph":
        monkeypatch.setitem(fast._TRANSFORMS, (ICRS, Galactic), object())
    elif kind == "nan":
        ra[0] = np.nan
    elif kind == "small":
        args = (ra[:2], dec[:2])
    actual, expected = cls(*args, **kwargs), ReferenceSkyCoord(*args, **kwargs)
    with capture_dispatch() as dispatch:
        output = actual.galactic
    reference = expected.galactic
    equal(output.spherical.lon, reference.spherical.lon, atol=0)
    equal(output.spherical.lat, reference.spherical.lat, atol=0)
    assert all(key[1] == "astropy" for key in dispatch)
    assert actual._extra_frameattr_names == expected._extra_frameattr_names
    for attr in actual._extra_frameattr_names:
        assert getattr(output, attr) == getattr(reference, attr)


def test_serialization_deep_import_and_instance_methods(tmp_path):
    from astropy.table import QTable

    coord = fast.SkyCoord(np.linspace(1, 350, 512), np.linspace(-80, 80, 512), unit="deg")
    restored = pickle.loads(pickle.dumps(coord))
    assert type(restored) is fast.SkyCoord
    equal(restored.ra, coord.ra, 0)
    path = tmp_path / "coordinates.ecsv"
    table = QTable({"sky": coord})
    table.write(path)
    loaded = QTable.read(path)
    equal(loaded["sky"].ra, coord.ra, 0)
    deep_class = importlib.import_module("rastropy.coordinates.sky_coordinate").SkyCoord
    assert deep_class is fast.SkyCoord
    assert deep_class is not ReferenceSkyCoord
    assert (
        importlib.import_module("astropy.coordinates.sky_coordinate").SkyCoord is ReferenceSkyCoord
    )
    assert ref.SkyCoord is ReferenceSkyCoord
    assert type(coord[:10]) is fast.SkyCoord
    assert isinstance(coord.separation(coord), ref.Angle)
    with capture_dispatch() as dispatch:
        fallback = coord.transform_to("fk5")
    expected = ReferenceSkyCoord(coord).transform_to("fk5")
    equal(fallback.ra, expected.ra, 0)
    assert all(key[1] == "astropy" for key in dispatch)


@pytest.mark.parametrize("target", [None, "not_a_frame", 1, np.ones(3)])
def test_transform_failures(target):
    a = fast.SkyCoord(np.linspace(1, 350, 512), np.ones(512), unit="deg")
    b = ReferenceSkyCoord(a)

    def failed(coord):
        try:
            coord.transform_to(target)
        except Exception as exc:
            return type(exc), str(exc)
        raise AssertionError("Expected failure")

    assert failed(a) == failed(b)


def test_native_validation_and_backend_disabled():
    from rastropy import _native

    a = np.linspace(0, 1, 512)
    with pytest.raises(ValueError):
        _native.angle_pairs(a, a[:3], a, a, False)
    with pytest.raises(ValueError):
        _native.rotate_spherical(a, a, np.ones(8))
    args = (a, a, a + 0.2, a + 0.1)
    with use_backend("astropy"), capture_dispatch() as routes:
        value = fast.angular_separation(*args)
    equal(value, ref.angular_separation(*args), 0)
    assert all(key[1] == "astropy" for key in routes)


@pytest.mark.parametrize("frame", ["icrs", "galactic"])
@pytest.mark.parametrize("longitude", [0.0, 1e-13, 360 - 1e-13])
def test_transform_wrap_boundary_preserves_observable_longitude(frame, longitude):
    target = ReferenceSkyCoord(
        np.full(8192, longitude) * u.deg, np.linspace(-70, 70, 8192) * u.deg, frame=frame
    )
    source = target.transform_to("galactic" if frame == "icrs" else "icrs")
    expected = source.transform_to(frame)
    actual = fast.SkyCoord(source).transform_to(frame)
    # Tiny vector errors cannot justify a 360-degree observable output jump.
    equal(actual.spherical.lon, expected.spherical.lon, 0)
    equal(actual.spherical.lat, expected.spherical.lat, 0)


@pytest.mark.parametrize("name", ["angular_separation", "position_angle"])
def test_nonlinear_global_unit_equivalencies_retain_reference_arithmetic(name):
    args = [
        np.linspace(0.1, 0.4, 512) * u.m,
        np.full(512, 0.3) * u.m,
        np.linspace(0.3, 0.8, 512) * u.m,
        np.full(512, 0.4) * u.m,
    ]
    equivalency = [(u.m, u.rad, lambda x: x * x, lambda x: np.sqrt(x))]
    with u.add_enabled_equivalencies(equivalency), capture_dispatch() as routes:
        actual = getattr(fast, name)(*args)
        expected = getattr(ref, name)(*args)
    equal(actual, expected, 0)
    assert all(k[1] == "astropy" for k in routes)


def test_coordinate_public_assignment_and_cache_clear_match_reference():
    ra, dec = np.linspace(1, 350, 8192), np.linspace(-80, 80, 8192)
    actual, expected = fast.SkyCoord(ra, dec, unit="deg"), ReferenceSkyCoord(ra, dec, unit="deg")
    _ = actual.cartesian, expected.cartesian, actual.galactic, expected.galactic
    actual[0] = ReferenceSkyCoord(10, 20, unit="deg")
    expected[0] = ReferenceSkyCoord(10, 20, unit="deg")
    equal(actual.galactic.l, expected.galactic.l, 1e-10)
    actual.data.lon[1] = 11 * u.deg
    expected.data.lon[1] = 11 * u.deg
    actual.cache.clear()
    expected.cache.clear()
    equal(actual.galactic.l, expected.galactic.l, 1e-10)

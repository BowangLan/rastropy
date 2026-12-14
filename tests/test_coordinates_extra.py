"""Adversarial coordinate state, graph customization and serialization contracts."""

import subprocess
import sys
import textwrap
import warnings

import astropy.coordinates as ref
import numpy as np
import pytest
from astropy import units as u
from astropy.table import QTable, Table
from astropy.time import Time
from astropy.wcs import WCS

import rastropy.coordinates as fast
from rastropy import capture_dispatch


def isolated(script):
    outcome = subprocess.run(
        [sys.executable, "-I", "-c", textwrap.dedent(script)],
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert outcome.returncode == 0, outcome.stdout + outcome.stderr


@pytest.mark.parametrize("method", ["separation", "position_angle"])
def test_registered_same_frame_transform_is_observed(method):
    isolated(
        """
        import numpy as np
        import astropy.coordinates as ref
        import rastropy.coordinates as fast
        from astropy import units as u
        from rastropy import capture_dispatch

        def shifted(source, target):
            lon = source.spherical.lon + 5 * u.deg
            return target.realize_frame(ref.UnitSphericalRepresentation(lon, source.spherical.lat))
        ref.FunctionTransform(shifted, ref.ICRS, ref.ICRS,
                              register_graph=ref.frame_transform_graph)
        lon = np.linspace(10., 300., 300)
        lat = np.linspace(-50., 50., 300)
        actual = fast.SkyCoord(lon, lat, unit="deg")
        other = fast.SkyCoord(lon + 2, lat + 1, unit="deg")
        expected = ref.SkyCoord(actual)
        other_reference = ref.SkyCoord(other)
        with capture_dispatch() as audit:
            got = getattr(actual, METHOD)(other)
        wanted = getattr(expected, METHOD)(other_reference)
        np.testing.assert_allclose(got.to_value(u.rad), wanted.to_value(u.rad),
                                   rtol=0, atol=2e-12)
        assert all(backend == "astropy" for (_, backend, _) in audit)
    """.replace("METHOD", repr(method))
    )


def test_non_linear_graph_installed_before_import_is_not_assumed_rotation():
    isolated("""
        import numpy as np
        import astropy.coordinates as ref
        from astropy import units as u

        def warped(source, target):
            lon = source.spherical.lon
            lat = source.spherical.lat
            return target.realize_frame(ref.UnitSphericalRepresentation(
                lon + 5 * u.deg * np.sin(lon), lat))
        ref.FunctionTransform(warped, ref.ICRS, ref.Galactic,
                              register_graph=ref.frame_transform_graph)
        import rastropy.coordinates as fast
        from rastropy import capture_dispatch
        actual = fast.SkyCoord(np.linspace(10., 300., 8192),
                               np.linspace(-50., 50., 8192), unit="deg")
        expected = ref.SkyCoord(actual).galactic
        with capture_dispatch() as audit:
            got = actual.galactic
        np.testing.assert_allclose(got.l.deg, expected.l.deg, rtol=0, atol=1e-10)
        np.testing.assert_allclose(got.b.deg, expected.b.deg, rtol=0, atol=1e-10)
        assert all(backend == "astropy" for (_, backend, _) in audit)
    """)


def test_in_place_transform_function_change_invalidates_cached_rotation():
    isolated("""
        import numpy as np
        import astropy.coordinates as ref
        import rastropy.coordinates as fast
        from astropy import units as u
        from rastropy import capture_dispatch

        composite = ref.frame_transform_graph.get_transform(ref.ICRS, ref.Galactic)
        component = composite.transforms[0]
        original = component.matrix_func
        angle = np.deg2rad(20.)
        rotation = np.array([[np.cos(angle), -np.sin(angle), 0.],
                             [np.sin(angle), np.cos(angle), 0.], [0., 0., 1.]])
        component.matrix_func = lambda source, target: rotation @ original(source, target)
        actual = fast.SkyCoord(np.linspace(10., 300., 8192),
                               np.linspace(-50., 50., 8192), unit="deg")
        expected = ref.SkyCoord(actual).galactic
        with capture_dispatch() as audit:
            got = actual.galactic
        np.testing.assert_allclose(got.l.deg, expected.l.deg, rtol=0, atol=1e-10)
        np.testing.assert_allclose(got.b.deg, expected.b.deg, rtol=0, atol=1e-10)
        assert all(backend == "astropy" for (_, backend, _) in audit)
    """)


def make_coordinate_pair(kind):
    lon, lat = np.linspace(10, 300, 8), np.linspace(-50, 50, 8)
    kwargs = {"unit": "deg"}
    if kind == "distance_motion":
        kwargs["unit"] = (u.deg, u.deg, u.kpc)
        kwargs.update(
            distance=np.linspace(1, 2, 8) * u.kpc,
            pm_ra_cosdec=np.linspace(1, 2, 8) * u.mas / u.yr,
            pm_dec=np.linspace(3, 4, 8) * u.mas / u.yr,
            radial_velocity=np.linspace(5, 6, 8) * u.km / u.s,
        )
    elif kind == "obstime":
        kwargs["obstime"] = Time(np.linspace(50000, 50007, 8), format="mjd", scale="utc")
    elif kind == "masked":
        from astropy.utils.masked import Masked

        lon = Masked(lon * u.deg, mask=np.arange(8) % 3 == 0)
        lat = lat * u.deg
        kwargs = {}
    elif kind == "shaped":
        lon, lat = lon.reshape(2, 4), lat.reshape(2, 4)
    return fast.SkyCoord(lon, lat, **kwargs), ref.SkyCoord(lon, lat, **kwargs)


@pytest.mark.parametrize("kind", ["direction", "distance_motion", "obstime", "masked", "shaped"])
@pytest.mark.parametrize("table_type", [Table, QTable])
def test_ecsv_canonical_tag_preserves_mixin_state(tmp_path, kind, table_type):
    actual, expected = make_coordinate_pair(kind)
    for coord in (actual, expected):
        coord.info.name = "position"
        coord.info.description = "Source coordinate"
        coord.info.meta = {"catalog": "fixture", "nested": {"release": 2}}
    left = tmp_path / f"fast_{kind}.ecsv"
    right = tmp_path / f"reference_{kind}.ecsv"
    table_type({"position": actual}).write(left)
    table_type({"position": expected}).write(right)
    serialized = left.read_text()
    assert "rastropy.coordinates" not in serialized
    assert "astropy.coordinates.sky_coordinate.SkyCoord" in serialized
    loaded_actual = table_type.read(left)["position"]
    loaded_expected = table_type.read(right)["position"]
    assert type(loaded_actual) is ref.SkyCoord
    assert loaded_actual.shape == loaded_expected.shape
    assert loaded_actual.frame.is_equivalent_frame(loaded_expected.frame)
    assert loaded_actual.info.description == loaded_expected.info.description
    assert loaded_actual.info.meta == loaded_expected.info.meta
    assert loaded_actual._extra_frameattr_names == loaded_expected._extra_frameattr_names
    np.testing.assert_array_equal(loaded_actual.data.lon, loaded_expected.data.lon)
    np.testing.assert_array_equal(loaded_actual.data.lat, loaded_expected.data.lat)
    np.testing.assert_array_equal(loaded_actual.mask, loaded_expected.mask)
    if kind == "distance_motion":
        np.testing.assert_array_equal(loaded_actual.distance, loaded_expected.distance)
        np.testing.assert_array_equal(loaded_actual.pm_ra_cosdec, loaded_expected.pm_ra_cosdec)
        np.testing.assert_array_equal(
            loaded_actual.radial_velocity, loaded_expected.radial_velocity
        )
    if kind == "obstime":
        np.testing.assert_array_equal(loaded_actual.obstime.jd1, loaded_expected.obstime.jd1)
        np.testing.assert_array_equal(loaded_actual.obstime.jd2, loaded_expected.obstime.jd2)


def test_constructor_classmethods_and_subclass_transform_keep_class():
    class Custom(fast.SkyCoord):
        pass

    table = Table(
        {"ra": np.linspace(10, 300, 8192) * u.deg, "dec": np.linspace(-50, 50, 8192) * u.deg}
    )
    for cls in (fast.SkyCoord, Custom):
        got = cls.guess_from_table(table)
        wanted = ref.SkyCoord.guess_from_table(table)
        assert type(got) is cls
        assert type(got[::2]) is cls
        np.testing.assert_array_equal(got.ra, wanted.ra)
        with capture_dispatch() as audit:
            converted = got.galactic
        assert type(converted) is cls
        np.testing.assert_allclose(converted.l.deg, wanted.galactic.l.deg, rtol=0, atol=1e-10)
        if cls is Custom:
            assert all(backend == "astropy" for (_, backend, _) in audit)
    wcs = WCS(naxis=2)
    wcs.wcs.crpix = [100, 100]
    wcs.wcs.cdelt = [-0.01, 0.01]
    wcs.wcs.crval = [180, 45]
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    pixels = np.linspace(10, 80, 300)
    got = Custom.from_pixel(pixels, pixels + 1, wcs)
    wanted = ref.SkyCoord.from_pixel(pixels, pixels + 1, wcs)
    assert type(got) is Custom
    np.testing.assert_array_equal(got.ra, wanted.ra)
    np.testing.assert_array_equal(got.dec, wanted.dec)


@pytest.mark.parametrize("method", ["separation", "position_angle"])
@pytest.mark.parametrize("other", [None, "invalid", 1])
def test_method_failure_and_warning_details(method, other):
    coords = fast.SkyCoord(np.linspace(10, 300, 300), np.linspace(-50, 50, 300), unit="deg")
    outcomes = []
    for coord in (coords, ref.SkyCoord(coords)):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                getattr(coord, method)(other)
            except Exception as exc:
                outcome = (type(exc), str(exc))
            else:
                raise AssertionError("invalid coordinate unexpectedly accepted")
        outcomes.append((outcome, [(w.category, str(w.message)) for w in caught]))
    assert outcomes[0] == outcomes[1]


@pytest.mark.parametrize("method", ["angular_separation", "position_angle"])
def test_overflowing_angle_unit_probe_does_not_duplicate_reference_warnings(method):
    args = [
        np.full(300, 1e308) * u.cycle,
        np.full(300, 0.3) * u.rad,
        np.full(300, 0.5) * u.rad,
        np.full(300, 0.4) * u.rad,
    ]
    outcomes = []
    for module in (fast, ref):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = getattr(module, method)(*args)
        outcomes.append((result, [(w.category, str(w.message)) for w in caught]))
    assert outcomes[0][1] == outcomes[1][1]
    assert outcomes[0][0].unit == outcomes[1][0].unit
    np.testing.assert_array_equal(outcomes[0][0].value, outcomes[1][0].value)


@pytest.mark.parametrize("origin_mismatch", ["warn", "error", "ignore", "bad"])
def test_non_rotation_origin_policy_preserves_result_warning_and_failure(origin_mismatch):
    coords = fast.SkyCoord(np.linspace(10, 300, 300), np.linspace(-50, 50, 300), unit="deg")
    other = ref.SkyCoord(
        x=np.linspace(1, 2, 300) * u.kpc,
        y=np.zeros(300) * u.kpc,
        z=np.zeros(300) * u.kpc,
        frame="galactocentric",
    )
    outcomes = []
    for coord in (coords, ref.SkyCoord(coords)):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                result = coord.separation(other, origin_mismatch=origin_mismatch)
                failure = None
            except Exception as exc:
                result, failure = None, (type(exc), str(exc))
        outcomes.append((result, failure, [(w.category, str(w.message)) for w in caught]))
    assert outcomes[0][1:] == outcomes[1][1:]
    if outcomes[0][1] is None:
        assert outcomes[0][0].unit == outcomes[1][0].unit
        np.testing.assert_array_equal(outcomes[0][0].value, outcomes[1][0].value)


@pytest.mark.parametrize("destination", ["icrs", "galactic"])
@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("delta", [1e-2, 1e-4, 1e-6, 1e-8, 1e-9])
def test_output_pole_conditioning_preserves_longitude_parity(destination, sign, delta):
    longitude = np.linspace(10, 300, 8192) * u.deg
    latitude = np.full(8192, sign * (90 - np.rad2deg(delta))) * u.deg
    if destination == "galactic":
        source = ref.SkyCoord(l=longitude, b=latitude, frame="galactic").icrs
    else:
        source = ref.SkyCoord(ra=longitude, dec=latitude, frame="icrs").galactic
    actual = fast.SkyCoord(source)
    with capture_dispatch() as audit:
        got = actual.transform_to(destination)
    wanted = ref.SkyCoord(source).transform_to(destination)
    difference = (got.spherical.lon - wanted.spherical.lon).wrap_at(180 * u.deg)
    np.testing.assert_allclose(difference.to_value(u.deg), 0, rtol=0, atol=1e-10)
    np.testing.assert_allclose(got.spherical.lat.deg, wanted.spherical.lat.deg, rtol=0, atol=1e-11)
    if delta <= 1e-4:
        assert all(backend == "astropy" for (_, backend, _) in audit)


@pytest.mark.parametrize("step", [1e-6, 1e-10, 1e-12, 1e-13])
@pytest.mark.parametrize("antipodal", [False, True])
def test_position_angle_near_degenerate_orientation(step, antipodal):
    lon = np.linspace(0.1, 2, 300)
    lat = np.linspace(-1, 1, 300)
    other_lon = lon + (np.pi if antipodal else 0) + step
    other_lat = (-lat if antipodal else lat) + step
    got = fast.position_angle(lon, lat, other_lon, other_lat)
    wanted = ref.position_angle(lon, lat, other_lon, other_lat)
    assert got.unit == wanted.unit
    np.testing.assert_allclose(got.value, wanted.value, rtol=0, atol=2e-12)


def test_mixed_catalog_uses_reference_for_sensitive_subset_and_native_for_rest():
    ordinary_ra = np.linspace(15, 345, 8191)
    ordinary_dec = np.linspace(-50, 50, 8191)
    pole = ref.SkyCoord(l=50 * u.deg, b=(90 - 1e-7) * u.deg, frame="galactic").icrs
    ra = np.concatenate((ordinary_ra, [pole.ra.deg]))
    dec = np.concatenate((ordinary_dec, [pole.dec.deg]))
    actual = fast.SkyCoord(ra, dec, unit="deg")
    expected = ref.SkyCoord(ra, dec, unit="deg").galactic
    with capture_dispatch() as audit:
        got = actual.galactic
    difference = (got.l - expected.l).wrap_at(180 * u.deg)
    np.testing.assert_allclose(difference.deg, 0, rtol=0, atol=1e-10)
    np.testing.assert_allclose(got.b.deg, expected.b.deg, rtol=0, atol=1e-11)
    assert type(got) is fast.SkyCoord
    assert got.shape == (8192,)
    assert any(backend == "rust" for (_, backend, _) in audit)
    assert any(
        backend == "astropy" and reason == "sensitive output subset"
        for (_, backend, reason) in audit
    )
    np.testing.assert_array_equal(got[-1].l, expected[-1].l)
    np.testing.assert_array_equal(got[-1].b, expected[-1].b)

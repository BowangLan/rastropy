"""Coordinate, pixel and display observations using local sky positions."""

import numpy as np
import pytest
from astropy import coordinates as c
from astropy import units as u
from astropy.time import Time
from astropy.wcs import WCS

from .test_tail import data


def transformations(key, fn, patches, t, points):
    if key.endswith("frame_transform_graph.remove_transform"):
        graph = c.frame_transform_graph

        class Start(c.BaseCoordinateFrame):
            pass

        class End(c.BaseCoordinateFrame):
            pass

        edge = c.FunctionTransform(lambda a, b: b.realize_frame(a.data), Start, End)
        graph.add_transform(Start, End, edge)
        try:
            assert graph.get_transform(Start, End).transforms[0] is edge
            fn(Start, End, edge)
            assert graph.get_transform(Start, End) is None
            return graph.find_shortest_path(Start, End)
        finally:
            if graph.get_transform(Start, End) is not None:
                graph.remove_transform(Start, End, edge)
    if key.endswith("graph._add_merged_transform"):
        graph = c.frame_transform_graph
        before = graph.get_transform(c.ICRS, c.FK5)
        assert len(before.transforms) == 1
        with pytest.raises(ValueError) as err:
            fn(c.ICRS, c.FK5)
        assert graph.get_transform(c.ICRS, c.FK5) is before
        return type(err.value), str(err.value)
    if key.endswith("make_transform_graph_docs"):
        doc = fn(c.frame_transform_graph)
        assert "ICRS" in doc
        return doc
    if key.endswith("get_jd12"):
        return tuple(map(data, fn(t, "tt")))
    if key.endswith("gcrs_precession_mat"):
        return data(fn(t))
    if key.endswith("get_body"):
        body = fn("moon", t, ephemeris="builtin")
        return data(body.cartesian.xyz), body.frame.name
    if key.endswith("get_body_barycentric_posvel"):
        pos, vel = fn("earth", t, ephemeris="builtin")
        return data(pos.xyz), data(vel.xyz)
    if key.endswith(".of_site"):
        from astropy.coordinates.sites import SiteRegistry

        registry = SiteRegistry()
        registry.add_site(["Peak", "demo"], c.EarthLocation.from_geodetic(32, 41, 830 * u.m))
        patches.setattr(c.EarthLocation, "_site_registry", registry)
        site = fn("demo")
        with pytest.raises(c.errors.UnknownSiteException) as exc:
            fn("missing")
        return tuple(map(data, site.to_geocentric())), str(exc.value)
    if key.endswith(".from_name"):
        from astropy.coordinates import name_resolve

        calls = []

        def resolver(name, parse, cache):
            calls.append((name, parse, cache))
            return points[0].icrs.frame

        patches.setattr(name_resolve, "get_icrs_coordinates", resolver)
        result = fn("offline", frame="galactic", cache=False)
        assert calls == [("offline", False, False)] and isinstance(result, c.SkyCoord)
        return calls, result.frame.name, data(result.l), data(result.b)
    if key.endswith("ErfaAstromInterpolator"):
        instance = fn(12 * u.h)
        times = instance._get_support_points(t)
        return instance.mjd_resolution, times.scale, data(times.jd1), data(times.jd2)
    if key.endswith("erfa_astrom.set"):
        from astropy.coordinates.erfa_astrom import ErfaAstromInterpolator, erfa_astrom

        old = erfa_astrom.get()
        new = ErfaAstromInterpolator(1 * u.h)
        with fn(new):
            assert erfa_astrom.get() is new
        assert erfa_astrom.get() is old
        return old.__class__, new.mjd_resolution
    raise AssertionError(key)


def coordinates(key, fn, patches, points):
    t = Time([60000.01, 60000.3], format="mjd", scale="utc")
    name = key.split(".")[-1]
    lon, lat = points.ra, points.dec
    if name == "RepresentationMapping":
        mapping = fn("lon", "ra", u.deg)
        return type(mapping), tuple(mapping)
    if name == "Attribute":
        item = fn(default=2)
        return item.default, item.convert_input("alpha")
    if name == "QuantityAttribute":
        item = fn(default=1 * u.km, unit=u.m)
        v, changed = item.convert_input(250 * u.cm)
        with pytest.raises(u.UnitsError) as exc:
            item.convert_input(2 * u.s)
        return data(item.default), data(v), changed, str(exc.value)
    if name == "CoordinateAttribute":
        value, changed = fn(frame=c.Galactic).convert_input(points)
        return value.name, data(value.cartesian.xyz), changed
    if name == "EarthLocationAttribute":
        base = c.EarthLocation.from_geodetic(90, 0, 250 * u.m)
        value, changed = fn().convert_input(base)
        return tuple(map(data, value.to_geocentric())), changed, value is base
    if name == "TimeAttribute":
        value, changed = fn().convert_input("J2010")
        return value.scale, value.jd1, value.jd2, changed
    if name in {"GCRS", "GeocentricTrueEcliptic", "GeocentricMeanEcliptic", "ITRS"}:
        result = fn(obstime=t)
        return type(result), result.shape, result.obstime.scale, data(result.obstime.jd)
    if name == "BarycentricTrueEcliptic":
        value = fn(lon=lon, lat=lat, equinox="J2010")
        return value.equinox.jd, data(value.cartesian.xyz)
    if name == "CartesianRepresentation":
        obj = fn(points.cartesian.xyz)
        return data(obj.xyz), data(obj.norm())
    if name == "CartesianDifferential":
        diff = fn(points.cartesian.xyz * u.km / u.s)
        return data(diff.d_xyz), data(diff.norm())
    if name == "SphericalRepresentation":
        obj = fn(lon, lat, [4, 9] * u.pc)
        return data(obj.distance), data(obj.to_cartesian().xyz)
    if name == "UnitSphericalRepresentation":
        return data(fn(lon, lat).to_cartesian().xyz)
    if name == "Distance":
        v = fn(parallax=np.array([2.0, 5.0]) * u.mas)
        return data(v), data(v.distmod)
    if name == "position_angle":
        return data(fn(lon, lat, lon[::-1], lat[::-1]))
    if name == "StokesCoord":
        item = fn(["I", "Q", "V"])
        return data(item.value), data(item.symbol)
    if name == "custom_stokes_symbol_mapping":
        from astropy.coordinates import polarization

        previous = polarization.STOKES_VALUE_SYMBOL_MAP.copy()
        with fn({88: c.StokesSymbol("AA", "probe")}):
            result = data(c.StokesCoord(["I", "AA"]).value)
        assert polarization.STOKES_VALUE_SYMBOL_MAP == previous
        return result
    return transformations(key, fn, patches, t, points)


def pixel(key, fn, wcs, points):
    if key.endswith(".append"):
        from astropy.wcs import utils

        registry = getattr(utils, key.split(".")[2])
        before = list(registry)
        sentinel = [lambda x: None]
        try:
            fn(sentinel)
            assert registry[-1] is sentinel
            return len(registry) - len(before)
        finally:
            registry[:] = before
    if key.endswith("obsgeo_to_frame"):
        result = fn([6378137.0, 0.0, 0.0, np.nan, np.nan, np.nan], "2020-01-01")
        return type(result), data(result.cartesian.xyz), result.obstime.isot
    if key.endswith("custom_ctype_to_ucd_mapping"):
        test = WCS(naxis=1)
        test.wcs.ctype = ["DEMO"]
        before = list(test.world_axis_physical_types)
        with fn({"DEMO": "custom:probe"}):
            inside = list(test.world_axis_physical_types)
        assert test.world_axis_physical_types == before and inside != before
        return before, inside
    if key.endswith("high_level_objects_to_values"):
        return tuple(map(data, fn(points, low_level_wcs=wcs)))
    if key.endswith("skycoord_to_pixel"):
        return tuple(map(data, fn(points, wcs, origin=1)))
    if key.endswith(("pixel_to_skycoord", "from_pixel")):
        sky = fn(np.array([0.0, 3.0]), np.array([1.5, 5.0]), wcs, origin=0)
        assert isinstance(sky, c.SkyCoord)
        return sky.frame.name, data(sky.ra), data(sky.dec)
    if key.endswith("wcsapi_to_celestial_frame"):
        frame = fn(wcs)
        return type(frame), frame.name
    raise AssertionError(key)


def visualize(key, fn, wcs):
    x = np.linspace(0, 1, 20)
    if key.endswith("AsymmetricPercentileInterval"):
        obj = fn(5, 90)
        return obj.get_limits(x), data(obj(x))
    if key.endswith("Stretch"):
        stretch = fn(x**2) if key.endswith("HistEqStretch") else fn()
        y = stretch(x)
        return data(y), data(stretch.inverse(y))
    if key.endswith("make_lupton_rgb"):
        pixels = x.reshape(4, 5)
        return data(fn(pixels, 2 * pixels, 3 * pixels))
    if key.endswith("Quadrangle"):
        poly = fn((350, 10) * u.deg, 12 * u.deg, 2 * u.deg, resolution=12)
        return data(poly.get_xy()), poly.get_closed()
    import matplotlib.pyplot as plt

    with plt.ioff():
        fig = plt.figure()
        try:
            if key.endswith("WCSAxes"):
                ax = fn(fig, [0.1, 0.1, 0.8, 0.8], wcs=wcs)
                fig.add_axes(ax)
                return type(ax), data(ax.get_transform("world").transform([[15.0, -10.0]]))
            if key.endswith("hist"):
                values, bins, bars = fn(x, bins="scott", ax=fig.add_subplot())
                return data(values), data(bins), [bar.get_height() for bar in bars]
        finally:
            plt.close(fig)
    raise AssertionError(key)


def example(key, fn, patches):
    points = c.SkyCoord([15.0, 15.2] * u.deg, [-10.0, -9.9] * u.deg)
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    wcs.wcs.crval = [15.0, -10.0]
    wcs.wcs.crpix = [4.0, 4.0]
    wcs.wcs.cdelt = [-0.1, 0.1]
    if key.startswith("wcs.") or key.endswith(("from_pixel", "wcsapi_to_celestial_frame")):
        return pixel(key, fn, wcs, points)
    if key.startswith("visualization."):
        return visualize(key, fn, wcs)
    return coordinates(key, fn, patches, points)

"""Run the README calls on small, offline inputs and show which operations used Rust."""

from collections.abc import Callable
from typing import NamedTuple

import numpy as np
from astropy import stats
from astropy import units as u
from astropy.coordinates import CartesianRepresentation, SkyCoord, SphericalRepresentation
from astropy.io import fits
from astropy.table import Table
from astropy.time import Time
from astropy.timeseries import TimeSeries
from astropy.wcs import WCS

import rastropy as rt


class Example(NamedTuple):
    scope: Callable
    operation: Callable
    observe: Callable
    detail: str
    options: dict | None = None

    def context(self):
        return self.scope(**(self.options or {}))


def cases():
    header = fits.Header()
    header["NAXIS"] = 2
    header["NAXIS1"], header["NAXIS2"] = 2048, 2048
    header["CTYPE1"], header["CTYPE2"] = "RA---TAN-SIP", "DEC--TAN-SIP"
    header["CRPIX1"], header["CRPIX2"] = 1024.5, 1024.5
    header["CRVAL1"], header["CRVAL2"] = 112.0, -65.0
    header["CDELT1"], header["CDELT2"] = -0.005, 0.005
    header["A_ORDER"], header["B_ORDER"] = 2, 2
    header["A_1_1"], header["B_1_1"] = 1.25e-8, -1.25e-8

    def corners():
        return WCS(header)

    yield Example(rt.accelerate_wcs_headers, corners, WCS.calc_footprint, "1 TAN-SIP header")

    times = Time([59000, 59001, 59001, 59002], format="mjd", scale="tdb")
    series = TimeSeries(time=times, data={"flux": [1.0, 3.0, 2.0, 4.0]})
    keys = [times[3], times[1]]

    def flux():
        return series.loc[keys]

    yield Example(rt.accelerate_index_lookup, flux, lambda s: s["flux"], "2 keys · 4 rows")

    dates = np.array([f"59000.{i:016d}" for i in range(4096)], dtype="S22")

    def julian_dates():
        return Time(dates, format="mjd", scale="utc").to_value("jd", subfmt="bytes")

    yield Example(rt.accelerate_time_scales, julian_dates, np.asarray, "4,096 decimal dates")

    residuals = np.random.default_rng(9).normal(size=512)

    def jackknife():
        return stats.jackknife_stats(residuals, np.mean)

    def estimates(result):
        estimate, bias, error, interval = result
        return np.array([estimate, bias, error, *interval])

    yield Example(rt.accelerate_jackknife, jackknife, estimates, "512 residuals")

    ordered = Time(59000 + np.arange(4096) / 4096, format="mjd", scale="tdb")
    shuffled = ordered[np.random.default_rng(9).permutation(len(ordered))]

    def ordered_series():
        return TimeSeries(time=ordered)

    def shuffled_series():
        return TimeSeries(time=shuffled)

    def times_mjd(result):
        return result.iloc[:].time.mjd

    yield Example(rt.accelerate_time_order, ordered_series, times_mjd, "4,096 ordered times")
    yield Example(rt.accelerate_time_order, shuffled_series, times_mjd, "4,096 shuffled times")

    lines = [f"{ra:.8f} -27.50000000" for ra in np.linspace(12.0, 16, 1024)]

    def positions():
        return SkyCoord(lines, unit="deg")

    def degrees(coords):
        return np.column_stack((coords.ra.deg, coords.dec.deg))

    yield Example(rt.accelerate_angle_parsing, positions, degrees, "1,024 decimal pairs")

    names = [f"J{i % 24:02d}{i % 60:02d}12.53{(-1) ** i * (i % 90):+03d}2410.2" for i in range(512)]

    def latitude_cut():
        sky = SkyCoord(names, unit=(u.hourangle, u.deg))
        return np.abs(sky.galactic.b) >= 45 * u.deg

    yield Example(rt.accelerate_angle_parsing, latitude_cut, np.asarray, "512 names · |b| ≥ 45°")

    # Pixel centers over a synthetic disk, with missing lines of sight off the limb.
    axis = (np.arange(256) + 0.5 - 128) / 100
    x, y = np.meshgrid(axis, axis)
    radius2 = x * x + y * y
    z = np.full_like(x, np.nan)
    np.sqrt(1 - radius2, where=radius2 <= 1, out=z)
    packed = np.stack([x, y, z - 215], axis=-1)
    packed[~np.isfinite(z)] = np.nan
    points = CartesianRepresentation(packed * u.m, xyz_axis=-1, copy=False)
    matrix = np.array([[0, 0, -1], [1, 0, 0], [0, 1, 0]])
    rotated = points.transform(matrix)
    sky = SphericalRepresentation.from_cartesian(rotated)

    def rotate():
        return points.transform(matrix)

    def packed_norm():
        return rotated.norm()

    def polar():
        return SphericalRepresentation.from_cartesian(rotated)

    def reconstruct():
        return sky.to_cartesian()

    def xyz(result):
        return result.get_xyz(-1).to_value(u.m)

    def angles(result):
        return np.stack(
            (result.lon.to_value(u.rad), result.lat.to_value(u.rad), result.distance.to_value(u.m)),
            axis=-1,
        )

    for operation, observe in (
        (rotate, xyz),
        (packed_norm, np.asarray),
        (polar, angles),
        (reconstruct, xyz),
    ):
        yield Example(rt.accelerate_geometry, operation, observe, "256² disk grid", {"workers": 1})

    mag = np.random.default_rng(9).normal(18, 0.2, 4096).astype("f4")
    mag[::5] = np.nan
    visits = Table({"id": np.repeat(np.arange(256), 16), "mag": mag})
    visits["mag"].unit = "mag"
    grouped = visits.group_by("id")

    def minimum():
        return grouped.groups.aggregate(np.nanmin)

    def maximum():
        return grouped.groups.aggregate(np.nanmax)

    def scatter():
        return grouped.groups.aggregate(np.nanstd)

    for callback in (minimum, maximum, scatter):
        yield Example(
            rt.accelerate_tables,
            callback,
            Table.as_array,
            "256 sources · 4,096 visits",
            {"aggregate": True},
        )


def check(example, result, stock):
    observed = np.asarray(example.observe(result))
    np.testing.assert_array_equal(observed, stock, strict=True)
    if observed.tobytes() != stock.tobytes():
        raise AssertionError(f"Different output bytes in {example.operation.__name__}")


def warmup(example):
    stock = np.asarray(example.observe(example.operation())).copy()
    with example.context(), rt.capture_dispatch() as calls:
        result = example.operation()
    check(example, result, stock)
    return stock, calls


def compare():
    for example in cases():
        _, calls = warmup(example)
        yield example.operation.__name__, calls


if __name__ == "__main__":
    for name, calls in compare():
        native = [op for (op, backend, reason) in calls if backend == "rust"]
        print(f"{name:<20} matched   {', '.join(native) or 'no Rust call recorded'}")

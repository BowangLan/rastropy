"""Run the README calls on small, offline inputs and show which operations used Rust."""

import numpy as np
from astropy import stats
from astropy.io import fits
from astropy.time import Time
from astropy.timeseries import TimeSeries
from astropy.wcs import WCS

import rastropy as rt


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
        return WCS(header).calc_footprint()

    yield rt.accelerate_wcs_headers, corners

    times = Time([59000, 59001, 59001, 59002], format="mjd", scale="tdb")
    series = TimeSeries(time=times, data={"flux": [1.0, 3.0, 2.0, 4.0]})
    keys = [times[3], times[1]]

    def flux():
        return series.loc[keys]["flux"]

    yield rt.accelerate_index_lookup, flux

    dates = np.array([f"59000.{i:016d}" for i in range(4096)], dtype="S22")

    def julian_dates():
        return Time(dates, format="mjd", scale="utc").to_value("jd", subfmt="bytes")

    yield rt.accelerate_time_scales, julian_dates

    residuals = np.random.default_rng(9).normal(size=512)

    def jackknife():
        estimate, bias, error, interval = stats.jackknife_stats(residuals, np.mean)
        return np.array([estimate, bias, error, *interval])

    yield rt.accelerate_jackknife, jackknife

    ordered = Time(59000 + np.arange(4096) / 4096, format="mjd", scale="tdb")
    shuffled = ordered[np.random.default_rng(9).permutation(len(ordered))]

    def ordered_series():
        return TimeSeries(time=ordered).iloc[:].time.mjd

    def shuffled_series():
        return TimeSeries(time=shuffled).iloc[:].time.mjd

    yield rt.accelerate_time_order, ordered_series
    yield rt.accelerate_time_order, shuffled_series


def compare():
    for scope, operation in cases():
        stock = np.asarray(operation()).copy()
        with scope(), rt.capture_dispatch() as calls:
            scoped = np.asarray(operation())
        np.testing.assert_array_equal(scoped, stock, strict=True)
        if scoped.tobytes() != stock.tobytes():
            raise AssertionError(f"Different output bytes in {operation.__name__}")
        yield operation.__name__, calls


if __name__ == "__main__":
    for name, calls in compare():
        native = [op for (op, backend, reason) in calls if backend == "rust"]
        print(f"{name:<20} matched   {', '.join(native) or 'no Rust call recorded'}")

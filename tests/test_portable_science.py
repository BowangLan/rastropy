"""Public operations on every supported interpreter, including guarded fallbacks."""

import io
import sys
from contextlib import nullcontext

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.cosmology import FlatLambdaCDM, Planck18
from astropy.io import fits
from astropy.nddata import block_reduce
from astropy.stats import sigma_clip
from astropy.table import Table, vstack
from astropy.timeseries import BoxLeastSquares, LombScargle, TimeSeries, aggregate_downsample
from rastropy_storage_test_helpers import outcome

import rastropy
from benchmarks.run import assert_parity


def invalid_blocks(x):
    return block_reduce(x.reshape(64, 64), -2)


def spectral(x):
    wavelengths = (400 + x * 200) * u.nm
    return wavelengths.to(u.GHz, equivalencies=u.spectral())


def quantity(x):
    return np.concatenate([x * u.km, x * u.m])


def stacking(x):
    a = Table({"flux": x, "id": np.arange(x.size)}, meta={"source": "visits"})
    a["flux"].unit = "Jy"
    return vstack([a[1::2], a[::2]], join_type="exact")


def calendar_sort(x):
    return Table({"x": x, "id": np.arange(x.size)}).argsort(["x", "id"])


def fits_image(x):
    data = io.BytesIO()
    fits.PrimaryHDU(x.reshape(64, 64)).writeto(data)
    data.seek(0)
    with fits.open(data, memmap=False) as image:
        return image[0].data.copy()


def ecsv(x):
    stream = io.StringIO()
    Table({"flux": x}).write(stream, format="ascii.ecsv")
    return Table.read(stream.getvalue(), format="ascii.ecsv")


def directions(x):
    sky = SkyCoord(360 * x, 60 * x - 30, unit="deg")
    return (sky.ra.to_value(u.deg), sky.dec.to_value(u.deg), sky.separation(sky[0]).deg)


def angle_text(x):
    return SkyCoord(np.full(x.size, "11h30m00s -20d15m30s")).ra.deg


def downsample(x):
    series = TimeSeries(time_start="2020-01-01", time_delta=u.s * 1, data={"flux": x * u.Jy})
    bins = aggregate_downsample(series, time_bin_size=8 * u.s, aggregate_func=np.nanmedian)
    return bins.time_bin_start.jd1, bins.time_bin_start.jd2, bins["flux"]


def period(x):
    t = np.arange(x.size) / 48
    return LombScargle(t, x).power(np.linspace(0.1, 1, 256), method="fast")


def transit(x):
    t = np.arange(x.size) / 48
    fit = BoxLeastSquares(t, x).power(np.linspace(1, 5, 64), 0.1)
    return fit.power, fit.transit_time, fit.depth


@pytest.mark.parametrize(
    ("scope", "public"),
    [
        ("accelerate_blocks", lambda x: block_reduce(x.reshape(64, 64), 4)),
        ("accelerate_blocks", invalid_blocks),
        ("accelerate_quantities", quantity),
        ("accelerate_spectral", spectral),
        ("accelerate_vstack", stacking),
        ("accelerate_table_sort", calendar_sort),
        ("accelerate_fits", fits_image),
        ("accelerate_ecsv", ecsv),
        ("accelerate_coordinates", directions),
        ("accelerate_angle_parsing", angle_text),
        ("accelerate_sigma_clip", lambda x: sigma_clip(x, sigma=1.5).mask),
        ("accelerate_lomb_scargle", period),
        ("accelerate_transit_search", transit),
        ("accelerate_cosmology", lambda x: Planck18.comoving_distance(x)),
        ("accelerate_downsampling", downsample),
        ("accelerate_binning_pipeline", downsample),
    ],
)
@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_portable_scopes_match_stock_apis(scope, public, dtype):
    x = np.random.default_rng(934).uniform(0.01, 0.99, 4096).astype(dtype)
    before = x.tobytes()
    expected, error, warnings = outcome(lambda: public(x.copy()))
    if public is invalid_blocks:
        assert error is not None and error[0] is ValueError
    elif public is downsample and error:
        # A stock implementation may itself reject the Quantity copy policy.
        assert error[0] is ValueError and "Unable to avoid copy" in error[1]
    else:
        assert error is None
    if scope == "accelerate_cosmology" and sys.version_info[:2] != (3, 12):
        from rastropy.cosmology import FlatLambdaCDM as Local

        with pytest.raises(RuntimeError, match="requires audited CPython3.12"):
            with rastropy.accelerate_cosmology():
                pytest.fail("Unexpected admission on an unsupported interpreter")
        # The explicit scope declines this runtime. Exercise the local API and
        # verify that the failed scope left the original Planck18 method intact.
        params = dict(H0=67.7, Om0=0.31, Tcmb0=2.725)
        measured = Local(**params).comoving_distance(x)
        stock = FlatLambdaCDM(**params).comoving_distance(x)
        assert_parity(measured, stock, rtol=2e-10, atol=2e-11)
        factories = (nullcontext,)
    else:
        factories = (getattr(rastropy, scope), nullcontext)
    for factory in factories:
        with factory():
            actual, failure, observed = outcome(lambda: public(x))
        assert (failure, observed) == (error, warnings)
        assert x.tobytes() == before
        if not error:
            assert_parity(actual, expected, rtol=2e-10, atol=2e-11)

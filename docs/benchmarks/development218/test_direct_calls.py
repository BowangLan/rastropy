"""Exercise each target spelled as a call in at least two pinned projects."""

import importlib
import io
import json
import warnings
from pathlib import Path

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import ICRS
from astropy.io import fits
from astropy.wcs import WCS
from direct_calls import build, calls

import rastropy

HERE = Path(__file__).resolve().parent
INDEX = json.loads((HERE / "direct_calls.json").read_text())
TARGETS = [item["target"][8:] for item in INDEX["ranking"] if item["count"] >= 2]


def test_replay():
    assert build() == INDEX and len(TARGETS) == len(set(TARGETS)) == 24


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("import astropy.units as u\nu.Unit('m')", ["astropy.units.Unit"]),
        ("from astropy.io import fits as f\nf.open(path)", ["astropy.io.fits.open"]),
        ("import astropy.time\nastropy.time.Time(0)", ["astropy.time.Time"]),
        ("from .astropy.units import Unit\nUnit('m')", []),
        ("from astropy.units import Unit\nUnit = local\nUnit('m')", []),
        ("import astropy.units as u\ndef f(u): return u.Unit('m')", []),
        ("import astropy.units as u\nfrom other import *\nu.Unit('m')", []),
        ("from astropy.units import Unit\nUnit('m').to('km')", ["astropy.units.Unit"]),
        ("import astropy.units as u\n[x for u in units if u.Unit('m')]", []),
        ("u.Unit('m')\nfrom astropy import units as u", []),
        ("from astropy.units import Unit\nfrom q import Unit\nUnit('m')", []),
        ("import astropy.time as t\nif ok: t.Time(0)", ["astropy.time.Time"]),
    ],
)
def test_scanner(text, expected):
    assert [target for target, _ in calls(text, "snippet")] == expected


def sample(x):
    a = np.asarray(x)
    assert not a.dtype.hasobject
    return a.dtype.str, a.shape, a.tobytes(), str(getattr(x, "unit", None))


def wcs():
    image = WCS(naxis=2)
    image.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    image.wcs.cdelt = [-0.1, 0.05]
    image.wcs.crpix = [9.0, 11.0]
    image.wcs.crval = [358.0, 80.0]
    return image


def failure(func, *args, **kwargs):
    with pytest.raises(Exception) as err:
        func(*args, **kwargs)
    return type(err.value), str(err.value)


def exercise(key, fn):
    pixels = np.arange(12, dtype=np.float64).reshape(3, 4)
    if key == "units.Quantity":
        obj = fn(pixels, u.m, copy=False)
        obj[0, 1] = 5 * u.km
        assert pixels[0, 1] == 5000
        return sample(obj), sample(obj.to(u.cm)), failure(obj.to, u.s)
    if key == "units.Unit":
        unit = fn("km / s")
        return str(unit), unit.to(u.m / u.s), failure(fn, "invalid-unit-218")
    if key == "units.UnitsError":
        exc = fn("unrelated units")
        return type(exc), exc.args, str(exc)
    if key == "units.spectral":
        return sample((np.array([410, 656]) * u.nm).to(u.Hz, equivalencies=fn()))
    if key == "units.quantity_input":

        @fn(x=u.s)
        def seconds(x):
            return x.to(u.s)

        return sample(seconds(2 * u.h)), failure(seconds, 7 * u.m)
    if key == "coordinates.SkyCoord":
        sky = fn([-1, 0, 360], [-90, 0, 90], unit="deg")
        assert type(sky) is fn
        return sample(sky.ra), sample(sky.dec), failure(fn, 0, 91, unit="deg")
    if key == "coordinates.Angle":
        return sample(fn(["1:02:03", "-0:00:01"], unit=u.deg)), failure(fn, "x")
    if key == "coordinates.AltAz":
        obj = fn(az=400 * u.deg, alt=-10 * u.deg)
        return sample(obj.az), sample(obj.alt), sample(obj.pressure)
    if key == "coordinates.Longitude":
        obj = fn([0, 180, -1, 720], unit=u.deg)
        before = sample(obj)
        obj.wrap_angle = 180 * u.deg
        return before, sample(obj)
    if key == "time.Time":
        t = fn(["2016-12-31T23:59:60", "2017-01-01T00:00:00"], scale="utc")
        assert type(t) is fn
        t.precision = 6
        return t.scale, t.format, sample(t.isot), sample(t.jd1), sample(t.jd2), sample(t.tai.isot)
    if key == "table.Table":
        t = fn({"a": [1, 2]}, masked=True)
        assert type(t) is fn
        t["a"].mask[1] = True
        t.rename_column("a", "flux")
        return t.colnames, sample(t["flux"]), sample(t["flux"].mask), failure(t.remove_column, "a")
    if key == "wcs.WCS":
        obj = fn(wcs().to_header())
        assert type(obj) is fn
        return obj.to_header().tostring(), sample(obj.all_pix2world([[9.0, 11.0]], 1))
    if key == "wcs.utils.celestial_frame_to_wcs":
        return fn(ICRS(), projection="TAN").to_header().tostring()
    if key == "wcs.utils.wcs_to_celestial_frame":
        obj = fn(wcs())
        return type(obj), obj.name
    if key.startswith("wcs.utils.proj_plane_pixel_"):
        return sample(fn(wcs()))
    if key == "io.fits.Column":
        col = fn(name="FLUX", array=pixels.ravel(), format="D", unit="Jy")
        return col.name, col.unit, str(col.format), sample(col.array)
    if key == "io.fits.open":
        stream = io.BytesIO()
        fits.PrimaryHDU(pixels).writeto(stream)
        stream.seek(0)
        with fn(stream, memmap=False) as hdus:
            result = sample(hdus[0].data), hdus[0].header.tostring(), stream.tell()
        return result, stream.closed, failure(fn, io.BytesIO(b"not FITS"))
    if key in ("io.fits.PrimaryHDU", "io.fits.HDUList"):
        obj = fn(pixels) if key.endswith("PrimaryHDU") else fn([fits.PrimaryHDU(pixels)])
        stream = io.BytesIO()
        obj.writeto(stream)
        return stream.getvalue(), stream.closed, stream.tell()
    if key == "nddata.block_replicate":
        return sample(fn(pixels, (2, 3))), sample(fn(pixels, 2, conserve_sum=False))
    if key == "convolution.Box1DKernel":
        return sample(fn(4).array)
    if key == "convolution.convolve":
        pixels[1, 1] = np.nan
        return (
            sample(fn(pixels, np.ones((3, 3)))),
            sample(pixels),
            failure(fn, pixels, np.ones((2, 2))),
        )
    if key == "stats.mad_std":
        return sample(fn(pixels)), sample(fn(pixels, axis=1)), sample(fn(np.arange(8192.0)))
    raise AssertionError(key)


def observe(package, key):
    module, name = key.rsplit(".", 1)
    fn = getattr(importlib.import_module(package + "." + module), name)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        result = exercise(key, fn)
    return result, [(w.category, str(w.message)) for w in seen]


@pytest.mark.parametrize("key", TARGETS)
@pytest.mark.parametrize("backend", ("auto", "astropy"))
def test_shared_project_calls(key, backend):
    oracle = observe("astropy", key)
    with rastropy.use_backend(backend):
        result = observe("rastropy", key)
    assert result == oracle

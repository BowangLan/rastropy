"""Per-project additions after the fixed pooled survey sample."""

import importlib
import os
import warnings
from pathlib import Path

import numpy as np
import pytest
from astropy import units as u
from astropy.cosmology import FlatLambdaCDM
from astropy.io import fits
from astropy.nddata import NDData
from astropy.time import Time
from astropy.wcs import WCS

import rastropy

NAMES = """
nddata.CCDData.read
utils.deprecated_renamed_argument
cosmology.default_cosmology.get
cosmology.FlatLambdaCDM
io.ascii.convert_numpy
units.arcsecond.to
nddata.reshape_as_blocks
nddata.NDData
modeling.models.AffineTransformation2D
modeling.models.Const2D
modeling.models.Gaussian2D
modeling.models.Shift
modeling.utils.ellipse_extent
wcs.wcsapi.SlicedLowLevelWCS
nddata.VarianceUncertainty
uncertainty.normal
units.equivalencies.spectral_density
coordinates.HeliocentricMeanEcliptic
coordinates.Latitude
visualization.AsinhStretch
coordinates.representation.SphericalRepresentation
""".split()


def resolve(root, name):
    obj = importlib.import_module(root)
    for part in name.split("."):
        root += "." + part
        try:
            obj = getattr(obj, part)
        except AttributeError:
            obj = importlib.import_module(root)
    return obj


def data(x):
    a = np.asarray(x)
    assert not a.dtype.hasobject
    return type(x), a.shape, a.strides, a.dtype.str, a.tobytes(), str(getattr(x, "unit", None))


def failure(exc, fn, *args, **kwargs):
    with pytest.raises(exc) as caught:
        fn(*args, **kwargs)
    return type(caught.value), str(caught.value)


def exercise(key, fn, folder):
    x = np.arange(24.0, dtype="f8").reshape(4, 6)
    if key == "nddata.CCDData.read":
        path = folder / "calibration.fits"
        fits.writeto(path, x, fits.Header({"BUNIT": "adu", "FILTER": "R"}), overwrite=True)
        o = fn(path, format="fits")
        o.data[1, 2] = 11.0
        return type(o), o.meta["FILTER"], str(o.unit), data(o.data), data(fits.getdata(path))
    if key == "utils.deprecated_renamed_argument":

        @fn("old", "new", "1.0")
        def f(new=2):
            return new * 2

        return f(old=3), f(new=4), failure(TypeError, f, old=3, new=4)
    if key == "cosmology.default_cosmology.get":
        c = fn()
        return type(c), c.name, data(c.H0), c.Om0, fn() is c
    if key == "cosmology.FlatLambdaCDM":
        c = fn(H0=67.8, Om0=0.3, name="example")
        # Local class deliberately differs from the reference class.
        assert type(c) is fn and isinstance(c, FlatLambdaCDM)
        return (
            c.name,
            data(c.H0),
            c.Om0,
            data(c.luminosity_distance([0.0, 0.3, 1.0])),
            failure(ValueError, fn, 70, -1),
        )
    if key == "io.ascii.convert_numpy":
        convert, tag = fn(np.float64)
        return tag, data(convert(["-0.0", "1.2e-3"])), failure(ValueError, convert, ["bad"])
    if key == "units.arcsecond.to":
        return data(fn(u.deg, x)), failure(u.UnitConversionError, fn, u.s, x)
    if key == "nddata.reshape_as_blocks":
        blocks = fn(x, (2, 3))
        blocks[0, 1, 0, 1] = 73
        return (
            data(blocks),
            data(x),
            np.shares_memory(x, blocks),
            failure(ValueError, fn, x, (3, 2)),
        )
    if key == "nddata.NDData":
        obj = fn(x, mask=x > 15, unit=u.Jy, meta={"name": "example"})
        x[0, 0] = 89.0
        return type(obj), data(obj.data), data(obj.mask), str(obj.unit), obj.meta
    if key == "modeling.models.AffineTransformation2D":
        m = fn(matrix=[[0.0, -1.0], [1.0, 0.0]], translation=[2.0, 3.0])
        a, b = m(x, x + 1)
        return type(m), data(a), data(b), tuple(data(v) for v in m.inverse(a, b))
    if key == "modeling.models.Const2D":
        m = fn(5)
        a = data(m(x, x))
        m.amplitude = 19
        return a, data(m(x, x)), data(m.parameters)
    if key == "modeling.models.Gaussian2D":
        m = fn(2, x_mean=1, y_mean=1, x_stddev=0.5, y_stddev=2, theta=0.2)
        return type(m), data(m(x, x / 2)), data(m.parameters)
    if key == "modeling.models.Shift":
        m = fn(-0.5)
        return type(m), data(m(x)), data(m.inverse(m(x)))
    if key == "modeling.utils.ellipse_extent":
        return data(fn(3.0, 1.0, np.pi / 4)), data(fn(3 * u.m, 1 * u.m, 45 * u.deg))
    if key == "wcs.wcsapi.SlicedLowLevelWCS":
        w = WCS(naxis=3)
        w.wcs.ctype = ["RA---TAN", "DEC--TAN", "FREQ"]
        w.array_shape = (8, 12, 15)
        sub = fn(w, (1, slice(2, 8), slice(None)))
        return (
            type(sub),
            sub.array_shape,
            sub.pixel_shape,
            sub.world_axis_units,
            tuple(data(v) for v in sub.pixel_to_world_values(x, x)),
        )
    if key == "nddata.VarianceUncertainty":
        var = fn(x * u.Jy**2)
        obj = NDData(x, unit=u.Jy, uncertainty=var)
        return type(var), data(var.quantity), var.parent_nddata is obj, obj.uncertainty is var
    if key == "uncertainty.normal":
        old = np.random.get_state()
        try:
            np.random.seed(1091)
            dist = fn(x * u.m, std=0.1 * u.m, n_samples=8)
            return data(dist.distribution), data(dist.pdf_mean()), np.random.random()
        finally:
            np.random.set_state(old)
    if key == "units.equivalencies.spectral_density":
        eq = fn((400 + x) * u.nm)
        return type(eq), data((x * u.Jy).to(u.erg / u.cm**2 / u.s / u.AA, equivalencies=eq))
    if key == "coordinates.HeliocentricMeanEcliptic":
        f = fn(lon=x * u.deg, lat=(x - 12) * u.deg, distance=1 * u.au, obstime=Time("2020-01-01"))
        return type(f), data(f.cartesian.xyz), f.equinox.isot, f.obstime.isot
    if key == "coordinates.Latitude":
        angle = fn([-90, 0, 90], unit=u.deg)
        return data(angle), failure(ValueError, fn, [90.1], unit=u.deg)
    if key == "visualization.AsinhStretch":
        stretch = fn(a=0.2)
        dst = np.empty_like(x)
        a = stretch((x - 2) / 15, out=dst)
        return type(stretch), a is dst, data(a), data(stretch.inverse(a))
    if key == "coordinates.representation.SphericalRepresentation":
        s = fn(x * u.deg, (x - 12) * u.deg, (x + 1) * u.kpc)
        return type(s), data(s.to_cartesian().xyz), data(s.norm())
    raise AssertionError(key)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("backend", ["auto", "astropy"])
def test_project_calls(name, backend, tmp_path):
    package = os.getenv("RASTROPY_EXPECT_PACKAGE_ROOT")
    if package:
        assert Path(rastropy.__file__).resolve().parent == Path(package).resolve()

    def run(root):
        target = resolve(root, name)
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            result = exercise(name, target, tmp_path)
        return result, [(w.category, str(w.message)) for w in seen]

    expected = run("astropy")
    with rastropy.use_backend(backend):
        assert run("rastropy") == expected

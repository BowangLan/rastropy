"""Additional Astropy spellings observed in the seven notebook collections."""

import sys
import warnings

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import ICRS, earth
from astropy.coordinates.errors import ConvertError
from astropy.io import fits
from astropy.io.fits.verify import VerifyError
from astropy.modeling import fitting, models
from astropy.table import Table
from astropy.time import Time
from astropy.utils import iers

import rastropy
from docs.benchmarks.development368.survey import new_names

from .test_recurrent import resolve, values


def failure(error, fn, *args, **kwargs):
    with pytest.raises(error) as caught:
        fn(*args, **kwargs)
    return type(caught.value), str(caught.value)


def fits_case(name, fn, path):
    if name == "FITS_rec.from_columns":
        cols = [
            fits.Column(name="name", format="4A", array=["A", "B"]),
            fits.Column(name="flux", format="2D", array=[[1, 2], [3, 4]]),
        ]
        result = fn(cols, nrows=3)
        before = values(result["flux"]), values(result["name"])
        result["flux"][1, 0] = -1.0
        return (
            type(result),
            result.dtype,
            result.names,
            before,
            result.tobytes(),
            values(cols[1].array),
        )
    pixels = np.arange(24, dtype=np.int16).reshape(4, 6)
    header = fits.Header([("OBJECT", "test target", "object name"), ("EXPTIME", 12.0)])
    fits.HDUList([fits.PrimaryHDU(header=header), fits.ImageHDU(pixels, name="SCI")]).writeto(path)
    raw = path.read_bytes()
    if name == "util._get_array_mmap":
        with fits.open(path, memmap=True) as h:
            owner = h._file._mmap
            view = h[1].data[::2, ::-1]
            seen = fn(view)
            assert owner is None and seen is h._file._mmap
            assert fn(view.copy()) is None and fn(seen) is seen
            result = type(seen), seen.closed, values(view)
        del view
        return result, seen.closed
    if name == "getval":
        result = fn(path, "object"), fn(path, "NAXIS1", extname="SCI")
        missing = failure(KeyError, fn, path, "MISSING")
        assert path.read_bytes() == raw
        return result, missing, failure(ValueError, fn, path, "NAXIS1", ext="SCI")
    if name == "setval":
        result = fn(path, "OBJECT", value="quasar", comment="designation")
        fn(path, "EXPTIME", ext=1, value=4.0, after="EXTNAME")
        before = path.read_bytes()
        assert before != raw
        missing = failure(IndexError, fn, path, "FOO", value=2, ext=999)
        assert path.read_bytes() == before
        with fits.open(path) as h:
            assert h[0].header["OBJECT"] == "quasar" and h[1].header["EXPTIME"] == 4.0
            np.testing.assert_equal(h[1].data, pixels)
        invalid = path.with_suffix(".invalid.fits")
        invalid.write_bytes(raw)
        misplaced = failure(VerifyError, fn, invalid, "TEST", ext=1, value=1.0, after="NAXIS2")
        return result, before, missing, misplaced, invalid.read_bytes()
    if name == "info":
        rows = fn(path, output=False)
        assert len(rows) == 2 and path.read_bytes() == raw
        return rows
    raise AssertionError(name)


def visual_case(name, fn):
    data = np.ma.array(np.linspace(-5.0, 5.0, 4096).reshape(64, 64), mask=False)
    data.mask[0, 0] = True
    data[3, 5] = 1e5
    if name == "simple_norm":
        norm = fn(data, "asinh", percent=96)
        sample = norm(data)
        return type(norm), norm.vmin, norm.vmax, values(sample.data), values(sample.mask)
    if name == "time_support":
        from matplotlib.units import registry

        old = registry.get(Time)
        t = Time(["2022-01-01", "2022-01-02"])
        with fn(format="mjd") as conv:
            assert registry.get(Time) is conv
            units = conv.default_units(t, None)
            with pytest.raises(ArithmeticError), fn(scale="tdb") as inner:
                assert registry.get(Time) is inner
                raise ArithmeticError
            assert registry.get(Time) is conv
            saved = values(conv.convert(t, units, None)), units, conv.scale, conv.format
        assert registry.get(Time) is old
        return saved
    if name in ("ManualInterval", "MinMaxInterval", "ZScaleInterval"):
        interval = fn(-1.0, 1.0) if name == "ManualInterval" else fn()
        result = interval(data)
        return type(interval), interval.get_limits(data), values(result.data), values(result.mask)
    raise AssertionError(name)


def model_case(name, fn, patches):
    x = np.linspace(-2.0, 2.0, 11)
    if name == "fitting.SimplexLSQFitter":
        solver = fn()
        start = models.Linear1D()
        model = solver(start, x, 1.25 * x - 0.25, maxiter=300)
        return values(model.parameters), values(start.parameters), sorted(solver.fit_info.keys())
    if name == "fitting.parallel_fit_dask":
        options = dict(
            model=models.Linear1D(),
            fitter=fitting.LinearLSQFitter(),
            data=np.arange(14, dtype=float).reshape(7, 2),
            fitting_axes=(0,),
            scheduler="synchronous",
            chunk_n_max=1,
        )
        bad = failure(ValueError, fn, **options, diagnostics="all")
        model = fn(**options)
        np.testing.assert_allclose(model.slope.value, [2, 2], rtol=1e-12)
        patches.setitem(sys.modules, "dask", None)
        absent = failure(ImportError, fn, **options)
        return values(model.parameters), values(options["model"].parameters), bad, absent
    if name == "models.Polynomial1D.horner":
        return values(fn(x, [2.0])), values(fn(x, [1.0, 2.0, 3.0]))
    if name in ("models.Polynomial1D", "polynomial.Polynomial1D"):
        model = fn(3, c0=2.0, c3=3.5)
    elif name == "functional_models.Voigt1D":
        model = fn(x_0=0.1, amplitude_L=4.0, fwhm_L=0.125, fwhm_G=0.22, method="wofz")
    elif name == "models.Lorentz1D":
        model = fn(amplitude=4, x_0=1.0, fwhm=0.4)
    elif name == "models.BlackBody":
        model = fn(temperature=5200 * u.K)
        x = (x + 5) * 100 * u.nm
    else:
        raise AssertionError(name)
    result = values(model(x))
    model.parameters = model.parameters * 1.15
    return type(model), model.param_names, result, values(model(x))


def table_case(fn):
    source = Table(
        {"id": np.arange(8192, dtype="i8") % 4096, "flux": np.arange(8192, dtype=float)},
        meta={"band": "r"},
    )
    source["flux"].unit = u.Jy
    results = []
    for mode in ("first", "last", "none"):
        selected = fn(source, keys="id", keep=mode)
        results.append(
            (
                type(selected),
                selected.colnames,
                selected.meta,
                values(selected["id"]),
                values(selected["flux"]),
            )
        )
        selected["flux"][:] = 0.0
    assert np.array_equal(source["flux"], np.arange(8192))
    return results, failure(ValueError, fn, source, keys="id", keep="other")


def example(name, fn, patches, path):
    from astropy.cosmology import Planck13

    if name.startswith("io.fits."):
        return fits_case(name[8:], fn, path)
    if name.startswith("visualization."):
        return visual_case(name[14:], fn)
    if name.startswith("modeling."):
        return model_case(name[9:], fn, patches)
    if name == "table.unique":
        return table_case(fn)
    if name == "coordinates.EarthLocation.of_address":
        queries = []

        def offline(url, err_str, use_google):
            queries.append((url, err_str, use_google))
            return [{"lat": "19.8", "lon": "-155.5"}]

        patches.setattr(earth, "_get_json_result", offline)
        loc = fn("Sample observatory")
        missing = failure(ValueError, fn, "Sample observatory", get_height=True)
        assert len(queries) == 1
        return type(loc), queries, tuple(values(c) for c in loc.geocentric), missing
    if name == "coordinates.FK5":
        frame = fn(ra=[0, 180] * u.deg, dec=[-90, 90] * u.deg, equinox=Time("J2020"))
        return (
            type(frame),
            frame.equinox.jd,
            values(frame.cartesian.xyz),
            failure(ValueError, fn, ra=0 * u.deg, dec=91 * u.deg),
        )
    if name == "coordinates.Galactocentric":
        frame = fn(x=[0, 2] * u.kpc, y=[0, -1] * u.kpc, z=[1, 0] * u.kpc)
        return (
            type(frame),
            values(frame.cartesian.xyz),
            values(frame.transform_to(ICRS()).cartesian.xyz),
            failure(ConvertError, frame.transform_to, "icrs"),
        )
    if name == "cosmology.Planck13.angular_diameter_distance":
        return values(fn(np.array([0.0, 1e-6, 0.5, 5.0])))
    if name == "cosmology.z_at_value":
        z = fn(Planck13.lookback_time, [1.0, 5.0] * u.Gyr, zmax=12)
        return values(z), failure(u.UnitConversionError, fn, Planck13.lookback_time, 1 * u.m)
    if name == "convolution.convolve_fft":
        image = np.arange(100, dtype=float).reshape(10, 10)
        image[1, 1] = np.nan
        result = fn(image, np.ones((3, 3)), preserve_nan=True)
        return values(result), values(image), failure(ValueError, fn, image, np.ones(3))
    if name == "stats.poisson_conf_interval":
        return values(fn([0, 1, 5, 12], interval="frequentist-confidence")), failure(
            ValueError, fn, 1, interval="bad"
        )
    if name == "stats.sigma_clipped_stats":
        a = np.tile(np.arange(5, dtype="f8"), 2048)
        a[-1] = 1e8
        out = tuple(values(x) for x in fn(a))
        bad = failure(ValueError, fn, a, cenfunc="bad")
        return out, values(a), bad
    if name == "units.arcsec.to":
        return values(fn(u.deg, np.array([-3600.0, 0.0, 7200.0]))), failure(
            u.UnitConversionError, fn, u.s
        )
    if name == "units.dimensionless_angles":
        eq = fn()
        return eq.name, values((2 * u.rad**2).to(u.one, equivalencies=eq))
    if name == "units.doppler_optical":
        eq = fn(656.3 * u.nm)
        rest = np.array([656.0, 656.3, 657.0]) * u.nm
        speed = rest.to(u.km / u.s, equivalencies=eq)
        return (
            eq.name,
            values(speed),
            values(speed.to(u.nm, equivalencies=eq)),
            failure(u.UnitsError, fn, 1 * u.kg),
        )
    raise AssertionError(name)


@pytest.mark.parametrize("name", [key[8:] for key in new_names()])
@pytest.mark.parametrize("backend", ["auto", "astropy"])
def test_tutorial(name, backend, tmp_path, monkeypatch):
    def observe(root):
        fn = resolve(root, name)
        with (
            monkeypatch.context() as patches,
            iers.conf.set_temp("auto_download", False),
            warnings.catch_warnings(record=True) as seen,
        ):
            warnings.simplefilter("always")
            result = example(name, fn, patches, tmp_path / f"{root}.fits")
            return result, [(x.category, str(x.message)) for x in seen]

    reference = observe("astropy")
    with rastropy.use_backend(backend):
        assert observe("rastropy") == reference

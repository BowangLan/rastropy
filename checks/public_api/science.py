"""Numerical, physical and time-series observations for the source survey."""

import numpy as np
import pytest
from astropy import units as u
from astropy.modeling import models
from astropy.time import Time
from astropy.timeseries import TimeSeries

from .test_tail import data


def units(key, fn):
    if key in ("units.arcsec.to_string", "units.s.to_string"):
        return fn("fits"), fn("latex"), fn("unicode")
    if key == "units.Jy.to":
        return data(fn(u.mJy, [0, 0.7, 1]))
    if key == "units.deg.to":
        return data(fn(u.rad, [-360, 0, 90, 360]))
    if key.endswith("dimensionless_unscaled.is_equivalent"):
        return fn(u.m / u.km), fn(u.rad), fn(u.rad, equivalencies=u.dimensionless_angles())
    if key == "units.CompositeUnit":
        flux = fn(1e-3, [u.Jy, u.beam], [1, -1])
        return str(flux), flux.to(u.mJy / u.beam), str(flux.decompose())
    if key == "units.set_enabled_equivalencies":
        initial = u.nm.is_equivalent(u.Hz)
        with fn(u.spectral()):
            result = data((np.array([400, 650]) * u.nm).to(u.Hz))
        assert u.nm.is_equivalent(u.Hz) == initial
        return result
    if key == "units.set_enabled_aliases":
        with fn({"demo_velocity": u.km / u.s}):
            item = u.Unit("demo_velocity")
        with pytest.raises(ValueError) as err:
            u.Unit("demo_velocity")
        return str(item), str(err.value)
    if key == "units.beam_angular_area":
        start, target, equiv = 2 * u.Jy / u.beam, u.Jy / u.sr, fn(2.2 * u.arcsec**2)
    elif key == "units.brightness_temperature":
        start, target, equiv = 3 * u.Jy / u.sr, u.K, fn(115 * u.GHz)
    elif key == "units.doppler_redshift":
        start, target, equiv = np.array([0.0, 0.01, 0.9]) * u.one, u.km / u.s, fn()
    elif key == "units.doppler_relativistic":
        start, target, equiv = np.array([110.0, 115.0, 116.0]) * u.GHz, u.km / u.s, fn(115 * u.GHz)
    else:
        raise AssertionError(key)
    converted = start.to(target, equivalencies=equiv)
    return data(converted), data(converted.to(start.unit, equivalencies=equiv))


def model(key, fn):
    x = np.linspace(-1, 1, 11)
    if key.endswith("LSQFitter"):
        initial = models.Linear1D()
        result = fn()(initial, x, 3 * x + 5, weights=np.linspace(1, 2, len(x)))
        return type(result), data(initial.parameters), data(result.parameters), data(result(x))
    if key.endswith("Mapping"):
        obj = fn((1, 0, 1))
        return obj.n_inputs, obj.n_outputs, tuple(map(data, obj(x, x**2)))
    if key.endswith("evaluate"):
        return data(fn(x, 2.0, 0.1, 0.4))
    if key.endswith(("RotateNative2Celestial", "Pix2Sky_TAN")):
        transform = fn(30, 45, 180) if key.endswith("Celestial") else fn()
        pair = transform(x, x + 2)
        return tuple(map(data, pair)), tuple(map(data, transform.inverse(*pair)))
    if key.endswith(("Chebyshev1D", "Legendre1D")):
        curve = fn(2, c0=3, c1=-1, c2=2, domain=(-2, 2))
    elif key.endswith("Linear1D"):
        curve = fn(slope=0.2, intercept=3)
    elif key.endswith("Const1D"):
        curve = fn(amplitude=2.7)
    elif key.endswith("Moffat1D"):
        curve = fn(amplitude=3, x_0=0.1, gamma=0.2, alpha=2.5)
    else:
        raise AssertionError(key)
    first = data(curve(x))
    curve.parameters = curve.parameters + 1
    return type(curve), first, data(curve(x)), data(curve.parameters)


def measurements(key, fn):
    image = np.arange(30).reshape(5, 6)
    if key.endswith("bitfield_to_boolean_mask"):
        return data(fn(image, ignore_flags=[1, 4])), data(fn(image, good_mask_value=True))
    if key.endswith("extract_array"):
        cut, pos = fn(image, (3, 3), (0, 5), fill_value=-999, return_position=True)
        with pytest.raises(ValueError) as exc:
            fn(image, (3, 3), (0, 5), mode="strict")
        return data(cut), pos, type(exc.value), str(exc.value)
    if key.endswith("overlap_slices"):
        hit = fn(image.shape, (3, 3), (0.1, 4.9))
        with pytest.raises(ValueError) as exc:
            fn(image.shape, (2, 2), (-8, -8))
        return hit, type(exc.value), str(exc.value)
    if key.endswith("NDDataArray"):
        obj = fn(image, unit=u.adu, mask=image % 3 == 0, meta={"id": "visit"})
        cut = obj[1:3, 2:]
        return type(obj), data(cut.data), data(cut.mask), str(cut.unit), dict(cut.meta)
    unit = {"InverseVariance": u.Jy**-2, "VarianceUncertainty": u.Jy**2}.get(
        key.split(".")[-1], u.Jy
    )
    obj = fn(image + 1, unit=unit)
    return type(obj), obj.uncertainty_type, str(obj.unit), data(obj.array), data(obj[1:].array)


def statistics(key, fn):
    values = np.arange(96, dtype=np.float64).reshape(4, -1)
    values[:, 5] = -1000.0
    if key.endswith("calculate_bin_edges"):
        return data(fn(values.ravel(), bins="scott")), data(
            fn(values.ravel(), bins=4, range=(0, 10))
        )
    if key in ("stats.SigmaClip", "stats.sigma_clip"):
        clip = fn(sigma=2.5, maxiters=4) if key.endswith("SigmaClip") else fn
        kwargs = {} if clip is not fn else {"sigma": 2.5, "maxiters": 4}
        result, lo, hi = clip(values, axis=1, return_bounds=True, **kwargs)
        return data(result.data), data(result.mask), data(lo), data(hi), data(values)
    first = data(fn(values, axis=1))
    values[:, 3] = np.nan
    return first, data(fn(values, axis=1, ignore_nan=True)), data(values)


def series(key, fn):
    t = np.arange(128) / 8
    flux = np.sin(t * 2 * np.pi) + 0.01 * t
    if key.endswith("_is_regular"):
        return fn(t), fn(np.delete(t, 35))
    if key.endswith("LombScargle"):
        obj = fn(t, flux, dy=0.1)
        return data(obj.power(np.linspace(0.1, 2, 60), method="chi2")), data(obj.model(t, 1.0))
    if key.endswith("BoxLeastSquares"):
        obj = fn(t, flux, dy=0.1)
        answer = obj.power(np.array([0.8, 1.1, 1.5]), 0.2, method="slow")
        return tuple(
            data(answer[k]) for k in ("period", "power", "depth", "duration", "transit_time")
        )
    times = Time(60000 + t, format="mjd")
    if key.endswith("TimeSeries"):
        obj = fn(time=times, data={"flux": flux * u.Jy})
        obj["flux"][2] = 1 * u.Jy
        return type(obj), obj.colnames, data(obj.time.jd1), data(obj.time.jd2), data(obj["flux"])
    if key.endswith("aggregate_downsample"):
        obj = TimeSeries(time=times, data={"flux": flux * u.Jy})
        out = fn(obj, time_bin_size=12 * u.h, aggregate_func=np.nanmean)
        return (
            type(out),
            out.colnames,
            data(out.time_bin_start.jd1),
            data(out.time_bin_start.jd2),
            data(out.time_bin_size),
            data(out["flux"]),
            data(obj["flux"]),
        )
    raise AssertionError(key)


def example(key, fn):
    family = key.split(".", 1)[0]
    if family == "constants":
        return data(fn(u.km / u.s))
    if family == "cosmology":
        cosmo = fn(H0=70, Om0=0.3, Ode0=0.65)
        z = np.linspace(0, 2, 12)
        return data(cosmo.H(z)), data(cosmo.comoving_distance(z)), cosmo.is_flat
    if family == "convolution":
        if key.endswith("discretize_model"):
            return data(fn(models.Gaussian1D(3, 0, 1), (-5, 6), mode="oversample", factor=5))
        params = {
            "CustomKernel": ([[0.0, 1.0, 0.0], [1.0, 3.0, 1.0], [0.0, 1.0, 0.0]],),
            "Gaussian2DKernel": (1.25,),
            "Ring2DKernel": (1.2, 1.1),
            "Trapezoid1DKernel": (3.0, 0.5),
            "Tophat2DKernel": (2.1,),
        }
        kernel = fn(*params[key.split(".")[-1]])
        first = data(kernel.array)
        kernel.normalize("peak")
        return type(kernel), first, data(kernel.array), kernel.center
    return {
        "units": units,
        "modeling": model,
        "nddata": measurements,
        "stats": statistics,
        "timeseries": series,
    }[family](key, fn)

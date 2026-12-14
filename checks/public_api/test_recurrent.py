"""Additional examples for recurrent names in the ten-release source survey."""

import importlib
import io
import warnings
from pathlib import Path

import numpy as np
import pytest
from astropy import coordinates as coord
from astropy import log
from astropy import units as u
from astropy.io import fits, registry
from astropy.modeling import models
from astropy.table import Table
from astropy.wcs import WCS

import rastropy

from .survey import ranking
from .test_direct import TARGETS

PREVIOUS = set(TARGETS) | {
    "table.Table.read",
    "table.QTable",
    "table.QTable.read",
    "table.Table.from_pandas",
    "time.Time.now",
    "nddata.block_reduce",
    "table.join",
}
NAMES = [x["target"][8:] for x in ranking() if x["count"] >= 2]
EXTRA = [name for name in NAMES if name not in PREVIOUS]
assert len(NAMES) == 85 and len(EXTRA) == 54


def resolve(root, name):
    path = root
    obj = importlib.import_module(root)
    for part in name.split("."):
        path += "." + part
        try:
            obj = getattr(obj, part)
        except AttributeError:
            obj = importlib.import_module(path)
    return obj


def values(x):
    buf = np.asarray(x)
    return (
        type(x),
        buf.dtype,
        buf.shape,
        buf.strides,
        buf.tobytes(),
        str(getattr(x, "unit", None)),
    )


def fails(fn, *args, **kwargs):
    with pytest.raises(Exception) as err:
        fn(*args, **kwargs)
    return type(err.value), str(err.value)


def registry_example(key, fn):
    if key == "io.registry.UnifiedReadWriteMethod":
        getter = Table.__dict__["read"].fget
        desc = fn(getter)
        instance = Table()
        return type(desc), type(desc.__get__(instance, Table)), desc.fget is getter
    action = key.rsplit("_", 1)[-1]
    undo = getattr(registry, "unregister_" + action)

    def service(*a, **kw):
        return Table({"id": [12]}) if action == "reader" else True

    spec = ("rastropy-demo-244", Table)
    fn(*spec, service)
    try:
        if action == "identifier":
            active = registry.identify_format("read", Table, __file__, None, (__file__,), {})
            matched = spec[0] in active
        else:
            matched = getattr(registry, "get_" + action)(*spec) is service
        assert matched
        return matched, fails(fn, *spec, service)
    finally:
        undo(*spec)


def io_example(key, fn, pixels):
    if key.startswith("io.registry."):
        return registry_example(key, fn)
    if key == "io.ascii.read":
        result = fn(["id,f", "9,5.3", "2,1.2"], format="csv")
        return result.colnames, values(result["id"]), values(result["f"])
    if key == "io.fits.Header":
        h = fn([("OBJECT", "NGC 2237"), ("GAIN", 1.25)])
        h["EXPTIME"] = 90.0
        del h["GAIN"]
        return h.tostring(), fails(h.__getitem__, "GAIN")
    if key == "io.fits.Card":
        card = fn("OBS-ID", 301, "visit")
        before = card.image
        card.value = 302
        return before, card.image
    if key == "io.fits.connect.is_fits":
        return fn("read", "image.fits.gz", None), fn("read", "list.csv", None)
    data = io.BytesIO()
    if key in ("io.fits.getdata", "io.fits.getheader"):
        fits.PrimaryHDU(pixels).writeto(data)
        data.seek(0)
        obj = fn(data, 0)
        return (
            (obj.tostring() if isinstance(obj, fits.Header) else values(obj)),
            data.tell(),
            data.closed,
        )
    if key == "io.fits.ImageHDU":
        out = fn(data=pixels, name="SCI")
    elif key == "io.fits.BinTableHDU":
        out = fn(Table({"id": [2, 3], "x": [1.0, 0.0]}))
    elif key == "io.fits.BinTableHDU.from_columns":
        out = fn([fits.Column(name="FLUX", array=pixels.ravel(), format="D")])
    else:
        raise AssertionError(key)
    out.writeto(data)
    return out.name, out.header.tostring(), data.getvalue()


def utility(key, fn, directory):
    if key == "utils.data.download_file":
        file = directory / "sky.txt"
        file.write_bytes(b"J2000")
        path = Path(fn(file.as_uri(), cache=False, show_progress=False))
        try:
            return path.read_bytes()
        finally:
            if path != file:
                path.unlink()
    if key == "utils.data.get_pkg_data_filename":
        file = Path(fn("data/local.dat", package="astropy.utils.tests"))
        return file.name, file.read_bytes()
    if key.endswith("minversion"):
        return fn("numpy", "1.0"), fn("numpy", "999.0")
    if key.endswith("deprecated_renamed_argument"):

        @fn("old", "new", "1.0")
        def alias(new):
            return new

        return alias(old=4), fails(alias, old=4, new=5)
    if key.endswith("deprecated"):

        @fn("1.0")
        def example(x):
            return x * 2

        return example(6), example.__name__
    raise AssertionError(key)


def astro(key, fn, pixels):
    if key == "coordinates.ICRS":
        obj = fn(ra=-4 * u.deg, dec=-87 * u.deg)
        return values(obj.ra), values(obj.dec)
    if key in ("coordinates.EarthLocation", "coordinates.EarthLocation.from_geodetic"):
        obj = fn(12 * u.deg, 52 * u.deg, 105 * u.m)
        return tuple(values(a) for a in obj.geocentric)
    if key == "coordinates.Galactic":
        gal = fn(l=390 * u.deg, b=-32 * u.deg)
        return values(gal.l), values(gal.b)
    if key == "coordinates.SpectralCoord":
        spec = fn([486, 656] * u.nm)
        return values(spec), values(spec.to(u.Hz))
    if key == "coordinates.SkyOffsetFrame":
        center = coord.SkyCoord(359, 67, unit="deg")
        obj = fn(origin=center)
        out = coord.SkyCoord(1, 67, unit="deg").transform_to(obj)
        return values(out.lon), values(out.lat)
    if key.endswith("matrix_transpose"):
        return values(fn(pixels.reshape(2, 3, 4)))
    if key.endswith("rotation_matrix"):
        return values(fn(90 * u.deg, axis="z")), fails(fn, 1, axis="q")
    if key.endswith("lookup_name"):
        return fn("icrs"), fn("no_such_frame")
    if key.endswith("graph.transform"):

        class Source(coord.BaseCoordinateFrame):
            pass

        class Dest(coord.BaseCoordinateFrame):
            pass

        graph = coord.frame_transform_graph

        @fn(coord.FunctionTransform, Source, Dest)
        def convert(x, y):
            return y.realize_frame(x.data)

        try:
            transformed = graph.get_transform(Source, Dest)(
                Source(coord.CartesianRepresentation([1.0, 2.0, 3.0] * u.m)), Dest()
            )
            good = isinstance(transformed, Dest)
            assert good
        finally:
            graph.remove_transform(Source, Dest, None)
        return good, graph.get_transform(Source, Dest) is None
    raise AssertionError(key)


def exercise(key, fn, directory):
    pixels = np.arange(24, dtype=float).reshape(4, 6)
    if key.startswith("io."):
        return io_example(key, fn, pixels)
    if key.startswith("utils."):
        return utility(key, fn, directory)
    if key.startswith("coordinates."):
        return astro(key, fn, pixels)
    if key in ("log.info", "log.warning"):
        with log.log_to_list() as records:
            fn("observed %d frames", 6)
        return [(r.getMessage(), r.levelno, r.origin) for r in records]
    if key == "units.def_unit":
        unit = fn("example244", represents=1.2 * u.m)
        return str(unit), unit.to(u.cm)
    if key == "units.add_enabled_units":
        unit = u.def_unit("sky244", represents=3 * u.s)
        with fn([unit]):
            assert u.Unit("sky244") == unit
        return fails(u.Unit, "sky244")
    if key == "units.UnitConversionError":
        e = fn("invalid")
        return type(e), e.args
    if key == "units.deg.to_string":
        return fn(), fn("latex"), fails(fn, "unsupported")
    if key == "units.Quantity.__new__":
        q = fn(u.Quantity, pixels, unit="Jy", copy=False)
        q[0, 2] = 8 * u.mJy
        return values(q), np.shares_memory(q, pixels), values(pixels)
    if key == "units.equivalencies.spectral":
        return values((520 * u.nm).to(u.eV, equivalencies=fn()))
    if key == "time.TimeDelta":
        dt = fn([1, -1, 86400], format="sec")
        return values(dt.jd1), values(dt.jd2), values(dt.sec)
    if key in ("table.vstack", "table.hstack"):
        a = Table({"id": [1, 3], "x": [4.0, 0.0]})
        b = Table({"id": [2, 7], "x": [-1.0, 3.0]})
        out = fn([a, b], join_type="exact")
        return out.colnames, [values(x) for x in out.itercols()], values(a["id"]), fails(fn, [])
    if key in ("table.Column", "table.MaskedColumn"):
        col = fn([1.0, 2.0, 3.0], name="x", unit="m")
        if key.endswith("MaskedColumn"):
            col.mask[1] = True
            return values(col), values(col.mask), values(col.filled(-1))
        col.convert_unit_to(u.cm)
        return col.name, values(col)
    if key == "nddata.Cutout2D":
        out = fn(pixels, (0, 1), (4, 4), mode="partial", fill_value=-1)
        return values(out.data), out.slices_original, out.slices_cutout
    if key == "nddata.StdDevUncertainty":
        v = fn(pixels, unit="Jy", copy=False)
        return values(v.array), str(v.unit), np.shares_memory(v.array, pixels)
    if key == "wcs.utils.pixel_to_pixel":
        a, b = WCS(naxis=2), WCS(naxis=2)
        b.wcs.crpix = [2.0, 3.0]
        return tuple(values(x) for x in fn(a, b, pixels, pixels + 3))
    if key == "convolution.Gaussian1DKernel":
        return values(fn(1.1, x_size=7).array)
    if key == "modeling.Parameter":
        p = fn(name="center", default=1.0, bounds=(-1.0, 2.0))
        return p.name, p.default, p.bounds
    if key == "modeling.fitting.TRFLSQFitter":
        x = np.linspace(-1.0, 2.0, 12)
        fit = fn()(models.Linear1D(), x, 4 * x + 3)
        return values(fit.parameters)
    if key == "modeling.models.Gaussian1D":
        return values(fn(1, 0, 2)(pixels))
    if key == "modeling.models.Identity":
        return tuple(values(a) for a in fn(2)(pixels, pixels + 2))
    if key == "visualization.PercentileInterval":
        return fn(90.0).get_limits(pixels)
    if key in ("visualization.ImageNormalize", "visualization.LinearStretch"):
        obj = fn()
        y = obj(pixels)
        return values(y), values(obj.inverse(y))
    raise AssertionError(key)


@pytest.mark.parametrize("name", EXTRA)
@pytest.mark.parametrize("backend", ["auto", "astropy"])
def test_remaining_cases(name, backend, tmp_path):
    def observe(root):
        fn = resolve(root, name)
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            result = exercise(name, fn, tmp_path)
            return result, [(w.category, str(w.message)) for w in seen]

    stock = observe("astropy")
    with rastropy.use_backend(backend):
        assert observe("rastropy") == stock

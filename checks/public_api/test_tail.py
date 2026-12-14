"""All names tied at the 90 percent site cutoff, after the 85 recurrent names."""

import importlib
import warnings

import numpy as np
import pytest
from astropy import coordinates as coord
from astropy import units as u
from astropy.time import Time
from astropy.wcs import WCS

import rastropy

from .survey import ranking

RANK = ranking()
NAMES = [x["target"][8:] for x in RANK if x["count"] == 1 and x["sites"] >= 7]
assert len(NAMES) == 22


def resolve(root, name):
    value = importlib.import_module(root)
    for part in name.split("."):
        root += "." + part
        try:
            value = getattr(value, part)
        except AttributeError:
            value = importlib.import_module(root)
    return value


def data(a):
    v = np.asarray(a)
    return type(a), v.shape, v.dtype, v.strides, v.tobytes(), str(getattr(a, "unit", None))


def exercise(key, fn):
    x = np.arange(4.0)
    if key.endswith("graph.transform"):

        class A(coord.BaseCoordinateFrame):
            pass

        class B(coord.BaseCoordinateFrame):
            pass

        graph = coord.frame_transform_graph

        def transform(a, b):
            return b.realize_frame(a.data)

        try:
            wrapped = fn(coord.FunctionTransform, A, B)(transform)
            edge = graph.get_transform(A, B)
            return wrapped is transform, len(edge.transforms), edge.transforms[0].func is transform
        finally:
            graph.remove_transform(A, B, None)
            assert graph.get_transform(A, B) is None
    if key.endswith("graph._add_merged_transform"):
        # The bound private method must reject an already direct edge.
        graph = coord.frame_transform_graph
        before = graph.get_transform(coord.ICRS, coord.FK5)
        assert len(before.transforms) == 1
        with pytest.raises(ValueError) as err:
            fn(coord.ICRS, coord.FK5)
        assert graph.get_transform(coord.ICRS, coord.FK5) is before
        return type(err.value), str(err.value)
    if key == "coordinates.ConvertError":
        err = fn("unknown frame")
        return type(err), err.args, str(err)
    if key == "constants.Constant":
        name = "catalog test constant"
        assert name not in fn._registry
        try:
            c = fn("q245", name, 1.5, "m", 0.2, "example")
            assert fn._registry[name][None] is c
            return type(c), c.name, c.abbrev, data(c), c.uncertainty, c.reference
        finally:
            fn._registry.pop(name, None)
    if key == "visualization.quantity_support":
        import matplotlib.units as mu

        before = mu.registry.get(u.Quantity)
        with fn() as handler:
            assert mu.registry.get(u.Quantity) is handler
            result = data(handler.convert(x * u.km, u.m, None))
        assert mu.registry.get(u.Quantity) is before
        return result
    if key.endswith("RepresentationMapping"):
        item = fn("lon", "ra", u.deg)
        return type(item), tuple(item)
    if key.endswith("CartesianRepresentation"):
        a = fn(x, x + 1, x + 2, unit=u.pc)
        return type(a), data(a.xyz), data(a.norm())
    if key == "coordinates.StokesSymbol":
        a = fn("Q", "linear")
        return type(a), a.symbol, a.description
    if key == "log.debug":
        return fn("sorted %d visits", len(x))
    if key == "coordinates.HCRS":
        a = fn(20 * u.deg, -15 * u.deg, distance=4 * u.pc, obstime="J2010")
        return type(a), data(a.cartesian.xyz), a.obstime.jd
    if key.endswith("ImageNormalize") or key == "visualization.PowerStretch":
        model = fn(vmin=1, vmax=3) if key.endswith("ImageNormalize") else fn(2.0)
        y = model(x / 3)
        return data(y), data(model.inverse(y))
    if key == "coordinates.get_body_barycentric":
        return data(fn("earth", Time("J2012"), ephemeris="builtin").xyz)
    if key == "nddata.InverseVariance":
        v = fn(x + 1, unit=u.Jy**-2)
        return type(v), data(v.array), str(v.unit), v.uncertainty_type
    if key == "coordinates.get_sun":
        return data(fn(Time([2451545, 2451546], format="jd", scale="tt")).cartesian.xyz)
    if key == "units.spectral_density":
        return data((x * u.Jy).to(u.erg / u.s / u.cm**2 / u.AA, equivalencies=fn(5500 * u.AA)))
    if key == "coordinates.angular_separation":
        return data(fn(x * u.deg, 0 * u.deg, 1 * u.deg, x * u.deg))
    if key == "nddata.CCDData":
        c = fn(x.reshape(2, 2), mask=(x == 0).reshape(2, 2), unit=u.adu)
        return type(c), data(c.data), data(c.mask), str(c.unit)
    if key == "table.TableAttribute":
        from astropy.table import Table

        class Catalog(Table):
            band = fn(default="g")

        cat = Catalog(dict(x=x))
        default = cat.band
        cat.band = "r"
        return default, cat[:2].band, dict(cat.meta)
    if key == "time.Time.strptime":
        t = fn("2016-12-31 23:59:60", "%Y-%m-%d %H:%M:%S", scale="utc")
        return t.isot, t.scale, data(t.jd1), data(t.jd2)
    if key == "units.allclose":
        return fn(x * u.m, x * 100 * u.cm), fn(x * u.m, (x + 0.1) * u.m)
    if key.endswith("HighLevelWCSWrapper"):
        base = WCS(naxis=2)
        base.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        w = fn(base)
        return type(w), w.low_level_wcs is base, data(w.pixel_to_world(x, x).ra)
    raise AssertionError(key)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("backend", ["auto", "astropy"])
def test_tail(name, backend):
    def observe(root):
        fn = resolve(root, name)
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            result = exercise(name, fn)
        return result, [(w.category, str(w.message)) for w in seen]

    expected = observe("astropy")
    with rastropy.use_backend(backend):
        assert observe("rastropy") == expected

"""Enable exactly one requested call pattern and check restoration of upstream bindings."""

from contextlib import ExitStack, contextmanager

from astropy import units as u
from astropy.coordinates import SkyCoord, baseframe
from astropy.io import fits
from astropy.io.fits import connect, convenience, fitsrec, header
from astropy.io.fits.hdu import base
from astropy.table import Table
from astropy.units.format import FITS, Generic
from astropy.wcs import WCS

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development378.tasks import CASES


def bindings():
    by_scope = {
        "open": (vars(base._BaseHDU)["_readfrom_internal"], header._DelayedHeader.__get__),
        "read": (connect.read_table_fits, connect.table_to_hdu),
        "getdata": (fits.getdata, convenience.getdata),
        "table": (
            Table._init_from_ndarray,
            fitsrec.decode_ascii,
            fitsrec._ascii_encode,
            fitsrec.FITS_rec._convert_ascii,
        ),
        "header": (fits.getheader, convenience.getheader),
        "sky": (
            SkyCoord.__init__,
            vars(SkyCoord).get("__array_function__"),
            baseframe.angular_separation,
        ),
        "getval": (fits.getval, convenience.getval),
        "wcs": (WCS.__init__,),
        "info": (fits.info, convenience.info),
        "scalar": tuple(
            vars(u.Quantity).get(f) for f in ("__new__", "__iter__", "__array_function__")
        ),
        "unit": tuple(
            vars(cls).get(k)
            for cls in (Generic, FITS)
            for k in ("_do_parse", "_did_you_mean_units")
        ),
    }
    return {(k, i): f for k, row in by_scope.items() for i, f in enumerate(row)}


def changed(before):
    current = bindings()
    require(before.keys() == current.keys(), "scope count")
    return {k for k in before if before[k] is not current[k]}


def restored(original):
    require(not changed(original), "binding restoration")


@contextmanager
def scope(api, tier):
    fn = getattr(api, "accelerate_" + CASES[tier].scope)
    with ExitStack() as stack:
        stack.enter_context(fn(**({"unsigned": True} if tier == "getdata" else {})))
        if tier == "table":
            stack.enter_context(api.accelerate_fits_text())
        yield


def check(api, tier, original):
    label = "scalar" if tier == "collect" else tier
    want = {key for key in original if key[0] == label}
    require(bool(want), "scope selection")
    restored(original)
    with scope(api, tier):
        require(changed(original) == want, (tier, "active bindings", changed(original) ^ want))
    restored(original)

"""Direct solar coordinates at exact repeated instants."""

import threading
from functools import wraps

import erfa
import numpy as np
from astropy import coordinates as coord
from astropy.coordinates import funcs
from astropy.time import Time, formats

from rastropy import _observing as epochs
from rastropy._config import record_dispatch

_SUN = funcs.get_sun
_JD = formats.TimeJD
_CALLBACKS = tuple(
    (module, name, getattr(module, name))
    for module, names in (
        (funcs, "get_sun get_jd12 erfa GCRS CartesianRepresentation SkyCoord c np"),
        (coord, "get_sun SkyCoord GCRS"),
        (erfa, "ab"),
        (erfa.ufunc, "epv00 ab"),
        (np, "sqrt sum"),
        (Time, "jd1 jd2 __getattr__"),
    )
    for name in names.split()
)


@wraps(coord.get_body, assigned=("__doc__",))
def get_body(body, time, location=None, ephemeris=None):
    from rastropy._bodies import direct

    return direct(body, time, location, ephemeris)


def get_sun(time):
    """Compute geocentric solar coordinates, sharing identical TDB date pairs."""
    from rastropy.time import Time as LocalTime

    if (
        (type(time) is Time or type(time) is LocalTime)
        and threading.current_thread() is threading.main_thread()
        and time.scale in ("utc", "tt", "tai", "tdb")
        and 1 <= time.ndim <= 3
        and 64 <= time.size <= 4194304
        and not time.masked
        and epochs._ready()
        and epochs._standard("epv00", epochs._ORIGINAL["epv00"])
        and erfa.epv00 is epochs._ORIGINAL["epv00"]
        and formats.TimeJD is _JD
        and all(getattr(m, k, None) is f for m, k, f in _CALLBACKS)
    ):
        # The real scale access must occur on the original object first.
        # Custom per-row TDB corrections can separate equal UTC dates.
        tdb = time if time.scale == "tdb" else time.tdb
        if type(tdb) is Time or type(tdb) is LocalTime:
            a, b = tdb.jd1, tdb.jd2
            if epochs._array(a) and epochs._array(b) and a.shape == b.shape == time.shape:
                plan = epochs._INDEX(a.ravel(), b.ravel(), epochs._EMPTY, epochs._EMPTY)
                if plan is not None:
                    first, labels = plan
                    if first.size <= a.size // 2:
                        # Carry the exact words, avoiding normalization through
                        # a single float. No connection to the original caches.
                        sample = object.__new__(Time)
                        sample._format = "jd"
                        sample._location = None
                        sample._time = _JD(
                            a.ravel()[first], b.ravel()[first], "tdb", 3, "*", "*", from_jd=True
                        )
                        rep = _SUN(sample).data[labels.reshape(a.shape)]
                        out = coord.SkyCoord(rep, frame=coord.GCRS(obstime=time))
                        record_dispatch("coordinates.get_sun", "rust", "distinct TDB dates")
                        return out
    return _SUN(time)

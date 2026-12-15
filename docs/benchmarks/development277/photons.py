"""One-minute UTC windows wholly contained in a Fermi LAT good-time interval."""

import hashlib
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.io import fits
from astropy.time import Time

from docs.benchmarks.development275.schedule import require

SIZES = {"medium": 100_000, "large": 1_000_000, "super": 3_776_789}
BLOCK = 65536


def digest(a):
    return hashlib.sha256(memoryview(a).cast("B")).hexdigest()


def windows(file: Path, n):
    """Read and construct the full three-column timestamp product."""
    with fits.open(file, memmap=True) as hdus:
        h = hdus["EVENTS"].header
        require(h["TIMESYS"] == "TT" and h["TIMEUNIT"] == "s" and h["TIMEZERO"] == 0, "clock")
        origin = Time(h["MJDREFI"], h["MJDREFF"], format="mjd", scale="tt").utc
        met = np.array(hdus["EVENTS"].data["TIME"][:n], copy=True, order="C")
        start, stop = (hdus["GTI"].data[k].copy() for k in ("START", "STOP"))
    lo = origin + u.Quantity(start, u.s, copy=False)
    hi = origin + u.Quantity(stop, u.s, copy=False)
    offsets = np.array([-30.0, 0.0, 30.0]) * u.s
    jd1, jd2 = (np.empty((n, 3)) for _ in range(2))
    accepted = np.empty(n, dtype=bool)
    for i in range(0, n, BLOCK):
        sl = slice(i, i + BLOCK)
        times = origin + u.Quantity(met[sl], u.s, copy=False)
        grid = times[:, None] + offsets
        indices = np.searchsorted(start, met[sl], side="right") - 1
        accepted[sl] = (indices >= 0) & (grid[:, 0] >= lo[indices]) & (grid[:, 2] <= hi[indices])
        jd1[sl], jd2[sl] = grid.jd1, grid.jd2
        require(type(grid) is Time and grid.format == "mjd" and grid.scale == "utc", "UTC grid")
    return met, start, stop, jd1, jd2, accepted


def check(n, result):
    """Build the reference window mask without UTC, ERFA or the index search."""
    met, start, stop, jd1, jd2, accepted = result
    require(len(met) == n and met.dtype.str == ">f8" and np.isfinite(met).all(), "photon input")
    require(len(start) == len(stop) == 107 and (start < stop).all(), "intervals")
    require((stop[:-1] < start[1:]).all(), "overlapping intervals")
    require((met[:-1] <= met[1:]).all(), "event ordering")
    # Each interval selects a contiguous slice of the ordered photon list.
    # Equality at either edge is included. Binary64 integer translations
    # of these MET endpoints are exact since they stay in the same binade.
    require(2**28 < start.min() - 30 < stop.max() + 30 < 2**29, "MET exponent")
    expected = np.zeros(n, dtype=bool)
    left = np.searchsorted(met, start + 30.0, side="left")
    right = np.searchsorted(met, stop - 30.0, side="right")
    for x, y in zip(left, right, strict=True):
        expected[x:y] = True
    require(np.array_equal(accepted, expected), "independent MET mask")
    require(0 < accepted.sum() < n, "acceptance")
    require(np.isfinite(jd1).all() and np.isfinite(jd2).all(), "nonfinite output")
    require((np.abs(jd2) <= 0.5).all(), "second Julian part")
    return dict(
        n=n,
        accepted=int(accepted.sum()),
        arrays=[
            [a.dtype.str, list(a.shape), list(a.strides), a.flags.num, digest(a)] for a in result
        ],
    )

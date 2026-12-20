"""Trace the two inputs to hypot in a stock Astropy angular separation."""

import ctypes
import os
import platform
import sys
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import Angle, SkyCoord
from numpy._core import _multiarray_umath

from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development361.reference import values
from docs.benchmarks.development361.study import FILE, SHA, SIZES
from examples.ztf_angle_lists import positions, read_columns


def measure(path):
    require(sha(path) == SHA, "archive")
    require("rastropy" not in sys.modules, "stock only")
    _, ra, dec = read_columns(path, SIZES["super"], array=True)
    c = SkyCoord(17.0, -28.0, unit="deg", frame="icrs")
    coords = positions(ra, dec)
    a, b, x, y = coords.frame._prepare_unit_sphere_coords(c, "warn")
    s, t = np.sin(x - a), np.cos(x - a)
    p, q = np.sin(b), np.cos(b)
    r, h = np.sin(y), np.cos(y)
    left = h * s
    right = q * r - p * h * t
    num = np.hypot(left, right)
    den = p * r + q * h * t
    result = Angle(np.arctan2(num, den), unit=u.deg)
    require(values(result) == values(coords.separation(c)), "reference replay")

    lib = ctypes.CDLL("libm.so.6")
    lib.hypot.argtypes = ctypes.c_double, ctypes.c_double
    lib.hypot.restype = ctypes.c_double
    system = np.fromiter(
        map(lib.hypot, np.asarray(left), np.asarray(right)), dtype=float, count=len(result)
    )
    names = dict(
        sin_lon=s,
        cos_lon=t,
        sin_lat=p,
        cos_lat=q,
        sin_center=np.atleast_1d(r),
        cos_center=np.atleast_1d(h),
        left=left,
        right=right,
        numpy=num,
        system=system,
        denominator=den,
        degrees=result,
    )
    libraries = {
        line.split()[-1]
        for line in Path("/proc/self/maps").read_text().splitlines()
        if line.endswith("/libm.so.6")
    }
    require(len(libraries) == 1, "expected one math library")
    library = Path(libraries.pop())
    return dict(
        host=host(),
        revision=sha(Path(__file__)),
        job=os.getenv("GITHUB_RUN_ID"),
        system=dict(version=platform.libc_ver(), file=str(library), fingerprint=sha(library)),
        numpy=dict(version=np.__version__, fingerprint=sha(Path(_multiarray_umath.__file__))),
        data=SHA,
        fingerprints={k: values(v) for k, v in names.items()},
        different=int(np.count_nonzero(system != np.asarray(num))),
        maxima=float(np.max(np.abs(system - np.asarray(num)))),
    )


if __name__ == "__main__":
    print(canonical(measure(Path(sys.argv[1]) / FILE)).decode())

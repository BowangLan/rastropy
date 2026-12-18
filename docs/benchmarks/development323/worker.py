"""One independent target-list conversion, including a nested constructor timer."""

import gc
import hashlib
import json
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.coordinates import Angle, SkyCoord

from docs.benchmarks.development275.schedule import require, sha

HERE = Path(__file__).resolve().parent
INPUT = "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30"
TIERS = {"medium": (8192, 4), "large": (65536, 3), "super": (262144, 2)}
ARMS = ("stock", "control", "current", "numeric")
EVENT = "coordinates.SkyCoord.__init__|rust|ICRS decimal degrees"


def clock():
    return time.perf_counter_ns(), time.process_time_ns()


def stamp(angle):
    a = np.asarray(angle)
    require(a.ndim == 1 and a.dtype == np.float64 and np.isfinite(a).all(), "angle")
    return dict(
        cls=type(angle).__name__,
        unit=str(angle.unit),
        dtype=a.dtype.str,
        n=len(a),
        digest=hashlib.sha256(a.tobytes()).hexdigest(),
    )


def visit(path, tier, arm, output, warm):
    rt = binary = None
    if arm == "current":
        import rastropy as rt
        from rastropy import _native

        binary = sha(Path(_native.__file__))
    else:
        require("rastropy" not in sys.modules, "stock import")
    bindings = SkyCoord.__init__, Angle.__new__
    n = 899259 if tier == "full" else TIERS[tier][0]
    # Each interpreter primes its own lexer, transform path and scope before
    # starting clocks. No measured target is in this tiny warm-up.
    with rt.accelerate_angle_parsing() if rt else nullcontext():
        probe = SkyCoord(["12.0 -15.0"] * 256, unit="deg")
    require(len(probe.galactic) == 256, "warm-up")
    trace = rt.capture_dispatch() if rt and warm else nullcontext()
    gc.collect()
    with warnings.catch_warnings(record=True) as warnings_log, trace as calls:
        warnings.simplefilter("always")
        start = clock()
        if arm == "numeric":
            ra, dec = np.loadtxt(path, unpack=True)
        else:
            lines = path.read_text(encoding="ascii").splitlines()
        with rt.accelerate_angle_parsing() if rt else nullcontext() as scope:
            ready = clock()
            icrs = (
                SkyCoord(ra, dec, unit="deg") if arm == "numeric" else SkyCoord(lines, unit="deg")
            )
            constructed = clock()
        gal = icrs.galactic
        np.savetxt(output, np.column_stack((gal.l.deg, gal.b.deg)), fmt="%.8f")
        end = clock()
    require(not warnings_log and (SkyCoord.__init__, Angle.__new__) == bindings, "warnings or leak")
    if rt:
        require(
            scope.restored
            and scope.counts["coordinate_batches"] == 1
            and scope.counts["coordinate_rows"] == n,
            "decimal route",
        )
    else:
        require("rastropy" not in sys.modules, "stock contamination")
    require(type(icrs) is SkyCoord and icrs.shape == (n,) and icrs.frame.name == "icrs", "ICRS")
    require(
        type(gal) is SkyCoord and gal.shape == (n,) and gal.frame.name == "galactic", "Galactic"
    )
    return dict(
        arm=arm,
        binary=binary,
        versions=dict(astropy=astropy.__version__, numpy=np.__version__),
        calls={"|".join(k): v for k, v in (calls or {}).items()},
        observed=dict(
            ra=stamp(icrs.ra), dec=stamp(icrs.dec), l=stamp(gal.l), b=stamp(gal.b), file=sha(output)
        ),
        ns={
            key: [b - a for a, b in zip(t0, t1, strict=True)]
            for key, t0, t1 in (("constructor", ready, constructed), ("total", start, end))
        },
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    print(
        json.dumps(
            visit(
                Path(sys.argv[1]),
                sys.argv[2],
                sys.argv[3],
                Path(sys.argv[4]),
                sys.argv[5] == "warm",
            )
        )
    )

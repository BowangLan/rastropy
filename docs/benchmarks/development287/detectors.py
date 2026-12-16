"""Untimed full-frame rank filters on all published Hale LFC inputs."""

import hashlib
import json
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import ccdproc
import numpy as np
import scipy
from astropy import units as u
from astropy.io import fits
from astropy.nddata import CCDData

from benchmarks.lfc_fits import PINS
from docs.benchmarks.development236.inputs import OUT
from docs.benchmarks.development275.schedule import require, sha


def observe(a):
    v = a.data
    return dict(
        shape=list(v.shape),
        dtype=v.dtype.str,
        strides=list(v.strides),
        flags=v.flags.num,
        pixels=hashlib.sha256(memoryview(v)).hexdigest(),
        unit=str(a.unit),
        metadata=[list(t) for t in a.meta.items()],
    )


def measure(path, context):
    require(sha(path) == PINS[path.name], "file digest")
    raw, header = fits.getdata(path, header=True)
    require(raw.shape == (4128, 2080) and raw.dtype == np.dtype("u2"), "detector geometry")
    raw.flags.writeable = False
    frame = CCDData(raw, unit=u.adu, meta={k: header[k] for k in ("IMAGETYP", "OBJECT", "GAIN")})
    before = observe(frame)
    original = ccdproc.median_filter
    with warnings.catch_warnings(record=True) as seen, context as scope:
        warnings.simplefilter("always")
        result = ccdproc.median_filter(frame, size=11)
    require(ccdproc.median_filter is original and observe(frame) == before, "input changed")
    require(
        type(result) is CCDData and result.mask is result.uncertainty is result.wcs is None,
        "unexpected CCD state",
    )
    require(
        type(result.data) is np.ndarray
        and result.data.flags.owndata
        and result.data.flags.writeable
        and not np.shares_memory(result.data, raw)
        and result.meta is not frame.meta,
        "ownership",
    )
    record = dict(
        file=PINS[path.name],
        source=before,
        result=observe(result),
        warnings=[[w.category.__name__, str(w.message)] for w in seen],
    )
    if scope is not None:
        require(scope.restored and scope.spatial_medians == 1, "median route")
        record["route"] = dict(
            medians=scope.spatial_medians,
            palette=scope.palette_medians,
            resolved=scope.resolved_windows,
        )
    return record


def run(arm, out):
    require(arm in ("stock", "scoped") and not out.exists(), "choose new output")
    ctx = nullcontext
    if arm == "scoped":
        import rastropy
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "release build")
        ctx = rastropy.accelerate_ccdproc
    data = dict(
        versions={p.__name__: p.__version__ for p in (astropy, ccdproc, np, scipy)}, records={}
    )
    for name in sorted(PINS):
        row = measure(OUT / name, ctx())
        data["records"][name] = row
        print(name, row["source"]["metadata"][0][1], row.get("route"), flush=True)
    require(arm != "stock" or "rastropy" not in sys.modules, "stock import")
    with out.open("x") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]))

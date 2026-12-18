"""Execute the complete SunPy example, then round-trip solar coordinates."""

import ast
import gc
import json
import os
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import CartesianRepresentation as C
from astropy.coordinates import SphericalRepresentation as S

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development279 import worker as w
from docs.benchmarks.development310.worker import GRIDS, digest, prepare


def positions(folder, grids, tier, arm, gate):
    packed = np.load(folder / (tier + ".npy"), mmap_mode="r")
    points = C(u.Quantity(packed, u.m, copy=False), xyz_axis=-1, copy=False)
    matrix = w._transformations._matrix_hcc_to_hpc()
    expected = grids[tier]
    require(digest(packed) == expected["sha256"], "grid changed")
    require(np.shares_memory(packed, points.x), "input copy")
    bindings = C.transform, C.norm, S.from_cartesian, S.to_cartesian
    scope, trace = nullcontext, nullcontext({})
    if arm in ("previous", "current"):
        import rastropy as rt

        scope = rt.accelerate_geometry
        if gate:
            trace = rt.capture_dispatch()

    def clock():
        return time.perf_counter_ns(), time.process_time_ns()

    gc.collect()
    with warnings.catch_warnings(record=True) as seen, trace as calls:
        warnings.simplefilter("always")
        start = clock()
        with scope():
            a = clock()
            rotated = points.transform(matrix)
            b = clock()
            distance = rotated.norm()
            c = clock()
            sky = S.from_cartesian(rotated)
            d = clock()
            result = sky.to_cartesian()
            e = clock()
        finish = clock()
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    require(not seen, "unexpected coordinate warning")
    require(bindings == (C.transform, C.norm, S.from_cartesian, S.to_cartesian), "bindings")
    require(type(sky) is S and not sky.differentials and sky.shape == points.shape, "sky")
    require(type(distance) is u.Quantity and distance.unit is u.m, "distance")
    for vector in (rotated, result):
        require(
            type(vector) is C
            and vector._xyz_axis == -1
            and not vector.differentials
            and vector._xyz.flags.c_contiguous
            and vector._xyz.flags.writeable
            and vector._xyz.shape == packed.shape
            and vector._xyz.unit is u.m,
            "Cartesian cache",
        )
    require(sky.distance.unit is u.m and sky.lon.unit is u.rad and sky.lat.unit is u.rad, "units")
    require(int(np.isfinite(distance).sum()) == expected["visible"], "visibility changed")
    require(digest(distance) == digest(sky.distance), "independent distance calculations")
    require(digest(packed) == expected["sha256"], "input modified")
    stages = {}
    for suffix, before, after, outputs in (
        ("rotate", a, b, (rotated._xyz,)),
        ("norm", b, c, (distance,)),
        ("polar", c, d, (sky.lon, sky.lat, sky.distance)),
        ("xyz", d, e, (result._xyz,)),
    ):
        for q in outputs:
            require(q.dtype == packed.dtype and not np.shares_memory(packed, q), "storage")
        stages[tier + "_" + suffix] = dict(
            wall_ns=after[0] - before[0],
            cpu_ns=after[1] - before[1],
            peak_kib=peak,
            arrays=[digest(np.ascontiguousarray(q)) for q in outputs],
            calls=[],
        )
    stages[tier] = dict(
        wall_ns=finish[0] - start[0],
        cpu_ns=finish[1] - start[1],
        peak_kib=peak,
        arrays=[h for row in stages.values() for h in row["arrays"]],
        calls=[[*key, count] for key, count in sorted(calls.items())],
    )
    print(arm, tier, round(stages[tier]["wall_ns"] / 1e9, 4), stages[tier]["calls"], flush=True)
    return stages


def run(folder, target, arm, gate):
    source = folder / "inputs/example.py"
    require(sha(source) == w.SOURCE and sha(w.SAMPLE) == w.FITS, "input hash")
    units = [
        compile(ast.Module([node], []), "<sunpy-gallery>", "exec")
        for node in ast.parse(source.read_bytes()).body
    ]
    require(len(units) == 28, "gallery statements")
    native = wrapper = None
    mode = arm
    if arm in ("previous", "current"):
        import rastropy
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "build profile")
        native = sha(Path(_native.__file__))
        wrapper = sha(Path(rastropy.__file__).with_name("_geometry.py"))
        mode = "serial"
    binding = C._combine_operation
    series = dict(gallery=w.execute("gallery", mode, gate, units, None))
    require(C._combine_operation is binding, "unrestored arithmetic")
    require(sha(source) == w.SOURCE and sha(w.SAMPLE) == w.FITS, "changed observation")
    grids = json.loads((folder / "grids.json").read_bytes())
    for tier in GRIDS:
        series.update(positions(folder, grids, tier, arm, gate))
    require(native is not None or "rastropy" not in sys.modules, "stock imported Rastropy")
    versions = {
        m.__name__: m.__version__
        for m in (w.astropy, w.sunpy, w.erfa, w.matplotlib, w.np, w.scipy, w.reproject)
    }
    entry = dict(
        arm=arm,
        cpus=sorted(os.sched_getaffinity(0)),
        native=native,
        wrapper=wrapper,
        versions=versions,
        gate=gate,
        series=series,
    )
    with target.open("x") as f:
        json.dump(entry, f, sort_keys=True, allow_nan=False)
    print(arm, "gallery (s)", round(series["gallery"]["wall_ns"] / 1e9, 4), flush=True)


if __name__ == "__main__":
    require(__debug__ and "rastropy" not in sys.modules, "worker state")
    w.iers.conf.auto_download = False
    w.data.conf.allow_internet = False
    require(w.matplotlib.get_backend().lower() == "agg", "renderer")
    folder = Path(sys.argv[1])
    if sys.argv[2] == "prepare":
        prepare(folder)
    else:
        run(folder, Path(sys.argv[2]), sys.argv[3], sys.argv[4] == "0")

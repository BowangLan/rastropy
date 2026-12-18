"""Execute the complete SunPy example, then translate independent solar position grids."""

import ast
import gc
import hashlib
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
from astropy.coordinates import Distance

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development279 import worker as w

GRIDS = {"medium": 1, "large": 2, "super": 4}


def digest(value):
    return hashlib.sha256(memoryview(np.asarray(value)).cast("B")).hexdigest()


def prepare(folder):
    """Store read-only HCC-oriented components before moving the origin to Sun center."""
    require(sha(w.SAMPLE) == w.FITS, "solar input")
    smap = w.sunpy.map.Map(w.SAMPLE)
    ny, nx = smap.data.shape
    require((ny, nx) == (1024, 1024), "image dimensions")
    records = {}
    for tier, k in GRIDS.items():
        path = folder / (tier + ".npy")
        shape = ny * k, nx * k, 3
        positions = np.lib.format.open_memmap(path, mode="w+", dtype="<f8", shape=shape)
        x = (np.arange(k * nx) + 0.5) / k - 0.5
        block = (1 << 20) // len(x)
        for j in range(0, ny * k, block):
            y = (np.arange(j, j + block) + 0.5) / k - 0.5
            xx, yy = np.meshgrid(x, y)
            sky = smap.pixel_to_world(xx * u.pix, yy * u.pix)
            xyz = sky.frame.make_3d().cartesian
            # Same permutation and sign convention as SunPy's hpc_to_hcc.
            matrix = w._transformations._matrix_hcc_to_hpc().T
            positions[j : j + block] = xyz.transform(matrix).get_xyz(-1).to_value(u.m)
            del xx, yy, sky, xyz
        positions.flush()
        records[tier] = dict(
            shape=shape,
            sha256=digest(positions),
            visible=int(np.isfinite(positions[..., 2]).sum()),
        )
        del positions
        print(tier, records[tier], flush=True)
    records["radius_m"] = float(smap.observer_coordinate.radius.to_value(u.m)).hex()
    require("rastropy" not in sys.modules and sha(w.SAMPLE) == w.FITS, "stock preparation")
    (folder / "grids.json").write_text(json.dumps(records, sort_keys=True))


def translate(folder, grids, tier, arm, gate):
    packed = np.load(folder / (tier + ".npy"), mmap_mode="r")
    points = C(u.Quantity(packed, u.m, copy=False), xyz_axis=-1, copy=False)
    distance = Distance(float.fromhex(grids["radius_m"]), u.m)
    observer = C(0 * u.m, 0 * u.m, distance)
    expected = grids[tier]
    require(digest(packed) == expected["sha256"], "grid changed")
    require(np.shares_memory(packed, points.x), "input copy")
    original = C._combine_operation
    scope, trace = nullcontext, nullcontext({})
    if arm in ("previous", "current"):
        import rastropy as rt

        scope = rt.accelerate_geometry
        if gate:
            trace = rt.capture_dispatch()
    gc.collect()
    with warnings.catch_warnings(record=True) as seen, trace as calls:
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with scope():
            shifted = points + observer
        wall = time.perf_counter_ns() - start
        used = time.process_time_ns() - cpu
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    require(not seen and C._combine_operation is original, "warning or changed binding")
    require(type(shifted) is C and shifted._xyz is None, "output representation")
    require(not shifted.differentials and shifted.shape == points.shape, "shape or differentials")
    outputs = []
    for q, cls in zip(
        (shifted.x, shifted.y, shifted.z), (u.Quantity, u.Quantity, Distance), strict=True
    ):
        require(
            type(q) is cls
            and q.unit is u.m
            and q.dtype == packed.dtype
            and q.flags.owndata
            and q.flags.writeable
            and q.flags.c_contiguous
            and not np.shares_memory(packed, q),
            "component storage or unit",
        )
        outputs.append(digest(q))
    require(int(np.isfinite(shifted.z).sum()) == expected["visible"], "visibility changed")
    require(digest(packed) == expected["sha256"], "input modified")
    return dict(
        wall_ns=wall,
        cpu_ns=used,
        peak_kib=peak,
        arrays=outputs,
        calls=[[*key, count] for key, count in sorted(calls.items())],
    )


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
        series[tier] = translate(folder, grids, tier, arm, gate)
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

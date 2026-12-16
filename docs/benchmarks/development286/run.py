"""Measure first-pass, repeated and changing WCS mappings in separate interpreters."""

import gc
import json
import os
import resource
import subprocess
import sys
import warnings
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from benchmarks import m17 as m
from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha
from docs.benchmarks.development285 import run as prior
from docs.benchmarks.development285.run import ARMS, canonical, timer

HERE = Path(__file__).resolve().parent
PREVIOUS = "5c43ce132953e2b4869623c49e925da6426c9a9f"
SOURCES = [
    *prior.SOURCES,
    "docs/benchmarks/development286/METHOD.md",
    "docs/benchmarks/development286/run.py",
    "docs/benchmarks/development286/measure.sh",
    "src/rastropy/wcs/_grid.py",
    "src/rastropy/__init__.py",
    "rust/src/geometry.rs",
    "rust/src/lib.rs",
]


def scope(arm, cached):
    if arm in ARMS[:2]:
        return nullcontext()
    import rastropy as r

    fn = r.accelerate_pixel_mappings if arm == "current" else r.reuse_pixel_mappings
    return fn(reproject=cached, max_bytes=256 * 2**20 if cached else 0)


def changing(directory, tier, arm):
    """Each detector gets one conversion of the complete output grid. No cache."""
    import numpy as np
    from astropy.coordinates import SkyCoord
    from astropy.io import fits
    from astropy.wcs import WCS, utils
    from reproject.mosaicking import find_optimal_celestial_wcs

    n = m.TIERS[tier]
    hdus = [fits.open(directory / f"{i}.fits.gz", memmap=False)[0] for i in range(n)]
    try:
        a, shape = find_optimal_celestial_wcs(
            hdus, reference=SkyCoord(275.19583333, -16.17166667, unit="deg")
        )
        detectors = [WCS(h.header) for h in hdus]
    finally:
        for hdu in hdus:
            hdu._file.close()
    y, x = np.indices(shape, dtype=np.float64)
    hashes = [m.digest(v) for v in (x, y)]
    gc.collect()
    planes, calls = [], []
    with scope(arm, False) as s:
        for b in detectors:
            with warnings.catch_warnings(record=True) as notices:
                warnings.simplefilter("always")
                out, clocks = timer(lambda: utils.pixel_to_pixel(a, b, x, y))
            require(not notices and [m.digest(v) for v in (x, y)] == hashes, "detector inputs")
            require(type(out) is list and len(out) == 2, "pair")
            base = out[0].base
            require(out[1].base is base and type(base) is np.ndarray, "storage")
            require(base.shape == (x.size, 2) and base.flags.owndata, "layout")
            require(base.flags.writeable and base.flags.c_contiguous, "ownership")
            for i, view in enumerate(out):
                require(type(view) is np.ndarray and view.shape == shape, "shape")
                require(view.dtype == np.dtype("<f8") and view.flags.num == 256, "flags")
                require(view.strides == (shape[1] * 16, 16), "strides")
                require(view.ctypes.data == base.ctypes.data + 8 * i, "origin")
            planes.append(m.digest(base))
            calls.append(clocks)
            del out, base, view
    require(len(set(planes)) == n, "duplicated detector")
    if s is None:
        require(arm in ARMS[:2] and "rastropy" not in sys.modules, "stock")
        route = None
    else:
        route = dict(
            projected=getattr(s, "projected", 0),
            fallbacks=s.fallbacks,
            hits=s.hits,
            stores=s.stores,
            peak_bytes=s.peak_bytes,
            restored=s.restored,
        )
        require(s.restored and s.hits == s.stores == s.peak_bytes == s.retained_bytes == 0, route)
        require(
            (route["projected"], s.fallbacks) == ((n, 0) if arm == "current" else (0, n)), route
        )
    return planes, dict(calls=calls, route=route, rss_kib=resource.getrusage(0).ru_maxrss)


def measure(fn, directory, tier, arm, count):
    # The earlier observer calls the two scopes checked here its "current"
    # route. Both save one complete mapping per grid, never four WCSLIB calls.
    contexts = []

    def create(_label):
        ctx = scope(arm, True)
        contexts.append(ctx)
        return ctx

    role = "current" if arm in ARMS[2:] else arm
    with patch.object(prior, "scope", create):
        evidence, clocks = fn(directory, tier, role)
    (ctx,) = contexts
    if arm in ARMS[2:]:
        projected = getattr(ctx, "projected", 0)
        require(projected == (count if arm == "current" else 0), (arm, projected, count))
        clocks["route"]["projected"] = projected
    return evidence, clocks


def worker(out, directory, tier, arm):
    package = None
    if arm in ARMS[2:]:
        import rastropy as r
        from rastropy import _native
        from rastropy.wcs import _mapping

        binary = Path(_native.__file__).resolve()
        require(_mapping and binary.parent == (out / arm / "rastropy").resolve(), "installation")
        require(_native.build_info()["profile"] == "release", "wheel")
        require(hasattr(r, "accelerate_pixel_mappings") == (arm == "current"), "configuration")
        if arm == "current":
            from rastropy.wcs import _grid

            require(_grid.ready(), "conversion backend")
        package = sha(binary)
    env = {
        p: version(p)
        for p in (
            "astropy",
            "numpy",
            "reproject",
            "scipy",
            "matplotlib",
            "pyvo",
            "shapely",
            "pyerfa",
        )
    }
    science, main = measure(prior.mosaic, directory, tier, arm, m.TIERS[tier])
    gc.collect()
    coordinates, grid = measure(prior.mapping, directory, tier, arm, 1)
    gc.collect()
    planes, batch = changing(directory, tier, arm)
    require(planes[0] == coordinates["base"], "direct mapping")
    data = dict(
        versions=env,
        binary=package,
        mosaic=main,
        mapping=grid,
        changing=batch,
        evidence=dict(mosaic=science, mapping=coordinates, detectors=planes),
    )
    sys.stdout.buffer.write(canonical(data))


def run(out, directory, tier):
    m.prepare(directory, False)
    doc = dict(
        host=host(),
        tier=tier,
        previous=PREVIOUS,
        packages={},
        samples=[],
        inputs={f: sha(directory / f) for f in m.manifest()},
        sources={k: sha(ROOT / k) for k in SOURCES},
    )
    records = out / "records"
    records.mkdir(exist_ok=True)
    target = records / (tier + ".json")
    require(not target.exists(), "use a new experiment directory")

    def visit(arm):
        path = str(ROOT)
        if arm in ARMS[2:]:
            path = str(out / arm) + os.pathsep + path
        cmd = [sys.executable, "-sB", __file__, str(out), str(directory), tier, arm]
        child = subprocess.run(
            cmd,
            env=dict(os.environ, PYTHONPATH=path),
            check=True,
            stdout=subprocess.PIPE,
            timeout=600,
        )
        data = json.loads(child.stdout)
        evidence = data.pop("evidence")
        package = data.pop("binary")
        versions = data.pop("versions")
        require(doc.setdefault("versions", versions) == versions, "consumer versions")
        require(doc["packages"].setdefault(arm, package) == package, "binary changed")
        require(
            doc.setdefault("reference", evidence) == evidence, f"state mismatch on {tier} {arm}"
        )
        data["observed"] = m.digest(canonical(evidence))
        return data

    doc["warmup"] = {arm: visit(arm) for arm in ARMS}
    print(tier, "verified warmup", flush=True)
    for i, order in enumerate(orders(ARMS, 2)):
        row = dict(order=order, arms={arm: visit(arm) for arm in order})
        doc["samples"].append(row)
        print(tier, i + 1, "verified", flush=True)
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    args = (Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
    if len(sys.argv) == 5:
        worker(*args, sys.argv[4])
    else:
        run(*args)

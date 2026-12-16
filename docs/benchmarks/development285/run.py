"""Fresh interpreter per observation, with the original M17 scientific observer."""

import gc
import io
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
import warnings
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from importlib.metadata import version
from pathlib import Path

from benchmarks import m17 as m
from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "previous", "current")
PREVIOUS = "012dae8ea3440d4d0eddfb11b352d8f21613772b"
SOURCES = [
    "benchmarks/m17.py",
    "docs/benchmarks/development269/consumer/uv.lock",
    "docs/benchmarks/development269/inputs.json",
    "docs/benchmarks/development285/run.py",
    "docs/benchmarks/development285/measure.sh",
    "docs/benchmarks/development285/METHOD.md",
    "src/rastropy/wcs/_mapping.py",
    "src/rastropy/wcs/_reuse.py",
    "rust/src/wcs_cache.rs",
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
]


def canonical(x):
    return json.dumps(
        x, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode()


def timer(fn):
    cpu = time.process_time_ns()
    start = time.perf_counter_ns()
    result = fn()
    wall = time.perf_counter_ns() - start
    return result, dict(wall=wall, cpu=time.process_time_ns() - cpu)


def scope(arm):
    if arm in ARMS[:2]:
        return nullcontext()
    import rastropy

    if arm == "current":
        return rastropy.reuse_pixel_mappings(reproject=True)
    return rastropy.reuse_wcs_transforms()


def route(run, arm, n, passes):
    if arm in ARMS[:2]:
        require(run is None and "rastropy" not in sys.modules, "stock imported accelerator")
        return None
    record = {
        k: getattr(run, k)
        for k in (
            "misses",
            "hits",
            "stores",
            "fallbacks",
            "evictions",
            "retained_bytes",
            "peak_bytes",
            "restored",
        )
    }
    entries = n * (4 if arm == "previous" else 1)
    require(run.restored and run.retained_bytes == run.evictions == 0, record)
    require(run.stores == run.misses == entries and run.hits == (passes - 1) * entries, record)
    return record


def mosaic(directory, tier, arm):
    import matplotlib.pyplot as plt
    import numpy as np
    import pyvo.dal
    import reproject.mosaicking
    from astropy.config.paths import set_temp_cache
    from astropy.utils.data import conf, import_file_to_cache

    require(pyvo.dal.imagesearch and reproject.mosaicking, "imports")
    n = m.TIERS[tier]
    units = m.source_units((directory / "guide.rst").read_bytes())
    sio = (directory / "sia.xml").read_bytes()
    seen_requests = []
    output, errors = io.StringIO(), io.StringIO()

    def operation():
        with scope(arm) as run:
            result = m.guide(units) if tier == "super" else m.pair(directory, n)
        return result, run

    with tempfile.TemporaryDirectory() as root, set_temp_cache(root):
        for name, info in m.manifest().items():
            if name.endswith(".fits.gz") or name == "sesame.txt":
                import_file_to_cache(info["url"], directory / name)
        with (
            m.service_response(sio, seen_requests),
            conf.set_temp("allow_internet", False),
            warnings.catch_warnings(record=True) as seen,
            redirect_stdout(output),
            redirect_stderr(errors),
        ):
            warnings.simplefilter("always")
            np.random.seed(m.SEED)
            gc.collect()
            gc.disable()
            try:
                (result, run), clocks = timer(operation)
            finally:
                gc.enable()
        require(len(seen_requests) == (2 if tier == "super" else 0), "request count")
        evidence = m.observe(result, output, errors, seen, seen_requests, n)
        for ns in result[:2]:
            for hdu in ns.get("m17_hdus", []):
                hdu._file.close()
        plt.close("all")
    clocks.update(
        stages=result[-1],
        route=route(run, arm, n, len(result[-1])),
        rss_kib=resource.getrusage(0).ru_maxrss,
    )
    return evidence, clocks


def mapping(directory, tier, arm):
    """Map every pixel of the same mosaic onto the first input detector."""
    import numpy as np
    from astropy.coordinates import SkyCoord
    from astropy.io import fits
    from astropy.wcs import WCS, utils
    from reproject.mosaicking import find_optimal_celestial_wcs

    hdus = [fits.open(directory / f"{i}.fits.gz", memmap=False)[0] for i in range(m.TIERS[tier])]
    a, shape = find_optimal_celestial_wcs(
        hdus, reference=SkyCoord(275.19583333, -16.17166667, unit="deg")
    )
    b = WCS(hdus[0].header)
    y, x = np.indices(shape, dtype=np.float64)
    before = [m.digest(v) for v in (x, y)]
    evidence = []
    elapsed = []
    gc.collect()
    with scope(arm) as run:
        for _ in range(2):
            with warnings.catch_warnings(record=True) as notices:
                warnings.simplefilter("always")
                pair, clocks = timer(lambda: utils.pixel_to_pixel(a, b, x, y))
            require(type(pair) is list and pair[0].base is pair[1].base, "layout")
            require([m.digest(v) for v in (x, y)] == before, "input mutation")
            observation = dict(
                shape=shape,
                base=m.digest(pair[0].base),
                input=before,
                views=[
                    [v.shape, v.strides, v.dtype.str, v.flags.num, m.digest(v.tobytes())]
                    for v in pair
                ],
                warnings=[[w.category.__name__, str(w.message)] for w in notices],
            )
            evidence.append(observation)
            elapsed.append(clocks)
            del pair
    for hdu in hdus:
        hdu._file.close()
    require(evidence[0] == evidence[1], "repetition changed mapping")
    # The previous scope saves two individual WCSLIB transforms.
    expected = 2 if arm == "previous" else 1
    if run:
        require(run.stores == run.misses == run.hits == expected, "mapping dispatch")
        require(run.restored and run.retained_bytes == run.evictions == 0, "mapping exit")
    stats = (
        None
        if run is None
        else dict(
            stores=run.stores, hits=run.hits, peak_bytes=run.peak_bytes, restored=run.restored
        )
    )
    return evidence[0], dict(cold=elapsed[0], hot=elapsed[1], route=stats)


def worker(out, directory, tier, arm):
    package = None
    if arm in ARMS[2:]:
        import rastropy as r
        from rastropy import _native
        from rastropy.wcs import _reuse

        binary = Path(_native.__file__).resolve()
        require(_reuse and binary.parent == (out / arm / "rastropy").resolve(), "installation")
        require(_native.build_info()["profile"] == "release", "release wheel")
        require(hasattr(r, "reuse_pixel_mappings") == (arm == "current"), "wrong package")
        if arm == "current":
            from rastropy.wcs import _mapping

            require(_mapping, "imports")
        package = sha(binary)
    env = {
        p: version(p)
        for p in ("astropy", "numpy", "reproject", "scipy", "matplotlib", "pyvo", "shapely")
    }
    science, main = mosaic(directory, tier, arm)
    gc.collect()
    coordinates, grid = mapping(directory, tier, arm)
    data = dict(
        versions=env,
        binary=package,
        mosaic=main,
        mapping=grid,
        evidence=dict(mosaic=science, mapping=coordinates),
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

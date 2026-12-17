"""Isolated ZTF DR24 measurements for spherical_offsets_to and matching."""

import ctypes
import gc
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

from benchmarks import index_lookup as ztf
from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "previous", "current")
BLOCKS = {"medium": 4, "large": 3, "super": 2}
PRIOR = "5a9c1a762f40177a11afa7b2b236da4d72b1f1d8"
COUNTS = {
    "medium": (39585, 25951, 11932),
    "large": (405661, 493598, 215920),
    "super": (1755069, 2584770, 1129360),
}
EVENT = "coordinates.SkyCoord.spherical_offsets_to|rust|sky offset frame"
SOURCES = (
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/geometry.rs",
    "rust/src/lib.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/_geometry.py",
    "src/rastropy/_sky_offsets.py",
    "src/rastropy/_config.py",
    "src/rastropy/coordinates/__init__.py",
    "src/rastropy/__init__.py",
    "docs/benchmarks/development275/schedule.py",
    "benchmarks/index_lookup.py",
    "benchmarks/time_objects.py",
    "docs/benchmarks/development307/run.py",
    "docs/benchmarks/development307/measure.sh",
    "docs/benchmarks/development307/METHOD.md",
    ".github/workflows/sky-offsets.yml",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def batches(tier):
    n = {"medium": 5, "large": 2, "super": 1}[tier]
    return dict(match=1, pairs=n, field=n)


def prepare(out, tier, folder):
    import numpy as np

    ztf.download(folder, ["catalog"], [tier])
    source = ztf.arrays(folder, "catalog", tier)
    for k in ("objectid", "filterid", "objra", "objdec"):
        np.save(out / (k + ".npy"), source[k], allow_pickle=False)
    return {str(i): ztf.FILES[i][1] for i in ztf.parts("catalog", tier)}


def worker(out, tier, arm):
    import astropy
    import erfa
    import numpy as np
    import scipy
    from astropy import units as u
    from astropy.coordinates import Angle, Latitude, Longitude, SkyCoord

    def column(k):
        return np.load(out / (k + ".npy"), allow_pickle=False, mmap_mode="r")

    ids, band, ra, dec = map(column, ("objectid", "filterid", "objra", "objdec"))
    g, r = band == 1, band == 2
    ng, nr, nkeep = COUNTS[tier]
    require(int(g.sum()) == ng and int(r.sum()) == nr and len(ids) == ng + nr, "bands")
    columns = (ids, band, ra, dec)
    require([a.dtype.str for a in columns] == ["<i8", "|i1", "<f4", "<f4"], "data types")
    require(np.isfinite(ra).all() and np.isfinite(dec).all(), "points")

    def catalog(mask):
        return SkyCoord(ra[mask].astype(float), dec[mask].astype(float), unit=u.deg)

    def associate():
        green, red = catalog(g), catalog(r)
        index, sep, dist = green.match_to_catalog_sky(red)
        keep = sep < 1 * u.arcsec
        pairs = green[keep], red[index[keep]]
        return pairs, (index, sep, dist, keep, ids[g][keep], ids[r][index[keep]])

    def match():
        (first, second), products = associate()
        xy = first.spherical_offsets_to(second)
        coords = tuple(x.to_value(u.mas) for x in xy)
        center = np.array([np.median(x) for x in coords])
        return xy, (*products, *coords, center)

    pair, _ = associate()
    del _
    require(len(pair[0]) == nkeep, "pair count")
    field = SkyCoord(ra, dec, unit=u.deg)
    center = SkyCoord(float(ra[0]), float(dec[0]), unit=u.deg)
    center.spherical_offsets_to(field[:2])  # initialize the graph and ERFA converters
    require(field.data.lon.dtype == np.float32, "field dtype")
    cases = dict(
        match=match,
        pairs=lambda: (pair[0].spherical_offsets_to(pair[1]), ()),
        field=lambda: (center.spherical_offsets_to(field), ()),
    )
    scoped = arm in ("current", "previous")
    binary = None
    if scoped:
        import rastropy as rt
        from rastropy import _native

        so = Path(_native.__file__).resolve()
        require(so.parent == (out / arm / "rastropy").resolve(), "installation")
        require(_native.build_info()["profile"] == "release", "build")
        require(hasattr(_native, "sky_offsets") == (arm == "current"), "kernel version")
        binary = sha(so)
    original = SkyCoord.spherical_offsets_to
    versions = {p.__name__: p.__version__ for p in (astropy, erfa, np, scipy)}

    def snapshot():
        return [
            digest(v)
            for v in (
                *columns,
                g,
                r,
                *(np.asarray(a) for c in (*pair, field, center) for a in (c.data.lon, c.data.lat)),
            )
        ]

    initial = snapshot()
    trim = ctypes.CDLL(None).malloc_trim
    print(json.dumps(dict(inputs=initial, binary=binary, versions=versions)), flush=True)

    def observe(x):
        v = np.asarray(x)
        return [
            type(x).__name__,
            v.dtype.str,
            list(v.shape),
            list(v.strides),
            str(getattr(x, "unit", None)),
            digest(np.ascontiguousarray(v)),
        ]

    for cmd in sys.stdin:
        if cmd.strip() == "stop":
            return
        trace = cmd.strip() == "trace"
        record = {}
        for key, count in batches(tier).items():
            samples = []
            for _ in range(count):
                gc.collect()
                ctx = rt.capture_dispatch() if scoped and trace else nullcontext({})
                with warnings.catch_warnings(record=True) as seen, ctx as calls:
                    warnings.simplefilter("always")
                    cpu = time.process_time_ns()
                    start = time.perf_counter_ns()
                    with rt.accelerate_geometry(workers=1) if scoped else nullcontext():
                        xy, extras = cases[key]()
                    wall = time.perf_counter_ns() - start
                    cpu = time.process_time_ns() - cpu
                require(SkyCoord.spherical_offsets_to is original, "restoration")
                require(scoped or "rastropy" not in sys.modules, "stock import")
                require(not seen and type(xy) is tuple and len(xy) == 2, "warnings or return")
                require(
                    type(xy[0].base) is Longitude
                    and type(xy[1].base) is Latitude
                    and xy[0].base.wrap_angle == 180 * u.deg,
                    "angle views",
                )
                require(not np.shares_memory(*xy), "alias")
                for a in xy:
                    require(
                        type(a) is Angle
                        and a.unit is u.deg
                        and a.flags.writeable
                        and a.shape == ((ng + nr,) if key == "field" else (nkeep,))
                        and a.base.base.flags.owndata
                        and a.dtype == np.float64,
                        "storage",
                    )
                evidence = [observe(x) for x in (*xy, *extras)]
                del xy, extras, a
                samples.append(
                    dict(
                        output=digest(canonical(evidence)),
                        wall=wall,
                        cpu=cpu,
                        rss_kib=resource.getrusage(0).ru_maxrss,
                        calls={"|".join(k): v for k, v in calls.items()},
                    )
                )
            record[key] = dict(samples=samples, evidence=evidence)
        require(snapshot() == initial, "changed input")
        gc.collect()
        trim(0)
        print(json.dumps(record, allow_nan=False), flush=True)


def read(child):
    line = child.stdout.readline()
    if not line:
        raise RuntimeError(f"worker exited early ({child.wait()})")
    return json.loads(line)


def run(out, tier, folder):
    target = out / "records" / (tier + ".json")
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "choose a fresh directory")
    doc = dict(
        tier=tier,
        host=host(),
        files=prepare(out, tier, folder),
        previous=PRIOR,
        processes={},
        gate={},
        samples=[],
        sources={path: sha(ROOT / path) for path in SOURCES},
    )
    command = [sys.executable, "-B", str(HERE / "run.py"), str(out), tier]
    children = {}

    def measure(arm, trace=False):
        p = children[arm]
        p.stdin.write("trace\n" if trace else "start\n")
        p.stdin.flush()
        records = read(p)
        for case, record in records.items():
            truth = doc["gate"].setdefault(case, record["evidence"])
            require(record["evidence"] == truth, "observations")
            token = digest(canonical(truth))
            for sample in record["samples"]:
                require(sample["output"] == token, f"{tier} {case} {arm} output changed")
        return {case: record["samples"] for case, record in records.items()}

    try:
        for arm in ARMS:
            path = str(ROOT)
            if arm in ("current", "previous"):
                path = str(out / arm) + os.pathsep + path
            p = subprocess.Popen(
                [*command, arm],
                env=dict(os.environ, PYTHONPATH=path),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            children[arm] = p
            doc["processes"][arm] = read(p)
        doc["warmup"] = {arm: measure(arm, True) for arm in ARMS}
        for group in doc["warmup"]["current"].values():
            for sample in group:
                require(sample["calls"].get(EVENT) == 1, "offset route")
        require(doc["gate"]["match"][:2] == doc["gate"]["pairs"], "matching offsets")
        print(tier, "verified warmup", flush=True)
        for i, order in enumerate(orders(ARMS, BLOCKS[tier])):
            row = {arm: measure(arm) for arm in order}
            doc["samples"].append(dict(order=order, arms=row))
            print(tier, i + 1, "verified", flush=True)
        for p in children.values():
            p.stdin.write("stop\n")
            p.stdin.flush()
            require(p.wait(timeout=60) == 0, "child process shutdown")
    finally:
        for p in children.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    require(
        doc["host"] == host() and {path: sha(ROOT / path) for path in SOURCES} == doc["sources"],
        "drift",
    )
    require(
        all(ztf.sha(ztf.input_path(folder, int(k))) == v for k, v in doc["files"].items()),
        "input changed",
    )
    for arm in ("previous", "current"):
        (so,) = (out / arm / "rastropy").glob("_native*.so")
        require(doc["processes"][arm]["binary"] == sha(so), "wheel changed")
    with target.open("xb") as fp:
        fp.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    args = (Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3])
    if sys.argv[3] in ARMS:
        worker(*args)
    else:
        run(args[0], args[1], Path(args[2]).resolve())

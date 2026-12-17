"""Compare fresh and cached nearest-neighbor matching on ZTF DR24."""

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
PRIOR = "a02e27e6142680567737458cd99fe0990d2f5ed1"
COUNTS = {
    "medium": (39585, 25951, 11932),
    "large": (405661, 493598, 215920),
    "super": (1755069, 2584770, 1129360),
}
EVENT = "coordinates.match_coordinates_sky|rust|fresh nearest"
RESCUES = dict(medium=1, large=127, super=1416)
SOURCES = (
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/geometry.rs",
    "rust/src/nearest.rs",
    "src/rastropy/coordinates/matching.py",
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
    "docs/benchmarks/development308/run.py",
    "docs/benchmarks/development308/measure.sh",
    "docs/benchmarks/development308/METHOD.md",
    ".github/workflows/ztf-nearest.yml",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def batches(tier):
    n = 3 if tier == "medium" else 1
    return dict(match=1, fresh=n, cached=n)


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
    from astropy.coordinates.matching import CoordinateMatchResult
    from scipy.spatial import KDTree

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

    cache_key = "_kdtree_sky"

    def associate():
        green, red = catalog(g), catalog(r)
        result = green.match_to_catalog_sky(red)
        index, sep, _ = result
        keep = sep < 1 * u.arcsec
        pairs = green[keep], red[index[keep]]
        return pairs, result, (keep, ids[g][keep], ids[r][index[keep]]), red.cache[cache_key]

    def match():
        (first, second), result, products, tree = associate()
        xy = first.spherical_offsets_to(second)
        coords = tuple(x.to_value(u.mas) for x in xy)
        center = np.array([np.median(x) for x in coords])
        return result, tree, (*xy, *products, *coords, center)

    green, red = catalog(g), catalog(r)
    pair, _, _, _ = associate()
    del _
    require(len(pair[0]) == nkeep, "pair count")
    pair[0][:2].spherical_offsets_to(pair[1][:2])
    del pair

    def prepared():
        result = green.match_to_catalog_sky(red)
        return result, red.cache[cache_key], ()

    seen_rows = []
    query_code = KDTree.query.__code__

    def profile(frame, event, arg):
        if event == "call" and frame.f_code is query_code:
            seen_rows.append(len(frame.f_locals["x"]))

    scoped = arm in ("current", "previous")
    binary = None
    if scoped:
        import rastropy as rt
        from rastropy import _native

        so = Path(_native.__file__).resolve()
        require(so.parent == (out / arm / "rastropy").resolve(), "installation")
        require(_native.build_info()["profile"] == "release", "build")
        require(hasattr(_native, "nearest_rows") == (arm == "current"), "kernel version")
        binary = sha(so)
    original = SkyCoord.spherical_offsets_to, SkyCoord.match_to_catalog_sky
    versions = {p.__name__: p.__version__ for p in (astropy, erfa, np, scipy)}

    def snapshot():
        return [
            digest(v)
            for v in (
                *columns,
                g,
                r,
                *(np.asarray(a) for c in (green, red) for a in (c.data.lon, c.data.lat)),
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
                if key == "fresh":
                    red.cache.pop(cache_key, None)
                before = red.cache.get(cache_key)
                if key == "cached":
                    require(type(before) is KDTree, "missing cache")
                gc.collect()
                seen_rows.clear()
                if trace:
                    sys.setprofile(profile)
                ctx = rt.capture_dispatch() if scoped and trace else nullcontext({})
                with warnings.catch_warnings(record=True) as seen, ctx as calls:
                    warnings.simplefilter("always")
                    cpu = time.process_time_ns()
                    start = time.perf_counter_ns()
                    with rt.accelerate_geometry(workers=1) if scoped else nullcontext():
                        result, tree, extras = match() if key == "match" else prepared()
                    wall = time.perf_counter_ns() - start
                    cpu = time.process_time_ns() - cpu
                if trace:
                    sys.setprofile(None)
                require(
                    (SkyCoord.spherical_offsets_to, SkyCoord.match_to_catalog_sky) == original,
                    "restoration",
                )
                require(scoped or "rastropy" not in sys.modules, "stock import")
                require(not seen and type(result) is CoordinateMatchResult, "warnings or result")
                require(
                    type(tree) is KDTree
                    and tree.n == nr
                    and tree.m == 3
                    and tree.leafsize == 10
                    and tree.boxsize is None
                    and not tree.__dict__,
                    "tree",
                )
                if key != "match":
                    require(
                        tree is red.cache[cache_key] and (tree is before) == (key == "cached"),
                        "tree install",
                    )
                idx, sep, dist = result
                require(
                    type(idx) is np.ndarray
                    and type(sep) is Angle
                    and type(dist) is u.Quantity
                    and sep.unit is u.deg
                    and dist.unit is u.one,
                    "result types",
                )
                require(
                    all(v.shape == (ng,) and v.flags.writeable for v in result), "result arrays"
                )
                root = idx.base
                require(
                    type(root) is np.ndarray
                    and root.shape == (ng, 1)
                    and type(root.base) is memoryview
                    and not root.base.readonly
                    and root.base.obj.base.flags.owndata
                    and np.shares_memory(idx, root.base.obj.base),
                    "index base",
                )
                if key == "match":
                    require(
                        len(extras) == 8
                        and len(extras[0]) == nkeep
                        and type(extras[0].base) is Longitude
                        and type(extras[1].base) is Latitude
                        and extras[0].base.wrap_angle == 180 * u.deg,
                        "offsets",
                    )
                    values = (*extras[:2], *result, *extras[2:])
                else:
                    values = result
                evidence = dict(
                    values=list(map(observe, values)),
                    tree=[observe(x) for x in (tree.data, tree.indices, tree.mins, tree.maxes)],
                    nodes=tree.size,
                )
                del result, tree, idx, sep, dist, root, values, extras, before
                samples.append(
                    dict(
                        output=digest(canonical(evidence)),
                        wall=wall,
                        cpu=cpu,
                        rss_kib=resource.getrusage(0).ru_maxrss,
                        scipy_rows=list(seen_rows),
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
        for arm, groups in doc["warmup"].items():
            for key, group in groups.items():
                for sample in group:
                    active = arm == "current" and key != "cached"
                    require(sample["calls"].get(EVENT, 0) == int(active), "nearest dispatch")
                    require(
                        sample["scipy_rows"] == [RESCUES[tier] if active else COUNTS[tier][0]],
                        "query routing",
                    )
        gates = doc["gate"]
        require(gates["fresh"] == gates["cached"], "reuse")
        require(
            dict(gates["match"], values=gates["match"]["values"][2:5]) == gates["fresh"],
            "catalogue",
        )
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

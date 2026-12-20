"""Time one job on one CPU with two independent stock interpreters."""

import gc
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development360.study import (
    BATCH,
    HERE,
    SOURCES,
    arms,
    blocks,
    cases,
    expected,
    inputs,
)
from examples.legacy_pixel_scales import CATALOG, SIZES, analyze, measure


def formula(pixels, sky, cd):
    """Separate control only valid for the normalized linear data in this table."""
    return np.sqrt((cd**2).sum(axis=1, dtype=float)), np.abs(np.linalg.det(cd))


def array(a):
    v = np.asarray(a)
    require(np.isfinite(v).all(), "nonfinite value")
    return dict(dtype=v.dtype.str, shape=list(v.shape), data=v.tobytes().hex())


def frame(w, shape=None):
    # Check both the FITS encoding and WCSLIB results at five image locations.
    ny, nx = shape or w.array_shape
    positions = np.array(
        [[0, 0], [nx - 1, 0], [0, ny - 1], [nx - 1, ny - 1], [(nx - 1) / 2, (ny - 1) / 2]]
    )
    return dict(
        kind=f"{type(w).__module__}.{type(w).__name__}",
        header=digest(w.to_header(relax=True).tostring().encode()),
        shape=[ny, nx],
        names=list(w.wcs.cname),
        types=list(w.wcs.ctype),
        units=list(map(str, w.wcs.cunit)),
        corners=array(w.wcs_pix2world(positions, 0)),
    )


def inspect(case, result, dest):
    if case == "catalog":
        values = np.column_stack([result[k].value for k in ("scale_x", "scale_y", "area")])
        require(np.isfinite(values).all() and (values > 0).all(), "invalid pixel size")
        return dict(
            file=sha(dest),
            bytes=dest.stat().st_size,
            rows=len(result),
            fields=result.colnames,
            units=[str(result[k].unit) for k in result.colnames[-3:]],
            first=values[0].tolist(),
            last=values[-1].tolist(),
            low=values.min(axis=0).tolist(),
            high=values.max(axis=0).tolist(),
            data=digest(values),
        )
    if case in ("select", "cached"):
        return frame(result)
    if case == "mosaic":
        return frame(*result)
    if case == "units":
        return [dict(unit=str(q.unit), value=array(q.value)) for q in result]
    return array(result)


def images(task, folder):
    from astropy.io import fits
    from astropy.wcs import WCS, FITSFixedWarning, utils

    def load(name, ext):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FITSFixedWarning)
            return WCS(fits.getheader(folder / name, ext))

    w = load("hi4pi.fits", 0) if task == "sky" else load("hhli.fits", 1)
    shape = (450, 150, 150) if task == "sky" else (2141, 2407)
    require(w.array_shape == shape, "source axes")
    actions = {
        "select": lambda: w.celestial,
        "scales": lambda: utils.proj_plane_pixel_scales(w),
        "area": lambda: utils.proj_plane_pixel_area(w),
        "units": w.proj_plane_pixel_scales,
        "sky_scales": lambda: utils.proj_plane_pixel_scales(w.celestial),
    }
    if task == "sky":
        from reproject.mosaicking import find_optimal_celestial_wcs

        tiles = [load(f"{i}.fits.gz", 0) for i in range(8)]
        prepared = [(tile.array_shape, tile) for tile in tiles]
        for tile in tiles:
            tile.pixel_to_world(0, 0)
        actions["cached"] = lambda: tiles[0].celestial
        actions["mosaic"] = lambda: find_optimal_celestial_wcs(prepared)
    return actions


def worker(folder, task, arm):
    import astropy
    import reproject
    from astropy.wcs import _wcs as lib
    from astropy.wcs import utils, wcs

    active = arm in ("current", "copies")
    binary = build = None
    scope = nullcontext
    if active:
        import rastropy as rt
        from rastropy import _native

        binary = Path(_native.__file__)
        require(binary.parent == folder / "site/rastropy", "wrong wheel")
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "release")
        scope = rt.accelerate_wcs_axes if arm == "current" else rt.accelerate_wcs_copies
    else:
        require("rastropy" not in sys.modules, "reference process imported Rastropy")

    directory = folder / "inputs"
    actual = {name: sha(directory / name) for name in inputs(task)}
    require(actual == inputs(task), "wrong input")
    info = dict(
        pid=os.getpid(),
        host=host(),
        inputs=actual,
        versions=[astropy.__version__, np.__version__, wcs.WCSLIB_VERSION, reproject.__version__],
        reference={m.__name__: sha(Path(m.__file__)) for m in (wcs, utils, lib)},
        binary=sha(binary) if active else None,
        build=build,
    )
    if task in SIZES:
        method = formula if arm == "array" else measure
        data = directory / CATALOG
    else:
        actions = images(task, directory)
    print(canonical(info).decode(), flush=True)

    for i, line in enumerate(sys.stdin):
        if line == "stop\n":
            return
        trace = i == 0
        require(line == ("trace\n" if trace else "start\n"), "out of order")
        answer = {}
        dest = folder / f"{arm}-{i}.fits"
        for case in cases(task):
            n = 1 if trace else BATCH[case]
            gc.collect()
            with (
                warnings.catch_warnings(record=True) as seen,
                rt.capture_dispatch() if trace and active else nullcontext() as calls,
            ):
                warnings.simplefilter("always")
                start = time.process_time_ns()
                tick = time.perf_counter_ns()
                with scope():
                    if case == "catalog":
                        results = [analyze(data, dest, task, method=method)]
                    else:
                        fn = actions[case]
                        results = [fn() for _ in range(n)]
                wall = time.perf_counter_ns() - tick
                cpu = time.process_time_ns() - start
            require(not seen, [(item.category.__name__, str(item.message)) for item in seen])
            observed = inspect(case, results[0], dest)
            require(all(inspect(case, x, dest) == observed for x in results[1:]), "batch drift")
            del results
            if case == "catalog":
                dest.unlink()
            routes = {"|".join(k): v for k, v in (calls or {}).items()}
            require(routes == (expected(task, case, arm) if trace else {}), [arm, case, routes])
            answer[case] = dict(
                count=n,
                cpu=cpu,
                wall=wall,
                rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                calls=routes,
                output=digest(canonical(observed)),
            )
            if trace:
                answer[case]["evidence"] = observed
        print(canonical(answer).decode(), flush=True)


def run(folder, task):
    target = folder / "records" / (task + ".json")
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "existing result")
    doc = dict(
        task=task,
        host=host(),
        sources={k: sha(ROOT / k) for k in SOURCES},
        processes={},
        gate={},
        samples=[],
    )
    children = {}

    def visit(arm, trace=False):
        proc = children[arm]
        proc.stdin.write("trace\n" if trace else "start\n")
        proc.stdin.flush()
        row = read(proc)
        require(set(row) == set(cases(task)), "cases")
        for case, sample in row.items():
            if trace:
                evidence = sample.pop("evidence")
                require(doc["gate"].setdefault(case, evidence) == evidence, [arm, case, "gate"])
            require(sample["output"] == digest(canonical(doc["gate"][case])), "output drift")
        return row

    try:
        for arm in arms(task):
            paths = [str(ROOT)]
            if arm in ("current", "copies"):
                paths.insert(0, str(folder / "site"))
            proc = subprocess.Popen(
                [sys.executable, "-Bs", str(HERE / "run.py"), str(folder), task, arm],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            children[arm] = proc
            item = doc["processes"][arm] = read(proc)
            require(item["host"] == doc["host"] and item["inputs"] == inputs(task), "environment")
            for key in ("reference", "versions"):
                require(item[key] == doc["processes"]["stock"][key], key)
        doc["warmup"] = {a: visit(a, True) for a in arms(task)}
        print(task, "all warmups matched", flush=True)
        for i, order in enumerate(orders(arms(task), blocks(task)), 1):
            doc["samples"].append(dict(order=order, arms={a: visit(a) for a in order}))
            print(task, i, "verified", flush=True)
        for p in children.values():
            p.stdin.write("stop\n")
            p.stdin.flush()
            require(p.wait(timeout=60) == 0, "shutdown")
    finally:
        for p in children.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    (binary,) = (folder / "site/rastropy").glob("_native*.so")
    require(doc["processes"]["current"]["binary"] == sha(binary), "native binary changed")
    require(host() == doc["host"], "runtime drift")
    require({k: sha(ROOT / k) for k in SOURCES} == doc["sources"], "source drift")
    require(all(sha(folder / "inputs" / k) == v for k, v in inputs(task).items()), "input drift")
    target.write_bytes(canonical(doc) + b"\n")


if __name__ == "__main__":
    root, task = Path(sys.argv[1]).resolve(), sys.argv[2]
    if len(sys.argv) == 3:
        run(root, task)
    else:
        worker(root, task, sys.argv[3])

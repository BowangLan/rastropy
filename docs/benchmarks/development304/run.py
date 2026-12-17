"""Timed WCS construction, footprint export and whole M17 guide."""

import gc
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from study import CASES, HERE, VERSIONS, calls, check_map, digest, encode, inputs, orders, sources

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from examples.tess_footprints import export


def array(a):
    if a is not None:
        a = np.asarray(a)
        return [a.dtype.str, list(a.shape), hashlib.sha256(a.tobytes()).hexdigest()]


def observe(obj):
    require(type(obj) is WCS, "class")
    xy = np.asarray([[0.0, 0.0], [1.0, 1.0], [*(np.array(obj.pixel_shape) - 1.0)]])
    world = obj.all_pix2world(xy, 0)
    return dict(
        shape=list(obj.pixel_shape),
        state=vars(obj),
        serialized=hashlib.sha256(obj.to_header(relax=True).tostring().encode()).hexdigest(),
        sip=[array(getattr(obj.sip, k, None)) for k in ("crpix", "a", "b", "ap", "bp")],
        world=array(world),
        inverse=array(obj.all_world2pix(world, 0)),
        footprint=array(obj.calc_footprint(center=False)),
    )


def headers(task, paths):
    if task in ("export", "mosaic"):
        return []
    extensions = {"tiles": [0], "kepler": [2]}.get(task, [1, 2])
    items = [fits.getheader(p, ext) for p in paths for ext in extensions]
    return [h.tostring() for h in items] if task == "raw" else items


def snapshot(items):
    return [
        hashlib.sha256((h if type(h) is str else h.tostring()).encode()).hexdigest() for h in items
    ]


def visit(task, paths, items, arm, trace, out):
    import rastropy as rt

    _, n, passes = CASES[task]
    target = out / "corners.ecsv"
    before = WCS.__init__
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() if trace else nullcontext({}) as counters,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with rt.accelerate_wcs_headers() if arm == "current" else nullcontext():
            if task == "export":
                table = export(paths, target)
            else:
                results = [WCS(h) for _ in range(passes) for h in items]
        wall = time.perf_counter_ns() - start
        cpu = time.process_time_ns() - cpu
        messages = [
            [w.category.__module__ + "." + w.category.__name__, str(w.message)] for w in seen
        ]
        if task == "export":
            require(len(table) == n * 4, "footprint rows")
            state = dict(ecsv=sha(target), columns={k: array(table[k]) for k in table.colnames})
            target.unlink()
        else:
            observations = [observe(obj) for obj in results]
            require(
                len(observations) == n * passes and observations[:n] * passes == observations,
                "repeats",
            )
            state = observations[:n]
        require(len(messages) == len(seen), "unexpected post-timing warnings")
    require(before is WCS.__init__, "constructor restoration")
    return dict(state=state, warnings=messages), dict(
        wall=wall,
        cpu=cpu,
        rss_kib=resource.getrusage(0).ru_maxrss,
        calls={"|".join(k): v for k, v in counters.items()},
        restored=True,
    )


def mosaic(folder, directory, arm, trace):
    paths = [ROOT]
    if arm in ("current", "previous"):
        paths.insert(0, folder / "site")
    result = subprocess.run(
        [
            sys.executable,
            "-Bs",
            str(HERE / "mosaic.py"),
            str(folder / "site"),
            str(directory),
            arm,
            str(int(trace)),
        ],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        stdout=subprocess.PIPE,
        check=True,
    )
    parsed = json.loads(result.stdout)
    return parsed["reference"], parsed["sample"]


def run(folder, task):
    out = folder / "run.json"
    require(__debug__ and not out.exists(), "fresh directory and assertions")
    versions = [platform.python_version(), *(version(n) for n in ("astropy", "numpy", "scipy"))]
    require(versions == VERSIONS, "runtime")
    cpus = sorted(os.sched_getaffinity(0))

    def identity():
        if task != "mosaic":
            return host()
        require(2 <= len(cpus) <= 4, "mosaic affinity")
        try:
            os.sched_setaffinity(0, {cpus[0]})
            return dict(host(), cpus=cpus)
        finally:
            os.sched_setaffinity(0, cpus)

    if task != "mosaic":
        import rastropy as rt
        from rastropy.wcs import _header

        require(_header._ready() and rt._native.build_info()["profile"] == "release", "accelerator")
        binary = Path(rt._native.__file__).resolve()
        if (folder / "site").exists():
            require((folder / "site") in binary.parents, "wheel")
    else:
        (binary,) = (folder / "site/rastropy").glob("_native*.so")

    directory = {
        "kepler": ROOT / "docs/benchmarks/development209/raw",
        "tiles": folder / "inputs",
        "mosaic": folder / "inputs",
    }.get(task, folder)
    files = inputs(task)
    paths = [directory / n for n in files]
    require({n: sha(directory / n) for n in files} == files, "input hashes")
    items = headers(task, paths)
    meta = dict(
        task=task,
        host=identity(),
        versions=versions,
        sources=sources(),
        native=sha(binary),
        inputs=files,
        prepared=snapshot(items),
        rounds=[],
        complete=False,
    )
    for i, order in enumerate(orders(task)):
        row = dict(index=i, order=order, samples={})
        for arm in order:
            if task == "mosaic":
                obs, sample = mosaic(folder, directory, arm, i == 0)
                require(sample["cpus"] == cpus, "CPUs")
                if arm in ("previous", "current"):
                    check_map(sample["route"], cpus)
                    require(sample["native"] == meta["native"], "native")
                else:
                    require(sample["native"] is sample["route"] is None, "stock worker")
            else:
                obs, sample = visit(task, paths, items, arm, i == 0, folder)
                require(snapshot(items) == meta["prepared"], "header mutation")
            require(
                sample["calls"] == (calls(task) if arm == "current" and not i else {}),
                sample["calls"],
            )
            meta.setdefault("reference", obs)
            require(obs == meta["reference"], f"{task} mismatch in {arm}, {i}")
            sample["observed"] = digest(obs)
            row["samples"][arm] = sample
        meta["rounds"].append(row)
        out.write_bytes(encode(meta) + b"\n")
        print(task, i, {k: v["wall"] for k, v in row["samples"].items()}, flush=True)
    require(
        identity() == meta["host"]
        and sources() == meta["sources"]
        and sha(binary) == meta["native"],
        "drift",
    )
    require({n: sha(directory / n) for n in files} == files, "file mutation")
    meta["complete"] = True
    out.write_bytes(encode(meta) + b"\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])

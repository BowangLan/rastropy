"""Time the public interfaces. Verify the outputs after each clock stops."""

import gc
import hashlib
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path

import numpy as np
import photutils.centroids as pc
from astropy import nddata as nd
from independent import centers
from photutils.centroids import core
from photutils.utils import CutoutImage, _overlap
from study import (
    CUTOUTS,
    PIPELINES,
    SIZES,
    VERSIONS,
    digest,
    encode,
    expected,
    inputs,
    orders,
    sources,
)

import rastropy as rt
from docs.benchmarks.development275.schedule import host, require, sha
from examples.tess_centroids import candidates, image, track
from rastropy import _native
from rastropy.nddata import _centroid, utils


def observe(a):
    return dict(
        shape=a.shape,
        dtype=a.dtype.str,
        strides=a.strides,
        flags=a.flags.num,
        finite=int(np.isfinite(a).sum()),
        sha256=hashlib.sha256(a.tobytes()).hexdigest(),
    )


def bindings():
    return (
        nd.overlap_slices,
        nd.utils.overlap_slices,
        _overlap._astropy_overlap_slices,
        pc.centroid_sources,
        core.centroid_sources,
    )


def windows(task, data, x, y):
    out = np.empty((len(x), 7))
    for i, (xp, yp) in enumerate(zip(x, y, strict=True)):
        if task == "astropy":
            obj = nd.Cutout2D(data, (xp, yp), (7, 7), mode="partial", fill_value=0.0)
        else:
            obj = CutoutImage(data, (yp, xp), (7, 7), mode="partial", fill_value=0.0)
        row, col = obj.slices_original
        sy, sx = obj.slices_cutout
        out[i] = (row.start, row.stop, col.start, col.stop, sy.start, sx.start, obj.data.sum())
    return out


def setup(task, paths):
    if task in PIPELINES:
        return ()
    data, _ = image(paths[0])
    x, y = candidates(data)
    require(len(x) == len(y) == SIZES["super"], "peak list")
    n = SIZES[task] if task in SIZES else CUTOUTS[task]
    take = np.linspace(0, len(x) - 1, n, dtype=int)
    return data, x[take], y[take]


def visit(task, paths, prepared, arm, trace):
    before = bindings()
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() if trace else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with (
            rt.accelerate_cutouts(photutils=task != "astropy")
            if arm == "current"
            else nullcontext()
        ):
            if task in PIPELINES:
                result = track(paths)
            elif task in CUTOUTS:
                result = (windows(task, *prepared),)
            elif arm == "array":
                result = centers(*prepared)
            else:
                result = pc.centroid_sources(*prepared, box_size=7)
        wall = time.perf_counter_ns() - start
        cpu = time.process_time_ns() - cpu
        arrays = [observe(a) for a in result]
        if task in SIZES:
            x, y = result
            require(
                x.base is y.base and x.base.flags.owndata and not np.shares_memory(x, y),
                "output owner",
            )
            arrays.append(observe(x.base))
        if task in PIPELINES:
            require(not result[0][:, 2].any(), "quality bits")
    require(before == bindings() and not seen, "bindings or warning " + repr(seen))
    routes = {"|".join(key): value for key, value in calls.items()}
    require(routes == (expected(task) if trace and arm == "current" else {}), str(routes))
    return arrays, dict(
        wall=wall,
        cpu=cpu,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        observed=digest(arrays),
        calls=routes,
        restored=True,
        warnings=[],
    )


def run(folder, task):
    out = folder / "run.json"
    require(__debug__ and not out.exists(), "fresh output and assertions")
    versions = [
        platform.python_version(),
        *(version(n) for n in ("astropy", "numpy", "scipy", "photutils")),
    ]
    require(versions == VERSIONS and utils._SUPPORTED and _centroid._SUPPORTED, "runtime")
    require(_native.build_info()["profile"] == "release", "native build")
    if (folder / "site").exists():
        for module in (rt, _native, _centroid, utils):
            require((folder / "site").resolve() in Path(module.__file__).resolve().parents, "wheel")
    checksums = inputs(task)
    paths = [folder / n for n in checksums]
    require({p.name: sha(p) for p in paths} == checksums, "inputs")
    prepared = setup(task, paths)
    meta = dict(
        task=task,
        host=host(),
        versions=versions,
        sources=sources(),
        inputs=checksums,
        native=sha(Path(_native.__file__)),
        prepared=[observe(a) for a in prepared],
        rounds=[],
        complete=False,
    )
    for i, order in enumerate(orders(task)):
        row = dict(index=i, order=order, samples={})
        for arm in order:
            obs, sample = visit(task, paths, prepared, arm, i == 0)
            meta.setdefault("reference", obs)
            require(obs == meta["reference"], f"mismatch in {task}, round {i}, {arm}")
            row["samples"][arm] = sample
        meta["rounds"].append(row)
        out.write_bytes(encode(meta) + b"\n")
        print(task, i, {k: v["wall"] for k, v in row["samples"].items()}, flush=True)
    require(host() == meta["host"] and sources() == meta["sources"], "environment drift")
    require(sha(Path(_native.__file__)) == meta["native"], "native drift")
    require([observe(a) for a in prepared] == meta["prepared"], "mutated input")
    require({p.name: sha(p) for p in paths} == checksums, "input drift")
    meta["complete"] = True
    out.write_bytes(encode(meta) + b"\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])

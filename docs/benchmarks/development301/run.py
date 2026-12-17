"""Time the same method in balanced rounds. Compare cheaper methods separately."""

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
from astropy.convolution import Gaussian1DKernel, convolve, utils
from astropy.io import fits
from photutils.segmentation import make_2dgaussian_kernel
from study import SIZES, VERSIONS, digest, encode, hits, input_file, manifest, method, orders, scope

import rastropy as rt
from docs.benchmarks.development275.schedule import host, require, sha
from examples.m67_artificial_stars import measure
from rastropy import _native, _quadrature


def smooth(path, task, mode):
    with fits.open(path, memmap=False) as hdus:
        if task == "spectrum":
            raw = np.asarray(hdus["COADD"].data["flux"], dtype=np.float64)
            kernel = Gaussian1DKernel(2.0, mode=mode)
        else:
            raw = hdus[0].data.astype(np.float64)
            kernel = make_2dgaussian_kernel(2.5, size=9, mode=mode, oversampling=10)
    return raw, kernel.array, convolve(raw, kernel, boundary="extend")


def product(a):
    return dict(
        kind=type(a).__name__,
        shape=list(a.shape),
        dtype=a.dtype.str,
        strides=list(a.strides),
        flags=a.flags.num,
        finite=int(np.isfinite(a).sum()),
        sha256=hashlib.sha256(a.tobytes(order="C")).hexdigest(),
    )


def observe(task, output):
    if task in SIZES:
        table, raw, stars, injected = output
        require(len(table) == SIZES[task] and not table["flags"].any(), "positions")
        summary = dict(
            plate=product(raw),
            sources=product(stars),
            injected=product(injected),
            columns=table.colnames,
            table={k: product(table[k]) for k in table.colnames},
        )
        metric = np.asarray(table["increment"])
    else:
        raw, kernel, metric = output
        summary = dict(data=product(raw), kernel=product(kernel), result=product(metric))
    require(np.isfinite(metric).all(), "finite output")
    return summary, metric


def bindings():
    return utils.discretize_integrate_1D, utils.discretize_integrate_2D


def visit(path, task, index, arm):
    mode = method(arm)
    before = bindings()
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() if index == 0 else nullcontext({}) as trace,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        t = time.perf_counter_ns()
        with rt.accelerate_gaussian_integration() if scope(arm) else nullcontext():
            if task in SIZES:
                output = measure(path, SIZES[task], mode)
            else:
                output = smooth(path, task, mode)
        wall = time.perf_counter_ns() - t
        cpu = time.process_time_ns() - cpu
        obs, metric = observe(task, output)
    require(bindings() == before, "restoration")
    calls = {"|".join(k): n for k, n in trace.items()}
    require(calls == hits(task, index, arm), f"dispatch {arm} {calls}")
    obs["warnings"] = [[w.category.__name__, str(w.message)] for w in seen]
    require(not seen, "warning " + repr(obs["warnings"]))
    sample = dict(
        wall=wall,
        cpu=cpu,
        restored=True,
        observed=digest(obs),
        calls=calls,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    return sample, obs, metric


def run(folder, task):
    name, checksum = input_file(task)
    path = folder / name
    require(
        __debug__ and sha(path) == checksum and not (folder / "run.json").exists(),
        "input or freshness",
    )
    versions = [
        platform.python_version(),
        *(version(n) for n in ("astropy", "numpy", "scipy", "photutils")),
    ]
    require(versions == VERSIONS, "versions " + repr(versions))
    require(_quadrature._SUPPORTED and _native.build_info()["profile"] == "release", "profile")
    package = folder / "site/rastropy"
    for item in (rt, _quadrature, _native):
        require(Path(item.__file__).resolve().parent == package, "installation")
    (wheel,) = (folder / "wheels").glob("*.whl")
    meta = dict(
        task=task,
        versions=versions,
        host=host(),
        sources=manifest(),
        input=checksum,
        native=sha(Path(_native.__file__)),
        wheel=sha(wheel),
        complete=False,
        reference={},
        differences={},
        rounds=[],
    )

    def save():
        temp = folder / "writing.tmp"
        temp.write_bytes(encode(meta) + b"\n")
        temp.replace(folder / "run.json")

    save()
    for i, order in enumerate(orders()):
        group = dict(index=i, order=order, samples={})
        meta["rounds"].append(group)
        for arm in order:
            mode = method(arm)
            sample, obs, metric = visit(path, task, i, arm)
            group["samples"][arm] = sample
            if i == 0 and arm == "stock":
                exact = metric.copy()
            if mode not in meta["reference"]:
                require(i == 0 and not scope(arm), "baseline order")
                meta["reference"][mode] = obs
                delta = np.abs(metric - exact)
                meta["differences"][mode] = dict(
                    changed=int(np.count_nonzero(delta)),
                    maximum=float(delta.max()),
                    mean=float(delta.mean()),
                    count=int(exact.size),
                )
            require(obs == meta["reference"][mode], f"output changed {task}/{i}/{arm}")
            print(task, i, arm, round(sample["wall"] / 1e9, 6), flush=True)
            save()
    require(
        host() == meta["host"] and sha(path) == checksum and manifest() == meta["sources"], "drift"
    )
    require(meta["native"] == sha(Path(_native.__file__)) and meta["wheel"] == sha(wheel), "binary")
    meta["complete"] = True
    save()


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])

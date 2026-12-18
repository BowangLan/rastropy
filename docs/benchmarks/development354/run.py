"""A matched replay of Photutils and full-resolution Palomar color planes."""

import gc
import hashlib
import importlib.metadata
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import ExitStack, nullcontext
from pathlib import Path

from astropy.io.fits import Header
from astropy.io.fits.hdu.image import _ImageBaseHDU
from astropy.visualization import AsymmetricPercentileInterval, ImageNormalize
from matplotlib.colors import Colormap
from photutils import datasets

import rastropy as rt
from benchmarks.photutils_aperture import build_aperture
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.development296.study import ARMS, inputs
from docs.benchmarks.development354.study import HERE, expected, manifest, schedule
from examples.ccd_rgba import render
from rastropy import _native


def identity():
    return dict(
        binary=sha(Path(_native.__file__)),
        versions={
            k: importlib.metadata.version(k)
            for k in ("astropy", "numpy", "scipy", "matplotlib", "pillow", "photutils")
        },
        cpus=sorted(os.sched_getaffinity(0)),
    )


def bindings():
    return (
        ImageNormalize.__call__,
        Colormap.__call__,
        AsymmetricPercentileInterval.get_limits,
        datasets.make_model_image,
        Header.fromstring,
        _ImageBaseHDU._get_scaled_image_data,
    )


def digest(data):
    return hashlib.sha256(data).hexdigest()


def observe(a):
    return dict(
        dtype=a.dtype.str,
        shape=list(a.shape),
        strides=list(a.strides),
        writable=a.flags.writeable,
        sha256=digest(memoryview(a)),
    )


def visit(task, arm, paths, guide, audit):
    gc.collect()
    before = bindings()
    tracing = rt.capture_dispatch() if audit else nullcontext({})
    norm = color = None
    with warnings.catch_warnings(record=True) as log, tracing as counts:
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        wall = time.perf_counter_ns()
        with ExitStack() as scope:
            if arm in ("previous", "current"):
                scope.enter_context(
                    rt.accelerate_gaussians(photutils=True) if guide else rt.accelerate_fits()
                )
                scope.enter_context(rt.accelerate_image_limits())
            if arm == "current":
                scope.enter_context(rt.accelerate_image_rendering())
            if guide:
                result = guide.reference()
            else:
                result, norm, color = render(paths)
        wall = time.perf_counter_ns() - wall
        cpu = time.process_time_ns() - cpu
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if guide:
        output = {k: observe(a) for k, a in result.items()}
    else:
        output = [dict(limits=list(bounds), **observe(rgba)) for bounds, rgba in result]
    calls = {":".join(k): v for k, v in counts.items()}
    warnings_seen = [[v.category.__name__, str(v.message)] for v in log]
    restored = before == bindings()
    print(task, arm, "audit" if audit else "timed", wall / 1e9, calls, flush=True)
    require(restored and not log, "state " + str(warnings_seen))
    require(calls == (expected(task, arm) if audit else {}), "dispatch " + str(calls))
    fingerprint = digest(json.dumps(output, sort_keys=True, allow_nan=False).encode())
    row = dict(
        arm=arm,
        wall=wall,
        cpu=cpu,
        rss=rss,
        normalize=norm,
        color=color,
        restored=restored,
        digest=fingerprint,
        calls=calls,
        warnings=warnings_seen,
    )
    return row, output


def save(path, obj):
    with path.open("x") as stream:
        json.dump(obj, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def main(task, out, source, arm=None):
    require(__debug__ and _native.build_info()["profile"] == "release", "release")
    names = inputs(task)
    paths = [source / n for n in names]
    require([sha(p) for p in paths] == list(names.values()), "input")
    guide = build_aperture("medium", paths[0]) if task == "guide" else None
    if arm:
        row, output = visit(task, arm, paths, guide, True)
        save(out / (arm + ".json"), dict(row=row, output=output, identity=identity()))
        return
    out.mkdir()
    (wheel,) = (out.parent / "wheels").glob("*.whl")
    record = dict(
        job=os.environ.get("GITHUB_RUN_ID"),
        task=task,
        host=host(),
        inputs=names,
        identity=identity(),
        sources=manifest(),
        wheel=sha(wheel),
        audit={},
        rounds=[],
    )
    for name in ARMS:
        subprocess.run(
            [sys.executable, "-Bs", str(HERE / "run.py"), task, str(out), str(source), name],
            check=True,
        )
        audit = json.loads((out / (name + ".json")).read_bytes())
        require(record["identity"] == audit["identity"], "runtime")
        require(record.setdefault("output", audit["output"]) == audit["output"], "audit mismatch")
        record["audit"][name] = audit["row"]
    for i, seq in enumerate(schedule(task)):
        rows = {}
        for name in seq:
            row, output = visit(task, name, paths, guide, False)
            require(output == record["output"], "measurement mismatch")
            rows[name] = row
        record["rounds"].append(dict(index=i, order=seq, entries=rows))
    require(
        host() == record["host"]
        and manifest() == record["sources"]
        and identity() == record["identity"],
        "drift",
    )
    require([sha(p) for p in paths] == list(names.values()), "file changed")
    save(out / "result.json", record)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), *sys.argv[4:])

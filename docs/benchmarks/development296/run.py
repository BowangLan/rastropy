"""One warm process for paired times, separate interpreters for memory and dispatch."""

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
from astropy.visualization import AsymmetricPercentileInterval
from astropy.visualization.scripts.fits2bitmap import fits2bitmap
from photutils import datasets
from PIL import Image
from study import ARMS, HERE, check, inputs, manifest, order, require, sha

import rastropy as rt
from benchmarks.photutils_aperture import build_aperture
from docs.benchmarks.development275.schedule import host
from examples.ccd_previews import previews
from rastropy import _native


def digest(a):
    return hashlib.sha256(a).hexdigest()


def bind():
    return (
        AsymmetricPercentileInterval.get_limits,
        Header.fromstring,
        _ImageBaseHDU._get_scaled_image_data,
        datasets.make_model_image,
    )


def identity():
    return dict(
        binary=sha(Path(_native.__file__)),
        versions={
            k: importlib.metadata.version(k)
            for k in ("numpy", "scipy", "astropy", "matplotlib", "photutils", "pillow")
        },
        affinity=sorted(os.sched_getaffinity(0)),
    )


def prepare(task, folder):
    files = [folder / k for k in inputs(task)]
    for path, expected in zip(files, inputs(task).values(), strict=True):
        require(sha(path) == expected, "input " + path.name)
    guide = build_aperture("medium", files[0]) if task == "guide" else None
    return files, guide


def visit(task, arm, folder, context, audit=False):
    paths, guide = context
    target = folder / (task + "-" + arm + ".png")
    require(not target.exists(), "output collision")
    audit_ctx = rt.capture_dispatch() if audit else nullcontext({})
    gc.collect()
    before = bind()
    inner = None
    with warnings.catch_warnings(record=True) as messages, audit_ctx as counts:
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with ExitStack() as stack:
            if arm in ("previous", "current"):
                if guide:
                    stack.enter_context(rt.accelerate_gaussians(photutils=True))
                else:
                    stack.enter_context(rt.accelerate_fits())
            if arm == "current":
                stack.enter_context(rt.accelerate_image_limits())
            if guide:
                values = guide.reference()
            elif task == "bitmap":
                status = fits2bitmap(paths[0], out_fn=target, stretch="sqrt", percent=99.0)
            else:
                cuts, inner = previews(paths, target, overscan=32 if task == "overscan" else 0)
        wall = time.perf_counter_ns() - start
        cpu = time.process_time_ns() - cpu
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if guide:
        output = {
            k: dict(shape=list(v.shape), dtype=v.dtype.str, sha256=digest(v.tobytes()))
            for k, v in values.items()
        }
    else:
        with Image.open(target) as image:
            output = dict(
                png=sha(target),
                mode=image.mode,
                dimensions=list(image.size),
                pixels=digest(image.tobytes()),
            )
        if task == "bitmap":
            require(status is None, "converter status")
        else:
            output["cuts"] = [list(pair) for pair in cuts]
        target.unlink()
    return dict(
        task=task,
        arm=arm,
        audit=audit,
        wall=wall,
        cpu=cpu,
        rss=rss,
        inner=inner,
        output=output,
        warnings=[[w.category.__name__, str(w.message)] for w in messages],
        restored=before == bind(),
        calls={":".join(k): v for k, v in counts.items()},
    )


def save(path, obj):
    with path.open("x") as stream:
        json.dump(obj, stream, sort_keys=True, allow_nan=False, separators=(",", ":"))
        stream.write("\n")


def main(task, folder, source, arm=None):
    require(_native.build_info()["profile"] == "release" and __debug__, "release required")
    context = prepare(task, source)
    if arm is not None:
        row = visit(task, arm, folder, context, True)
        save(folder / (arm + ".json"), dict(row=row, identity=identity()))
        return
    folder.mkdir()
    stamp = host()
    run = dict(
        task=task,
        host=stamp,
        sources=manifest(),
        identity=identity(),
        inputs=inputs(task),
        audit={},
        rounds=[],
    )
    for name in ARMS:
        subprocess.run(
            [sys.executable, "-Bs", str(HERE / "run.py"), task, str(folder), str(source), name],
            check=True,
        )
        entry = json.loads((folder / (name + ".json")).read_bytes())
        require(entry["identity"] == run["identity"], "worker runtime")
        run["audit"][name] = entry["row"]
        expected = run["audit"]["stock"]["output"]
        check(task, name, entry["row"], expected, True)
        print(task, name, "audit", entry["row"]["calls"], flush=True)
    for i, sequence in enumerate([list(ARMS), *order(task)]):
        entries = {}
        for name in sequence:
            row = visit(task, name, folder, context)
            check(task, name, row, expected, False)
            entries[name] = row
        run["rounds"].append(dict(order=sequence, entries=entries))
        print(task, i, *[f"{entries[a]['wall'] / 1e9:.4f}" for a in ARMS], flush=True)
    require(
        host() == stamp and run["sources"] == manifest() and run["identity"] == identity(), "drift"
    )
    prepare(task, source)
    save(folder / "result.json", run)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), *sys.argv[4:])

"""Measure ZScale calls and full FITS-to-PNG contact sheets on one CPU using isolated workers."""

import gc
import io
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import contextmanager, nullcontext, redirect_stdout
from pathlib import Path

import astropy
import numpy as np
import PIL
from astropy.config import configuration
from astropy.io import fits
from astropy.io.fits import card, convenience, file, header
from astropy.io.fits.hdu import base, hdulist, image, table
from astropy.utils import data
from astropy.visualization import interval
from PIL import Image, PngImagePlugin

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development375.outcome import action, projection, source
from docs.benchmarks.development375.study import (
    SOURCES,
    VERSIONS,
    accelerated,
    arms,
    mode,
    orders,
    reads,
    route,
    scales,
    truth,
)
from docs.benchmarks.development375.tasks import BATCH, HERE, TASKS, identity

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def sources():
    return {path: sha(ROOT / path) for path in SOURCES}


def bindings():
    return (
        fits.getdata,
        convenience.getdata,
        fits.open,
        vars(fits.Header)["fromstring"],
        image._ImageBaseHDU._scale_data,
        image._ImageBaseHDU._get_scaled_image_data,
        interval.AsymmetricPercentileInterval.get_limits,
        interval.ZScaleInterval.get_limits,
    )


def wheel_id(folder):
    (wheel,) = (folder / "wheels").glob("*.whl")
    (lib,) = (folder / "site/rastropy").glob("_native*.so")
    return dict(wheel=sha(wheel), native=sha(lib))


@contextmanager
def both(api):
    with api.accelerate_fits(), api.accelerate_image_limits():
        yield


def scope(api, arm):
    if api is None:
        return nullcontext()
    if mode(arm) == "combo":
        return both(api)
    if reads(arm):
        return api.accelerate_fits()
    require(scales(arm), "scope")
    return api.accelerate_image_limits()


def expected(folder, tier):
    return {**truth(tier), "answer": json.loads((folder / "expected.json").read_bytes())[tier]}


def collect(source, ref, arm, api, trace, tier, target):
    expected = canonical(ref["answer"])
    before = bindings()
    repeat = BATCH[tier]
    control = mode(arm) == "manual"
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as notes,
        api.capture_dispatch() if api and trace else nullcontext() as audit,
    ):
        warnings.simplefilter("always")
        wall = cpu = 0
        for _ in range(repeat):
            require(not target.exists(), "existing output")
            stream = io.StringIO()
            with redirect_stdout(stream):
                c, t = CPU(), WALL()
                with scope(api, arm):
                    result = action(tier, source, target, control)
                elapsed = WALL() - t
                cost = CPU() - c
            require(not stream.getvalue() and not stream.closed, "unexpected output")
            require(canonical(projection(tier, result, target)) == expected, "image result")
            stream.close()
            require(bindings() == before, "scope restoration")
            del result
            wall += elapsed
            cpu += cost
        require(not notes, "unexpected warnings")
    return dict(
        wall=wall,
        cpu=cpu,
        batch=repeat,
        output=digest(canonical(ref)),
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        calls={"|".join(k): v for k, v in (audit or {}).items()},
    )


def worker(folder, tier, arm):
    require(arm in arms(tier) and __debug__, "worker")
    versions = [astropy.__version__, np.__version__, PIL.__version__]
    require(versions == VERSIONS, "stack")
    data.conf.allow_internet = False
    original = bindings()
    api = build = wheel = None
    if accelerated(arm):
        import rastropy as api
        from rastropy import _native

        require(
            Path(_native.__file__).resolve().is_relative_to((folder / "site").resolve()), "wheel"
        )
        build = _native.build_info()
        wheel = wheel_id(folder)
        require(build["profile"] == "release" and not build["fast_math"], "release")
        with scope(api, arm):
            changes = [a is not b for a, b in zip(bindings(), original, strict=True)]
            require(changes == [False] * 3 + [reads(arm)] * 3 + [scales(arm)] * 2, "scope bindings")
    else:
        require("rastropy" not in sys.modules, "reference imported Rastropy")
    require(bindings() == original, "binding drift")
    ref = expected(folder, tier)
    data_in = source(folder, tier, ref["pixels"])
    target = folder / f"result-{os.getpid()}.png"
    modules = (
        interval,
        Image,
        PngImagePlugin,
        card,
        configuration,
        convenience,
        file,
        header,
        base,
        hdulist,
        image,
        table,
        np._core._multiarray_umath,
    )
    info = dict(
        pid=os.getpid(),
        host=host(),
        inputs=identity(folder, TASKS[tier]),
        reference={m.__name__: sha(Path(m.__file__)) for m in modules},
        versions=versions,
        wheel=wheel,
        build=build,
    )
    print(canonical(info).decode(), flush=True)
    for i, line in enumerate(sys.stdin):
        if line == "stop\n":
            return
        trace = i == 0
        require(line == ("trace\n" if trace else "start\n"), "visit order")
        sample = collect(data_in, ref, arm, api, trace, tier, target)
        require(sample["calls"] == (route(arm, tier) if trace else {}), "dispatch")
        require(bindings() == original, "binding restoration")
        require(api or "rastropy" not in sys.modules, "reference isolation")
        print(canonical(sample).decode(), flush=True)
    raise ValueError("early shutdown")


def run(folder, tier):
    require(tier in TASKS and "rastropy" not in sys.modules, "parent")
    target = folder / "records" / f"{tier}.json"
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "existing measurements")
    ref = expected(folder, tier)
    workers = arms(tier)
    gate = digest(canonical(ref))
    doc = dict(
        tier=tier,
        answer=ref["answer"],
        host=host(),
        sources=sources(),
        workers={},
        gate=gate,
        samples=[],
    )
    procs = {}

    def visit(arm, trace=False):
        proc = procs[arm]
        proc.stdin.write("trace\n" if trace else "start\n")
        proc.stdin.flush()
        sample = read(proc)
        require(sample["output"] == gate, f"output drift {arm}")
        require(sample["calls"] == (route(arm, tier) if trace else {}), f"dispatch {arm}")
        return sample

    try:
        for arm in workers:
            paths = [str(ROOT)]
            if accelerated(arm):
                paths.insert(0, str(folder / "site"))
            child = subprocess.Popen(
                [sys.executable, "-Bs", str(HERE / "run.py"), str(folder), tier, arm],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            procs[arm] = child
            info = doc["workers"][arm] = read(child)
            require(info["host"] == doc["host"] and info["inputs"] == ref["inputs"], "worker")
            require(info["reference"] == doc["workers"][workers[0]]["reference"], "reference")
        doc["warmup"] = {arm: visit(arm, True) for arm in workers}
        print(tier, "all warm-ups matched", flush=True)
        for i, order in enumerate(orders(tier), 1):
            doc["samples"].append(dict(order=order, arms={arm: visit(arm) for arm in order}))
            print(tier, i, "verified", flush=True)
        for p in procs.values():
            p.stdin.write("stop\n")
            p.stdin.flush()
            require(p.wait(timeout=60) == 0, "shutdown")
    finally:
        for p in procs.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    require(wheel_id(folder) == doc["workers"]["current"]["wheel"], "binary drift")
    require(host() == doc["host"] and sources() == doc["sources"], "source drift")
    require(
        identity(folder, TASKS[tier]) == ref["inputs"] and expected(folder, tier) == ref,
        "input drift",
    )
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    folder, tier = Path(sys.argv[1]).resolve(), sys.argv[2]
    if len(sys.argv) == 3:
        run(folder, tier)
    else:
        worker(folder, tier, sys.argv[3])

"""Measure only the display method in four persistent, prewarmed interpreters."""

import gc
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import ExitStack, nullcontext
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import numpy as np
from matplotlib.colorizer import Colorizer
from matplotlib.colors import Colormap, Normalize

from benchmarks import m17
from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha
from docs.benchmarks.development291.observe import reference
from docs.benchmarks.development352.run import VERSIONS
from docs.benchmarks.development356 import worker
from docs.benchmarks.development356.run import ARMS, builds, canonical, sources

BATCH = 4
EXTRA = (
    ".github/workflows/m17-warm.yml",
    *("docs/benchmarks/development356/" + k for k in ("warm.py", "warm.sh", "WARM.md")),
)


def files():
    return {**sources(), **{k: sha(ROOT / k) for k in EXTRA}}


def order():
    return [list(ARMS), *orders(ARMS, 6)]


def prepare(out, tier):
    check = m17.observe

    def save(result, *args):
        report = check(result, *args)
        np.save(out / "coadd.npy", result[0]["array"], allow_pickle=False)
        return report

    with patch.object(m17, "observe", save):
        worker.run(out / "site", out / "inputs", "stock", tier, False)


def serve(out, tier, arm):
    original = Colorizer.to_rgba, Colormap.__call__
    scoped = arm in ARMS[2:]
    if scoped:
        import rastropy as rt
        from rastropy import _image_rendering

        require(
            _image_rendering._supported() and rt._native.build_info()["profile"] == "release",
            "backend",
        )
        require(out / "site" in Path(rt._native.__file__).resolve().parents, "wheel")
    require({k: version(k) for k in VERSIONS} == VERSIONS, "versions")
    require(("rastropy" in sys.modules) == scoped, "import")
    image = np.load(out / "coadd.npy", allow_pickle=False)
    src = reference(tier)["mosaic"]["arrays"]["ordinary.array"]
    rgba = Colorizer(cmap="viridis", norm=Normalize(600, 800))
    rgba.cmap.get_bad()

    def check_input():
        require(
            list(image.shape) == src["shape"]
            and image.dtype.str == src["dtype"]
            and m17.digest(image.view("u1")) == src["sha256"],
            "coadd",
        )

    check_input()
    gc.collect()
    gc.disable()
    for i, line in enumerate(sys.stdin):
        require(int(line) == i, "visit index")
        clocks = []
        digest = None
        with (
            warnings.catch_warnings(record=True) as seen,
            rt.capture_dispatch() if scoped and not i else nullcontext({}) as calls,
        ):
            warnings.simplefilter("always")
            for _ in range(BATCH):
                cpu = time.process_time_ns()
                start = time.perf_counter_ns()
                with (
                    rt.accelerate_image_rendering(fused=arm == "current")
                    if scoped
                    else nullcontext()
                ):
                    result = rgba.to_rgba(image)
                elapsed = time.perf_counter_ns() - start
                clocks.append([elapsed, time.process_time_ns() - cpu])
                require(
                    type(result) is np.ndarray
                    and result.shape == (*image.shape, 4)
                    and result.dtype.str == "<f8"
                    and result.flags.owndata
                    and result.flags.c_contiguous
                    and result.flags.writeable,
                    "RGBA",
                )
                actual = m17.digest(result.view("u1"))
                require(digest is None or actual == digest, "drift")
                digest = actual
                del result
        check_input()
        require(
            not seen and original == (Colorizer.to_rgba, Colormap.__call__),
            "warnings or restoration",
        )
        print(
            json.dumps(
                dict(
                    arm=arm,
                    clocks=clocks,
                    digest=digest,
                    rss=resource.getrusage(0).ru_maxrss,
                    cpus=sorted(os.sched_getaffinity(0)),
                    calls=[[*k, v] for k, v in sorted(calls.items())],
                )
            ),
            flush=True,
        )


def validate(row, arm, i, digest, cpus):
    method = "matplotlib.Colorizer.to_rgba" if arm == "current" else "matplotlib.Colormap"
    require(
        row["calls"] == ([[method, "rust", "float", BATCH]] if arm in ARMS[2:] and not i else []),
        "dispatch",
    )
    require(row["cpus"] == cpus and row["arm"] == arm and row["digest"] == digest, "arm or bytes")
    require(
        len(row["clocks"]) == BATCH
        and all(
            len(pair) == 2 and all(type(t) is int and t > 0 for t in pair) for pair in row["clocks"]
        )
        and row["rss"] > 0,
        "measurements",
    )


def run(out, tier):
    plan = dict(
        host=host(),
        builds=builds(out),
        sources=files(),
        tier=tier,
        run=os.environ.get("GITHUB_RUN_ID"),
    )
    prepare(out, tier)
    visits = []
    digest = None
    with ExitStack() as stack:
        workers = {}
        for a in ARMS:
            paths = [out / "site", ROOT] if a in ARMS[2:] else [ROOT]
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
            workers[a] = stack.enter_context(
                subprocess.Popen(
                    [sys.executable, "-sB", __file__, out, tier, a],
                    env=env,
                    text=True,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                )
            )
            # Close every input before waiting on any worker during unwinding.
            stack.callback(workers[a].stdin.close)
        for i, sequence in enumerate(order()):
            entries = {}
            for arm in sequence:
                proc = workers[arm]
                print(i, file=proc.stdin, flush=True)
                row = json.loads(proc.stdout.readline())
                if digest is None:
                    digest = row["digest"]
                validate(row, arm, i, digest, plan["host"]["cpus"])
                entries[arm] = row
            visits.append(dict(index=i, order=sequence, entries=entries))
        for proc in workers.values():
            proc.stdin.close()
            require(proc.wait() == 0, "worker failure")
    require(
        plan["host"] == host() and files() == plan["sources"] and builds(out) == plan["builds"],
        "identity",
    )
    (out / "run.json").write_bytes(canonical(dict(plan=plan, rounds=visits)) + b"\n")


if __name__ == "__main__":
    folder, case, *role = sys.argv[1:]
    if role:
        serve(Path(folder), case, *role)
    else:
        run(Path(folder), case)

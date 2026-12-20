"""Run four isolated workers. Compare all partitions and detections before recording times."""

import gc
import importlib
import os
import platform
import resource
import subprocess
import sys
from pathlib import Path

import astropy
import numpy as np
from astropy.stats import bayesian_blocks
from astropy.utils import data

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.variability.neowise import FROZEN
from docs.benchmarks.variability.study import (
    ACCELERATED,
    ARMS,
    HERE,
    SIZES,
    n_sources,
    schedule,
    sources,
    verify,
    verify_round,
)
from docs.benchmarks.variability.visit import batch_hash, visit
from examples.neowise_blocks import visits


def wheel(out):
    (archive,) = (out / "wheels").glob("*.whl")
    (lib,) = (out / "site/rastropy").glob("_native*.so")
    return dict(wheel=sha(archive), native=sha(lib))


def worker(out, tier, arm):
    require(__debug__ and arm in ARMS and "rastropy" not in sys.modules, "worker")
    data.conf.allow_internet = False
    bb = importlib.import_module("astropy.stats.bayesian_blocks")
    original = bb.PointMeasures.fit
    template = visits(FROZEN)
    require(len(template[0]) == 22 and sum(template[-1]) == 277, "observing template")
    info = dict(
        host=host(),
        pid=os.getpid(),
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        reference={m.__name__: sha(Path(m.__file__)) for m in (bb, np._core._multiarray_umath)},
        template=batch_hash(template[:3]).hex(),
        native=None,
        build=None,
    )
    api = None
    if arm in ACCELERATED:
        import rastropy as api
        from rastropy import _native
        from rastropy.stats import bayesian_blocks as blocks

        binary = Path(_native.__file__).resolve()
        require(binary.is_relative_to((out / "site").resolve()), "wrong extension")
        info.update(native=sha(binary), build=_native.build_info())
        require(info["build"]["profile"] == "release" and not info["build"]["fast_math"], "release")
    else:
        blocks = bayesian_blocks
    print(canonical(info).decode(), flush=True)
    for i, line in enumerate(sys.stdin):
        if line == "stop\n":
            return
        require(line == f"{i}\n", "order")
        gc.collect()
        result, times, rust = visit(template, SIZES[tier][0], i, blocks, api)
        require(
            bb.PointMeasures.fit is original and bb.bayesian_blocks is bayesian_blocks, "binding"
        )
        require(api or "rastropy" not in sys.modules, "isolation")
        require(
            host() == info["host"] and info["template"] == batch_hash(template[:3]).hex(), "drift"
        )
        values = dict(
            timings=times,
            rust=rust,
            kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            digest=digest(canonical(result)),
        )
        print(canonical([result, values]).decode(), flush=True)
    raise ValueError("missing shutdown")


def run(out, tier):
    require(__debug__ and "rastropy" not in sys.modules, "parent")
    target = out / "records" / f"{tier}.json"
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "existing result")
    info = dict(
        tier=tier,
        host=host(),
        sources=sources(),
        binaries=wheel(out),
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        size=n_sources(tier),
    )
    doc = dict(**info, workers={}, rounds=[], complete=False)
    print("Machine", canonical(info).decode(), flush=True)
    children = {}
    try:
        for arm in ARMS:
            search = [out / "site", ROOT] if arm in ACCELERATED else [ROOT]
            proc = children[arm] = subprocess.Popen(
                [sys.executable, "-BPs", str(HERE / "run.py"), str(out), tier, arm],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, search))),
                cwd=out,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            record = doc["workers"][arm] = read(proc)
            require(
                record["host"] == info["host"]
                and record["versions"] == ["3.12.16", "7.2.4", "2.5.5"],
                "worker stack",
            )
            require(record["reference"] == doc["workers"]["stock"]["reference"], "modules")
        with (out / f"{tier}.jsonl").open("xb") as journal:
            journal.write(canonical(doc) + b"\n")
            for i, order in enumerate(schedule(tier)):
                row = dict(order=order, draw=i, warmup=i == 0, arms={})
                for arm in order:
                    proc = children[arm]
                    proc.stdin.write(f"{i}\n")
                    proc.stdin.flush()
                    result, values = read(proc)
                    require(
                        result == row.setdefault("outcome", result), (tier, i, arm, "output drift")
                    )
                    row["arms"][arm] = values
                    print(
                        tier,
                        i,
                        arm,
                        "matched",
                        round(sum(v[0] for v in values["timings"]) / 1e9, 4),
                        "s",
                        flush=True,
                    )
                verify_round(row, tier, i, order)
                doc["rounds"].append(row)
                journal.write(canonical(row) + b"\n")
                journal.flush()
        for proc in children.values():
            proc.stdin.write("stop\n")
            proc.stdin.flush()
            require(proc.wait(timeout=60) == 0, "shutdown")
    finally:
        for proc in children.values():
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    require(
        host() == doc["host"] and sources() == doc["sources"] and wheel(out) == doc["binaries"],
        "changed host, source or wheel",
    )
    doc["complete"] = True
    verify(doc)
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")
    print(tier, "complete", sha(target), flush=True)


if __name__ == "__main__":
    folder, tier = Path(sys.argv[1]).resolve(), sys.argv[2]
    if len(sys.argv) == 4:
        worker(folder, tier, sys.argv[3])
    else:
        run(folder, tier)

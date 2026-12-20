"""One CPU, six isolated processes. Compare every answer before accepting a round."""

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
import scipy
from astropy.stats import bayesian_blocks
from astropy.utils import data

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.gaussian_pruning import long, study
from docs.benchmarks.populations import run as original
from docs.benchmarks.populations.visit import signature


def worker(out, case, arm):
    # For the original eight inputs reuse the original worker unchanged.
    engine = study.ARM[arm]
    if case not in study.LONG:
        return original.worker(out, case, "rust" if engine else "stock")
    require("rastropy" not in sys.modules, "unexpected import")
    data.conf.allow_internet = False
    bb = importlib.import_module("astropy.stats.bayesian_blocks")
    prepared = signature(long.samples(case))
    binding = bb.PointMeasures.fit
    api = None
    blocks = bayesian_blocks
    info = dict(
        host=host(),
        pid=os.getpid(),
        versions=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            scipy.__version__,
        ],
        reference={m.__name__: sha(Path(m.__file__)) for m in (bb, np._core._multiarray_umath)},
        input=prepared,
        native=None,
        build=None,
    )
    if engine:
        import rastropy as api
        from rastropy import _native
        from rastropy.stats import bayesian_blocks as blocks

        lib = Path(_native.__file__).resolve()
        require(lib.is_relative_to((out / "site").resolve()), "extension location")
        info.update(native=sha(lib), build=_native.build_info())
    print(canonical(info).decode(), flush=True)
    for i, line in enumerate(sys.stdin):
        if line == "stop\n":
            return
        require(line == f"{i}\n", "order")
        gc.collect()
        result, times, rust = long.visit(out / f"intervals-{i}.ecsv", case, blocks, api, prepared)
        require(
            bb.PointMeasures.fit is binding and bb.bayesian_blocks is bayesian_blocks, "bindings"
        )
        require(api or "rastropy" not in sys.modules, "isolation")
        require(host() == info["host"], "host drift")
        summary = dict(
            timings=times,
            rust=rust,
            kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            digest=digest(canonical(result)),
        )
        print(canonical([result, summary]).decode(), flush=True)
    raise ValueError("no shutdown")


def start(out, case, arm):
    engine = study.ARM[arm]
    folder = out / "workers" / case / arm
    folder.mkdir(parents=True)
    (folder / "data").symlink_to(out / "data", target_is_directory=True)
    search = [ROOT]
    if engine:
        installed = out / engine / "site"
        (folder / "site").symlink_to(installed, target_is_directory=True)
        search.insert(0, installed)
    return subprocess.Popen(
        [sys.executable, "-BPs", str(study.HERE / "run.py"), str(folder), case, arm],
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, search))),
        cwd=folder,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        bufsize=1,
    )


def identities(out, case):
    return dict(
        case=case,
        host=host(),
        sources=study.sources(),
        baseline=study.BASELINE,
        reverse_sha256=sha(out / "prior/rust/src/measure_blocks.rs"),
        binaries={engine: original.wheel(out / engine) for engine in ("reverse", "adaptive")},
        inputs=study.inputs(out / "data", case),
    )


def run(out, case):
    require(__debug__ and case in study.BATCH and "rastropy" not in sys.modules, "parent")
    target = out / "records" / f"{case}.json"
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "already measured")
    info = identities(out, case)
    doc = dict(
        **info,
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        workers={},
        rounds=[],
        complete=False,
    )
    children = {}
    expected = None
    count = study.BATCH[case]
    try:
        for arm in study.ARM:
            proc = children[arm] = start(out, case, arm)
            meta = doc["workers"][arm] = read(proc)
            require(meta["host"] == doc["host"] and meta["versions"] == study.base.STACK, "worker")
            require(meta["input"] == doc["workers"]["stock"]["input"], "sample changed")
        with (out / f"{case}.jsonl").open("xb") as journal:
            journal.write(canonical(doc) + b"\n")
            for i, order in enumerate(study.schedule()):
                row = dict(index=i, order=order, warmup=i == 0, arms={})
                for arm in order:
                    proc = children[arm]
                    records = row["arms"][arm] = []
                    for j in range(count):
                        proc.stdin.write(f"{i * count + j}\n")
                        proc.stdin.flush()
                        result, values = read(proc)
                        if expected is None:
                            study.verify_outcome(case, result)
                            doc["outcome"] = expected = result
                        require(result == expected, (case, i, arm, j, "output changed"))
                        records.append(values)
                study.verify_frame(case, row, digest(canonical(expected)), i)
                doc["rounds"].append(row)
                journal.write(canonical(row) + b"\n")
                journal.flush()
                print(case, i, "matched", flush=True)
        for child in children.values():
            child.stdin.write("stop\n")
            child.stdin.flush()
            require(child.wait(timeout=60) == 0, "unexpected shutdown")
    finally:
        for child in children.values():
            if child.poll() is None:
                child.kill()
                child.wait()
    require(info == identities(out, case), "drift")
    doc["complete"] = True
    study.verify(doc)
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")
    print(case, sha(target), flush=True)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    workload = sys.argv[2]
    if len(sys.argv) == 4:
        worker(folder, workload, sys.argv[3])
    else:
        run(folder, workload)

"""Search each rounded grid with stock Astropy and Rastropy in separate processes."""

import gc
import json
import os
import platform
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl, core, methods
from astropy.utils import data

from docs.benchmarks.bls_precision import study
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.run import wheel
from docs.benchmarks.eclipse_grid.study import ARMS, REFERENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import outcome, snapshot
from docs.benchmarks.keller_sample.archive import HERE
from docs.benchmarks.keller_sample.scoring import labels, score
from docs.benchmarks.keller_sample.worker import bindings
from examples import keller_population as app

CPU = time.process_time_ns
WALL = time.perf_counter_ns


def run_band(name, t, flux, band, api):
    a, b = CPU(), WALL()
    model, original, w, df = app.prepare(t, flux, band)
    p, projection = study.projection(original, df)
    del original
    c, d = WALL(), CPU()
    before = snapshot(model, t, flux, p, w)
    e, f = CPU(), WALL()
    ctx = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with ctx:
        answer = app.peak(model, t, p, w)
    candidate = app.candidate(answer)
    g, h = WALL(), CPU()
    # Access the reference period only for the subsequent scoring and validation.
    inputs = (model, t, flux, p, w, df, labels(name)["keller"], None)
    values = outcome(inputs, answer, before)
    values["candidate"] = candidate
    values["projection"] = projection
    route = None
    if api:
        route = [ctx.accepted, ctx.declined, ctx.last_workers, ctx.restored]
        require(route == [1, 0, 1, True], "native dispatch and restoration")
    clocks = dict(grid=[c - b, d - a], search=[g - f, h - e], route=route)
    return values, clocks


def worker(name, arm, site, smoke=False):
    require(__debug__ and arm in ARMS and "rastropy" not in sys.modules, "worker isolation")
    data.conf.allow_internet = False
    machine = host()
    original = bindings()
    api = binary = build = None
    if arm not in REFERENCE:
        import rastropy as api
        from rastropy import _native

        lib = Path(_native.__file__).resolve()
        require(lib.is_relative_to(site.resolve()), "installed release")
        binary = sha(lib)
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "optimization")
    stack = dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            m.__name__: sha(Path(m.__file__))
            for m in (core, _impl, methods, np._core._multiarray_umath)
        },
    )
    require(stack["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "pinned stack")
    gc.collect()
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        a, b = CPU(), WALL()
        t, flux, error = app.read(HERE / "epochs.csv", name)
        initial = app.cuts(flux, error)
        c, d = WALL(), CPU()
        if smoke:
            # Local plumbing test, never a scientific result.
            t = t * (6.0 / t[-1])
        clocks = dict(read=[c - b, d - a])
        bands = {}
        for band in app.BANDS:
            bands[band], clocks[band] = run_band(name, t, flux, band, api)
            require(bindings() == original, "changed bindings")
        science = dict(
            name=name, smoke=smoke, initial=initial, bands=bands, decision=score(name, bands)
        )
    require(not notes, [(n.category.__name__, str(n.message)) for n in notes])
    require(api or "rastropy" not in sys.modules, "reference isolation")
    require(host() == machine, "worker machine")
    entry = dict(
        arm=arm,
        clocks=clocks,
        kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        output=digest(canonical(science)),
    )
    return dict(host=machine, stack=stack, native=binary, build=build, visit=entry, science=science)


def run(folder, index, smoke=False):
    require("rastropy" not in sys.modules and __debug__, "parent isolation")
    raw = folder / "records"
    raw.mkdir(exist_ok=True)
    mode = "smoke" if smoke else "full"
    key = f"cast{index:02d}" if not smoke else "practice"
    target = raw / (key + ".json")
    require(not target.exists(), "existing result")
    name = study.base.TARGETS[index]
    source = study.sources()
    machine = host()
    binaries = wheel(folder)
    doc = dict(
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        shard=index % study.FOLDS,
        host=machine,
        sources=source,
        binaries=binaries,
        index=index,
        order=study.order(index),
        visits=[],
        complete=False,
    )
    print("Target", index, name, canonical(doc).decode(), flush=True)
    with (raw / (key + ".jsonl")).open("xb") as journal:
        journal.write(canonical(doc) + b"\n")
        for arm in doc["order"]:
            paths = [ROOT] if arm in REFERENCE else [folder / "site", ROOT]
            cmd = [
                sys.executable,
                "-BPs",
                str(study.HERE / "run.py"),
                "worker",
                name,
                arm,
                str(folder / "site"),
                mode,
            ]
            result = subprocess.check_output(
                cmd, cwd=folder, env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
            )
            journal.write(result)
            journal.flush()
            r = json.loads(result)
            require(canonical(r) + b"\n" == result and r["host"] == machine, "worker")
            require(doc.setdefault("stack", r["stack"]) == r["stack"], "reference modules")
            if arm in REFERENCE:
                require(r["native"] is r["build"] is None, "stock")
            else:
                require(r["native"] == binaries["native"], "binary")
                require(doc.setdefault("build", r["build"]) == r["build"], "build")
            require(
                doc.setdefault("science", r["science"]) == r["science"], "scientific disagreement"
            )
            study.base.verify_science(r["science"], index, smoke)
            visit = r["visit"]
            study.base.verify_visit(visit, arm, digest(canonical(doc["science"])))
            doc["visits"].append(visit)
            require(
                host() == machine and study.sources() == source and wheel(folder) == binaries,
                "drift",
            )
            print(index, arm, "matched both grids", flush=True)
    doc["complete"] = True
    study.verify(doc, index, full=True, smoke=smoke)
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")
    print(key, "complete", sha(target), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "worker":
        name, arm, site, mode = sys.argv[2:]
        require(mode in ("smoke", "full"), "mode")
        print(canonical(worker(name, arm, Path(site), mode == "smoke")).decode())
        sys.exit(0)
    out, task = Path(sys.argv[1]).resolve(), sys.argv[2]
    if task == "smoke":
        run(out, 0, True)
    else:
        require(task in map(str, range(study.FOLDS)), "shard")
        for i in range(int(task), len(study.base.TARGETS), study.FOLDS):
            run(out, i)

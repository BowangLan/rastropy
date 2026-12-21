"""Run a single fresh observation. Neither Astropy control imports Rastropy."""

import argparse
import gc
import importlib
import os
import platform
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

from astropy.stats.bayesian_blocks import Events, PointMeasures
from astropy.timeseries.periodograms.bls import _impl, methods
from astropy.utils import data

from docs.benchmarks.astropy8_cost import study
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid import worker as bls
from docs.benchmarks.infrared_survey import check
from examples import infrared_search as ir
from examples import keller_population as keller

MODULES = (
    "astropy.stats.bayesian_blocks",
    "astropy.timeseries.periodograms.bls.core",
    "astropy.timeseries.periodograms.bls.methods",
    "astropy.timeseries.periodograms.bls._impl",
    "astropy.io.fits",
    "numpy._core._multiarray_umath",
)


def pinned():
    if sys.platform == "linux":
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    data.conf.allow_internet = False


def processor(info):
    fields = {}
    for line in info.splitlines():
        key, _, value = line.partition(":")
        if value.strip():
            fields.setdefault(key.strip(), value.strip())
    if "model name" in fields:
        return fields["model name"]
    names = ("CPU implementer", "CPU architecture", "CPU variant", "CPU part", "CPU revision")
    require("CPU implementer" in fields and "CPU part" in fields, "unknown ARM processor")
    return " / ".join(f"{name} {fields[name]}" for name in names if name in fields)


def environment():
    linux = sys.platform == "linux"
    if linux:
        cpu = processor(Path("/proc/cpuinfo").read_text())
        affinity = sorted(os.sched_getaffinity(0))
    else:
        cpu = subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
        affinity = None
    modules = {}
    for name in MODULES:
        path = Path(importlib.import_module(name).__file__).resolve()
        require(path.is_relative_to(Path(sys.prefix).resolve()), "module path")
        modules[name] = sha(path)
    env = dict(
        label=study.system(),
        system=platform.system(),
        machine=platform.machine(),
        kernel=platform.release(),
        cpu=cpu,
        affinity=affinity,
        versions=study.versions(),
        modules=modules,
        env={k: os.environ.get(k) for k in study.SETTINGS},
    )
    study.check_environment(env)
    return env


def bindings():
    return (
        Events.fit,
        PointMeasures.fit,
        ir.bayesian_blocks,
        _impl.bls_impl,
        methods.bls_impl,
        keller.BoxLeastSquares.power,
        keller.BoxLeastSquares.transit_mask,
    )


def clocks():
    return time.perf_counter_ns(), time.process_time_ns()


def rss():
    size = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(size) * (1024 if sys.platform == "linux" else 1)


def search(rt, practice):
    inputs = bls.prepare("smoke" if practice else "j1637")
    model, t, _, periods, widths = inputs[:5]
    initial = bls.snapshot(*inputs[:5])
    gc.collect()
    start = clocks()
    with rt.accelerate_transit_search(workers=1) if rt else nullcontext() as scope:
        result = keller.peak(model, t, periods, widths)
    end = clocks()
    peak = rss()
    if rt:
        require(
            (scope.accepted, scope.declined, scope.last_workers, scope.restored) == (1, 0, 1, True),
            "BLS route",
        )
    science = bls.outcome(inputs, result, initial)
    return science, dict(
        rss=peak, accepted=int(rt is not None), wall=end[0] - start[0], cpu=end[1] - start[1]
    )


def survey(rt, folder, dest):
    source = folder / "measurements.fits"
    expect = (folder / "inputs.json").read_bytes()
    require(not dest.exists(), "fresh output")
    gc.collect()
    start = clocks()
    parents, rows = ir.read(source)
    visits, selection = ir.prepare(parents, rows)
    pre = clocks()
    with rt.accelerate_bayesian_blocks() if rt else nullcontext():
        fitted = ir.fit(visits)
    post = clocks()
    choices, states = ir.detect(visits, fitted)
    ir.save(dest, choices)
    end = clocks()
    peak = rss()
    current = check.input_record(source, parents, rows, visits, selection)
    require(study.canonical(current) == expect, "input fingerprint")
    report = check.partitions(visits, fitted, states, choices)
    report["file"] = check.check_file(dest, choices)
    record = dict(rss=peak, accepted=report["fits"] if rt else 0)
    for i, c in enumerate(("wall", "cpu")):
        record[c] = end[i] - start[i]
        record["prepare_" + c] = pre[i] - start[i]
        record["fit_" + c] = post[i] - pre[i]
        record["finish_" + c] = end[i] - post[i]
    sample = {k: v for k, v in current.items() if k not in ("parents", "lengths")}
    sample.update(n=len(current["parents"]), identity=study.digest(current))
    return dict(inputs=sample, outputs=report), record


def visit(job, arm, folder, serial, practice=False):
    require(__debug__ and "rastropy" not in sys.modules, "startup")
    pinned()
    host = environment()
    before = bindings()
    engine = rt = None
    if arm not in study.eclipse.REFERENCE:
        import rastropy as rt

        engine = study.installation()
    require(before == bindings(), "import side effect")
    begin = study.stamp()
    with (
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() if rt else nullcontext() as trace,
    ):
        warnings.simplefilter("always")
        if job == "j1637":
            result, record = search(rt, practice)
        else:
            result, record = survey(rt, folder, folder / f"output{serial:02d}.csv")
    ended = study.stamp()
    if rt:
        if job == "infrared":
            require(
                dict(trace) == {("stats.bayesian_blocks", "rust", "measures"): 1610}, "survey route"
            )
        else:
            require(
                len(trace) == 1
                and all(
                    k[:2] == ("BoxLeastSquares.power", "rust") and v == 1 for k, v in trace.items()
                ),
                "BLS trace",
            )
    else:
        require("rastropy" not in sys.modules, "contaminated control")
    require(environment() == host and before == bindings(), "postconditions")
    record.update(
        job=job,
        arm=arm,
        pid=os.getpid(),
        start=begin,
        end=ended,
        engine=engine,
        serial=serial,
        environment=study.digest(host),
        restored=True,
        science=study.digest(result),
        warnings=[[w.category.__name__, str(w.message)] for w in log],
    )
    study.check_result(job, result, practice)
    study.check_visit(record, job, arm, host, engine)
    return dict(result=result, record=record)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("job", choices=study.SCENARIOS)
    cli.add_argument("arm", choices=study.ARMS)
    cli.add_argument("folder", type=Path)
    cli.add_argument("serial", type=int)
    cli.add_argument("--practice", action="store_true")
    sys.stdout.buffer.write(study.canonical(visit(**vars(cli.parse_args()))))

"""One isolated interpreter. Only the parent reads any astronomical labels."""

import gc
import importlib
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.stats import bayesian_blocks
from astropy.utils import data

from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_survey import check, signals
from examples import infrared_search as survey

WALL = time.perf_counter_ns
CPU = time.process_time_ns
ROUTE = ("stats.bayesian_blocks", "rust", "measures")


def clocks():
    return WALL(), CPU()


def visit(source, dest, expected, api, blocks, scoped, replicate=0):
    """Repeated full jobs. Performance observations are discarded for all permutations."""
    with (
        warnings.catch_warnings(record=True) as log,
        api.capture_dispatch() if api else nullcontext() as trace,
    ):
        warnings.simplefilter("always")
        begin = clocks()
        parents, rows = survey.read(source)
        visits, selection = survey.prepare(parents, rows)
        if replicate:
            visits = signals.shuffle(visits, replicate)
            before = check.arrays(*visits)
        pre = clocks()
        with api.accelerate_bayesian_blocks() if scoped else nullcontext():
            fitted = survey.fit(visits, blocks)
        post = clocks()
        choices, states = survey.detect(visits, fitted)
        survey.save(dest, choices)
        end = clocks()
        result = check.partitions(visits, fitted, states, choices)
        result["file"] = check.check_file(dest, choices)
        if replicate:
            require(result["samples"] == before, "shuffled inputs changed")
            visits = survey.prepare(parents, rows)[0]
        require(
            check.input_record(source, parents, rows, visits, selection) == expected,
            "input mutation",
        )
        require(result["fits"] == expected["fits"], "missing fit")
        require(not log, ("warnings", [str(w.message) for w in log]))
        if api:
            require(dict(trace) == {ROUTE: expected["fits"]}, ("route", trace))
    dest.unlink()
    times = {}
    for i, clock in enumerate(("wall", "cpu")):
        times[clock] = end[i] - begin[i]
        times["prepare_" + clock] = pre[i] - begin[i]
        times["fit_" + clock] = post[i] - pre[i]
        times["finish_" + clock] = end[i] - post[i]
    return (
        result,
        choices,
        dict(
            timings=times,
            rust=expected["fits"] if api else 0,
            kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            digest=digest(canonical(result)),
        ),
    )


def run(out, arm, mode):
    require(
        __debug__ and "rastropy" not in sys.modules and mode in ("stock", "direct", "scope"),
        "isolation",
    )
    data.conf.allow_internet = False
    bb = importlib.import_module("astropy.stats.bayesian_blocks")
    original = bb.PointMeasures.fit
    source = out / "inputs.fits"
    expected = check.initial(source)
    stamps = (bb, astropy.io.fits, np._core._multiarray_umath)
    record = dict(
        pid=os.getpid(),
        host=host(),
        mode=mode,
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        reference={m.__name__: sha(Path(m.__file__)) for m in stamps},
        inputs=digest(canonical(expected)),
        native=None,
        build=None,
    )
    blocks, api = bayesian_blocks, None
    if mode != "stock":
        import rastropy as api
        from rastropy import _native
        from rastropy.stats import bayesian_blocks as accelerated

        binary = Path(_native.__file__).resolve()
        require(binary.is_relative_to((out / "site").resolve()), "unexpected extension")
        record.update(native=sha(binary), build=_native.build_info())
        require(
            record["build"]["profile"] == "release" and not record["build"]["fast_math"], "release"
        )
        if mode == "direct":
            blocks = accelerated
    print(canonical(record).decode(), flush=True)
    count = 0
    for line in sys.stdin:
        if line == "stop\n":
            return
        token, value = line.split()
        replicate = int(value)
        if token == "round":
            require(replicate == count, "round")
            replicate = 0
            count += 1
        else:
            require(token == "shuffle" and replicate > 0, "command")
        gc.collect()
        payload = visit(
            source, out / f"out-{arm}.csv", expected, api, blocks, mode == "scope", replicate
        )
        require(
            bb.PointMeasures.fit is original and bb.bayesian_blocks is bayesian_blocks,
            "binding drift",
        )
        require(api or "rastropy" not in sys.modules, "stock")
        require(host() == record["host"], "changed host")
        print(canonical(payload).decode(), flush=True)
        del payload
    raise ValueError("missing shutdown")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3])

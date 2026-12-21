"""Rehearse or measure the generation, fits and decisions of one complete pass."""

import argparse
import gc
import os
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

from astropy.utils import data

from docs.benchmarks.development275.schedule import host, require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_alerts import audit, search, study
from docs.benchmarks.long_curve import worker as public


def measure(v, blocks):
    stamps = []

    def stamp():
        stamps.append((time.process_time_ns(), time.perf_counter_ns()))

    stamp()
    result = search.evaluate(v, blocks, stamp)
    stamp()
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    require(len(stamps) == 4, "two fitting markers")
    costs = {}
    for i, clock in enumerate(("cpu", "wall")):
        costs[clock] = stamps[-1][i] - stamps[0][i]
        for j, stage in enumerate(("prepare", "fit", "finish")):
            costs[stage + "_" + clock] = stamps[j + 1][i] - stamps[j][i]
    return result, dict(timings=costs, kib=peak)


def inspect(folder, arm, v, blocks, api):
    with api.capture_dispatch(details=True) if api else nullcontext({}) as trace:
        result = search.evaluate(v, blocks)
    audit.verify(v, result)
    raw, plain = audit.archive(result)
    with (folder / (arm + ".json.xz")).open("xb") as file:
        file.write(raw)
    return result, dict(
        dispatch=[[*k, v] for k, v in sorted(trace.items())], archive=digest(raw), raw=plain
    )


def run(folder, wheel, arm, examine, practice):
    require(__debug__ and "rastropy" not in sys.modules, "clean worker")
    data.conf.allow_internet = False
    state = public.bindings()
    machine = host()
    environment = public.environment()
    api, blocks, package = None, public.stock, None
    if arm not in study.prior.REFERENCE:
        import rastropy as api
        from rastropy.stats import bayesian_blocks as blocks

        package = study.calendar.package(wheel, practice)
    require(public.bindings() == state, "reference changed on import")
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        v = search.visits(practice)
        before = study.calendar.identity(v)
        gc.collect()
        if examine:
            result, extra = inspect(folder, arm, v, blocks, api)
        else:
            result, extra = measure(v, blocks)
        checks = audit.fingerprint(result)
        require(study.calendar.identity(v) == before, "original inputs changed")
        require(not seen, ("warnings", [str(r.message) for r in seen]))
    require(public.bindings() == state, "bindings changed")
    require(api or "rastropy" not in sys.modules, "stock contamination")
    require(host() == machine and public.environment() == environment, "runtime changed")
    return dict(
        pid=os.getpid(),
        host=machine,
        runtime=environment,
        package=package,
        arm=arm,
        audit=examine,
        input=before,
        warnings=[],
        result=checks,
        **extra,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("arm", choices=study.prior.ARMS)
    parser.add_argument("--examine", action="store_true")
    parser.add_argument("--practice", action="store_true")
    print(canonical(run(**vars(parser.parse_args()))).decode())

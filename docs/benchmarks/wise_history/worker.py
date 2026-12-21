"""Run one history benchmark arm in a clean interpreter, then verify its answers."""

import argparse
import gc
import os
import resource
import sys
import tempfile
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

from astropy.utils import data

from docs.benchmarks.development275.schedule import host, require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.infrared_survey import check
from docs.benchmarks.long_curve import worker as public
from docs.benchmarks.wise_history import audit, study
from examples import wise_history as app


def durations(stamps):
    require(len(stamps) == len(study.STAGES) + 1, "time boundaries")
    result = {}
    for i, clock in enumerate(study.CLOCKS):
        result[clock] = stamps[-1][i] - stamps[0][i]
        for j, stage in enumerate(study.STAGES):
            result[f"{stage}_{clock}"] = stamps[j + 1][i] - stamps[j][i]
    return result


def run(folder, wheel, arm, round_id, practice):
    require(__debug__ and "rastropy" not in sys.modules, "unmodified worker")
    data.conf.allow_internet = False
    method = arm.removesuffix("_repeat")
    before = public.bindings()
    machine, runtime = host(), public.environment()
    examine = round_id < 0
    require(method != "plain" or examine, "no clock for the separate detector")
    api, package = None, None
    blocks = None if method == "plain" else public.stock
    if method in ("scope", "direct"):
        import rastropy as api

        package = study.calendar.package(wheel, practice)
        if method == "direct":
            from rastropy.stats import bayesian_blocks as blocks
    calls, stamps = [], []

    def measure():
        if not examine:
            stamps.append((time.process_time_ns(), time.perf_counter_ns()))

    def traced(t, y, s, **kwargs):
        calls.append([check.arrays(t, y, s), kwargs])
        return blocks(t, y, s, **kwargs)

    require(before == public.bindings(), "imports")
    with (
        warnings.catch_warnings(record=True) as caught,
        tempfile.TemporaryDirectory(dir=folder.parent) as tmp,
    ):
        warnings.simplefilter("always")
        v = search.visits(practice)
        original = study.calendar.identity(v)
        output = (folder if examine and arm in ("plain", "astropy") else Path(tmp)) / (arm + ".csv")
        trace = api.capture_dispatch(details=True) if examine and api else nullcontext({})
        solver = traced if examine and blocks else blocks
        gc.collect()
        with trace as seen:
            measure()
            if method == "scope":
                with api.accelerate_bayesian_blocks():
                    fitted = app.fit(v, solver)
            else:
                fitted = app.fit(v, solver)
            measure()
            bases, updates = app.compare(v, fitted)
            measure()
            app.save(output, updates)
            measure()
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result = audit.fingerprint(v, fitted, bases, updates, output, detailed=examine)
        if examine:
            extra = dict(
                dispatch=[[*k, n] for k, n in sorted(seen.items())],
                prefixes=audit.same_calls(v, fitted, calls) if blocks else None,
                archive=audit.archive(fitted, folder / "edges.json.xz")
                if arm == "astropy"
                else None,
            )
        else:
            extra = dict(timings=durations(stamps), kib=peak)
        require(study.calendar.identity(v) == original, "unchanged observations")
        require(not caught, [(r.category.__name__, str(r.message)) for r in caught])
    require(
        public.bindings() == before and (api is not None) == ("rastropy" in sys.modules),
        "restoration",
    )
    require(machine == host() and runtime == public.environment(), "runtime state")
    return dict(
        arm=arm,
        round=round_id,
        pid=os.getpid(),
        host=machine,
        runtime=runtime,
        package=package,
        input=original,
        warnings=[],
        result=result,
        **extra,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("wheel", type=Path)
    cli.add_argument("arm", choices=(*study.ARMS, "plain"))
    cli.add_argument("round_id", type=int)
    cli.add_argument("--practice", action="store_true")
    print(canonical(run(**vars(cli.parse_args()))).decode())

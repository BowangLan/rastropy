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
from docs.benchmarks.infrared_cadence import study as calendar
from docs.benchmarks.infrared_survey import check
from docs.benchmarks.long_curve import worker as public
from docs.benchmarks.wise_history import audit
from docs.benchmarks.wise_history.worker import durations
from docs.benchmarks.wise_prefixes import study
from examples import wise_history as app
from examples import wise_prefixes as batched


def run(folder, wheel, arm, round_id, practice):
    require(__debug__ and "rastropy" not in sys.modules, "unmodified worker")
    data.conf.allow_internet = False
    solver, review = study.strategy(arm)
    method = solver.removesuffix("_repeat")
    before = public.bindings()
    machine, runtime = host(), public.environment()
    examine = round_id < 0
    api, package = None, None
    blocks = public.stock
    if method == "direct":
        import rastropy as api

        package = calendar.package(wheel, practice)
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
        original = calendar.identity(v)
        output = (folder if examine and arm == "astropy" else Path(tmp)) / (arm + ".csv")
        trace = api.capture_dispatch(details=True) if examine and api else nullcontext({})
        function = traced if examine else blocks
        compare = batched.compare if review == "batch" else app.compare
        gc.collect()
        with trace as seen:
            measure()
            if review == "batch":
                batched._check(v)
            fitted = app.fit(v, function)
            measure()
            bases, updates = compare(v, fitted)
            measure()
            app.save(output, updates)
            measure()
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result = audit.fingerprint(v, fitted, bases, updates, output, detailed=examine)
        if examine:
            extra = dict(
                dispatch=[[*k, n] for k, n in sorted(seen.items())],
                prefixes=audit.same_calls(v, fitted, calls),
                archive=audit.archive(fitted, folder / "edges.json.xz")
                if arm == "astropy"
                else None,
            )
        else:
            extra = dict(timings=durations(stamps), kib=peak)
        require(calendar.identity(v) == original, "unchanged observations")
        require(not caught, [(r.category.__name__, str(r.message)) for r in caught])
    require(
        public.bindings() == before and (api is not None) == ("rastropy" in sys.modules),
        "restoration",
    )
    require(machine == host() and runtime == public.environment(), "runtime state")
    return dict(
        arm=arm,
        solver=solver,
        review=review,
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
    cli.add_argument("arm", choices=study.ARMS)
    cli.add_argument("round_id", type=int)
    cli.add_argument("--practice", action="store_true")
    print(canonical(run(**vars(cli.parse_args()))).decode())

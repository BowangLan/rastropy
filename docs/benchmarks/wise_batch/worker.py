"""One independent review, with all hashing and replay outside the timed region."""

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
from types import SimpleNamespace

from astropy.utils import data

from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_alerts import audit, search
from docs.benchmarks.infrared_survey import check
from docs.benchmarks.long_curve import worker as public
from docs.benchmarks.wise_batch import study
from examples import infrared_search as app
from examples import wise_batch, wise_followup


def select(v, edges, batch):
    if batch:
        return wise_batch.review(v, edges)
    choices, states = app.detect(v, edges)
    return choices, states, wise_followup.review(v, choices, states)


def evaluate(group, source, solver, batch, output, mark):
    """Start at a local FITS filename or at prepared matched visits."""
    gc.collect()
    mark()
    if group == "hosts":
        ids, rows = app.read(source)
        v, selection = app.prepare(ids, rows)
    else:
        fields = search.fields(source)
        c = search.calendar(fields)
        v = search.batch(source, fields, c)
    mark()
    edges = app.fit(v, solver)
    mark()
    choices, states, alerts = select(v, edges, batch)
    mark()
    if group == "hosts":
        wise_batch.save(output, choices, alerts)
    else:
        kinds, ticks = search.score(len(fields.parents), c, choices, alerts)
    mark()
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if group == "hosts":
        result = SimpleNamespace(
            sample=v,
            edges=edges,
            choices=choices,
            states=states,
            alerts=alerts,
            ids=ids,
            rows=rows,
            selection=selection,
        )
    else:
        result = search.Result(c, v, edges, choices, states, alerts, kinds, ticks)
    return result, peak


def fingerprint(group, source, result, output, examine):
    if group == "hosts":
        checks = check.partitions(result.sample, result.edges, result.states, result.choices)
        checks.update(
            samples_count=len(result.choices),
            selected=digest(canonical(result.alerts)),
            exposures=check.arrays(result.ids, result.rows),
            selection=check.arrays(*result.selection),
            csv=sha(output),
        )
        if examine:
            audit.verify_alerts(result)
    else:
        checks = audit.fingerprint(result)
        if examine:
            audit.verify(source, result)
    checks.update(
        runs=sum(x.peak is not None for x in result.choices),
        alerts=sum(x is not None for x in result.alerts),
    )
    return checks


def measure(stamps):
    require(len(stamps) == 5, "stage boundaries")
    values = {}
    for j, clock in enumerate(("cpu", "wall")):
        values[clock] = stamps[-1][j] - stamps[0][j]
        for i, stage in enumerate(study.STAGES):
            values[stage + "_" + clock] = stamps[i + 1][j] - stamps[i][j]
    return values


def run(folder, wheel, group, arm, round_id, practice):
    require("rastropy" not in sys.modules and __debug__, "stock process isolation")
    data.conf.allow_internet = False
    bindings = public.bindings()
    machine, runtime = host(), public.environment()
    solver, api, package = public.stock, None, None
    rust, batch = study.strategy(arm)
    if rust:
        import rastropy as api
        from rastropy.stats import bayesian_blocks as solver

        package = study.calendar.package(wheel, practice)
    require(bindings == public.bindings(), "import bindings")
    examine = round_id < 0
    stamps = []

    def mark():
        stamps.append((time.process_time_ns(), time.perf_counter_ns()))

    with (
        warnings.catch_warnings(record=True) as seen,
        tempfile.TemporaryDirectory(dir=folder.parent) as tmp,
    ):
        warnings.simplefilter("always")
        source = folder.parent / "hosts.fits" if group == "hosts" else search.visits(practice)
        identity = sha if group == "hosts" else study.calendar.identity
        before = identity(source)
        # Only the first reference file is retained. Every target starts absent.
        output = (folder if examine and arm == "astropy" else Path(tmp)) / "hosts.csv"
        trace = api.capture_dispatch(details=True) if examine and api else nullcontext({})
        with trace as dispatch:
            result, peak = evaluate(
                group, source, solver, batch, output, (lambda: None) if examine else mark
            )
        extra = (
            dict(dispatch=[[*k, v] for k, v in sorted(dispatch.items())])
            if examine
            else dict(timings=measure(stamps), kib=peak)
        )
        checks = fingerprint(group, source, result, output, examine)
        require(identity(source) == before, "input state")
        require(not seen, [(r.category.__name__, str(r.message)) for r in seen])
    require(
        public.bindings() == bindings and bool(api) == ("rastropy" in sys.modules),
        "reference state",
    )
    require(host() == machine and public.environment() == runtime, "runtime")
    return dict(
        arm=arm,
        round=round_id,
        pid=os.getpid(),
        host=machine,
        runtime=runtime,
        package=package,
        input=before,
        warnings=[],
        result=checks,
        **extra,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("wheel", type=Path)
    cli.add_argument("group", choices=study.GROUPS)
    cli.add_argument("arm", choices=study.ARMS)
    cli.add_argument("round_id", type=int)
    cli.add_argument("--practice", action="store_true")
    print(canonical(run(**vars(cli.parse_args()))).decode())

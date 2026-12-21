"""One fresh interpreter. Emit complete checks for every timed and untimed result."""

import argparse
import gc
import lzma
import os
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.utils import data

from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.eclipse_grid.study import ARMS, REFERENCE
from docs.benchmarks.infrared_controls import science
from docs.benchmarks.infrared_survey import check, worker
from docs.benchmarks.long_curve import worker as public
from examples import infrared_search as survey


def examined(v, dest, api, blocks):
    """Keep the full arrays for independent offline replay outside all timings."""
    before = check.arrays(*v)
    with api.capture_dispatch() if api else nullcontext() as trace:
        fitted = survey.fit(v, blocks)
        choices, states = survey.detect(v, fitted)
        survey.save(dest, choices)
    result = check.partitions(v, fitted, states, choices)
    result["file"] = check.check_file(dest, choices)
    require(result["samples"] == before, "fit mutated input")
    require(result["fits"] == 2 * int(np.count_nonzero(np.diff(v.offsets) >= 2)), "fit count")
    if api:
        require(dict(trace) == {worker.ROUTE: result["fits"]}, ("dispatch", trace))
    return result, dict(
        edges=[None if e is None else [x.tolist() for x in e] for e in fitted],
        choices=choices,
    )


def inspect(source, out, expected, api, blocks):
    """One blind replay before timing. The only identifiers are numeric row keys."""
    out.mkdir()
    ids, rows = survey.read(source)
    v, sel = survey.prepare(ids, rows)
    require(check.input_record(source, ids, rows, v, sel) == expected, "changed sample")
    clean = np.bincount(np.searchsorted(ids, rows["parent"][sel.clean]), minlength=len(ids))
    raw, found = examined(v, out / "original.csv", api, blocks)
    proof = dict(original=raw)
    replay = dict(original=found, visits=[x.tolist() for x in v], clean=clean.tolist())
    measurements = science.fields(v)
    before = check.arrays(*measurements)
    for level in science.LEVELS:
        key = "add" + str(level)
        injected, starts = science.inject(measurements, level)
        trial, details = examined(injected, out / (key + ".csv"), api, blocks)
        proof[key] = trial
        replay[key] = dict(**details, starts=starts)
    require(check.arrays(*measurements) == before, "changed control")
    require(check.input_record(source, ids, rows, v, sel) == expected, "sample mutation")
    evidence = canonical(replay)
    path = out / "replay.json.xz"
    with lzma.open(path, "xb", preset=4) as f:
        f.write(evidence)
    return dict(results=proof, replay=digest(evidence), archive=sha(path))


def run(folder, wheel, arm, audit):
    require(__debug__ and "rastropy" not in sys.modules and arm in ARMS, "fresh worker")
    data.conf.allow_internet = False
    source = folder / "observations.fits"
    state = public.bindings()
    baseline = host()
    environment = public.environment()
    api, blocks, package = None, public.stock, None
    if arm not in REFERENCE:
        import rastropy as api
        from rastropy.stats import bayesian_blocks as blocks

        package = public.release(wheel)
        build = package["build"]
        require(
            build["profile"] == "release"
            and not build["debug_assertions"]
            and not build["fast_math"],
            "optimized build",
        )
    require(public.bindings() == state, "binding change on import")
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        expected = check.initial(source)
        gc.collect()
        if audit:
            result = inspect(source, folder / arm, expected, api, blocks)
        else:
            outcome, _, details = worker.visit(
                source, folder / "output.csv", expected, api, blocks, False
            )
            result = dict(result=outcome, **details)
        require(not seen, ("warning", [str(r.message) for r in seen]))
    require(public.bindings() == state, "changed reference")
    require(api or "rastropy" not in sys.modules, "stock contamination")
    require(host() == baseline and public.environment() == environment, "changed runtime")
    return dict(
        pid=os.getpid(),
        host=baseline,
        runtime=environment,
        package=package,
        arm=arm,
        audit=audit,
        input=digest(canonical(expected)),
        warnings=[],
        **result,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("arm", choices=ARMS)
    parser.add_argument("--audit", action="store_true")
    print(canonical(run(**vars(parser.parse_args()))).decode())

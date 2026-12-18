"""Time row iteration and a Galactic catalog with a single Quantity scope."""

import gc
import hashlib
import importlib
import json
import os
import resource
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pyarrow
from astropy import units as u
from astropy.coordinates import SkyCoord

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development342.measure import (
    FILES,
    INPUT,
    SIZES,
    elapsed,
    fingerprint,
    install,
    order,
    read,
    tick,
)

HERE = Path(__file__).resolve().parent
BASE = "1211660ae5a9b72c2dfe53b56945ca916f97b6ab"
ROW = "Quantity.__iter__|rust|measurement"


def sources():
    paths = [
        ROOT / ".github/workflows/ztf-quantity-rows.yml",
        ROOT / "docs/benchmarks/development342/measure.py",
        *(ROOT / s for s in FILES if not s.startswith(".github/")),
        *(HERE / k for k in ("measure.py", "measure.sh", "METHOD.md")),
    ]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def bindings():
    return vars(u.Quantity)["__new__"], u.Quantity.__array_function__, u.Quantity.__iter__


def check_rows(rows, source):
    """Visit every result after stopping both clocks."""
    digest = hashlib.sha256()
    backing = source.base
    for row in rows:
        require(type(row) is u.Quantity and row.unit is u.deg and len(vars(row)) == 1, "row unit")
        require(
            row.dtype is source.dtype
            and row.shape == (2,)
            and row.strides == (4,)
            and row.flags.num == 1283,
            "row layout",
        )
        require(type(row.base) is np.ndarray and row.base.base is backing, "row base")
        digest.update(memoryview(row))
    return digest.hexdigest()


def visit(path, n, arm, modules, audit):
    gc.collect()
    module = modules.get(arm)
    trace = nullcontext({})
    if audit and module:
        trace = importlib.import_module(module.__package__ + "._config").capture_dispatch()
    original = bindings()
    with warnings.catch_warnings(record=True) as log, trace as events:
        warnings.simplefilter("always")
        start = tick()
        ids, degree = read(path, n)
        source = u.Quantity(degree, u.deg)
        with module.QuantityScope() if module else nullcontext() as scope:
            if arm == "array":
                measurements = source
                iteration = None
            else:
                before = tick()
                measurements = list(source)
                iteration = elapsed(before)
            ready = elapsed(start)
            before = tick()
            if arm == "array":
                values = measurements.to(u.rad)
            else:
                values = u.Quantity(measurements, unit=u.rad)
            collect = elapsed(before)
        sky = SkyCoord(values[:, 0], values[:, 1], frame="icrs").galactic
        total = elapsed(start)
    require(original == bindings(), "restoration")
    if module:
        require(scope.restored and scope.accepted == 1, "collection")
    require(ids.shape == (n,) and degree.shape == (n, 2) and len(measurements) == n, "shape")
    require(
        np.all((degree[:, 0] >= 0) & (degree[:, 0] < 360)) and np.all(np.abs(degree[:, 1]) <= 90),
        "sky",
    )
    require(
        type(values) is u.Quantity
        and values.unit is u.rad
        and values.dtype == degree.dtype == np.float32,
        "result",
    )
    require(
        source.unit is u.deg
        and source.value.tobytes() == degree.tobytes()
        and not np.shares_memory(values, source),
        "isolation",
    )
    clocks = dict(ready=ready, collect=collect, total=total)
    if iteration is not None:
        require(check_rows(measurements, source) == fingerprint(degree)[2], "ordered row bytes")
        clocks["iteration"] = iteration
    calls = {"|".join(k): v for k, v in events.items()}
    require(calls.get(ROW, 0) == (n if audit and arm == "current" else 0), "iteration route")
    state = dict(
        ids=fingerprint(ids),
        degree=fingerprint(degree),
        values=fingerprint(values),
        flags=values.flags.num,
        strides=values.strides,
        base=type(values.base).__name__,
        frame=sky.frame.name,
        longitude=fingerprint(sky.l.deg),
        latitude=fingerprint(sky.b.deg),
        warnings=[[w.category.__name__, str(w.message)] for w in log],
    )
    return dict(
        arm=arm,
        clocks=clocks,
        state=state,
        calls=calls,
        verified_rows=0 if arm == "array" else n,
        process_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def cycle(path, n, modules, slot, audit):
    result = [visit(path, n, arm, modules, audit) for arm in order(slot)]
    reference = next(r["state"] for r in result if r["arm"] == "stock")
    for row in result:
        require(row["state"] == reference, "observed state " + row["arm"])
    return result


def main(path, prior, output, slot):
    require(sha(path) == INPUT and 0 <= slot < 8, "input and slot")
    modules = install(prior)
    report = dict(
        host=host(),
        job=os.environ.get("GITHUB_RUN_ID"),
        slot=slot,
        sources=sources(),
        base=BASE,
        versions=[astropy.__version__, np.__version__, pyarrow.__version__],
        builds={
            k: dict(native=sha(Path(m._native.__file__)), wrapper=sha(Path(m.__file__)))
            for k, m in modules.items()
        },
        input=INPUT,
        records={},
    )
    for tier, n in SIZES.items():
        for phase in ("warm", "timed"):
            samples = cycle(path, n, modules, slot, phase == "warm")
            report["records"][tier + "-" + phase] = samples
            print(tier, phase, [r["clocks"]["total"][0] for r in samples], flush=True)
    require(sha(path) == INPUT and sources() == report["sources"], "changed files")
    output.write_text(json.dumps(report, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    main(*(Path(s).resolve() for s in sys.argv[1:4]), int(sys.argv[4]))

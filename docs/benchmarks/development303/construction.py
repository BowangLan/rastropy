"""Independent construction costs on measured and simulated cadences."""

import gc
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.time import Time
from astropy.timeseries import BinnedTimeSeries, TimeSeries
from run import DATA, observe
from study import SOURCE, VERSIONS, digest, encode, inputs, orders

import rastropy as rt
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from examples.kepler_time_lookup import read_exposures
from rastropy import _native

BUILDS = {"sampled": 32, "binned": 32, "million": 3, "shuffled": 3}
EXTRA = (
    "src/rastropy/time/__init__.py",
    "src/rastropy/time/_order.py",
    ".github/workflows/time-order.yml",
    "docs/benchmarks/development303/construction.py",
    "docs/benchmarks/development303/construct.sh",
    "docs/benchmarks/development303/ORDER.md",
)


def sources():
    return {p: sha(ROOT / p) for p in (*SOURCE, *EXTRA)}


def files(task):
    return inputs("large") if task in ("sampled", "binned") else {}


def calls(task):
    return {} if task == "shuffled" else {"time.argsort|rust|already ordered": BUILDS[task]}


def dates(task):
    products = files(task)
    require({n: sha(DATA / n) for n in products} == products, "inputs")
    if products:
        t = read_exposures([DATA / n for n in products]).time
        # Construct a fresh Time. The time column of an existing series
        # can carry an existing index, which would measure a deep copy.
        start = Time(t.jd1, t.jd2, format="jd", scale="tdb")
        if task == "binned":
            delta = np.full(len(t), 0.02043359821692) * u.day
            start = start - delta / 2
        else:
            delta = None
    else:
        offsets = np.arange(1 << 20, dtype=float) / 86400000
        if task == "shuffled":
            np.random.default_rng(3032026).shuffle(offsets)
        start = Time(2460000.0, offsets, format="jd", scale="tai")
        delta = None
    require("info" not in vars(start), "no prior index")
    return start, delta


def state(t):
    e = t.indices[0].index.data
    a = t[t.primary_key[0]]
    return dict(
        cls=type(t).__name__,
        primary=list(t.primary_key),
        columns=t.colnames,
        source=[observe(a.jd1), observe(a.jd2)],
        scale=a.scale,
        format=a.format,
        ordered=[observe(e.cols[0].jd1), observe(e.cols[0].jd2)],
        row=observe(e.row_index),
        width=observe(t.time_bin_size) if type(t) is BinnedTimeSeries else None,
    )


def visit(task, prepared, ref, arm, trace):
    epochs, delta = prepared
    before = Time.argsort
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() if trace else nullcontext({}) as counts,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with rt.accelerate_time_order() if arm == "current" else nullcontext():
            for _ in range(BUILDS[task]):
                if delta is None:
                    table = TimeSeries(time=epochs)
                else:
                    table = BinnedTimeSeries(time_bin_start=epochs, time_bin_size=delta)
        wall = time.perf_counter_ns() - start
        cpu = time.process_time_ns() - cpu
        obs = state(table)
        require(np.array_equal(table.indices[0].sorted_data(), ref), "reference permutation")
    require(
        Time.argsort is before and "argsort" not in vars(Time) and not seen, "binding or warning"
    )
    routes = {"|".join(key): value for key, value in counts.items()}
    require(routes == (calls(task) if arm == "current" and trace else {}), str(routes))
    return obs, dict(
        wall=wall,
        cpu=cpu,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        observed=digest(obs),
        calls=routes,
        restored=True,
        warnings=[],
    )


def run(folder, task):
    out = folder / "run.json"
    versions = [platform.python_version(), *(version(n) for n in ("astropy", "numpy", "scipy"))]
    require(__debug__ and versions == VERSIONS and not out.exists(), "config")
    require(_native.build_info()["profile"] == "release", "release")
    if (folder / "site").exists():
        require((folder / "site").resolve() in Path(_native.__file__).resolve().parents, "wheel")
    prepared = dates(task)
    epochs, delta = prepared
    ref = epochs.argsort()

    def snapshot():
        return [observe(epochs.jd1), observe(epochs.jd2), observe(ref)]

    meta = dict(
        task=task,
        host=host(),
        versions=versions,
        sources=sources(),
        inputs=files(task),
        native=sha(Path(_native.__file__)),
        prepared=snapshot(),
        builds=BUILDS[task],
        rounds=[],
        complete=False,
    )
    for i, order in enumerate(orders(task)):
        row = dict(index=i, order=order, samples={})
        for arm in order:
            obs, sample = visit(task, prepared, ref, arm, i == 0)
            meta.setdefault("reference", obs)
            require(obs == meta["reference"], f"mismatch {task} {i} {arm}")
            row["samples"][arm] = sample
        meta["rounds"].append(row)
        out.write_bytes(encode(meta) + b"\n")
        print(task, i, {k: v["wall"] for k, v in row["samples"].items()}, flush=True)
    require(host() == meta["host"] and sources() == meta["sources"], "environment drift")
    require(
        snapshot() == meta["prepared"] and sha(Path(_native.__file__)) == meta["native"], "drift"
    )
    require({n: sha(DATA / n) for n in files(task)} == files(task), "input drift")
    meta["complete"] = True
    out.write_bytes(encode(meta) + b"\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])

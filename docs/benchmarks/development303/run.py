"""Kepler event lists, binned time windows and a separate high-rate clock stress."""

import gc
import hashlib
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
from astropy.table import index, sorted_array
from astropy.time import Time
from astropy.timeseries import BinnedTimeSeries, TimeSeries
from study import CASES, SEED, VERSIONS, digest, encode, expected, inputs, orders, sources

import rastropy as rt
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from examples.kepler_time_lookup import events, export, read_exposures
from rastropy import _native
from rastropy.table import _time_lookup

DATA = ROOT / "docs/benchmarks/development209/raw"


def observe(a):
    x = np.asarray(a)
    return dict(
        shape=list(x.shape),
        dtype=x.dtype.str,
        unit=str(getattr(a, "unit", "")),
        sha256=hashlib.sha256(np.ascontiguousarray(x).view(np.uint8)).hexdigest(),
    )


def table_result(t, file=None):
    require(type(t) is TimeSeries and t.primary_key == ("time",), "result table")
    return dict(
        dates=[observe(t.time.jd1), observe(t.time.jd2)],
        scale=t.time.scale,
        format=t.time.format,
        columns=t.colnames,
        data=[observe(t[n]) for n in t.colnames[1:]],
        ecsv=sha(file) if file else None,
    )


def setup(task, paths):
    _, n, k = CASES[task]
    if task == "super":
        # Independent, unique 1-ms simulated events. The column and index are
        # allocated once. No interpolation or replication of observed flux.
        time = Time(2460000.0, np.arange(n, dtype=np.float64) / 86400000, format="jd", scale="tai")
        t = TimeSeries(time=time)
        ids = np.random.default_rng(SEED).choice(n, k, replace=False)
        return t, ids, observe(ids)

    t = read_exposures(paths)
    require(len(t) == n, "finite times")
    if task == "windows":
        # Every file in the frozen set has the same TIMEDEL.
        width = 0.02043359821692 * u.d
        bins = BinnedTimeSeries(
            time_bin_start=t.time - width / 2, time_bin_size=width, data={"cadence": t["cadence"]}
        )
        triggers = t.time[(t["quality"] & 32) != 0]
        require(len(triggers) == k, "desaturations")
        left, right = triggers - 0.5 * u.d, triggers + 0.5 * u.d
        dates = bins.time_bin_start
        require(np.all(dates[1:] > dates[:-1]), "increasing bin starts")
        # Independent mask, no binary search.
        spans = []
        for a, b in zip(left, right, strict=True):
            rows = np.flatnonzero((dates >= a) & (dates <= b))
            spans.append((rows[0], rows[-1], len(rows), bins["cadence"][rows].sum()))
        return bins, (left, right), observe(np.array(spans, dtype=np.int64))

    selected = events(t)
    require(selected.sum() == k, "quality bits")
    return t, np.flatnonzero(selected), table_result(t[selected])


def prepare(task, t, ids):
    if task == "windows":
        return list(zip(*ids, strict=True))
    if task == "export":
        return None
    return list(t.time[ids])


def windows(t, queries):
    spans = []
    for a, b in queries:
        rows = t.loc_indices[a:b]
        spans.append((rows[0], rows[-1], len(rows), t["cadence"][rows].sum()))
    return np.asarray(spans, dtype=np.int64)


def bindings():
    return (
        index.TableLoc._get_row_idxs_as_list,
        Time._time_comparison,
        sorted_array.SortedArray.find,
        sorted_array.SortedArray.find_pos,
    )


def visit(task, paths, prepared, arm, trace, target):
    t, ids, check = prepared
    keys = prepare(task, t, ids)
    before = bindings()
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() if trace else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with rt.accelerate_index_lookup() if arm == "current" else nullcontext():
            if task == "windows":
                result = windows(t, keys)
            elif task == "export":
                result = export(paths, target, direct=arm == "direct")
            elif task == "super":
                result = t.loc_indices[keys]
            else:
                result = t.loc[keys]
        wall = time.perf_counter_ns() - start
        cpu = time.process_time_ns() - cpu
        if task in ("super", "windows"):
            if task == "super":
                require(
                    type(result) is list and all(type(i) is np.int64 for i in result), "row types"
                )
            obs = observe(result)
        else:
            obs = table_result(result, target if task == "export" else None)
            if task == "export":
                target.unlink()
        cmp = {**obs, "ecsv": None} if task == "export" else obs
        require(cmp == check, "direct selection")
    require(before == bindings() and not seen, "patch or warning " + str(seen))
    routes = {"|".join(key): value for key, value in calls.items()}
    require(routes == (expected(task) if trace and arm == "current" else {}), str(routes))
    return obs, dict(
        wall=wall,
        cpu=cpu,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        observed=digest(obs),
        calls=routes,
        restored=True,
        warnings=[],
    )


def snapshot(task, prepared):
    t, ids, _ = prepared
    e = t.indices[0].index.data
    key = e.cols[0]
    fields = [observe(key.jd1), observe(key.jd2), observe(e.row_index)]
    for v in ids if task == "windows" else [ids]:
        fields.extend([observe(v.jd1), observe(v.jd2)] if type(v) is Time else [observe(v)])
    return fields


def run(folder, task):
    out = folder / "run.json"
    require(__debug__ and not out.exists(), "fresh output and assertions")
    versions = [platform.python_version(), *(version(n) for n in ("astropy", "numpy", "scipy"))]
    require(versions == VERSIONS and _time_lookup._ready(Time), "runtime")
    require(_native.build_info()["profile"] == "release", "release")
    if (folder / "site").exists():
        for module in (rt, _native, _time_lookup):
            require((folder / "site").resolve() in Path(module.__file__).resolve().parents, "wheel")
    files = inputs(task)
    paths = [DATA / n for n in files]
    require({n: sha(DATA / n) for n in files} == files, "FITS inputs")
    prepared = setup(task, paths)
    meta = dict(
        task=task,
        host=host(),
        versions=versions,
        sources=sources(),
        inputs=files,
        native=sha(Path(_native.__file__)),
        prepared=snapshot(task, prepared),
        rounds=[],
        complete=False,
    )
    for i, order in enumerate(orders(task)):
        row = dict(index=i, order=order, samples={})
        for arm in order:
            obs, sample = visit(task, paths, prepared, arm, i == 0, folder / "events.ecsv")
            meta.setdefault("reference", obs)
            require(obs == meta["reference"], f"mismatch in {task}, round {i}, {arm}")
            row["samples"][arm] = sample
        meta["rounds"].append(row)
        out.write_bytes(encode(meta) + b"\n")
        print(task, i, {k: v["wall"] for k, v in row["samples"].items()}, flush=True)
    require(host() == meta["host"] and sources() == meta["sources"], "environment drift")
    require(sha(Path(_native.__file__)) == meta["native"], "native drift")
    require(snapshot(task, prepared) == meta["prepared"], "index drift")
    require({n: sha(DATA / n) for n in files} == files, "input drift")
    meta["complete"] = True
    out.write_bytes(encode(meta) + b"\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])

"""One job measures complete calls and verifies every observed result after timing."""

import gc
import gzip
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
from astropy.time import Time, formats
from study import CACHE, CALLS, CASES, COLUMN, VERSIONS, N, digest, encode, orders, sources

import rastropy as rt
from docs.benchmarks.development275.schedule import host, require, sha
from examples.julian_dates import convert, export, read_column
from rastropy import _native


def array(x):
    return [
        x.dtype.str,
        list(x.shape),
        list(x.strides),
        x.flags.num,
        hashlib.sha256(memoryview(x).cast("B")).hexdigest(),
    ]


def observe(t, jd, target):
    require(type(t) is Time and type(jd) is np.ndarray, "classes")
    require(t.to_value("jd", "str" if jd.dtype.kind == "U" else "bytes") is jd, "cache miss")
    require(jd.base is t.jd1.base is t.jd2.base is None, "ownership")
    return dict(
        state=[t.format, t.scale, t.precision, t.in_subfmt, t.out_subfmt, t.writeable],
        cache=[list(key) for key in t.cache["format"]],
        parts=[array(t.jd1), array(t.jd2)],
        text=array(jd),
        endpoints=[str(jd[0]), str(jd[-1])],
        file=sha(target) if target else None,
    )


def visit(arm, source, column, target, trace):
    before = (Time._get_time_fmt, Time.to_value, formats.day_frac, Time._set_scale)
    gc.collect()
    with (
        rt.capture_dispatch() if trace else nullcontext({}) as counter,
        warnings.catch_warnings(record=True) as seen,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with rt.accelerate_time_scales() if arm == "current" else nullcontext():
            t, jd = export(source, target) if target else convert(column)
        wall = time.perf_counter_ns() - start
        cpu = time.process_time_ns() - cpu
        observation = observe(t, jd, target)
        require(not seen, [(w.category.__name__, str(w.message)) for w in seen])
    require(
        before == (Time._get_time_fmt, Time.to_value, formats.day_frac, Time._set_scale), "scope"
    )
    if target:
        target.unlink()
    calls = {"|".join(k): v for k, v in counter.items()}
    require(calls == (CALLS if trace and arm == "current" else {}), calls)
    return observation, dict(
        wall=wall,
        cpu=cpu,
        calls=calls,
        warnings=[],
        restored=True,
        rss_kib=resource.getrusage(0).ru_maxrss,
        observed=digest(observation),
    )


def run(folder, task):
    versions = [
        platform.python_version(),
        *(version(n) for n in ("astropy", "numpy", "scipy", "pyerfa")),
    ]
    require(versions == VERSIONS, versions)
    binary = Path(_native.__file__).resolve()
    require(
        folder / "site" in binary.parents and _native.build_info()["profile"] == "release",
        "release",
    )
    source = folder / "mjd.txt"
    source.write_bytes(gzip.decompress((folder / "mjd.gz").read_bytes()))
    require(sha(source) == COLUMN, "column")
    raw = read_column(source)
    require(raw.size == N, "rows")
    n = CASES[task]
    column = np.tile(raw, 5) if task == "super" else raw[:n]
    if task == "unicode":
        column = column.astype("U22")
    target = folder / "jd.txt" if task == "file" else None
    report = dict(
        task=task,
        host=host(),
        versions=versions,
        native=sha(binary),
        sources=sources(),
        cache=CACHE,
        column=COLUMN,
        prepared=array(column),
        rounds=[],
        complete=False,
    )
    out = folder / "run.json"
    require(not out.exists(), "fresh directory")
    for i, order in enumerate(orders()):
        row = dict(index=i, order=order, samples={})
        for arm in order:
            observation, sample = visit(arm, source, column, target, i == 0)
            report.setdefault("reference", observation)
            require(observation == report["reference"], f"{task} {arm} {i}")
            require(array(column) == report["prepared"] and sha(source) == COLUMN, "input mutation")
            row["samples"][arm] = sample
        report["rounds"].append(row)
        out.write_bytes(encode(report) + b"\n")
        print(task, i, {k: v["wall"] for k, v in row["samples"].items()}, flush=True)
    require(
        host() == report["host"]
        and sources() == report["sources"]
        and sha(binary) == report["native"],
        "drift",
    )
    report["complete"] = True
    out.write_bytes(encode(report) + b"\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])

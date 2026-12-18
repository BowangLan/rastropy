"""Time a public Astropy call on a fresh, single-flux Kepler series."""

import gc
import json
import random
import sys
import time
import warnings
from contextlib import nullcontext
from itertools import permutations
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.time import Time
from astropy.timeseries import TimeSeries, aggregate_downsample, downsample
from kepler import load, stamp

import rastropy as rt
from rastropy import _native

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "development275"))
from schedule import host, require, sha  # noqa: E402

ARMS = ("stock", "control", "current")


def schedule():
    rng = random.Random(3212026)
    yield list(ARMS)
    for _ in range(2):
        block = list(permutations(ARMS))
        rng.shuffle(block)
        for row in block:
            yield list(row)


def run(data, clean, role):
    t, flux, flags = data
    keep = np.isfinite(t)
    if clean:
        keep &= (flags == 0) & np.isfinite(flux)
    epoch = Time(2454833.0, t[keep], format="jd", scale="tdb")
    series = TimeSeries(time=epoch)
    series["signal"] = flux[keep] * (u.electron / u.s)
    series.meta = {"target": "Kepler-69"}
    before = stamp(series.time.jd1, series.time.jd2, series["signal"])
    original = downsample.reduceat
    size = 6 * u.hour
    gc.collect()
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        begin = time.perf_counter_ns()
        cpu = time.process_time_ns()
        with rt.accelerate_downsampling() if role == "current" else nullcontext() as owner:
            result = aggregate_downsample(series, time_bin_size=size, aggregate_func=np.nanstd)
        used = time.process_time_ns() - cpu
        elapsed = time.perf_counter_ns() - begin
    require(original is downsample.reduceat, "binding")
    require(before == stamp(series.time.jd1, series.time.jd2, series["signal"]), "input mutation")
    require(
        result["signal"].unit == series["signal"].unit and result.time_bin_start.scale == "tdb",
        "unit",
    )
    out = stamp(
        result.time_bin_start.jd1, result.time_bin_start.jd2, result.time_bin_size, result["signal"]
    )
    counts = {}
    if owner is not None:
        require(owner.restored and not owner.issues, "teardown")
        counts = dict(owner.counts)
        require(counts["nanstd"] == 1, "dispatch")
        require(counts.get("all_nan_original_groups", 0) == len(messages), "empty bins")
    warnings_seen = [
        (m.category.__name__, str(m.message), Path(m.filename).name, m.lineno) for m in messages
    ]
    return dict(
        wall=elapsed,
        cpu=used,
        counts=counts,
        observed=dict(
            before=before,
            after=out,
            bins=len(result),
            samples=len(series),
            warnings=len(messages),
            messages=stamp(np.array(warnings_seen)),
        ),
    )


def execute(output):
    data = load()
    doc = dict(
        host=host(),
        binary=sha(Path(_native.__file__)),
        sources={k: sha(HERE / k) for k in ("binning.py", "kepler.py", "BINNING.md")},
        records={},
    )
    for mode in ("finite_times", "quality_zero"):
        rows = []
        doc["records"][mode] = rows
        baseline = None
        for i, order in enumerate(schedule()):
            arms = {}
            for arm in order:
                visit = run(data, mode == "quality_zero", arm)
                baseline = baseline or visit["observed"]
                require(visit["observed"] == baseline, "selected observations")
                arms[arm] = visit
            rows.append(dict(order=order, arms=arms))
            output.write_text(json.dumps(doc, separators=(",", ":"), allow_nan=False) + "\n")
            print(mode, i, flush=True)


if __name__ == "__main__":
    execute(Path(sys.argv[1]))

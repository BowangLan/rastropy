"""Predict Kepler transit windows from the published DR25 signal catalog.

The linear ephemerides include false positives. No observability cut or
transit timing variations are applied. All source times are treated as BKJD
on the TDB scale. Output columns preserve both binary64 Julian-date words.
"""

import argparse
import csv
import hashlib
import io
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.table import Table
from astropy.time import Time, TimeDelta

URL = (
    "https://exoplanetarchive.ipac.caltech.edu/TAP/sync?"
    "query=select%20kepid,kepoi_name,koi_period,koi_time0bk,koi_duration"
    "%20from%20q1_q17_dr25_koi%20order%20by%20kepoi_name&format=csv"
)
SHA256 = "6231208a2526fb4ffbffe6aa27947095fd80abf08b1a6692407f4bc20893b0aa"
START, STOP = 131, 1591
COUNT = 8054


def read(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Expected the pinned Kepler DR25 catalog")
    rows = list(csv.DictReader(io.StringIO(data.decode("ascii"))))
    if len(rows) != COUNT or len({row["kepoi_name"] for row in rows}) != COUNT:
        raise ValueError("Unexpected signal count")
    return (
        np.asarray([row["kepoi_name"] for row in rows]),
        *(
            np.array([float(row[k]) for row in rows])
            for k in ("koi_period", "koi_time0bk", "koi_duration")
        ),
    )


def cycles(period, epoch):
    """Expand the half-open midpoint interval into ordered signal and cycle indices."""
    first = np.ceil((START - epoch) / period).astype(np.int64)
    after = np.ceil((STOP - epoch) / period).astype(np.int64)
    counts = after - first
    index = np.repeat(np.arange(len(epoch)), counts)
    base = np.cumsum(counts) - counts
    cycle = np.arange(len(index)) + (first - base)[index]
    return index, cycle


def windows(period, epoch, duration):
    index, cycle = cycles(period, epoch)
    origin = Time(2454833.0, epoch[index], format="jd", scale="tdb")
    interval = TimeDelta(period[index], format="jd", scale="tdb")
    half = TimeDelta(duration[index] * u.h, scale="tdb") / 2
    center = origin + interval * cycle
    return index, cycle, center - half, center, center + half


def table(data, limit):
    names, period, epoch, duration = data
    if not 1 <= limit <= len(names):
        raise ValueError("Select at least one signal and at most the catalog size")
    index, cycle, start, center, end = windows(period[:limit], epoch[:limit], duration[:limit])
    result = Table({"signal": names[index], "cycle": cycle}, meta={"TIMESYS": "TDB"})
    for name, times in (("start", start), ("center", center), ("end", end)):
        result[name + "_jd1"] = times.jd1 * u.day
        result[name + "_jd2"] = times.jd2 * u.day
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path, help="Kepler DR25 CSV from " + URL.replace("%", "%%"))
    parser.add_argument("--signals", type=int, default=64)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = table(read(args.catalog), args.signals)
    output.write(args.output, format="fits", overwrite=False)
    print(f"Saved {len(output)} predicted windows for {args.signals} signals")

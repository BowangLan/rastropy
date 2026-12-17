"""Convert one LF-terminated, fixed-width column of UTC MJD dates to JD text."""

import sys
from pathlib import Path

import numpy as np
from astropy.time import Time


def convert(values):
    times = Time(values, format="mjd", scale="utc")
    return times, times.to_value("jd", subfmt="bytes" if values.dtype.kind == "S" else "str")


def read_column(path):
    # The supplied observation file uses 5 whole digits and 16 decimal places.
    data = path.read_bytes()
    if not data or len(data) % 23 or data[22::23] != b"\n" * (len(data) // 23):
        raise ValueError("expected one 22-byte MJD per line, terminated by LF")
    return np.frombuffer(data, dtype="S23").astype("S22")


def export(source, target):
    times, dates = convert(read_column(source))
    if dates.itemsize > 24:
        raise ValueError("JD does not fit the output column")
    rows = np.empty((dates.size, 25), dtype="u1")
    rows[:, :24].view("S24")[:, 0] = dates
    rows[:, 24] = 10
    target.write_bytes(rows.tobytes().replace(b"\0", b" "))
    return times, dates


if __name__ == "__main__":
    export(*map(Path, sys.argv[1:]))

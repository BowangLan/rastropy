"""Independent Python 3.13+ scalar FMA check of the entire transit-time reconstruction."""

import argparse
import json
import math
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.release_replay import public


def position(t, width, p, step, pad):
    """Check center and center + period. A wrapped center can be above half the duration."""
    half = 0.5 * width
    bound = math.ceil(p / step) + pad - round(width / step)
    for v in (t, t + p):
        i = round((v - half) / step)
        if 0 <= i <= bound and (i * step + half) % p == t:
            return i
    raise ValueError("no valid center")


def check(folder):
    require(hasattr(math, "fma"), "use CPython 3.13 or newer")
    ref = json.loads((public.HERE / "rounding.json").read_bytes())
    t, d, p = [
        np.load(folder / (k + ".npy"), mmap_mode="r", allow_pickle=False)
        for k in ("transit_time", "duration", "period")
    ]
    require(digest(t) == ref["x86"], "x86 transit times")
    step = ref["step"]

    def pair(t, w, p):
        return math.fma(position(t, w, p, step, 10), step, w * 0.5) % p

    result = np.fromiter(
        (pair(float(ti), float(w), float(f)) for ti, w, f in zip(t, d, p, strict=True)),
        dtype="<f8",
        count=len(t),
    )
    require(digest(result) == ref["arm"], "ARM transit times")
    require(len(np.flatnonzero(result != t)) == ref["changed"], "change count")
    require(float(abs(result - t).max()) == ref["max_days"], "maximum")
    return len(result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(check(cli.parse_args().folder), "scalar centers checked")

"""Replayable differential stress test of the prepared unweighted BLS inputs."""

import argparse
import json
from collections import Counter

import numpy as np
from astropy.timeseries.periodograms.bls.methods import bls_impl

from docs.benchmarks.development275.schedule import require
from rastropy import _native

SEED = 3902026


def case(index):
    rng = np.random.default_rng([SEED, index])
    size = int(rng.choice([32, 65, 128, 316, 521, 1050, 8192, rng.integers(32, 8193)]))
    pad = int(rng.integers(1, 65))
    # Choose the step first. Ensure at least four widths and keep even
    # the longest period on the dense side of the sparse routing rule.
    limit = min(8192 - pad - 2, 8 * size - 2)
    min_d = float(10.0 ** rng.uniform(-3, -1))
    step = min_d / pad
    widths = rng.integers(4, 33)
    ends = rng.integers(pad + 1, min(2 * pad + 1, limit - 1))
    d = np.r_[min_d, rng.uniform(min_d, step * ends, widths - 1)]
    rng.shuffle(d)
    p = step * rng.integers(ends + 1, limit, size=rng.integers(8, 35)).astype(float)
    p[1:4] = p[0], np.nextafter(p[0], np.inf), np.nextafter(p[0], 0)
    t = rng.uniform(0, 600, size)
    if index % 3 == 0:
        t = np.round(t / step) * step
    if index % 7 == 0:
        t[: size // 2] = t[-1]
    if index % 43 == 0:
        t.fill(0)
    t[0] = 0
    y = rng.uniform(-1, 1, size)
    match index % 6:
        case 0:
            y.fill(1)
            y[1::5] = -1
        case 1:
            y.fill(0)
            y[0], y[-1] = -1, 1
        case 2:
            y.fill(1)
            y[-1] = np.nextafter(1, 0)
        case 3:
            y *= 1e-20
            y[0], y[1] = 1, -1
        case 4:
            y.fill(0)
            y[::4] = -1
            y[1::4] = np.nextafter(-1, 0)
        case _:
            y[0] = 1
    y *= rng.choice([1e-8, 1e8, 1, 10.0 ** rng.uniform(-8, 8)])
    return t, y, np.ones_like(y), p, d, pad, True


def stress(num):
    stats = Counter(cases=num)
    for i in range(num):
        args = case(i)
        before = [x.tobytes() for x in args[:5]]
        ref = bls_impl(*args)
        result = _native.bls_likelihood(*args)
        require(before == [x.tobytes() for x in args[:5]], f"inputs {i}")
        stats["trials"] += len(args[3])
        bad = np.isneginf(ref[0])
        if bad.any():
            # Astropy leaves other columns unspecified. The whole call must
            # be declined. Also compare the sub-grid of all the valid fits.
            require(result is None, f"must delegate {i}")
            stats["delegated"] += 1
            stats["no_fit"] += int(bad.sum())
            if bad.all():
                continue
            good = (*args[:3], args[3][~bad], *args[4:])
            result = _native.bls_likelihood(*good)
        require(result is not None and len(ref) == len(result) == 7, f"valid result {i}")
        for j, (a, b) in enumerate(zip(ref, result, strict=True)):
            require(a.dtype == b.dtype and a[~bad].shape == b.shape, f"shape {i}/{j}")
            require(a[~bad].tobytes() == b.tobytes(), f"values {i}/{j}")
        stats["compared"] += int((~bad).sum())
    require(stats["compared"] + stats["no_fit"] == stats["trials"], "accounting")
    return dict(seed=SEED, **stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=4096)
    count = parser.parse_args().cases
    require(count > 0, "positive cases")
    print(json.dumps(stress(count), sort_keys=True))

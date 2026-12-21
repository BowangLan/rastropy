"""Bytewise differential check of both weighted dense objectives, including no-fit grids."""

import argparse
import json
import warnings
from collections import Counter
from functools import reduce
from operator import add

import numpy as np
from astropy.timeseries.periodograms.bls.methods import bls_impl

from docs.benchmarks.bls_screen import stress as unweighted
from docs.benchmarks.development275.schedule import require
from rastropy import _native

SEED = 4272026
CASES = 8192


def case(i):
    """Vary flux range and inverse variances independently of bin and phase geometry."""
    t, y, _, p, widths, h, _ = unweighted.case(i)
    rng = np.random.default_rng([SEED, i])
    n = len(t)
    amplitude = rng.choice([2.0**-16, 4096, 1, 2.0 ** rng.uniform(-16, 12)])
    y = y / np.abs(y).max() * amplitude
    match i % 7:
        case 0:
            weights = np.full(n, 0.75)
            weights[::2] = np.nextafter(0.75, 0)
        case 1:
            weights = np.ones(n)
            weights[0] = (2**18 - n + 1) * (1 - 1e-8)
        case 2:
            weights = np.full(n, 1.0 / n)
            weights[-1] += 1e-9
        case 3:
            weights = np.ones(n)
            weights[0] -= 42 * np.finfo(float).eps
        case 4:
            weights = np.full(n, 2.0**26 / n)
            weights[-1] *= 0.99999
        case 5:
            weights = np.full(n, 12.5)
        case _:
            weights = rng.uniform(0.01, 0.12, n) ** -2
            weights *= 2.0 ** rng.uniform(0.02, 25.98) / weights.sum()
            weights = np.maximum(weights, weights.sum() * 2.0**-17)
    total = reduce(add, map(float, weights), 0.0)
    require(1 <= total <= 2**26 and min(weights) >= total * 2.0**-18, f"admission {i}")
    require(2.0**-16 <= abs(y).max() <= 4096 and np.any(weights != 1), f"flux {i}")
    wrap = int(np.ceil(max(p) / (min(widths) / h)))
    require(wrap < 8 * n and wrap + h + 1 <= 8192 and len(widths) >= 4, f"dense {i}")
    return t, y, weights, p, widths, h


def trial(i):
    values = case(i)
    before = [a.tobytes() for a in values[:5]]
    common = None
    for likelihood in (True, False):
        args = (*values, likelihood)
        expected = bls_impl(*args)
        result = _native.bls_likelihood(*args)
        bad = np.isneginf(expected[0])
        good = ~bad
        require(np.array_equal(np.isfinite(expected[0]), good), f"reference {i}")
        if common is not None:
            require(np.array_equal(bad, common), "eligibility independent of objective")
        common = bad
        if bad.any():
            require(result is None, f"must decline complete grid {i}")
            if good.any():
                result = _native.bls_likelihood(*args[:3], args[3][good], *args[4:])
        require([a.tobytes() for a in args[:5]] == before, f"input state {i}")
        if not good.any():
            continue
        require(result is not None and len(expected) == len(result) == 7, f"fields {i}")
        for j, (a, b) in enumerate(zip(expected, result, strict=True)):
            target = a[good]
            require(
                target.dtype == b.dtype and target.shape == b.shape and b.strides == (8,),
                f"layout {i}/{j}",
            )
            require(target.tobytes() == b.tobytes(), f"values {i}/{likelihood}/{j}")
        require(result[0].tobytes() == result[6 if likelihood else 5].tobytes(), "objective")
    return Counter(
        trials=len(common),
        compared=int(np.count_nonzero(~common)),
        no_fit=int(common.sum()),
        delegated=int(common.any()),
    )


def stress(count=CASES):
    require(type(count) is int and count > 0, "positive integer")
    totals = Counter()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for i in range(count):
            totals.update(trial(i))
    require(totals["trials"] == totals["compared"] + totals["no_fit"], "all periods")
    return dict(seed=SEED, geometry=unweighted.SEED, cases=count, objectives=2, **totals)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cases", type=int, default=CASES)
    print(json.dumps(stress(cli.parse_args().cases), sort_keys=True))

"""Direct comparison of the two prepared-grid kernels across a reproducible SNR corpus."""

import argparse
import json
from collections import Counter

import numpy as np
from astropy.timeseries.periodograms.bls.methods import bls_impl

from docs.benchmarks.bls_screen.stress import SEED, case
from docs.benchmarks.development275.schedule import require
from rastropy import _native


def trial(i):
    # Share the exact prepared inputs with the earlier likelihood test.
    args = (*case(i)[:-1], False)
    before = [a.tobytes() for a in args[:5]]
    expected = bls_impl(*args)
    observed = _native.bls_likelihood(*args)
    mask = np.isneginf(expected[0])
    valid = ~mask
    require(np.array_equal(np.isfinite(expected[0]), valid), f"reference {i}")
    if mask.any():
        require(observed is None, f"must decline entire grid {i}")
        if valid.any():
            subset = (*args[:3], args[3][valid], *args[4:])
            observed = _native.bls_likelihood(*subset)
    require(before == [a.tobytes() for a in args[:5]], f"inputs {i}")
    if valid.any():
        require(observed is not None and len(expected) == len(observed) == 7, f"fields {i}")
        for j, (a, b) in enumerate(zip(expected, observed, strict=True)):
            want = a[valid]
            require(want.dtype == b.dtype and want.shape == b.shape, f"layout {i}/{j}")
            require(want.tobytes() == b.tobytes(), f"values {i}/{j}")
        require(observed[0].tobytes() == observed[5].tobytes(), "power is depth SNR")
    return Counter(
        trials=len(mask),
        compared=int(valid.sum()),
        no_fit=int(mask.sum()),
        delegated=int(mask.any()),
    )


def stress(count):
    require(type(count) is int and count > 0, "positive integer")
    totals = Counter()
    for i in range(count):
        totals.update(trial(i))
    require(totals["trials"] == totals["no_fit"] + totals["compared"], "trial accounting")
    return dict(seed=SEED, cases=count, **totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=8192)
    print(json.dumps(stress(parser.parse_args().cases), sort_keys=True))

"""Derive integer index hashes from source redshifts independently of Astropy."""

import gzip
import hashlib
import itertools
import json
import sys
from pathlib import Path

import numpy as np

from benchmarks.sky_search import SDSS_ROWS, SDSS_SHA
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development334.measure import SIZES


def digest(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def oracle(path):
    require(sha(path) == SDSS_SHA, "archive")
    with gzip.open(path, "rb") as stream:
        redshifts = [float(row.split()[3]) for row in itertools.islice(stream, 80, None)]
    require(len(redshifts) == SDSS_ROWS and np.all(np.isfinite(redshifts)), "redshifts")
    result = {}
    for size, n in SIZES.items():
        count = min(n, SDSS_ROWS)
        bands = n // count
        order = np.array(sorted(range(count), key=redshifts.__getitem__), dtype="<i8")
        positions = np.array([b + bands * k for k in order for b in range(bands)], dtype="<i8")
        labels = np.arange(n, dtype="<i8")
        inverse = np.full(n, -1, dtype="<i8")
        inverse[positions] = labels
        require(inverse.min() >= 0, "permutation")
        result[size] = dict(
            positions=digest(positions),
            query=digest(order),
            keys=digest((labels // bands).astype(">i8")),
            source=digest(labels),
            output=digest(inverse),
        )
    return result


if __name__ == "__main__":
    print(json.dumps(oracle(Path(sys.argv[1])), indent=2))

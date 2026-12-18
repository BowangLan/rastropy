"""Independently read the three complete columns and convert in vectorized Astropy."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from astropy import units as u

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development342.measure import INPUT, SIZES


def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def main(source):
    require(sha(source) == INPUT, "catalog")
    table = pq.read_table(source, columns=["objectid", "objra", "objdec"], use_threads=False)
    ids = table["objectid"].to_numpy()
    require(len(ids) == len(np.unique(ids)) == SIZES["super"], "object count")
    angles = np.stack((table["objra"].to_numpy(), table["objdec"].to_numpy()), axis=1)
    require(np.isfinite(angles).all() and angles.dtype == np.float32, "angles")
    radians = u.Quantity(angles, u.deg).to_value(u.rad)
    out = {
        tier: dict(ids=digest(ids[:n]), degree=digest(angles[:n]), values=digest(radians[:n]))
        for tier, n in SIZES.items()
    }
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

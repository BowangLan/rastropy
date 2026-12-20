"""Independent cone membership via the half-angle identity on unit vectors."""

import argparse
import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development361.study import FILE, HERE, SELECTED, SHA, SIZES


def values(x):
    a = np.ascontiguousarray(x)
    require(a.dtype.str in ("<f8", "<i8") and a.ndim == 1, "dtype or shape")
    return digest(a)


def unit(x, y):
    lon, lat = np.deg2rad(x), np.deg2rad(y)
    return np.stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)), axis=-1)


def reference(path, task):
    # Use the Table reader, a separate projection and independently chosen
    # arithmetic. Compare against both Astropy processes and against Rust.
    n = SIZES[task]
    data = pq.read_table(path, columns=["objdec", "objectid", "objra"], use_threads=False)[:n]
    ids = data["objectid"].to_numpy()
    ra, dec = (data[k].to_numpy().astype(float) for k in ("objra", "objdec"))
    require(len(ids) == n == len(np.unique(ids)) and not data["objra"].null_count, "objects")
    require(all(np.isfinite(x).all() for x in (ra, dec)), "finite positions")
    xyz = unit(ra, dec)
    center = unit(17.0, -28.0)
    near = np.linalg.norm(xyz - center, axis=1)
    far = np.linalg.norm(xyz + center, axis=1)
    radius = np.rad2deg(2 * np.arctan2(near, far))
    keep = radius <= 2.0
    margin = float(np.min(np.abs(radius - 2.0)))
    require(keep.sum() == SELECTED[task] and margin > 1e-10, "count or ambiguous edge")
    evidence = dict(
        input=[values(x) for x in (ids, ra, dec)],
        output=[values(x[keep]) for x in (ids, ra, dec)],
        rows=n,
        selected=SELECTED[task],
        first=int(ids[keep][0]),
        last=int(ids[keep][-1]),
    )
    return evidence, margin, radius[keep]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--write", action="store_true")
    opts = parser.parse_args()
    path = opts.directory / FILE
    require(sha(path) == SHA, "catalog identity")
    answers = {k: reference(path, k)[0] for k in SIZES}
    target = HERE / "reference.json"
    if opts.write:
        target.write_bytes(canonical(answers) + b"\n")
    require(answers == json.loads(target.read_bytes()), "reference drift")
    print("Verified all three ZTF selections and their ordered IDs and positions")


if __name__ == "__main__":
    main()

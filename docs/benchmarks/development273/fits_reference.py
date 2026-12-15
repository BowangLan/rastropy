"""Independent stock Astropy replay of every eligible ZTF object, without timing."""

import argparse
import io
import json
import multiprocessing
import platform
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import astropy
import numpy as np
import pyarrow
from astropy.table import Column, MaskedColumn, Table

from benchmarks import masked_visits as study
from examples.visit_scatter import scatter


def stock_batch(batch):
    # Independently select eligible whole light curves from run lengths.
    a = batch.arrays
    starts = np.flatnonzero(a["point_row"] == 1)
    assert len(starts) == batch.metadata["object_rows"] and starts[0] == 0
    counts = np.add.reduceat(a["valid"].astype("i8"), starts)
    take = np.repeat(counts >= 20, np.diff(np.r_[starts, len(a["valid"])]))
    visits = Table()
    visits["objectid"] = Column(a["objectid"][take])
    visits["mag"] = MaskedColumn(a["mag"][take], mask=~a["valid"][take], unit="mag")
    f = io.BytesIO()
    visits.write(f, format="fits")
    f.seek(0)
    t = Table.read(f, format="fits", memmap=False)
    before = study.state(t)
    result = scatter(t)
    assert study.state(t) == before
    expected_ids = np.sort(a["objectid"][starts[counts >= 20]])
    assert np.array_equal(result["objectid"], expected_ids)
    assert all(col.unit == "mag" and not col.mask.any() for col in list(result.itercols())[1:])
    return dict(
        group=batch.metadata["row_group"],
        start=batch.metadata["object_row_start"],
        objects=len(starts),
        raw=len(take),
        kept=len(t),
        masked=int(t["mag"].mask.sum()),
        eligible=len(result),
        fits=study.state(result),
    )


def row_group(arg):
    tile, group = arg
    assert "rastropy" not in sys.modules
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        rows = [stock_batch(b) for b in study.iter_ztf_batches(tile, row_groups=[group])]
    assert "rastropy" not in sys.modules
    print(f"Checked row group {group} with stock Astropy", file=sys.stderr, flush=True)
    return rows


def run(path, workers):
    assert study.digest(path) == study.PINNED_REFERENCE["sha256"]
    groups = [(path, i) for i in range(7)]
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as pool:
        rows = [row for batch in pool.map(row_group, groups) for row in batch]
    assert study.digest(path) == study.PINNED_REFERENCE["sha256"]
    assert sum(r["raw"] for r in rows) == study.PINNED_REFERENCE["raw_observations"]
    assert sum(r["objects"] for r in rows) == study.PINNED_REFERENCE["object_rows"]
    return dict(
        tile=study.PINNED_REFERENCE["sha256"],
        scripts={
            p.name: study.digest(p)
            for p in (
                Path(__file__),
                study.ROOT / "examples/visit_scatter.py",
                study.ROOT / "benchmarks/ztf.py",
                Path(study.__file__),
            )
        },
        versions=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            pyarrow.__version__,
        ],
        workers=workers,
        batches=rows,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tile", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 8), default=1)
    args = parser.parse_args()
    print(json.dumps(run(args.tile, args.workers), indent=2))

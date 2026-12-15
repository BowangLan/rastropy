"""Compare the native catalog before and after FITS, then check a stock subsample."""

import argparse
import io
import json
import platform
import warnings
from pathlib import Path

import astropy
import numpy as np
import pyarrow
from astropy.table import MaskedColumn, Table

import rastropy
from benchmarks import masked_visits as study
from examples.visit_scatter import scatter
from rastropy import _native

STEP = 128


def equal(left, right):
    assert type(left) is type(right)
    assert left.colnames == right.colnames
    for name in left.colnames:
        a, b = left[name], right[name]
        assert type(a) is type(b) and a.unit == b.unit and a.shape == b.shape
        # FITS stores integers and floats in big endian byte order.
        assert a.dtype.newbyteorder("=") == b.dtype.newbyteorder("=")
        assert np.asarray(a).tobytes() == np.asarray(b, dtype=a.dtype).tobytes()
        if isinstance(a, MaskedColumn):
            assert np.array_equal(a.mask, b.mask)
            assert not a.mask.any()


def accelerated(table):
    before = study.state(table)
    with rastropy.accelerate_tables(aggregate=True) as scope, rastropy.capture_dispatch() as log:
        out = scatter(table)
    assert scope.restored and scope.aggregate_calls == 3 and before == study.state(table)
    assert log["table.group_by", "rust", ""] == 1
    for label in study.CALLS:
        assert log["table.groups.aggregate", "rust", label] == 1
    return out


def check_sample(t, result):
    """Deterministic systematic sample and the two endpoints within every batch."""
    objects = np.asarray(result["objectid"])
    indices = np.unique(np.r_[np.arange(0, len(objects), STEP), len(objects) - 1])
    sample = t[np.isin(t["objectid"], objects[indices])]
    before = study.state(sample)
    # Outside any scope with the original Table, using the example's Astropy imports.
    with rastropy.capture_dispatch() as log:
        reference = scatter(sample)
    assert not log and before == study.state(sample)
    subset = result[indices]
    equal(reference, subset)
    return len(indices), study.state(reference)


def check_batch(batch, seen):
    ids, values, mask = study.select(batch.arrays)
    raw = Table(dict(objectid=ids, mag=MaskedColumn(values, mask=mask, unit="mag")), copy=False)
    objects = np.unique(ids)
    rows = np.unique(batch.arrays["object_row"][batch.arrays["valid"]], return_counts=True)
    assert len(objects) == np.count_nonzero(rows[1] >= 20)
    assert seen.isdisjoint(objects)
    seen.update(objects)

    f = io.BytesIO()
    raw.write(f, format="fits")
    f.seek(0)
    reread = Table.read(f, format="fits", memmap=False)
    x = reread["mag"]
    assert np.array_equal(reread["objectid"], ids)
    assert type(x) is MaskedColumn and x.unit == "mag" and x.dtype.str == ">f4"
    assert np.array_equal(x.mask, mask) and np.isnan(np.asarray(x)[mask]).all()
    assert values[~mask].tobytes() == np.asarray(x, dtype=values.dtype)[~mask].tobytes()
    direct = accelerated(raw)
    reloaded = accelerated(reread)
    assert np.array_equal(reloaded["objectid"], objects)
    equal(direct, reloaded)
    n, oracle = check_sample(reread, reloaded)
    return dict(
        group=batch.metadata["row_group"],
        start=batch.metadata["object_row_start"],
        objects=batch.metadata["object_rows"],
        raw=batch.metadata["raw_observations"],
        kept=len(ids),
        masked=int(mask.sum()),
        eligible=len(objects),
        sampled=n,
        original=study.state(direct),
        fits=study.state(reloaded),
        stock_sample=oracle,
    )


def run(path):
    source = study.PINNED_REFERENCE
    assert study.digest(path) == source["sha256"]
    assert _native.build_info()["profile"] == "release"
    seen = set()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        rows = [check_batch(batch, seen) for batch in study.iter_ztf_batches(path)]
    totals = {
        name: sum(row[name] for row in rows)
        for name in ("objects", "raw", "kept", "masked", "eligible", "sampled")
    }
    assert (
        totals["objects"] == source["object_rows"] and totals["raw"] == source["raw_observations"]
    )
    assert totals["eligible"] == len(seen)
    assert study.digest(path) == source["sha256"]
    return dict(
        tile=source["sha256"],
        scripts={
            p.name: study.digest(p)
            for p in (
                Path(__file__),
                study.ROOT / "examples/visit_scatter.py",
                study.ROOT / "benchmarks/ztf.py",
                Path(study.__file__),
            )
        },
        native=study.digest(_native.__file__),
        versions=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            pyarrow.__version__,
        ],
        step=STEP,
        totals=totals,
        batches=rows,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tile", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.tile), indent=2))

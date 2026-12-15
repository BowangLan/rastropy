"""Untimed reader and table-grouping differentials across all five order-3 DR24 files."""

import argparse
import hashlib
import json
import platform
import sys
import warnings
from pathlib import Path

import astropy
import numpy as np
import pyarrow
import pyarrow.compute as pc
import pyarrow.parquet as pq
from astropy.table import MaskedColumn, Table

import rastropy
from benchmarks import masked_visits as original
from rastropy import _native
from rastropy.table.lightcurve import LightCurves, read_lightcurves

MANIFEST = Path(__file__).resolve().parent.parent / "development249/raw/shards.json"
NAMES = ["hmjd", "mag", "magerr", "catflags"]
MINIMUM = 20
BATCH = 32768


def oracle(batch):
    """Classify with Arrow's predicates and count with exclusive prefix differences."""
    obj = batch.column("lightcurve")
    ids = batch.column("objectid")
    epochs = batch.column("nepochs")
    assert not (ids.null_count or epochs.null_count or obj.null_count)
    lengths = epochs.to_numpy()
    assert lengths.min() > 0
    leaves = [obj.field(k) for k in NAMES]
    for leaf in leaves:
        assert not leaf.null_count and np.array_equal(leaf.value_lengths().to_numpy(), lengths)
    t, v, err, flags = [x.flatten() for x in leaves]
    assert not any(x.null_count for x in (t, v, err, flags))
    keep = pc.and_(pc.is_finite(t), pc.is_finite(v))
    keep = pc.and_(keep, pc.is_finite(err))
    keep = pc.and_(keep, pc.greater(err, 0.0))
    valid = pc.and_(keep, pc.equal(flags, 0)).to_numpy(zero_copy_only=False)
    prefix = np.empty(len(valid) + 1, dtype=np.int64)
    prefix[0] = 0
    np.cumsum(valid, out=prefix[1:])
    offsets = leaves[0].offsets.to_numpy()
    counts = np.diff(prefix[offsets - offsets[0]])
    retain = counts >= MINIMUM
    slots = np.repeat(retain, lengths)
    expanded = ids.to_numpy()[retain]
    return LightCurves(
        expanded,
        lengths[retain],
        np.ma.MaskedArray(v.to_numpy()[slots], mask=~valid[slots], copy=False),
        len(valid),
        int(prefix[-1]),
    )


def signature(t):
    h = hashlib.sha256()
    h.update(original.state(t).encode())
    h.update(original.state(t.groups.keys).encode())
    original.array(h, t.groups.indices)
    return h.hexdigest()


def compare(standard, sample, h):
    for a, b in zip(standard[:2], sample[:2], strict=True):
        assert a.dtype == b.dtype == np.int64 and np.array_equal(a, b)
    x, y = standard.values, sample.values
    assert x.dtype == y.dtype == np.float32
    assert np.array_equal(x.data.view("u4"), y.data.view("u4"))
    assert np.array_equal(x.mask, y.mask)
    # Build the baseline independently of the packed table adapter.
    ref = Table(
        dict(
            objectid=np.repeat(standard.ids, standard.counts),
            mag=MaskedColumn(x.data, mask=x.mask, unit="mag", copy=False),
        ),
        copy=False,
    )
    test = sample.to_table(unit="mag")
    before = original.state(ref)
    assert before == original.state(test)
    want = signature(ref.group_by("objectid"))
    with rastropy.accelerate_tables() as scope, rastropy.capture_dispatch() as log:
        got = signature(test.group_by("objectid"))
    assert scope.restored and scope.calls == 1 and got == want
    assert original.state(test) == original.state(ref) == before
    assert log["table.group_by", "rust", ""] == int(len(test) >= 4096)
    for value in (before, want):
        h.update(value.encode())
    return int(len(test) >= 4096)


def audit(path, info):
    assert path.stat().st_size == info["bytes"] and original.digest(path) == info["sha256"]
    with rastropy.capture_dispatch() as routes:
        series = read_lightcurves(path, masked=True, minimum=MINIMUM)
    names = ["objectid", "nepochs", *["lightcurve." + k for k in NAMES]]
    records = raw = good = i = j = blocks = rust = 0
    h = hashlib.sha256()
    with pq.ParquetFile(path) as f:
        groups = f.num_row_groups
        assert routes == {("table.read_lightcurves", "rust", "masked"): groups}
        for batch in f.iter_batches(batch_size=BATCH, columns=names, use_threads=False):
            expected = oracle(batch)
            a, b = i + len(expected.ids), j + len(expected.values)
            sample = LightCurves(
                series.ids[i:a],
                series.counts[i:a],
                series.values[j:b],
                expected.raw_visits,
                expected.good_visits,
            )
            rust += compare(expected, sample, h)
            i, j = a, b
            raw += expected.raw_visits
            good += expected.good_visits
            records += len(batch)
            blocks += 1
    assert i == len(series.ids) and j == len(series.values)
    assert records == info["rows"] and (raw, good) == series[3:]
    assert original.digest(path) == info["sha256"]
    return dict(
        file=path.name,
        sha256=info["sha256"],
        objects=records,
        raw=raw,
        good=good,
        eligible=i,
        visits=j,
        masked=int(series.values.mask.sum()),
        row_groups=groups,
        batches=blocks,
        rust_groups=rust,
        paired_state=h.hexdigest(),
    )


def run(folder):
    assert _native.build_info()["profile"] == "release"
    records = []
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for info in json.loads(MANIFEST.read_text()).values():
            record = audit(folder / info["name"], info)
            print(record["file"], record["visits"], file=sys.stderr, flush=True)
            records.append(record)
    return dict(
        script=original.digest(__file__),
        pipeline=original.digest(original.__file__),
        manifest=original.digest(MANIFEST),
        native=original.digest(_native.__file__),
        versions=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            pyarrow.__version__,
        ],
        minimum=MINIMUM,
        batch=BATCH,
        files=records,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    print(json.dumps(run(parser.parse_args().input), indent=2))

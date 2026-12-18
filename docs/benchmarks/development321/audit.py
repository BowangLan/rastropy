"""Rebuild per-source scores with plain NumPy, by width rather than by table group."""

import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from astropy.table import Table
from worker import FIELDS, INPUT, TIERS, sha, stamp

import rastropy as rt
from rastropy import _native


def sources(path, limit):
    # Read row groups rather than iter_batches. Match list offsets against nepochs.
    parts = []
    raw = good = 0
    with pq.ParquetFile(path) as file:
        for i in range(file.num_row_groups):
            batch = file.read_row_group(i, columns=FIELDS, use_threads=False).slice(0, limit)
            series = batch["lightcurve"].combine_chunks()
            ids = batch["objectid"].to_numpy()
            count = batch["nepochs"].to_numpy()
            for key in ("hmjd", "mag", "magerr", "catflags"):
                np.testing.assert_array_equal(np.diff(series.field(key).offsets.to_numpy()), count)
            t, x, err, flags = [
                series.field(k).flatten().to_numpy() for k in ("hmjd", "mag", "magerr", "catflags")
            ]
            drop = (flags != 0) | ~np.isfinite(t) | ~np.isfinite(x) | ~np.isfinite(err) | (err <= 0)
            x = x.copy()
            x[drop] = np.nan
            ends = count.cumsum()
            missing = np.diff(np.r_[0, drop.cumsum()[ends - 1]])
            keep = (count - missing) >= 20
            good += len(x) - int(drop.sum())
            raw += len(x)
            parts.append((ids[keep], count[keep], x[np.repeat(keep, count)]))
            limit -= len(batch)
            if not limit:
                break
    assert limit == 0
    return (*map(np.concatenate, zip(*parts, strict=True)), raw, good)


def verify(path, limit):
    ids, n, x, raw, good = sources(path, limit)
    starts = n.cumsum() - n
    order = ids.argsort(kind="stable")
    keys = ids[order]
    assert np.all(keys[1:] > keys[:-1])
    widths = np.unique(n)
    std = np.empty_like(ids, dtype=x.dtype)
    var = np.empty_like(std)
    for width in widths:
        take = n == width
        matrix = x[starts[take, None] + np.arange(width)]
        std[take] = np.nanstd(matrix, axis=1)
        var[take] = np.nanvar(matrix, axis=1)
    with rt.capture_dispatch() as calls, rt.accelerate_tables(aggregate=True):
        data = Table({"objectid": np.repeat(ids, n), "mag": x}, copy=False)
        groups = data.group_by("objectid")
        for fn, scores in ((np.nanstd, std), (np.nanvar, var)):
            out = groups.groups.aggregate(fn)
            assert out["objectid"].tobytes() == keys.tobytes()
            assert out["mag"].dtype == x.dtype and out["mag"].tobytes() == scores[order].tobytes()
            assert calls["table.groups.aggregate", "rust", fn.__name__] == 1
    pick = order[std[order] >= 0.1]
    result = dict(
        data=dict(
            input=[stamp(a) for a in (ids, n, x)],
            raw=raw,
            good=good,
            sources=len(ids),
            visits=len(x),
            missing=int(np.isnan(x).sum()),
            longest=int(n.max()),
            retained=len(pick),
        ),
        widths=len(widths),
        scores=[stamp(keys), stamp(std[order])],
        selected=[stamp(ids[pick]), stamp(std[pick])],
        variance=stamp(var[order]),
        edges=stamp(np.r_[0, n[order].cumsum()]),
    )
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    source = Path(sys.argv[1])
    assert sha(source) == INPUT
    results = {tier: verify(source, limit) for tier, limit in TIERS.items()}
    print(
        json.dumps(
            dict(results=results, binary=sha(Path(_native.__file__))), indent=2, sort_keys=True
        )
    )

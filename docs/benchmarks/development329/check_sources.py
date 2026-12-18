"""Independent input read, separated by source width and compared with the scoped table."""

import json
import sys
from pathlib import Path

import numpy as np
from astropy.table import Table

import rastropy as rt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "development321"))
from audit import sources  # noqa: E402
from worker import INPUT, TIERS, sha, stamp  # noqa: E402


def audit(path, limit):
    ids, n, x, raw, good = sources(path, limit)
    starts = n.cumsum() - n
    order = ids.argsort(kind="stable")
    keys = ids[order]
    assert np.all(keys[1:] > keys[:-1])
    lo = np.empty_like(ids, dtype=x.dtype)
    hi = np.empty_like(lo)
    for width in np.unique(n):
        take = n == width
        matrix = x[starts[take, None] + np.arange(width)]
        lo[take] = np.nanmin(matrix, axis=1)
        hi[take] = np.nanmax(matrix, axis=1)
    with rt.capture_dispatch() as calls, rt.accelerate_tables(aggregate=True):
        data = Table({"objectid": np.repeat(ids, n), "mag": x}, copy=False)
        groups = data.group_by("objectid")
        for fn, values in ((np.nanmin, lo), (np.nanmax, hi)):
            out = groups.groups.aggregate(fn)
            assert stamp(out["objectid"]) == stamp(keys)
            assert stamp(out["mag"]) == stamp(values[order])
            assert calls["table.groups.aggregate", "rust", fn.__name__] == 1
    delta = hi[order] - lo[order]
    keep = delta >= 0.5
    return {
        "data": dict(
            input=[stamp(a) for a in (ids, n, x)],
            raw=raw,
            good=good,
            sources=len(ids),
            visits=len(x),
            missing=int(np.isnan(x).sum()),
            longest=int(n.max()),
            retained=int(keep.sum()),
        ),
        "min": [stamp(keys), stamp(lo[order])],
        "max": [stamp(keys), stamp(hi[order])],
        "range": [stamp(keys), stamp(delta)],
        "selected": [stamp(keys[keep]), stamp(delta[keep])],
        "edges": stamp(np.r_[0, n[order].cumsum()]),
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    source = Path(sys.argv[1])
    assert sha(source) == INPUT
    results = {tier: audit(source, n) for tier, n in TIERS.items()}
    print(json.dumps(results, indent=2, sort_keys=True))

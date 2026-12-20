"""Independent checks on exposure, visit, block and candidate state."""

import hashlib
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest
from examples import infrared_search as survey


def update(h, a):
    require(type(a) is np.ndarray, "plain array")
    h.update(canonical([a.dtype.descr, a.shape, a.strides, a.flags.num, a.base is None]))
    h.update(a.tobytes())


def arrays(*values):
    h = hashlib.sha256()
    for a in values:
        update(h, a)
    return h.hexdigest()


def input_record(path, parents, rows, v, m):
    require(
        (v.parents == parents).all() and v.offsets[0] == 0 and v.offsets[-1] == len(v.times), "IDs"
    )
    require(v.errors.shape == v.flux.shape == (2, len(v.times)), "bands")
    require(np.all(np.isfinite(v.flux)) and np.all(v.flux > 0), "flux")
    require(np.all(np.isfinite(v.errors)) and np.all(v.errors > 0), "errors")
    n = np.diff(v.offsets)
    require(np.all(n >= 0) and np.all(v.counts >= 3), "sampling")
    require(np.all(np.diff(v.times)[np.diff(np.repeat(parents, n)) == 0] > 60), "visits")
    kept = np.flatnonzero(m.assignment >= 0)
    require(np.array_equal(np.bincount(m.assignment[kept]), v.counts), "membership")
    require(np.isin(kept, m.clean).all() and np.isin(m.clean, m.nearest).all(), "quality")
    require(m.associated[m.nearest].all() and m.eligible[m.associated].all(), "association")
    require((rows["parent"][kept] == np.repeat(parents, n)[m.assignment[kept]]).all(), "host")
    return dict(
        file=sha(path),
        exposures=arrays(parents, rows),
        selection=arrays(*m),
        visits=arrays(*v),
        sizes=[
            len(rows),
            int(m.eligible.sum()),
            int(m.associated.sum()),
            len(m.nearest),
            len(m.clean),
            len(kept),
            len(v.times),
        ],
        lengths=n.tolist(),
        parents=parents.tolist(),
        fits=int(np.count_nonzero(n >= 2)) * 2,
    )


def initial(path):
    parents, rows = survey.read(path)
    v, m = survey.prepare(parents, rows)
    return input_record(path, parents, rows, v, m)


def partitions(v, fitted, states, choices):
    """Check each array before folding it into the order-dependent digest."""
    edges = hashlib.sha256()
    decisions = hashlib.sha256()
    total, splits = 0, 0
    seen = set()
    for i, (pair, bases, c, parent) in enumerate(
        zip(fitted, states, choices, v.parents, strict=True)
    ):
        a, b = v.offsets[i : i + 2]
        n = b - a
        require(c.parent == parent and c.visits == n and type(c.passes) is bool, "prediction")
        if n < 2:
            require(
                pair is None and bases is None and not c.passes and c.peak is None, "short curve"
            )
            continue
        t = v.times[a:b]
        cells = np.r_[t[0], 0.5 * (t[1:] + t[:-1]), t[-1]]
        require(len(pair) == len(bases) == 2, "two bands")
        for e, base in zip(pair, bases, strict=True):
            require(
                type(e) is np.ndarray and e.dtype == np.float64 and e.shape == (len(e),), "array"
            )
            require(e.base is None and e.strides == (8,) and e.flags.num == 1287, "layout")
            require(id(e) not in seen and 2 <= len(e) <= n, "length and ownership")
            seen.add(id(e))
            require(e[0] == t[0] and e[-1] == t[-1] and np.all(np.diff(e) > 0), "limits")
            require(np.isin(e, cells).all(), "midpoints")
            update(edges, e)
            require(base.high.dtype == np.bool_ and base.high.shape == (n,), "mask")
            require(not base.high.all() and base.scatter >= 0 and base.error > 0, "baseline")
            decisions.update(canonical(list(map(float, base[:3]))))
            update(decisions, base.high)
            total += len(e)
            splits += int(len(e) > 2)
        joint = bases[0].high & bases[1].high
        p = c.peak
        require((p is not None) == np.any(joint[1:] & joint[:-1]), "joint excess")
        if p is not None:
            x, y = np.searchsorted(t, [p.first, p.last])
            require(x < y and t[x] == p.first and t[y] == p.last and joint[x : y + 1].all(), "run")
            require((not x or not joint[x - 1]) and (y == n - 1 or not joint[y + 1]), "maximal")
            for k, date in enumerate((p.peak_w1, p.peak_w2)):
                require(t[x + np.argmax(v.flux[k, a + x : a + y + 1])] == date, "band peak")
    return dict(
        edges=edges.hexdigest(),
        decisions=decisions.hexdigest(),
        counts=[total, splits],
        predictions=digest(canonical(choices)),
        samples=arrays(*v),
        fits=len(seen),
    )


def check_file(path, choices):
    """A separate encoding checks missing fields and float round trips."""
    encoded = ["parent,visits,passes,first,last,peak_w1,peak_w2,score,date"]
    for p in choices:
        label = f"{p.parent},{p.visits},{int(p.passes)}"
        if p.peak is None:
            encoded.append(label + "," * 6)
        else:
            encoded.append(",".join([label, *[repr(x) for x in p.peak], repr(p.peak.date)]))
    raw = ("\n".join(encoded) + "\n").encode("ascii")
    require(raw == Path(path).read_bytes(), "CSV")
    return digest(raw)

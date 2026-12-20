"""One matched population draw. Timed detection is blind to the simulated labels."""

import hashlib
import time
import warnings
from contextlib import nullcontext

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from examples.sparse_survey import LENGTHS, detect, evaluate, fit, simulate

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def array(h, x):
    h.update(canonical([x.dtype.str, x.shape, x.strides, int(x.flags.num)]))
    h.update(x.tobytes())


def batch_hash(batch):
    h = hashlib.sha256()
    for part in batch:
        array(h, part)
    return h.digest()


def checked_output(batch, edges, detections, expected, h):
    require(batch_hash(batch) == expected, "changed inputs or labels")
    t = batch.times
    n = len(t)
    size = len(batch.kind)
    require(type(edges) is list and len(edges) == size, "fits")
    require(len(set(map(id, edges))) == size, "shared arrays")
    lengths = np.fromiter(map(len, edges), dtype=np.int64, count=size)
    require(np.all((lengths >= 2) & (lengths <= n)), "edge counts")
    for e in edges:
        if (
            type(e) is not np.ndarray
            or e.dtype != np.float64
            or e.ndim != 1
            or e.strides != (8,)
            or e.flags.num != 1287
            or e.base is not None
        ):
            raise ValueError("edge layout or ownership")
    payload = np.concatenate(edges)
    stops = lengths.cumsum()
    starts = stops - lengths
    require(np.all(payload[starts] == t[0]) and np.all(payload[stops - 1] == t[-1]), "endpoints")
    require(np.all(np.delete(np.diff(payload), stops[:-1] - 1) > 0), "strict edges")
    cells = np.r_[t[0], 0.5 * (t[1:] + t[:-1]), t[-1]]
    require(np.isin(payload, cells).all(), "non-cell edge")
    for a in (lengths, payload, *detections):
        array(h, a)
    flag, hit = evaluate(batch, detections)
    array(h, flag)
    array(h, hit)
    group = np.where(
        batch.kind == 0,
        0,
        (batch.kind - 1) * 5 + np.searchsorted([2, 3, 4, 6, 10], batch.strength) + 1,
    )

    def counts(mask):
        return np.bincount(group[mask], minlength=16).tolist()

    return dict(split=counts(lengths > 2), flag=counts(flag), hit=counts(hit), edges=len(payload))


def visit(template, size, draw, blocks, api):
    source = hashlib.sha256()
    out = hashlib.sha256()
    counts = []
    times = []
    with (
        warnings.catch_warnings(record=True) as log,
        api.capture_dispatch() if api else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        for n in LENGTHS:
            batch = simulate(template, n, size, draw)
            t, x, s = batch[:3]
            before = batch_hash(batch)
            source.update(before)
            a, b = CPU(), WALL()
            edges = fit(t, x, s, blocks=blocks)
            c, d = WALL(), CPU()
            detections = detect(t, x, s, edges)
            e, f = WALL(), CPU()
            times.append([e - b, f - a, c - b, d - a])
            counts.append(checked_output(batch, edges, detections, before, out))
            del edges, detections, batch, t, x, s
        require(not log, ("warnings", [str(w.message) for w in log]))
    rust = size * len(LENGTHS) if api else 0
    require(
        not api or calls == {("stats.bayesian_blocks", "rust", "measures"): rust},
        ("dispatch", calls),
    )
    return dict(input=source.hexdigest(), output=out.hexdigest(), counts=counts), times, rust

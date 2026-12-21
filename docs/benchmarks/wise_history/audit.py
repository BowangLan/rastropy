"""Check every prefix, boundary, baseline and issued decision in a history replay."""

import hashlib
import lzma
import math

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_survey import check
from docs.benchmarks.infrared_survey.audit import checked_baseline
from examples import wise_history as app


def indices(v):
    for i, (a, b) in enumerate(zip(v.offsets[:-1], v.offsets[1:], strict=True)):
        for j in range(a + 2, b):
            yield i, int(a), j


def same_calls(v, histories, calls):
    """Reconstruct the exact arrays and prior without trusting the worker slices."""
    expected = []
    for i, a, j in indices(v):
        for band in range(2):
            sig = check.arrays(v.times[a:j], v.flux[band, a:j], v.errors[band, a:j])
            expected.append(
                [sig, dict(fitness="measures", ncp_prior=1.32 + 0.577 * math.log10(j - a))]
            )
    require(
        len(expected) == 2 * len(histories) and canonical(calls) == canonical(expected),
        "prefix calls",
    )
    return digest(canonical(expected))


def fingerprint(v, histories, bases, updates, path, *, detailed=False):
    edge, base, events = (hashlib.sha256() for _ in range(3))
    total = 0
    records = zip(indices(v), histories, bases, updates, strict=True)
    for (i, a, j), history, pair, u in records:
        require(history[:3] == (i, a, j), "history order")
        require(u[:3] == (int(v.parents[i]), j - a, float(v.times[j])), "decision order")
        require(len(history.edges) == len(pair) == 2, "two independent bands")
        for b, (bounds, state, flag) in enumerate(zip(history.edges, pair, u[3:], strict=True)):
            require(
                bounds.dtype == np.float64
                and bounds.ndim == 1
                and bounds[0] == v.times[a]
                and bounds[-1] == v.times[j - 1]
                and 2 <= len(bounds) <= j - a,
                "block limits",
            )
            require(state.high.shape == (j - a,) and state.high.dtype == np.bool_, "history mask")
            check.update(edge, bounds)
            base.update(canonical(state[:3]))
            check.update(base, state.high)
            total += len(bounds)
            if detailed:
                earlier = v.times[a:j]
                possible = {0.5 * (x + y) for x, y in zip(earlier[1:], earlier[:-1], strict=True)}
                require(np.all(bounds[:-1] < bounds[1:]) and set(bounds[1:-1]) <= possible, "edges")
                _, m, s, e = checked_baseline(
                    earlier, v.flux[b, a:j], v.errors[b, a:j], bounds, state
                )
                # This independent check may round differently. The measured
                # implementation still has to reproduce the exact bits above.
                z = (float(v.flux[b, j]) - m) / max(s, math.hypot(e, v.errors[b, j]))
                require(flag is bool(z > 5), "five-sigma decision")
        events.update(canonical(list(u) + [u.alert]))
    return dict(
        edges=edge.hexdigest(),
        bases=base.hexdigest(),
        events=events.hexdigest(),
        csv=sha(path),
        updates=len(updates),
        boundaries=total,
        alerts=sum(u.alert for u in updates),
        sources=len({u.parent for u in updates if u.alert}),
    )


def archive(histories, path):
    """Only store the two independent edge lists once. The input archive fixes the rest."""
    raw = canonical([[a.tolist(), b.tolist()] for *_, (a, b) in histories])
    with lzma.open(path, "xb", preset=6) as f:
        f.write(raw)
    return sha(path)


def encoded(v, pairs):
    return [
        app.History(i, a, j, (np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)))
        for (i, a, j), (x, y) in zip(indices(v), pairs, strict=True)
    ]

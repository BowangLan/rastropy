"""One local file to ECSV measurement. Open labels only after the output is closed."""

import hashlib
import time
import warnings
from contextlib import nullcontext

import numpy as np
from astropy.table import Table

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical
from examples import flare_recovery as flare
from examples import stellar_blocks as stars

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def signature(series):
    """Fingerprint array type, data, layout, state and ordering."""
    h = hashlib.sha256()
    for row in series:
        h.update(canonical(len(row)))
        for a in row:
            if a is None:
                h.update(b"N")
                continue
            require(type(a) is np.ndarray, "array subclass")
            h.update(canonical([a.dtype.str, a.shape, a.strides, int(a.flags.num), a.base is None]))
            h.update(a.tobytes())
    return h.hexdigest()


def curve_table(edges):
    return Table(
        {
            "curve": np.repeat(np.arange(len(edges)), [len(a) - 1 for a in edges]),
            "start": np.concatenate([a[:-1] for a in edges]),
            "stop": np.concatenate([a[1:] for a in edges]),
        }
    )


def checked_edges(case, series, edges):
    require(type(edges) is list and len(set(map(id, edges))) == len(series), "shared arrays")
    counts = []
    for (epochs, _, _), e in zip(series, edges, strict=True):
        require(
            type(e) is np.ndarray
            and e.dtype == np.float64
            and e.ndim == 1
            and e.strides == (8,)
            and e.flags.num == 1287
            and e.base is None,
            "edge layout",
        )
        t = np.unique(epochs) if case == "xray" else epochs
        require(2 <= len(e) <= len(t) and np.all(np.diff(e) > 0), "strict partition")
        require(e[0] == t[0] and e[-1] == t[-1], "endpoints")
        require(np.isin(e[1:-1], 0.5 * (t[1:] + t[:-1])).all(), "non-cell boundary")
        if case in ("noise", "excursion", "frequent"):
            targets = dict(noise=[], excursion=[2399.5, 2599.5], frequent=np.arange(49.5, 4999, 50))
            expected = targets[case]
            hits = int(np.isin(e[1:-1], expected).sum())
            counts.append([hits, len(expected) - hits, len(e) - 2 - hits])
    return dict(
        edges=signature([edges]),
        blocks=[len(e) - 1 for e in edges],
        hits_missed_extra=counts,
    )


def load(case, folder):
    return flare.segments(folder) if case == "gj1243" else stars.load(case, folder)


def visit(folder, path, case, blocks, api, original):
    with (
        warnings.catch_warnings(record=True) as log,
        api.capture_dispatch() if api else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        a, b = CPU(), WALL()
        series = load(case, folder)
        if blocks is not None:
            c, d = CPU(), WALL()
            if case == "gj1243":
                edges = flare.fit(series, blocks=blocks)
            else:
                edges = stars.fit(case, series, blocks=blocks)
            e, f = WALL(), CPU()
        else:
            edges = None
        if case == "gj1243":
            found = flare.locate(series, edges)
            table = Table(found, names=("start", "stop"))
        else:
            table = curve_table(edges)
        table.write(path, format="ascii.ecsv")
        g, h = WALL(), CPU()

        timings = dict(wall=g - b, cpu=h - a)
        outcome = dict(input=signature(series), ecsv=sha(path), rows=len(table))
        require(outcome["input"] == original, "changed inputs")
        if edges is not None:
            outcome.update(checked_edges(case, series, edges))
            timings.update(fit_wall=e - d, fit_cpu=f - c)
        if case == "gj1243":
            reference_times = np.concatenate([row[0] for row in series])
            outcome.update(
                candidates=signature([[found]]),
                score=flare.score(found, folder, reference_times),
            )
        require(not log, ("warnings", [str(w.message) for w in log]))
    path.unlink()
    reason = "" if case == "xray" else "measures"
    rust = len(series) if api else 0
    require(
        not api or calls == {("stats.bayesian_blocks", "rust", reason): rust},
        ("unexpected dispatch", calls),
    )
    return outcome, timings, rust

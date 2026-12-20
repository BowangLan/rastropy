"""Fresh 50,000-point controls with matched cadence, signal and noise."""

import time
import warnings
from contextlib import nullcontext

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.populations.visit import checked_edges, curve_table, signature


def samples(case):
    require(case in ("quiet50", "dip50"), "simulation")
    g = np.random.default_rng(3872026)
    n = 50_000
    t = np.cumsum(g.geometric(0.9, n), dtype=float) / 1440
    s = g.uniform(0.65, 1.55, n)
    x = g.normal(size=n) * s
    if case == "dip50":
        x[23500:23680] -= 0.9
    return [(t, x, s)]


def visit(path, case, blocks, api, original):
    with (
        warnings.catch_warnings(record=True) as log,
        api.capture_dispatch() if api else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        a, b = time.process_time_ns(), time.perf_counter_ns()
        series = samples(case)
        ((t, x, s),) = series
        c, d = time.process_time_ns(), time.perf_counter_ns()
        edges = [blocks(t, x, s, fitness="measures", p0=0.05)]
        e, f = time.perf_counter_ns(), time.process_time_ns()
        table = curve_table(edges)
        table.write(path, format="ascii.ecsv")
        g, h = time.perf_counter_ns(), time.process_time_ns()
        timing = dict(wall=g - b, cpu=h - a, fit_wall=e - d, fit_cpu=f - c)
        require(signature(series) == original, "input bytes")
        cells = np.r_[t[0], 0.5 * (t[1:] + t[:-1]), t[-1]]
        indices = np.searchsorted(cells, edges[0])
        require(cells[indices].tobytes() == edges[0].tobytes(), "cell locations")
        result = dict(
            input=original,
            edges=checked_edges(case, series, edges)["edges"],
            ecsv=sha(path),
            rows=len(table),
            indices=indices.tolist(),
            truth=[23500, 23680] if case == "dip50" else [],
        )
        require(not log, "unexpected warnings")
    path.unlink()
    require(not api or calls == {("stats.bayesian_blocks", "rust", "measures"): 1}, "fallback")
    return result, timing, int(api is not None)

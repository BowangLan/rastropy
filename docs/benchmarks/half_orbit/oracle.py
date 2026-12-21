"""Independently recover grid boundaries and fit the peak boxes without the accelerator."""

import math

import numpy as np

from benchmarks.keller_bls import BANDS
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.half_orbit import calls
from docs.benchmarks.weighted_bls.audit import replay


def periods(name, ref, ids):
    lo, hi = BANDS[name][:2]
    require(all(type(i) is int and 0 <= i < ref["sizes"][1] for i in ids), "trial indices")
    frequency = 1.0 / hi + np.asarray(ids, dtype=np.float64) * ref["df"]
    return 1.0 / np.minimum(frequency, 1.0 / lo)


def permitted(ref, days):
    step = ref["widths"][0] / 10.0
    keep = 0
    for w in ref["widths"]:
        part, n = math.modf(w / step)
        if (int(n) + int(part >= 0.5)) * step <= 0.5 * days:
            keep += 1
    require(keep > 0, "at least one fitted width")
    return keep


def regions(name, ref, spans):
    """The endpoint counts and strict decreases prove maximality on a monotone grid."""
    n, widths = ref["sizes"][1:]
    start, previous = 0, widths + 1
    for span in spans:
        a, b, u = (span[k] for k in ("start", "stop", "widths"))
        require(all(type(v) is int for v in (a, b, u)), "integer boundaries")
        require(a == start and a < b <= n and 1 <= u < previous, "ordered regions")
        p, q = periods(name, ref, [a, b - 1])
        require(permitted(ref, p) == permitted(ref, q) == u, "width boundary")
        previous, start = u, b
    require(start == n, "coverage")


def axes(series, name, ref, *, grid=False):
    lo, hi = BANDS[name][:2]
    t, x = series[:2]
    n, m, nw = ref["sizes"]
    baseline = float(t.max() - t.min())
    total = math.floor((hi / lo - 1) / 0.0005 * baseline) + 1
    require(n == len(t) and nw == len(ref["widths"]) and m == total, "grid shape")
    require(ref["df"] == 0.0005 / (hi * baseline), "frequency spacing")
    require(ref["oversample"] == 10 and ref["baseline_days"] == baseline, "phase bins")
    require(digest(np.stack([t, x])) == ref["input_sha256"], "photometry order")
    if grid:
        from benchmarks.keller_bls import grid as make_grid

        p, w, df = make_grid(name, baseline)
        require(df == ref["df"] and digest(p) == ref["sha256"]["period"], "all periods")
        require(canonical(w.tolist()) == canonical(ref["widths"]), "widths")
        return p
    return None


def fields(row, period, objective):
    c, values = row["candidate"], row["values"]
    require(set(values) == set(SCIENCE) and all(map(math.isfinite, values.values())), "fields")
    require(values["period"] == period == c["days"], "selected period")
    require(c["depth"] >= 0 and values["depth_err"] > 0, "depth")
    for name in ("power", "depth", "duration"):
        require(values[name] == c[name], name)
    score = "log_likelihood" if objective == "likelihood" else "depth_snr"
    require(values["power"] == values[score] and values["transit_time"] == c["center"], "score")
    keep = c["duration"] <= period / 2
    away = all(abs(period - edge) > 0.0005 for edge in (0.02, 0.1))
    decision = keep and away and c["in_transit"] >= 5
    require(c["accepted"] is bool(decision), "candidate cuts")


def check(series, name, ref, row, weighted, *, unrestricted=False, refit=False):
    i = row["candidate"]["index"]
    p = periods(name, ref, [i])
    days = float(p[0])
    widths = np.asarray(ref["widths"], dtype=np.float64)
    if not unrestricted:
        widths = widths[: permitted(ref, days)]
        require(row["candidate"]["duration"] <= days / 2, "half orbit")
    objective = ref["objective"]
    fields(row, days, objective)
    t, x, err = series[:3]
    mask = np.abs((t - row["candidate"]["center"] + days / 2) % days - days / 2)
    selected = mask < row["candidate"]["duration"] / 2
    require(int(selected.sum()) == row["candidate"]["in_transit"], "selected count")
    require(digest(selected) == row["mask"], "selected observations")
    if not refit:
        return
    dy = err if weighted else None
    oracle = calls.Fitter(t, x, dy, objective)
    fit, _ = oracle.call(p, widths)
    expected = oracle.solution(fit, 0, i)
    require(canonical(row) == canonical(expected), "stock peak refit")
    scalar = replay(t, x, dy, days, widths, objective)
    require(scalar is not None, "finite scalar fit")
    rename = {"period": "days", "transit_time": "center"}
    values = {k: scalar[rename.get(k, k)] for k in SCIENCE}
    require(canonical(values) == canonical(row["values"]), "scalar box replay")
    require(
        row["mask"] == scalar["mask"] and scalar["in_transit"] == row["candidate"]["in_transit"],
        "scalar mask",
    )

"""Independent, untimed scalar checks of association, visit formation and decisions.

No NumPy sorting, reduceat, bulk median or vectorized candidate decisions.
The fitted boundaries themselves come from the solver being checked.
"""

import math
import statistics
from bisect import bisect_right
from itertools import groupby

from docs.benchmarks.development275.schedule import require


def select(rows):
    """Explicitly choose the catalog object before retaining one row per timestamp."""
    preferred = {}
    eligible = []
    for parent, t, distance, owner, *_ in rows:
        keep = t < 59945
        eligible.append(keep)
        if keep and owner:
            old = preferred.get(parent)
            if old is None or (distance, owner) < old:
                preferred[parent] = distance, owner
    nearest = {}
    associated = []
    for i, row in enumerate(rows):
        parent, t, distance, owner = row[:4]
        ok = eligible[i] and (owner == 0 or preferred[parent][1] == owner)
        associated.append(ok)
        if ok:
            key = parent, t
            rank = distance, owner, i
            if key not in nearest or rank < nearest[key]:
                nearest[key] = rank
    ordered = [nearest[k][2] for k in sorted(nearest)]
    clean = []
    for i in ordered:
        _, _, _, owner, cc, quality, frame, qi, w1, e1, w2, e2 = rows[i]
        if cc != b"00" or not all(map(math.isfinite, [w1, w2, e1, e2])):
            continue
        if not (0 < e1 <= 0.2 and 0 < e2 <= 0.2):
            continue
        if not owner and not (
            len(quality) == 2 and all(c in b"AB" for c in quality) and frame > 0 and qi > 0
        ):
            continue
        clean.append(i)
    return eligible, associated, ordered, clean


def groups(rows, clean):
    for parent, indices in groupby(clean, lambda i: rows[i][0]):
        run = []
        for i in indices:
            if run and rows[i][1] - rows[run[-1]][1] > 60:
                if len(run) >= 3:
                    yield parent, run
                run = []
            run.append(i)
        if len(run) >= 3:
            yield parent, run


def coadd(rows, ids, col):
    flux = [math.pow(10, -0.4 * (rows[i][col] - 12)) for i in ids]
    center = statistics.median(flux)
    sigma = [0.4 * math.log(10) * f * rows[i][col + 1] for f, i in zip(flux, ids, strict=True)]
    propagated = math.hypot(*sigma) / len(ids)
    robust = 1.4826 * statistics.median(abs(f - center) for f in flux) / math.sqrt(len(ids))
    return center, max(propagated, robust)


def check_visits(rows, visits, selection):
    records = rows.tolist()
    masks = select(records)
    for expected, actual in zip(masks, selection[:4], strict=True):
        require(expected == actual.tolist(), "exposure selection")
    ids = visits.parents.tolist()
    offsets = visits.offsets.tolist()
    assignment = [-1] * len(records)
    count = 0
    errors = [0.0, 0.0]
    for parent, batch in groups(records, masks[-1]):
        host = bisect_right(offsets, count) - 1
        require(parent == ids[host] and len(batch) == visits.counts[count], "membership")
        require(statistics.median(records[i][1] for i in batch) == visits.times[count], "time")
        for i in batch:
            assignment[i] = count
        for band, col in enumerate((8, 10)):
            reference = coadd(records, batch, col)
            actual = visits.flux[band, count], visits.errors[band, count]
            for j, (x, y) in enumerate(zip(reference, actual, strict=True)):
                err = abs(x - float(y)) / x
                require(err <= 1e-12, "scalar photometric cross-check")
                errors[j] = max(errors[j], err)
        count += 1
    require(assignment == selection.assignment.tolist(), "exposure-to-visit IDs")
    require(count == len(visits.times) == offsets[-1], "complete visits")
    return dict(max_flux_relative=errors[0], max_error_relative=errors[1])


def checked_baseline(t, y, s, edges, state):
    groups = {}
    for i, time in enumerate(t):
        groups.setdefault(bisect_right(edges[1:-1], time), []).append(i)
    require(len(groups) == len(edges) - 1, "nonempty blocks")
    remaining = set(range(len(y)))

    def summarize(ids):
        level = statistics.fmean(y[i] for i in ids)
        err = math.hypot(*(s[i] for i in ids)) / len(ids)
        return level, err

    baseline = []
    for group in sorted(groups.values(), key=lambda g: summarize(g)[0]):
        if baseline:
            center, error = summarize(baseline)
            scatter = statistics.pstdev(y[i] for i in baseline)
            next_level, next_err = summarize(group)
            if (next_level - center) / max(scatter, math.hypot(error, next_err)) > 5:
                break
        baseline.extend(group)
        remaining.difference_update(group)
    level, err = summarize(baseline)
    sigma = statistics.pstdev(y[i] for i in baseline)
    for a, b in zip((level, sigma, err), state[:3], strict=True):
        require(math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-14), "numerical baseline")
    require({i for i, high in enumerate(state.high) if high} == remaining, "excess visits")
    return remaining, level, sigma, err


def check_predictions(v, edges, choices, states):
    for i, (bands, predicted, local) in enumerate(zip(edges, choices, states, strict=True)):
        a, b = v.offsets[i : i + 2]
        n = int(b - a)
        require(predicted.parent == v.parents[i] and predicted.visits == n, "parent")
        if n < 2:
            require(bands is local is predicted.peak is None and not predicted.passes, "too short")
            continue
        t, flux, errors = v.times[a:b].tolist(), v.flux[:, a:b].tolist(), v.errors[:, a:b].tolist()
        joint = set(range(n))
        estimates = []
        passed = True
        for j in (0, 1):
            y, s = flux[j], errors[j]
            above, mean, scatter, err = checked_baseline(t, y, s, bands[j].tolist(), local[j])
            estimates.append((mean, scatter, err))
            joint.intersection_update(above)
            median = statistics.median(y)
            passed &= math.fsum(((y[k] - median) / s[k]) ** 2 for k in range(n)) > n - 1
        require(predicted.passes == passed, "variability cut")
        candidates = []
        for on, run in groupby(range(n), lambda k: k in joint):
            ids = list(run)
            if not on or len(ids) < 2:
                continue
            peaks = []
            score = 0.0
            for j, (mu, spread, error) in enumerate(estimates):
                k = max(ids, key=flux[j].__getitem__)
                peaks.append(t[k])
                score += (flux[j][k] - mu) / max(spread, math.hypot(error, errors[j][k]))
            candidates.append((t[ids[0]], t[ids[-1]], *peaks, score))
        peak = predicted.peak
        require(bool(candidates) == (peak is not None), "candidate presence")
        if candidates:
            best = max(candidates, key=lambda r: r[-1])
            require(peak[:4] == best[:4], "run and peak times")
            require(math.isclose(best[-1], peak.score, rel_tol=1e-12), "candidate score")

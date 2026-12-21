"""Verify a width-limited maximum by a complete search and by the subset bound."""

from itertools import pairwise

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.half_orbit.calls import Fitter
from examples.short_eclipse_search import groups


def region_limits(periods, widths):
    """Check the binary searches by the two adjacent periods at every transition."""
    result = list(groups(periods, widths))
    require(result[0][0].start == 0 and result[-1][0].stop == len(periods), "run endpoints")
    require(all(a.stop == b.start for (a, _), (b, _) in pairwise(result)), "continuous runs")
    step = float(widths[0]) / 10
    for region, allowed in result:
        for p in (periods[region.start], periods[region.stop - 1]):
            keep = []
            for w in widths:
                ratio = float(w) / step
                n = int(ratio) + int(ratio - int(ratio) >= 0.5)
                if n * step <= p / 2:
                    keep.append(w)
            require(keep == allowed.tolist(), "maximal legal prefix")
    return result


def original(fitter, p, w, api, reference):
    """Match the original survey's entire periodogram before using it as an upper bound."""
    if reference is None:
        # Only the small test fixtures start without archived stock results.
        fit, info = fitter.pair(p, w, api)
    else:
        fit, info = fitter.call(p, w, api)
    i = int(np.argmax(fit.power))
    solution = fitter.solution(fit, i)
    if reference is not None:
        require(
            reference["sizes"] == [len(fitter.t), len(p), len(w)]
            and reference["widths"] == w.tolist()
            and reference["objective"] == fitter.objective
            and reference["oversample"] == 10,
            "grid and score",
        )
        state = fitter.state(p, w)[0][0]
        require(digest(canonical(state)) == reference["state"], "model and grids")
        require(digest(np.stack([fitter.t, fitter.x])) == reference["input_sha256"], "input order")
        hashes = dict(info["hashes"], mask=solution["mask"])
        require(hashes == reference["sha256"], "unrestricted arrays and mask")
        require(info["no_fit"] == reference.get("no_fit", []), "unrestricted no-fit positions")
        require(canonical(solution["candidate"]) == canonical(reference["candidate"]), "first peak")
    return fit, dict(info, **solution)


def bound(power, period, duration):
    """Best retained score, then every removed winner still capable of reaching it."""
    finite = np.isfinite(power)
    allowed = finite & (duration <= period / 2)
    wide = finite & ~allowed
    lower = np.max(power, initial=-np.inf, where=allowed)
    risk = wide & (power >= lower)
    return (
        allowed,
        risk,
        dict(
            kept=int(allowed.sum()),
            removed=int(wide.sum()),
            floor=float(lower) if np.isfinite(lower) else None,
            refit=int(risk.sum()),
            positions=digest(np.packbits(risk, bitorder="little")),
        ),
    )


def check_subset(old, ids, new, legal):
    """The two power inequalities and unchanged parameters for every surviving box."""
    require(np.all(new.duration <= new.period / 2), "restricted duration")
    upper = old.power[ids]
    require(np.all(new.power <= upper), "subset bound")
    changed = ~legal & np.isfinite(upper)
    require(np.all(new.power[changed] < upper[changed]), "removed first maximum must decrease")
    for k in SCIENCE:
        require(digest(new[k][legal]) == digest(old[k][ids][legal]), "retained solution " + k)


def winner(scores):
    first = int(np.argmax(scores))
    if np.isneginf(scores[first]):
        return None
    tied = scores == scores[first]
    return dict(
        index=first,
        power=float(scores[first]),
        maxima=int(tied.sum()),
        positions=digest(np.packbits(tied, bitorder="little")),
    )


def compare(fitter, p, w, api, fit, *, complete):
    """For known stars, also solve every trial of every changed run independently."""
    allowed, risk, proof = bound(fit.power, p, fit.duration)
    ranks = np.where(allowed, fit.power, -np.inf)
    direct = np.empty_like(ranks) if complete else None
    records = []
    solutions = {}
    for region, use in region_limits(p, w):
        start, end = region.start, region.stop
        ids = np.flatnonzero(risk[region]) + start
        reduced = len(use) < len(w)
        doc = dict(start=start, stop=end, widths=len(use), trial_count=len(ids))
        if len(ids):
            require(reduced, "a forbidden winner requires a shorter duration list")
            short, rec = fitter.pair(p[ids], use, api)
            check_subset(fit, ids, short, allowed[ids])
            ranks[ids] = short.power
            doc["subset"] = rec
            k = int(np.argmax(short.power))
            if np.isfinite(short.power[k]):
                solutions[int(ids[k])] = fitter.solution(short, k, int(ids[k]) - k)
            del short
        if complete:
            if reduced:
                full, rec = fitter.pair(p[region], use, api)
                check_subset(fit, region, full, allowed[region])
                direct[region] = full.power
                doc["full"] = rec
                if len(ids):
                    for k in SCIENCE:
                        require(digest(full[k][ids - start]) == doc["subset"]["hashes"][k], k)
                del full
            else:
                direct[region] = fit.power[region]
        records.append(doc)
    claim = winner(ranks)
    if complete:
        require(winner(direct) == claim, "first maximum and all tied indices")
        proof["restricted_power"] = digest(direct)
    require(proof["refit"] == sum(x["trial_count"] for x in records), "competitor count")
    report = dict(proof=proof, regions=records, winner=claim)
    if claim is None:
        return report
    k = claim["index"]
    if allowed[k]:
        first = fitter.solution(fit, k)
    else:
        first = solutions[k]
    require(first["candidate"]["power"] == claim["power"], "winning score")
    region = next(r for r in records if r["start"] <= k < r["stop"])
    chosen, _ = fitter.call(p[k : k + 1], w[: region["widths"]])
    require(canonical(fitter.solution(chosen, 0, k)) == canonical(first), "independent winner")
    report["solution"] = first
    if complete:
        equal = np.flatnonzero(ranks == claim["power"])
        same = []
        for rec in records:
            ids = equal[(equal >= rec["start"]) & (equal < rec["stop"])]
            if len(ids):
                values, _ = fitter.call(p[ids], w[: rec["widths"]])
                require(np.all(values.power == claim["power"]), "tied scores")
                for j, i in enumerate(ids):
                    same.append(fitter.solution(values, j, int(i) - j))
        require(canonical(same[0]) == canonical(first) and len(same) == claim["maxima"], "ties")
        report["ties"] = same
    return report


def run(series, p, w, objective, weighted, api, reference=None, *, complete=True):
    t, x, dy = series[:3]
    fitter = Fitter(t, x, dy if weighted else None, objective)
    before = fitter.state(p, w)
    fit, info = original(fitter, p, w, api, reference)
    result = compare(fitter, p, w, api, fit, complete=complete)
    require(fitter.state(p, w) == before, "persistent state after comparison")
    return dict(original=info, **result)

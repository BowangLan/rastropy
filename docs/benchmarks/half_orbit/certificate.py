"""Reconcile the original and shorter eclipse fits with each recorded periodogram."""

import math
from collections import Counter

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.half_orbit import oracle
from docs.benchmarks.half_orbit.journal import HEX

LIMIT = "BLS numeric, floating-point or phase-grid limit"
MINIMUM = "BLS requires at least 8 periods and a count that fits a C int"
SOLUTION = {"values", "mask", "candidate"}


def count(n, cap):
    return type(n) is int and 0 <= n <= cap


def outputs(report, n, widths, objective, stat, kind, periods=None):
    """Audit the selected algorithm and digests. Preserve every fallback in the totals."""
    keys = {"n", "widths", "route", "hashes", "no_fit"}
    require(set(report) == (keys | SOLUTION if kind == "original" else keys), "array record")
    require(report["n"] == n and report["widths"] == widths and n > 0, "trial axes")
    missing = report["no_fit"]
    require(missing == sorted(set(missing)) and all(count(i, n - 1) for i in missing), "no fit")
    hashes = report["hashes"]
    require(set(hashes) == set(SCIENCE) and all(map(HEX.fullmatch, hashes.values())), "all arrays")
    key = "depth_snr" if objective == "snr" else "log_likelihood"
    require(hashes["power"] == hashes[key], "objective bytes")
    if periods is not None:
        require(len(periods) == n and digest(periods) == hashes["period"], "trial order")
    if n < 8:
        expected = ["astropy", MINIMUM]
    elif missing:
        expected = ["astropy", LIMIT]
    else:
        expected = ["rust", f"fast {objective} grid"]
    require(report["route"] == expected, "dispatch and reason")
    stat[kind + "_calls"] += 1
    stat[kind + "_periods"] += n
    stat[kind + "_no_fit"] += len(missing)
    stat[kind + "_" + expected[0]] += 1


def runs(name, ref, report, stat, full, p):
    """Check shape, contiguous ranges, restricted width counts and which runs were evaluated."""
    regions = report["regions"]
    oracle.regions(name, ref, regions)
    widths = len(ref["widths"])
    candidates = 0
    for r in regions:
        a, b, use, n = (r[k] for k in ("start", "stop", "widths", "trial_count"))
        keys = {"start", "stop", "widths", "trial_count"}
        require(count(n, b - a), "refitted trials")
        if n:
            require(use < widths, "only refit periods with fewer allowed durations")
            keys.add("subset")
            outputs(r["subset"], n, use, ref["objective"], stat, "subset")
            candidates += n
        if full and use < widths:
            keys.add("full")
            region = None if p is None else p[a:b]
            outputs(r["full"], b - a, use, ref["objective"], stat, "full", region)
            if n == b - a:
                require(r["full"] == r["subset"], "same calls")
        if use == widths:
            stat["reused"] += b - a
        require(set(r) == keys, "calls for this region")
    stat["regions"] += len(regions)
    return candidates


def bounds(report, ref, full, candidates):
    proof = report["proof"]
    keys = {"kept", "removed", "refit", "floor", "positions"}
    if full:
        keys.add("restricted_power")
        require(HEX.fullmatch(proof["restricted_power"]), "full restricted scores")
    require(set(proof) == keys and HEX.fullmatch(proof["positions"]), "proof fields")
    n = report["n"]
    kept, removed, active = (proof[k] for k in ("kept", "removed", "refit"))
    require(count(kept, n) and count(removed, n) and count(active, removed), "partition counts")
    require(kept + removed + len(ref.get("no_fit", [])) == n, "classified every period")
    require(active == candidates, "complete list of competitors")
    floor = proof["floor"]
    if kept == 0:
        require(floor is None and active == removed, "no retained solution")
    else:
        require(math.isfinite(floor) and 0 <= floor <= ref["peak"], "minimum required score")
    if active == 0:
        require(proof["positions"] == digest(bytes((n + 7) // 8)), "no competitive positions")
    old = ref["candidate"]
    survives = old["duration"] <= old["days"] / 2
    if survives:
        require(kept > 0 and floor == ref["peak"], "retained first maximum")
    else:
        require(removed >= active > 0, "invalid maximum must be reconsidered")
    winner = report["winner"]
    if winner is None:
        require(
            not kept
            and all(
                len(r["subset"]["no_fit"]) == r["trial_count"]
                for r in report["regions"]
                if r["trial_count"]
            ),
            "no fit at any competitive trial",
        )
        return
    require(
        set(winner) == {"index", "power", "maxima", "positions"}
        and count(winner["index"], n - 1)
        and count(winner["maxima"], n)
        and winner["maxima"] > 0
        and HEX.fullmatch(winner["positions"]),
        "maximum summary",
    )
    first = report["solution"]["candidate"]
    require(first["power"] == winner["power"] and first["index"] == winner["index"], "first tie")
    require((0 if floor is None else floor) <= first["power"] <= ref["peak"], "score bracket")
    if survives:
        unchanged(report["solution"], ref)
    if first["power"] == ref["peak"]:
        require(first["index"] >= ref["winner"], "first equal peak cannot move earlier")
        if not survives:
            require(first["index"] > ref["winner"], "a removed first maximum must decrease")


def unchanged(solution, ref):
    require(canonical(solution["candidate"]) == canonical(ref["candidate"]), "previous peak")
    require(solution["mask"] == ref["sha256"]["mask"], "previous mask")


def tied(report):
    """All known-system maxima are explicit, sorted and committed by a packed bit vector."""
    items = report["ties"]
    require(bool(items) and canonical(items[0]) == canonical(report["solution"]), "first winner")
    winner = report["winner"]
    require(winner["maxima"] == len(items), "equal maxima")
    bits = bytearray((report["n"] + 7) // 8)
    last = -1
    for item in items:
        index = item["candidate"]["index"]
        require(count(index, report["n"] - 1) and index > last, "original grid order")
        require(item["candidate"]["power"] == winner["power"], "equal scores")
        bits[index // 8] |= 1 << (index % 8)
        last = index
    require(digest(bits) == winner["positions"], "all winning positions")
    return items


def band(series, name, ref, report, weighted, policy, *, grids=False, refit=False):
    n = ref["sizes"][1]
    p = oracle.axes(series, name, ref, grid=grids)
    require(
        report["method"] == policy and report["df"] == ref["df"] and report["n"] == n,
        "evaluation scope",
    )
    stat = Counter(bands=1, periods=n)
    stat[policy] += 1
    keys = {"n", "df", "method"}
    if policy == "unchanged":
        keys.add("solution")
        unchanged(report["solution"], ref)
        solutions = [report["solution"]]
    else:
        require(policy in ("complete", "subset"), "policy")
        full = policy == "complete"
        keys.update({"original", "regions", "proof", "winner"})
        old = report["original"]
        outputs(old, n, len(ref["widths"]), ref["objective"], stat, "original", p)
        previous = {k: old[k] for k in SOLUTION}
        require(dict(old["hashes"], mask=old["mask"]) == ref["sha256"], "original Astropy arrays")
        require(old["no_fit"] == ref.get("no_fit", []), "undefined positions")
        unchanged(previous, ref)
        oracle.check(series, name, ref, previous, weighted, unrestricted=True, refit=refit)
        candidates = runs(name, ref, report, stat, full, p)
        bounds(report, ref, full, candidates)
        for k in ("kept", "removed", "refit"):
            stat[k] += report["proof"][k]
        solutions = []
        if report["winner"] is not None:
            keys.add("solution")
            if full:
                keys.add("ties")
                solutions = tied(report)
            else:
                solutions = [report["solution"]]
    require(set(report) == keys, "reported grid data")
    for item in solutions:
        require(set(item) == SOLUTION, "fit fields")
        oracle.check(series, name, ref, item, weighted, refit=refit)
    stat["solutions"] += len(solutions)
    if not solutions:
        stat["empty"] += 1
    elif canonical(solutions[0]["candidate"]) != canonical(ref["candidate"]):
        stat["changed"] += 1
    return stat

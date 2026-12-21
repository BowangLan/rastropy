"""Summaries in SI seconds. Qualification uses integer comparisons on the raw nanoseconds."""

import csv
import io
from fractions import Fraction
from statistics import median

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.long_curve import run, verify

ARMS = dict(A="Astropy", D="Rastropy direct", S="Rastropy scope")
CANDIDATES = ("D", "S")
SIZES = (100_000, 1_000_000)
STAGES = ("full", "fit")
CLOCKS = ("cpu", "wall")
SECOND = 1_000_000_000


def samples(values):
    require(len(values) > 0 and all(type(v) is int and v > 0 for v in values), "positive times")
    lo, hi = min(values), max(values)
    return dict(
        median=median(values) / SECOND,
        low=lo / SECOND,
        high=hi / SECOND,
        stable=20 * hi <= 21 * lo,
        spread=hi / lo,
        values=[x / SECOND for x in values],
    )


def relative(a, b):
    require(len(a) == len(b) and len(a) in (3, 6), "matched observations")
    original, candidate = samples(a), samples(b)
    stable = original["stable"] and candidate["stable"]
    ratios = [Fraction(x, y) for x, y in zip(a, b, strict=True)]
    lower, upper = Fraction(min(a), max(b)), Fraction(max(a), min(b))
    require(all(lower <= r <= upper for r in ratios), "all pairings")
    reason = [
        key for key, arm in (("stock", original), ("candidate", candidate)) if not arm["stable"]
    ]
    if not stable:
        # Keep individual costs visible. A withheld speedup must not leak
        # into a chart or the qualified ratio column of the result table.
        return dict(status="Withheld", reason=reason, ratio=None, hundred=False)
    return dict(
        status="Faster" if lower > Fraction(21, 20) else "Inconclusive",
        reason=reason,
        ratio=list(map(float, (median(ratios), lower, upper))),
        hundred=lower >= 100,
    )


def panel(rows, n):
    triples = [{} for _ in range(6 if n == 100_000 else 3)]
    rounds = sorted({r["index"] for r in rows if r["n"] == n})
    require(len(rounds) == len(triples), "all rounds")
    for row in rows:
        if row["n"] == n:
            v = row["visit"]
            group = triples[rounds.index(row["index"])]
            require(v["arm"] not in group, "duplicate measurement")
            group[v["arm"]] = v
    require(all(group.keys() == ARMS.keys() for group in triples), "all methods")
    output = {}
    for stage in STAGES:
        output[stage] = {}
        for clock in CLOCKS:
            raw = {k: [g[k][stage][clock] for g in triples] for k in ARMS}
            output[stage][clock] = dict(
                times={k: samples(raw[k]) for k in ARMS},
                comparisons={k: relative(raw["A"], raw[k]) for k in CANDIDATES},
            )
    return dict(
        **output,
        n=n,
        rounds=rounds,
        peak={a: max(g[a]["kib"] for g in triples) for a in ARMS},
        observation=triples[0]["A"]["observation"],
    )


def summarize(data):
    require(data["complete"] is True and len(data["rows"]) == 27, "complete measurement required")
    rows = data["rows"]
    for row, (index, pos, n, arm) in zip(rows, verify.order(), strict=True):
        require(
            (row["index"], row["position"], row["n"], row["visit"]["arm"]) == (index, pos, n, arm),
            "sequence",
        )
    return {n: panel(rows, n) for n in SIZES}


def lines(rows):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=tuple(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def visits(data):
    rows = []
    for r in data["rows"]:
        v = r["visit"]
        rows.append(
            dict(
                round=r["index"] + 1,
                observations=r["n"],
                sequence=run.ORDERS[r["index"]][1],
                position=r["position"] + 1,
                arm=v["arm"],
                implementation=ARMS[v["arm"]],
                start_utc=v["start"],
                end_utc=v["end"],
                pid=v["pid"],
                **{f"{stage}_{clock}_ns": v[stage][clock] for stage in STAGES for clock in CLOCKS},
                peak_kib=v["kib"],
                boundaries=" ".join(map(str, v["observation"]["boundaries"])),
                edges_sha256=v["observation"]["edges"]["sha256"],
            )
        )
    return lines(rows)


def estimates(results):
    rows = []
    for n in SIZES:
        for stage in STAGES:
            for clock in CLOCKS:
                item = results[n][stage][clock]
                stock = item["times"]["A"]
                for key in CANDIDATES:
                    c = item["comparisons"][key]
                    ratio, lower, upper = c["ratio"] or [None] * 3
                    alt = item["times"][key]
                    rows.append(
                        dict(
                            observations=n,
                            stage=stage,
                            clock=clock,
                            arm=key,
                            method=ARMS[key],
                            rounds=len(stock["values"]),
                            astropy_min_s=stock["low"],
                            astropy_median_s=stock["median"],
                            astropy_max_s=stock["high"],
                            astropy_max_min=stock["spread"],
                            candidate_min_s=alt["low"],
                            candidate_median_s=alt["median"],
                            candidate_max_s=alt["high"],
                            candidate_max_min=alt["spread"],
                            verdict=c["status"],
                            unstable=" ".join(c["reason"]),
                            median_ratio=ratio,
                            lower_ratio=lower,
                            upper_ratio=upper,
                            hundred=c["hundred"],
                        )
                    )
    return lines(rows)

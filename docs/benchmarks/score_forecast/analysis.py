"""Score four previously fitted eclipse windows at the same later ZTF dates."""

import csv
import io
import statistics
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks import phase_coverage
from docs.benchmarks.bls_objective import analysis as base
from docs.benchmarks.bls_resolution import later
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.eclipse_update import analysis as previous
from docs.benchmarks.eclipse_update import sample

HERE = Path(__file__).resolve().parent
METHOD = "7cd3e6c331152fd647ed34a7849dbb8abbffb1955d0a0cff5272d394be7cbb3a"
KEYS = (*base.SCORES, *("weighted_" + k for k in base.SCORES))
LABELS = ("Equal likelihood", "Equal SNR", "Weighted likelihood", "Weighted SNR")
PAIRS = ((0, 1), (2, 3), (0, 2), (1, 3))
DIVISOR = 20 * 33 * len(KEYS)


def decide(phase):
    """Keep the rotation's integer lengths and replace the earlier study's cutoff."""
    if phase["inside"] is None:
        reason = "duration"
    elif min(phase["inside"], phase["n"] - phase["inside"]) < 5:
        reason = "coverage"
    elif phase["centered"] <= 0:
        reason = "direction"
    else:
        area, total = map(int, phase["fraction"])
        require(0 <= area <= total and total > 0, "phase lengths")
        reason = "supported" if DIVISOR * area <= total else "phase fraction"
    return dict(phase, supported=reason == "supported", reason=reason)


def membership(t, mag, fit):
    p, w, c = (fit[k] for k in ("days", "duration", "center"))
    require(np.isfinite([p, w, c]).all() and p > 0, "fitted window")
    mask = BoxLeastSquares(t, -mag).transit_mask(t, p, w, c)
    residues = (t - c + 0.5 * p) % p - 0.5 * p
    require(np.array_equal(mask, np.abs(residues) < 0.5 * w), "strict eclipse mask")
    return digest(mask), int(mask.sum())


def predict(t0, mag0, t, mag, fit):
    """Check the discovery mask, then keep its fitted window fixed through all years."""
    candidate = fit["candidate"]
    require(all(fit[k] == candidate[k] for k in ("days", "duration", "center")), "peak")
    require(fit["post"] == candidate["accepted"], "post-search cuts")
    require(np.isfinite([fit[k] for k in ("days", "duration", "center")]).all(), "finite peak")
    require(fit["days"] > 0, "period")
    if 0 < fit["duration"] < fit["days"]:
        require(membership(t0, mag0, fit) == (fit["mask"], fit["in_transit"]), "discovery mask")
    result = decide(previous.evaluate(t, mag, candidate))
    if result["inside"] is not None:
        require(membership(t, mag, fit) == (result["mask"], result["inside"]), "later mask")
    limit = phase_coverage.diagnostic(t, candidate, result, divisor=DIVISOR)
    keep = (
        "days",
        "duration",
        "center",
        "mask",
        "in_transit",
        "maxima",
        "selected",
        "post",
        "rejected",
        "steps",
        "direct",
        "closest_steps",
    )
    return dict(**{k: fit[k] for k in keep}, phase=result, limit=limit)


def dates(first, update, final):
    sample.disjoint(first, update, final)
    origin = float(first[0]["hjd"])
    t0, mag0 = later.aligned(first, origin)
    t, mag = later.aligned([*update, *final], origin)
    require(t0[0] == 0.0 and t[0] > t0[-1], "discovery time origin")
    return t0, mag0, t, mag


def evaluate(stars, groups, keys=KEYS):
    require(sha(HERE / "METHOD.md") == METHOD, "forecast plan")
    first, update, final = groups
    require(list(first) == list(update) == list(final) == [s["name"] for s in stars], "star order")
    require([sum(map(len, x.values())) for x in groups] == [20879, 36017, 9656], "detections")
    require(len(stars) == 33 and sum(s["periods"] for s in stars) == 428950215, "search")
    rows = []
    for i, star in enumerate(stars):
        name = star["name"]
        a, b, c = first[name], update[name], final[name]
        require(i == star["index"] and len(a) == star["n"], "discovery sample")
        t0, mag0, t, mag = dates(a, b, c)
        fits = {}
        for key in keys:
            fit = star[key]
            require(fit["labels"][star["ref"]]["period"] == star["period"], "label")
            fits[key] = predict(t0, mag0, t, mag, fit)
        info = {k: star[k] for k in ("index", "name", "n", "period", "primary", "ref", "pre")}
        rows.append(
            dict(
                **info,
                origin=float(a[0]["hjd"]),
                update=len(b),
                final=len(c),
                time=digest(t),
                magnitude=digest(mag),
                fits=fits,
            )
        )
    return rows


def fraction(x):
    return [str(x.numerator), str(x.denominator)]


def average(xs):
    return sum(xs, Fraction()) / len(xs)


def metrics(rows, key):
    fits = [s["fits"][key] for s in rows]
    phases = [f["phase"] for f in fits]
    mean = average([previous.rational(p) for p in phases])
    limits = Counter(f["limit"]["reason"] for f in fits)
    require(sum(limits.values()) == len(rows), "coverage accounting")
    selected = {}
    for name, initial, post in (
        ("all", False, False),
        ("initial", True, False),
        ("post", False, True),
        ("both", True, True),
    ):
        chosen = [
            (f, p)
            for s, f, p in zip(rows, fits, phases, strict=True)
            if (not initial or s["pre"]) and (not post or f["post"])
        ]
        selected[name] = dict(
            count=len(chosen),
            eligible=sum(p["eligible"] for _, p in chosen),
            possible=sum(f["limit"]["possible"] for f, _ in chosen),
            supported=sum(p["supported"] for _, p in chosen),
        )
    return dict(
        contrast=float(mean),
        fraction=fraction(mean),
        limits=dict(limits),
        reasons=dict(Counter(p["reason"] for p in phases)),
        selected=selected,
        passes=[r["name"] for r, p in zip(rows, phases, strict=True) if p["supported"]],
    )


def difference(star, i, j):
    a, b = (star["fits"][KEYS[k]] for k in (i, j))
    x, y = a["phase"], b["phase"]
    diff = previous.rational(y) - previous.rational(x)
    comparable = x["mask"] is not None and y["mask"] is not None
    return dict(
        name=star["name"],
        first=KEYS[i],
        second=KEYS[j],
        changed_peak=any(a[k] != b[k] for k in ("days", "duration", "center")),
        changed_discovery=a["mask"] != b["mask"],
        changed_later=x["mask"] != y["mask"] if comparable else None,
        both=x["eligible"] and y["eligible"],
        delta=float(diff),
        fraction=fraction(diff),
    )


def compare(rows, i, j):
    pairs = [difference(star, i, j) for star in rows]
    diffs = [Fraction(*map(int, p["fraction"])) for p in pairs]
    common = [x for x, p in zip(diffs, pairs, strict=True) if p["both"]]
    mean = average(diffs)
    return dict(
        first=KEYS[i],
        second=KEYS[j],
        delta=float(mean),
        fraction=fraction(mean),
        higher=sum(x > 0 for x in diffs),
        lower=sum(x < 0 for x in diffs),
        same=diffs.count(0),
        changed_peak=sum(p["changed_peak"] for p in pairs),
        changed_discovery=sum(p["changed_discovery"] for p in pairs),
        changed_later=sum(p["changed_later"] is True for p in pairs),
        comparable=sum(p["changed_later"] is not None for p in pairs),
        common=len(common),
        common_delta=float(average(common)) if common else None,
    )


def sensitivity(rows):
    """Post hoc concentration check for the primary score change only."""
    pairs = [difference(r, *PAIRS[0]) for r in rows]
    xs = [Fraction(*map(int, p["fraction"])) for p in pairs]
    order = sorted(range(len(xs)), key=xs.__getitem__, reverse=True)
    largest = order[:3]
    remaining = [xs[i] for i in order[3:]]
    omitted = [(sum(xs) - x) / (len(xs) - 1) for x in xs]
    return dict(
        median=float(statistics.median(xs)),
        leave_one=[float(min(omitted)), float(max(omitted))],
        three=[dict(name=pairs[i]["name"], delta=float(xs[i])) for i in largest],
        rest=float(average(remaining)),
    )


def summary(rows):
    require(len(rows) == 33 and all(set(r["fits"]) == set(KEYS) for r in rows), "132 forecasts")
    return dict(
        stars=len(rows),
        predictions=len(rows) * len(KEYS),
        divisor=DIVISOR,
        counts={k: sum(r[k] for r in rows) for k in ("n", "update", "final")},
        methods={k: metrics(rows, k) for k in KEYS},
        changes=[compare(rows, i, j) for i, j in PAIRS],
        sensitivity=sensitivity(rows),
    )


def flat(row, key):
    f = row["fits"][key]
    p = f["phase"]
    num, den = p.get("fraction", (None, None))
    cn, cd = fraction(previous.rational(p))
    return dict(
        **{k: v for k, v in row.items() if k != "fits"},
        objective=key.removeprefix("weighted_"),
        weighted=key.startswith("weighted_"),
        **{k: v for k, v in f.items() if k not in ("limit", "phase")},
        later=p["n"],
        later_mask=p["mask"],
        inside=p["inside"],
        **{
            k: p[k]
            for k in ("brighter", "fainter", "equal", "pairs", "centered", "eligible", "contrast")
        },
        contrast_num=cn,
        contrast_den=cd,
        phase_tail=p["tail"],
        phase_num=num,
        phase_den=den,
        **phase_coverage.columns(f["limit"]),
        supported=p["supported"],
        reason=p["reason"],
    )


def csv_bytes(records):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return buf.getvalue().encode("ascii")


def predictions(rows):
    return csv_bytes([flat(row, k) for row in rows for k in KEYS])


def changes(rows):
    records = []
    for row in rows:
        for i, j in PAIRS:
            rec = difference(row, i, j)
            rec["numerator"], rec["denominator"] = rec.pop("fraction")
            records.append(rec)
    return csv_bytes(records)

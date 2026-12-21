"""Evaluate fixed windows on 2024–25 detections and time only the two local fits."""

import csv
import io
from collections import Counter
from fractions import Fraction

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks import phase_coverage
from docs.benchmarks.bls_resolution import later
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.eclipse_update import sample, study
from docs.benchmarks.keller_sample import archive
from docs.benchmarks.keller_sample.scoring import labels
from docs.benchmarks.record_checks import paired

METHODS = ("original", *study.FITS)
CLOCKS = ("cpu", "wall")
SECOND = 1_000_000_000


def evaluate(t, mag, candidate):
    """Reconcile direct pair counts with centered ranks for every usable fixed window."""
    phase = later.assess(t, mag, candidate)
    if phase["inside"] is None:
        return dict(
            **phase,
            eligible=False,
            brighter=None,
            fainter=None,
            equal=None,
            pairs=None,
            contrast=0.0,
            mask=None,
        )
    m = BoxLeastSquares(t, -mag).transit_mask(
        t, candidate["days"], candidate["duration"], candidate["center"]
    )
    require(int(m.sum()) == phase["inside"], "phase membership")
    a, b = mag[m, None], mag[~m]
    fainter = int(np.count_nonzero(a > b))
    brighter = int(np.count_nonzero(a < b))
    equal = int(np.count_nonzero(a == b))
    count = len(a) * len(b)
    require(fainter + equal + brighter == count, "all pairs")
    require(fainter - brighter == phase["centered"], "direct pairs and midranks")
    eligible = min(len(a), len(b)) >= 5
    require(eligible == (phase["reason"] != "coverage"), "eligibility")
    contrast = (fainter - brighter) / count if eligible else 0.0
    require(not phase["supported"] or contrast > 0, "direction")
    return dict(
        **phase,
        eligible=eligible,
        brighter=brighter,
        fainter=fainter,
        equal=equal,
        pairs=count,
        contrast=contrast,
        mask=digest(m),
    )


def rational(phase):
    """Absent coverage contributes a zero to the all-star score only."""
    if not phase["eligible"]:
        return Fraction(0)
    return Fraction(phase["centered"], phase["pairs"])


def star(i, entry, early, extra, held, pair, fits):
    original = sample.read(i)["science"]
    name = entry["name"]
    require(name == original["name"] and all(g["name"] == name for g in fits), "catalog order")
    label = "burdge" if entry["table"] == "A4" else "keller"
    truth = labels(name)[label]
    subset = entry["table"] == "1" and 0.004 <= truth <= 0.1
    origin = float(early[0]["hjd"])
    t, y = later.aligned(held, origin)
    band = original["decision"]["selected"]
    base = original["bands"][band]
    df = base["df"]
    records = {
        "original": dict(
            peak=base["candidate"],
            initial=original["initial"]["accepted"],
            mask=base["sha256"]["mask"],
            epochs=len(early),
            maxima=len(base["ties"]),
            index=base["winner"] * 64,
        )
    }
    for key, out in zip(study.FITS, fits, strict=True):
        g = pair[key]
        require(out["band"] == band and out["seed"] == base["winner"], "seed")
        require(out["fit"] == key and out["grid_step"] * 64 == df, "local search")
        records[key] = dict(
            peak=g["candidate"],
            initial=out["initial"],
            mask=g["mask"],
            epochs=out["epochs"],
            maxima=g["maxima"],
            index=out["frequency_index"],
        )
    require(records["refined"]["peak"]["power"] >= base["peak"], "unchanged trial")
    for rec in records.values():
        c = rec["peak"]
        error = abs(1 / c["days"] - 1 / truth) / df
        rec.update(
            steps=error,
            match=error <= 1,
            post=c["accepted"],
            selected=bool(c["accepted"] and rec["initial"]),
            phase=evaluate(t, y, c),
            shift=(rec["index"] - base["winner"] * 64) / 64,
        )
        rec["limit"] = phase_coverage.diagnostic(t, c, rec["phase"])
    return dict(
        index=i,
        name=name,
        origin=origin,
        n=len(early),
        added=len(extra),
        evaluation=len(held),
        band=band,
        table=entry["table"],
        subset=subset,
        label=label,
        truth=truth,
        df=df,
        fits=records,
    )


def difference(row, a, b):
    return rational(row["fits"][b]["phase"]) - rational(row["fits"][a]["phase"])


def compare(rows, a, b):
    """Use exact fractions for signs and means. Convert only for presentation."""
    diffs = [difference(row, a, b) for row in rows]
    common = [
        delta
        for row, delta in zip(rows, diffs, strict=True)
        if all(row["fits"][key]["phase"]["eligible"] for key in (a, b))
    ]
    return dict(
        start=a,
        end=b,
        delta=float(sum(diffs) / len(rows)),
        higher=sum(v > 0 for v in diffs),
        same=sum(v == 0 for v in diffs),
        lower=sum(v < 0 for v in diffs),
        common=len(common),
        common_delta=float(sum(common) / len(common)) if common else None,
        gains=[
            row["name"]
            for row in rows
            if row["subset"] and row["fits"][b]["match"] and not row["fits"][a]["match"]
        ],
        losses=[
            row["name"]
            for row in rows
            if row["subset"] and row["fits"][a]["match"] and not row["fits"][b]["match"]
        ],
    )


def metrics(rows, key):
    fits = [row["fits"][key] for row in rows]
    phases = [fit["phase"] for fit in fits]
    return dict(
        contrast=float(sum(map(rational, phases)) / len(rows)),
        reasons=dict(Counter(p["reason"] for p in phases)),
        limits=dict(Counter(f["limit"]["reason"] for f in fits)),
        eligible=sum(p["eligible"] for p in phases),
        supported=sum(p["supported"] for p in phases),
        supported_names=[r["name"] for r in rows if r["fits"][key]["phase"]["supported"]],
        matches=sum(r["fits"][key]["match"] for r in rows if r["subset"]),
        pairs=sum(p["pairs"] or 0 for p in phases),
        nonzero=sum(p["contrast"] > 0 for p in phases),
        tied_pairs=sum(p["equal"] or 0 for p in phases),
        **{k: sum(fit[k] for fit in fits) for k in ("initial", "post", "selected")},
    )


def science(outcome):
    early, extra, held = sample.observations()
    raw = outcome["rows"]
    rows = []
    for i, entry in enumerate(archive.catalog()):
        n = entry["name"]
        series = early[n], extra[n], held[n]
        rows.append(star(i, entry, *series, outcome["bands"][n], raw[2 * i : 2 * i + 2]))
    require(len(rows) == 33 and len(raw) == 66 and sum(r["subset"] for r in rows) == 15, "sample")
    require(sum(r["evaluation"] for r in rows) == 9656, "evaluations")
    counts = {k: metrics(rows, k) for k in METHODS}
    require(counts["original"]["matches"] == 5, "original matches")
    return dict(
        rows=rows,
        counts=counts,
        contrasts=[
            compare(rows, a, b)
            for a, b in (study.FITS, ("original", "refined"), ("original", "updated"))
        ],
        fits=len(raw),
        trials=sum(f["periods"] for f in raw),
        no_fit=sum(f["no_fit"] for f in raw),
        maxima=sum(f["maxima"] for f in raw),
        delegated=sum(f["no_fit"] > 0 for f in raw),
    )


def times(visits):
    require(len(visits) == 36, "all nine rounds")
    rounds = []
    for i, order in enumerate(study.schedule()):
        group = {}
        for j, arm in enumerate(order):
            v = visits[i * 4 + j]
            require(v["arm"] == arm and v["round"] == i and v["position"] == j, "visit")
            group[arm] = {k: v[k]["work"] for k in CLOCKS}
        if i:
            rounds.append(group)
    costs = {clock: paired(rounds, study.SEED, study.ARMS, clock) for clock in CLOCKS}
    return dict(
        **costs, rss={arm: max(v["kib"] for v in visits if v["arm"] == arm) for arm in study.ARMS}
    )


def summarize(doc):
    return dict(**science(doc["outcome"]), costs=times(doc["visits"]))


def table(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=tuple(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def predictions(rows):
    lines = []
    for row in rows:
        delta = float(difference(row, *study.FITS))
        for key in METHODS:
            r = row["fits"][key]
            c = r["peak"]
            p = r["phase"]
            lines.append(
                dict(
                    name=row["name"],
                    fit=key,
                    label=row["label"],
                    table=row["table"],
                    in_primary_15=row["subset"],
                    published_days=row["truth"],
                    band=row["band"],
                    training=r["epochs"],
                    origin_hjd=row["origin"],
                    period_days=c["days"],
                    center_days=c["center"],
                    duration_days=c["duration"],
                    power=c["power"],
                    depth_mag=c["depth"],
                    training_inside=c["in_transit"],
                    maxima_in_band=r["maxima"],
                    initial=r["initial"],
                    post=r["post"],
                    original_df=row["df"],
                    shift_steps=r["shift"],
                    error_steps=r["steps"],
                    match=r["match"],
                    evaluation=p["n"],
                    inside=p["inside"],
                    eligible=p["eligible"],
                    fainter=p["fainter"],
                    brighter=p["brighter"],
                    equal=p["equal"],
                    pairs=p["pairs"],
                    centered=p["centered"],
                    contrast=p["contrast"],
                    updated_minus_refined=delta if key == "updated" else None,
                    rotation_tail=p["tail"],
                    rotation_numerator=p.get("fraction", ["", ""])[0],
                    rotation_denominator=p.get("fraction", ["", ""])[1],
                    supported=p["supported"],
                    reason=p["reason"],
                    **phase_coverage.columns(r["limit"]),
                    mask_sha256=p["mask"],
                )
            )
    return table(lines)


def visits(doc):
    return table(
        [
            dict(
                round=v["round"],
                warmup=v["round"] == 0,
                position=v["position"],
                arm=v["arm"],
                pid=v["pid"],
                **{
                    f"{clock}_{k}_ns": v[clock][k]
                    for clock in CLOCKS
                    for k in ("work", "audit", "total")
                },
                peak_kib=v["kib"],
                outcome_sha256=v["digest"],
            )
            for v in doc["visits"]
        ]
    )

"""Count changes per target, including the exact observations entering and leaving a mask."""

import csv
from collections import Counter

import numpy as np

from docs.benchmarks.bls_precision.study import CASES, base
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.keller_sample.archive import catalog
from examples.keller_population import BANDS, read


def winner(science, time):
    name = science["decision"]["selected"]
    b = science["bands"][name]
    c = b["candidate"]
    hp = c["days"] * 0.5
    phase = (time - c["center"] + hp) % c["days"] - hp
    mask = np.abs(phase) < 0.5 * c["duration"]
    require(digest(mask) == b["sha256"]["mask"] and mask.sum() == c["in_transit"], "mask")
    k = science["decision"]["labels"]["keller"]
    overview = dict(
        band=name,
        step=b["df"],
        maximum=c["power"],
        index=c["index"],
        days=c["days"],
        count=c["in_transit"],
        after=c["accepted"],
        multiplicity=sum(
            len(v["ties"]) for v in science["bands"].values() if v["peak"] == b["peak"]
        ),
        direct=k["direct"],
        error=k["steps"][0],
        equal=k["closest_equal"][0],
        duration=c["duration"],
        center=c["center"],
    )
    return overview, mask, phase


def record(label, first, second, exposures):
    name = label["name"]
    require(name == first["name"] == second["name"], "target")
    t, flux, e = read(base.HERE / "epochs.csv", name)
    require(len(t) == len(exposures), "exposure count")
    a, m, x = winner(first, t)
    b, n, y = winner(second, t)
    changes = np.flatnonzero(m ^ n)
    inside = int((m & n).sum())
    out, new = np.flatnonzero(m & ~n), np.flatnonzero(n & ~m)
    period = float(label["period_days"])
    changes_at = [
        dict(
            position=int(i),
            exposure=exposures[i]["expid"],
            hjd=exposures[i]["hjd"],
            filter=exposures[i]["filtercode"],
            mag=float(-flux[i]),
            error=float(e[i]),
            before=float(x[i] / a["duration"]),
            after=float(y[i] / b["duration"]),
            added=bool(n[i]),
        )
        for i in changes
    ]
    require(len(out) + len(new) == len(changes_at), "symmetric difference")
    require(a["count"] == inside + len(out) and b["count"] == inside + len(new), "membership")
    per_band = {}
    for band in BANDS:
        left = first["bands"][band]
        right = second["bands"][band]
        g = right["projection"]
        per_band[band] = dict(
            count=g["trials"],
            same_frequency=g["duplicates"],
            max_steps=g["max_steps"],
            peak=left["peak"] != right["peak"],
            index=left["winner"] != right["winner"],
            mask=left["sha256"]["mask"] != right["sha256"]["mask"],
        )
    return dict(
        name=name,
        table=label["table"],
        period=period,
        compared=label["table"] == "1" and 0.004 <= period <= 0.1,
        baseline=float(t[-1]),
        epochs=len(t),
        first=a,
        second=b,
        bands=per_band,
        shared=inside,
        lost=len(out),
        added=len(new),
        delta=changes_at,
        points=[
            [
                int(i),
                round(float(-flux[i]), 6),
                round(float(x[i] / a["duration"]), 6),
                round(float(y[i] / b["duration"]), 6),
                int(m[i]),
                int(n[i]),
            ]
            for i in np.flatnonzero(
                (np.abs(x) <= 1.5 * a["duration"]) | (np.abs(y) <= 1.5 * b["duration"])
            )
        ],
        changed=dict(
            mask=bool(len(changes_at)),
            band=a["band"] != b["band"],
            index=a["index"] != b["index"],
            pair=(a["band"], a["index"]) != (b["band"], b["index"]),
            peak=a["maximum"] != b["maximum"],
            period=a["days"] != b["days"],
            post=a["after"] != b["after"],
            matches=a["direct"] != b["direct"],
            multiplicity=a["multiplicity"] != b["multiplicity"],
        ),
    )


def records(pairs):
    labels = catalog()
    with (base.HERE / "epochs.csv").open() as f:
        exposures = list(csv.DictReader(f))
    require(len(pairs) == len(labels) == len(CASES), "sample")
    return [
        record(lab, a, b, [v for v in exposures if v["name"] == lab["name"]])
        for lab, (a, b) in zip(labels, pairs, strict=True)
    ]


def results(rows):
    labels = [r for r in rows if r["compared"]]
    require(len(rows) == 33 and len(labels) == 15, "fixed samples")
    by_band = {}
    for k in BANDS:
        b = [r["bands"][k] for r in rows]
        by_band[k] = {
            key: sum(v[key] for v in b)
            for key in ("count", "same_frequency", "peak", "index", "mask")
        }
        by_band[k]["max_steps"] = max(v["max_steps"] for v in b)
    changes = Counter(key for r in rows for key, v in r["changed"].items() if v)
    concordance = [
        [
            sum((r["changed"]["pair"], r["changed"]["mask"]) == (i, j) for r in rows)
            for j in (False, True)
        ]
        for i in (False, True)
    ]
    return dict(
        targets=len(rows),
        epochs=sum(r["epochs"] for r in rows),
        by_band=by_band,
        trials=sum(b["count"] for b in by_band.values()),
        duplicates=sum(b["same_frequency"] for b in by_band.values()),
        max_steps=max(b["max_steps"] for b in by_band.values()),
        changes={k: changes[k] for k in rows[0]["changed"]},
        concordance=concordance,
        same_size_different_mask=sum(r["lost"] == r["added"] and r["lost"] > 0 for r in rows),
        shared=sum(r["shared"] for r in rows),
        lost=sum(r["lost"] for r in rows),
        added=sum(r["added"] for r in rows),
        post=[sum(r[k]["after"] for r in rows) for k in ("first", "second")],
        in_range=len(labels),
        matches=[sum(r[k]["direct"] for r in labels) for k in ("first", "second")],
        changed_match=sum(r["changed"]["matches"] for r in labels),
    )

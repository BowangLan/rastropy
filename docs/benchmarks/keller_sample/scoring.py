"""Evaluate a frozen search without changing its period or transit mask."""

import csv

from docs.benchmarks.keller_sample.archive import HERE, catalog
from examples.keller_population import BANDS

HARMONICS = (1, 2, 4)


def labels(name):
    (entry,) = (r for r in catalog() if r["name"] == name)
    with (HERE / "burdge.csv").open() as f:
        independent = {r["name"]: float(r["period_seconds"]) / 86400.0 for r in csv.DictReader(f)}
    return {"keller": float(entry["period_days"])} | (
        {"burdge": independent[name]} if name in independent else {}
    )


def distances(period, truth, df):
    return [abs(1.0 / period - k / truth) / df for k in HARMONICS]


def score(name, data):
    """Compare to the first maximum. Report equal maxima separately."""
    selected = max(BANDS, key=lambda b: data[b]["peak"])
    power = data[selected]["peak"]
    first = data[selected]["ties"][0]
    result = {}
    for label, truth in labels(name).items():
        primary = distances(first["days"], truth, data[selected]["df"])
        offsets = [
            distances(p["days"], truth, data[b]["df"])
            for b in BANDS
            if data[b]["peak"] == power
            for p in data[b]["ties"]
        ]
        result[label] = dict(
            period=truth,
            steps=primary,
            closest_equal=list(map(min, zip(*offsets, strict=True))),
            direct=primary[0] <= 1,
            harmonic=next((k for k, err in zip(HARMONICS, primary, strict=True) if err <= 1), None),
        )
    return dict(selected=selected, labels=result)

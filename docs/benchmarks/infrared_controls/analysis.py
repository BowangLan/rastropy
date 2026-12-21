"""Prepare the public pair table and the individual visit plots from verified results."""

import csv
import io
import json
from collections import Counter

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_controls import catalog, coverage, sample, science
from examples.infrared_search import Visits


def csv_text(rows):
    """Preserve nulls as empty fields and use 0 and 1 for flags."""
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        require(list(row) == list(rows[0]), "table columns")
        writer.writerow({k: int(v) if isinstance(v, bool) else v for k, v in row.items()})
    return output.getvalue()


def pairing(pairs, folder=sample.HERE):
    status = Counter(r["status"] for r in sample.rows(folder, "selection"))
    require(sum(status.values()) == 823 and status["paired"] == len(pairs), "cohort")

    def get(key):
        return np.array([p[key] for p in pairs])

    h, c = (get(k + "_w1") - get(k + "_w2") for k in ("host", "control"))
    differences = {
        "Separation (arcsec)": get("distance_uas") / 1e6,
        "W1 difference (mag)": abs(get("host_w1") - get("control_w1")) / 1000,
        "W2 difference (mag)": abs(get("host_w2") - get("control_w2")) / 1000,
        "Color difference (mag)": abs(h - c) / 1000,
    }
    for k in (1, 2):
        a, b = (get(f"{name}_e{k}") for name in ("host", "control"))
        differences[f"W{k} error ratio"] = np.maximum(a, b) / np.minimum(a, b)
    requests = json.loads((folder / "queries.json").read_bytes())
    archive = json.loads((folder / "field.json").read_bytes())
    return dict(
        decisions={k: status[k] for k in sorted(status)},
        centers=sum(q["centers"] for q in requests),
        batches=len(requests),
        neighbors=sum(q["rows"] for q in requests),
        options=sum(r["member"] == "option" for r in sample.rows(folder, "eligible")),
        exposures=sum(q["rows"] for q in archive["queries"]),
        comparisons={
            k: dict(
                maximum=float(v.max()),
                minimum=float(v.min()),
                median=float(np.median(v)),
                mean=float(np.mean(v)),
            )
            for k, v in differences.items()
        },
    )


def segment(times, peak):
    if peak is None:
        return None
    a, b = np.searchsorted(times, peak[:2])
    require(0 <= a < b < len(times), "selected visits")
    require([times[a], times[b]] == peak[:2], "selected bounds")
    return [int(a), int(b) + 1]


def plot(v, i, result):
    """Preserve the selected run, both partitions and all visits even when a fit was skipped."""
    lo, hi = v.offsets[i : i + 2]
    times = v.times[lo:hi]
    name, count, _, peak = result["choices"][i]
    require(name == v.parents[i] and count == len(times), "display identity")
    edges = result["edges"][i]
    require((count < 2) == (edges is None), "fit eligibility")
    blocks = []
    for band in edges or []:
        require(band[0] == times[0] and band[-1] == times[-1], "endpoints")
        cuts = [0, *np.searchsorted(times, band[1:-1]).tolist(), count]
        require(np.all(np.diff(cuts) > 0) and len(cuts) == len(band), "block assignment")
        blocks.append(cuts)
    date = None if peak is None else (peak[2] + peak[3]) / 2
    return dict(
        flux=v.flux[:, lo:hi].tolist(),
        cuts=blocks,
        selected=segment(times, peak),
        date=date,
    )


def observations(v, i, result, clean, name):
    lo, hi = v.offsets[i : i + 2]
    return dict(
        name=name,
        times=v.times[lo:hi].tolist(),
        errors=v.errors[:, lo:hi].tolist(),
        counts=v.counts[lo:hi].tolist(),
        clean=clean[i],
        original=plot(v, i, result),
    )


def light_curves(data, pairs):
    state = data["state"]
    v = Visits(*(np.array(x) for x in state["visits"]))
    n = len(pairs)
    require(len(v.parents) == n * 2, "display cohort")
    field = science.fields(v)
    tests = {k: science.inject(field, k) for k in science.LEVELS}
    for i, (pair, outcome) in enumerate(zip(pairs, data["rows"], strict=True)):
        require(pair["parent"] == outcome["parent"] == v.parents[i], "host identifier")
        require(pair["control"] == v.parents[n + i] == v.parents[i] + catalog.OFFSET, "field ID")
        host = observations(v, i, state["original"], state["clean"], pair["host"])
        other = observations(v, i + n, state["original"], state["clean"], pair["name"])
        require(other["original"]["date"] == outcome["field_peak"], "field lead")
        require(host["original"]["date"] == outcome["host_peak"], "host lead")
        for level, (series, starts) in tests.items():
            key = f"add{level}"
            require(starts[i] == outcome["start"], "displayed event")
            other[key] = plot(series, i, state[key])
            hit = science.overlap(other[key]["selected"], starts[i])
            require(hit == outcome[f"hit{level}"], "displayed recovery")
        yield dict(
            id=pair["parent"],
            separation=pair["distance_uas"] / 1e6,
            published=outcome["published"],
            start=outcome["start"],
            previous=outcome["preexisting"],
            host=host,
            field=other,
            hit4=outcome["hit4"],
            hit8=outcome["hit8"],
        )


def display(data, pairs):
    original = data["checks"]["results"]["original"]
    return dict(
        stats=data["stats"],
        coverage=data["coverage"],
        stage_labels=coverage.LABELS,
        costs=data["costs"],
        sources=list(light_curves(data, pairs)),
        inputs=data["inputs"]["sizes"],
        fits=original["fits"],
        edges=original["counts"][0],
        rounds=data["visits"],
    )

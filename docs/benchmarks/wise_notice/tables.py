"""Build inspectable WISE review tables and the data for the source explorer."""

import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.wise_history.tables import tabulate
from docs.benchmarks.wise_notice import analysis as a

POLICY = dict(
    every="Every flag", first="First per source", start="Episode start", rise="Start and rise"
)
NAMES = dict(blocks="Bayesian Blocks", plain="One group")
SCOPES = dict(host="Catalog hosts", field="Field sources")
ORDER = ("every", "rise", "start", "first")


def visits(v, sources, flags):
    for i, (r, a0, b) in enumerate(zip(sources, v.offsets[:-1], v.offsets[1:], strict=True)):
        for j in range(a0, b):
            line = dict(
                index=i,
                source=int(v.parents[i]),
                visit=int(j - a0),
                mjd=float(v.times[j]),
                eligible=int(j >= a0 + 2),
                near=int(abs(float(v.times[j]) - float(r["ref_mjd"])) <= 90),
                w1=float(v.flux[0, j]),
                w2=float(v.flux[1, j]),
                w1_error=float(v.errors[0, j]),
                w2_error=float(v.errors[1, j]),
            )
            for m, name in enumerate(a.RULES):
                for p, policy in enumerate(a.P):
                    line[name + "_" + policy] = int(flags[j, m, p])
            yield line


def catalog(sources, emitted, near):
    for i, r in enumerate(sources):
        line = {"index": i, **{k: r[k] for k in ("sample", "source", "name", "ref_mjd", "visits")}}
        for m, name in enumerate(a.RULES):
            for p, policy in enumerate(a.P):
                line[name + "_" + policy] = int(emitted[i, m, p])
                line[name + "_" + policy + "_near"] = int(near[i, m, p])
        yield line


def simulation(settings):
    for r in settings:
        for name in a.RULES:
            for policy in a.P:
                item = r[name][policy]
                out = dict(
                    days=r["days"],
                    level=r["level"],
                    baseline=name,
                    policy=policy,
                    all_ticks=r["starts"],
                    eligible_ticks=r["eligible"],
                    reported_ticks=item["ticks"],
                    all_pct=item["all"],
                    eligible_pct=item["observed"],
                )
                for key in ("loss", "observed_loss"):
                    for end, value in zip(
                        ("pp", "low", "high"), item[key] or [""] * 3, strict=True
                    ):
                        out[key + "_" + end] = value
                yield out


def evidence(v, sources, changed):
    field = a.search.fields(v)
    for i, (a0, b) in enumerate(zip(field.offsets[:-1], field.offsets[1:], strict=True)):
        for j in range(a0, b):
            row = dict(source=sources[i + a.N]["source"], visit=int(j - a0))
            for m, name in enumerate(a.RULES):
                for k, level in enumerate(a.search.LEVELS):
                    for p, policy in enumerate(a.P):
                        row[name + "_" + level + "_" + policy] = int(changed[j, k, m, p])
            yield row


def dataset(v, result, settings, sources, flags, emitted, near, changed):
    lines = list(visits(v, sources, flags))
    places = list(catalog(sources, emitted, near))
    files = {
        "sources.csv": tabulate(places),
        "visits.csv": tabulate(lines),
        "settings.csv": tabulate(list(simulation(settings))),
        "injected.csv": tabulate(list(evidence(v, sources, changed))),
        "review.json": (
            json.dumps(result, allow_nan=False, sort_keys=True, indent=2) + "\n"
        ).encode(),
    }
    series = []
    first_field = int(v.offsets[a.N])
    losses = []
    for row, a0, b in zip(places, v.offsets[:-1], v.offsets[1:], strict=True):
        entry = dict(
            sample=row["sample"],
            name=row["name"],
            source=row["source"],
            ref=float(row["ref_mjd"]),
        )
        data = lines[a0:b]
        entry["visits"] = [
            [x[k] for k in ("mjd", "w1", "w2", "w1_error", "w2_error", "near")] for x in data
        ]
        for name in a.RULES:
            entry[name] = {}
            for policy in a.P:
                key = name + "_" + policy
                indices = [x["visit"] for x in data if x[key]]
                matches = [j for j in indices if data[j]["near"]]
                require(len(indices) == row[key] and len(matches) == row[key + "_near"], "rollup")
                entry[name][policy] = indices
        if row["sample"] == "field":
            # Four bits hold the decisions in POLICIES order for each
            # possible first affected visit. The chart never refits a prefix.
            entry["pulse"] = {}
            for r, name in enumerate(a.RULES):
                grid = changed[a0 - first_field : b - first_field, :, r, :]
                entry["pulse"][name] = (
                    grid[..., 0] + 2 * grid[..., 1] + 4 * grid[..., 2] + 8 * grid[..., 3]
                ).tolist()
                for t, flags_at_visit in enumerate(grid):
                    if name == "blocks" and any(hit[0] and not hit[3] for hit in flags_at_visit):
                        losses.append((row["index"], t))
        series.append(entry)
    require(len(losses) == 1, "one field visit explains all losses with a rise requirement")
    return files, dict(
        series=series,
        counts=result,
        labels=POLICY,
        methods=NAMES,
        groups=SCOPES,
        order=ORDER,
        levels=a.search.LEVELS,
        policies=a.P,
        loss=losses[0],
    )

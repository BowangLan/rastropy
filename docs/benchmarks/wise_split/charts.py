"""Rebuild the WISE exposure-split analysis and every downloadable table."""

import argparse
from statistics import median

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_cadence.analysis import csv_text
from docs.benchmarks.wise_split import analysis, explore, graphic, inputs, verify


def report(hosts, cohorts, summary):
    a, b = summary["alternate"], summary["early"]
    alt, field, late, _ = cohorts[:4]
    random = summary["random"]["both"]
    trials = [r for r in cohorts[4:] if r["sample"] == "host"]
    some = sum(q["new"] > 0 for q in trials)
    renamed = sum(q["replaces_run"] > 0 for q in trials)
    missed = next(q for q in hosts if not q["near"])
    details = []
    for q in graphic.arranged(hosts):
        details.append(
            f"| {q['name']} | {q['visit'] + 1} | {q['exposures']} | {q['visits']} → "
            f"{q['retained']} | {q['restricted']} | {q['alternate_left']} | "
            f"{q['alternate_right']} | {q['random']}/32 | {q['random_high']}/32 |"
        )
    groups = []
    for group in ("host", "field"):
        selected = [row for row in cohorts if row["sample"] == group]
        for label, sub in (
            ("Alternating", selected[:1]),
            ("Earlier/later", selected[1:2]),
            ("Random", selected[2:]),
        ):
            values = []
            for k in ("fitted", "either", "both", "same", "new", "replaces_run"):
                data = [p[k] for p in sub]
                if min(data) == max(data):
                    values.append(str(data[0]))
                else:
                    values.append(f"{median(data):g} ({min(data)}–{max(data)})")
            groups.append(f"| {group.title()} | {label} | " + " | ".join(values) + " |")
    return f"""# Which WISE alerts repeat after splitting exposures?

[Design](METHOD.md) · [Source records](hosts.csv) · [All 544 host comparisons](outcomes.csv)
· [Counts by sample](cohorts.csv) · [Counts by split](splits.csv)

## Original follow-up targets

We looked at **{summary["original"]} hosts** flagged for
[single-visit review](../infrared_alerts/README.md). Keep a visit if
it has at least six accepted exposures. This keeps
**{summary["retained_visits"]:,} of {summary["visits"]:,} visits**
and {summary["exposures"]:,} exposures. The review targets themselves
account for {sum(q["exposures"] for q in hosts)} of these exposures.

* **{summary["available"]} of {summary["original"]}** targets were available
  on both sides. None was lost for lack of a comparison visit.
* Repeating the search on **all** exposures from the retained visits
  preserved **{summary["retained"]}** original review locations.
  Removing other visits therefore changed the outcome for
  **{summary["original"] - summary["retained"]}** of these targets.
* The primary alternating split repeated **{a["both"]}/{summary["original"]}**
  alerts, or **{a["both"]}/{summary["available"]}** of those available.
  Among the {summary["near"]} earlier date matches the count was
  **{a["near"]}**. For the earlier/later split, these counts were
  **{b["both"]}** and **{b["near"]}**.
* With random assignment the median number repeating in both
  halves was **{random["median"]:g}**, ranging from **{random["min"]}
  to {random["max"]}** across 32 splits. Among earlier date matches
  the median was {summary["random"]["near"]["median"]:g}
  ({summary["random"]["near"]["min"]}–{summary["random"]["near"]["max"]}).
  Four repeated in every random split. Three repeated in none.

![Host by host recovery across exposure splits](matrix.svg)

“Visit” uses one-based numbering in this table and the interactive
display. The [CSV files](hosts.csv) use zero-based indices. Counts
before and after requiring six exposures are per host. “Full” uses
all exposures on that restricted set. A and B refer to alternating
exposures. For a random split, “Selected” requires both halves to
pick that visit for review. “Bright” requires only that **both bands**
are high there in **both halves**, before ranking or giving priority
to runs of two or more visits.

| Host | Visit | Exposures | Visits | Full | A | B | Selected | Bright |
|---|---:|---:|---:|---|---|---|---:|---:|
{chr(10).join(details)}

In the alternating split **{a["high"]}** targets were bright on both
sides. In the earlier/later split the count was **{b["high"]}**.
The median was {summary["random"]["high"]["median"]:g} in the random splits
(range {summary["random"]["high"]["min"]}–{summary["random"]["high"]["max"]}).
For **{missed["name"]}** the target was bright on both sides
{missed["random_high"]} times but was selected only {missed["random"]} times.
This alert had also missed the original 90-day reference window.
Looking at only the selected visit can hide competition from other
bright visits on the same light curve.

## All {summary["n"]} hosts and {summary["n"]} nearby field sources

A host can change category as the available measurements change.
The all-exposure search on retained visits issued {alt["restricted"]}
host reviews, including {alt["retained_at_original"]} at their original
location. It issued {field["restricted"]} field reviews. The earlier/later
split had {late["same"]} agreeing host pairs, including {late["new"]}
at a new location. The table includes every source, even without
enough data for a fit on either side.

| Sample | Split | Fitted | Either | Both | Same | New | Replaced run |
|---|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(groups)}

“Fitted” counts sources with at least two retained visits on each
side. “Either” and “Both” count sources with a single-visit review.
“Same” requires identical original visit IDs. “New” counts agreeing
reviews where the original **unrestricted** search did not review
that visit. “Replaced run” is the subset where an original two-visit
candidate became a review. [The complete counts](cohorts.csv)
also compare against the restricted search.

Random entries give medians and ranges. Of 32 random splits, {some}
produced a new agreeing review on at least one host and {renamed}
included one that replaced an original run. Halving the number of
measurements can change dates, fluxes, uncertainties, blocks and
baseline estimates. None of these changes tests whether a source is
a genuine flare. Only {field["fitted"]} of the nearby field objects
could be fitted on both sides.

## What was verified?

We recomputed the unsplit visits with the [saved conversion](power.json).
Relative to the earlier paired experiment, {summary["scores_changed"]}
of 132 scores differed. Identities, candidate types, visit counts
and chosen dates matched.

The archived [Astropy](evidence/stock.json) and [Rust](evidence/rust.json)
records agree across {summary["stages"]} stages. They contain
**{summary["fits"]:,} Bayesian Blocks fits** and
**{summary["edges"]:,} returned boundary values**. This is an untimed
comparison. The dispatch check found no fallbacks. [Inspect the
verification rules and limits](README.md#what-can-this-prove).
"""


def artifacts(sample, records, metrics):
    hosts, rows, cohorts, splits, s = analysis.summarize(sample, records)
    s.update(metrics)
    doc = explore.contents(sample, records, hosts, rows)
    return {
        "summary.json": canonical(s).decode() + "\n",
        "hosts.csv": csv_text(hosts),
        "cohorts.csv": csv_text(cohorts),
        "outcomes.csv": csv_text(rows),
        "splits.csv": csv_text(splits),
        "matrix.svg": graphic.matrix(hosts, rows, s),
        "matrix-mobile.svg": graphic.matrix(hosts, rows, s, True),
        "compare.html": explore.html(doc),
        "REPORT.md": report(hosts, cohorts, s),
    }


def generate(*, check=False, scalar=False):
    files = artifacts(*verify.read(scalar=scalar))
    for name, content in files.items():
        path = inputs.HERE / name
        if check:
            require(path.read_bytes() == content.encode(), "stale file " + name)
        else:
            path.write_bytes(content.encode())
    return len(files)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--scalar", action="store_true")
    print(generate(**vars(cli.parse_args())), "artifacts")

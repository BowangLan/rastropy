"""Report additional candidates separately from the duration experiment."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_alerts import analysis, search
from docs.benchmarks.infrared_cadence import windows
from docs.benchmarks.infrared_controls.report import interval


def sample_line(name, g):
    return (
        f"| {name} | {g['n']} | {g['fitted']} | {g['original']} | {g['new']} | "
        f"{g['fraction']:.2%} ({interval(g['interval'])}) | {g['conditional']:.2%} |"
    )


def original(observed, s):
    h, f = s["host"], s["field"]
    misses = [
        p for p in observed if p["sample"] == "host" and p["review"] and not p["within_90_days"]
    ]
    require(len(misses) == 1, "unique host beyond tolerance")
    miss = misses[0]
    matched = h["original_near"] + h["new_near"]
    return f"""# What would reviewing a single WISE visit add?

[Design](METHOD.md) · [Proof and limits](PROOF.md) ·
[All host and field outcomes](observed.csv) · [Every injection](injections.csv)
· [Rates](rates.csv) · [Interactive charts](compare.html)

## How much extra work would a reviewer see?

Among **{h["n"]} published hosts**, the original rule selected
**{h["original"]}** candidates. A separate list added **{h["new"]}**.
The new rule left the first list unchanged. Of the added peaks,
**{h["new_near"]}** were within 90 days of the published dates. This raised the
number of date matches from **{h["original_near"]} to {matched}**. The other alert,
**{miss["name"]}**, occurred {abs(miss["offset_days"]):.3f} days
{"later" if miss["offset_days"] > 0 else "earlier"} than the reference date. The catalog and
the search use related WISE measurements. This comparison checks
consistency with the catalog.

| Sample | All | Fit possible | Two visits | Added | Added / all (95%) | Added / fitted |
|---|---:|---:|---:|---:|---:|---:|
{sample_line("Hosts", h)}
{sample_line("Nearby fields", f)}

Among the **{f["n"]} nearby sources**, {f["original_near"]} original and
{f["new_near"]} extra peaks matched the paired host date. The added review
burden was **{f["per_thousand"]:g} per 1,000**. With no events, a bootstrap can
only return zero. A 95% Wilson interval for the fraction in this
sample extends to **{f["wilson"][1]:.3%}** ({1000 * f["wilson"][1]:.2f} per 1,000)
under independent Bernoulli sampling. Only {f["fitted"]} had even two
visits to fit. The field sources have unknown variability. We cannot
use this result as a general false-alarm rate.
"""


def calendar(rows, s, doc):
    p = s["primary"]
    groups = [rows[i : i + len(search.LEVELS)] for i in range(0, len(rows), len(search.LEVELS))]
    durations, levels = [], []
    for group in groups:
        row = group[search.PRIMARY[1]]
        durations.append(
            f"| {row['days']} | {row['two_visit']:.2%} | {row['eligible']:.2%} | "
            f"{row['added']:.2%} | {row['given_eligible']:.2%} | {row['combined']:.2%} | "
            f"{row['added_sources']} |"
        )
        levels.append(f"| {row['days']} | " + " | ".join(f"{q['added']:.4%}" for q in group) + " |")
    controls = doc["controls"]
    c = controls[0]
    require(
        {q["source"] for q in controls} == {c["source"]} and all(q["level"] == 5 for q in controls),
        "same field for W1",
    )
    visits = len(c["original"]["t"])
    for q in controls:
        i = q["original"]["selected"]
        require(
            not q["original"]["bright"][0][i]
            and q["original"]["bright"][1][i]
            and q["original"]["y"][1] == q["after"]["y"][1]
            and q["original"]["bright"][1] == q["after"]["bright"][1]
            and all(t[i] for t in q["after"]["bright"]),
            "observed high W2 control",
        )
    require(
        sum(c["original"]["bright"][1]) == len(controls)
        and len({q["original"]["selected"] for q in controls}) == len(controls),
        "all high W2 visits",
    )
    w1, w2 = groups[search.PRIMARY[0]][-2:]
    empty = s["empty"]
    return f"""## What would a random start date look like?

We injected **90-day** pulses into the field measurements. Each
pulse adds **50% of the median flux** in each band. Every source has
the same weight, including the **{empty}** with no usable visit. The
date is uniform within the range where the pulse would fit.

* **{p["eligible"]:.2%}** of starts had exactly one visit inside and at least
  one outside (95% interval {interval(s["eligibility_interval"])}).
* The review list recovered **{p["added"]:.2%} of all starts** (95% interval
  {interval(s["added_interval"])}), or **{p["given_eligible"]:.2%} of eligible starts**.
  Counting even pre-existing alerts gives {p["including_repeats"]:.2%} of all starts.
* For {p["none"]:.4%} of all starts the coverage was right but there was
  no alert. For another {p["run"]:.4%} a run of at least two bright visits
  took priority. Alerts elsewhere account for {p["elsewhere"]:.4%}.

The first two intervals and the alert intervals above use 10,000
paired bootstrap draws of the {s["pairs"]} host and field pairs.
They describe variation within this chosen sample. Selection,
correlated errors and real source variability can affect any
extrapolation.

![Fraction recovered by the two rules](recovery.svg)

### At +50% flux, how much comes from each rule?

The [two-visit credit](../infrared_cadence/REPORT.md) requires at
least two injected visits, at least one visit outside and a matching
selected run. “Eligible” below means eligibility for **one** injected
visit with a separate baseline. “Added” requires a new review at
that visit. Only “If eligible” changes the denominator. “Total”
adds the two disjoint fractions. “Ever added” counts sources with
at least one start interval of positive length earning extra credit.

| Days | Two visits | Eligible | Added | If eligible | Total | Ever added |
|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(durations)}

### How often did the review list add an alert?

Every entry is a fraction of **all** starts. In the first five columns
we change both bands. Percentages refer to median flux and “errors”
to multiples of the median reported visit error, separately by band.
The last two columns change only one band by half its median flux.

| Days | {" | ".join(analysis.LABELS)} |
|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(levels)}

## Can a one-band change trigger a two-band alert?

Yes. With only W1 changed, **{w1["added"]:.4%}** of 90-day starts
triggered a new alert. With only W2 changed the rate was
**{w2["added"]:.4%}**. All new alerts in those control experiments
come from one source, **{c["name"]}**. Its W2 fit already marked
{len(controls)} of {visits} visits high. Increasing W1 at any one of
those {len(controls)} visits triggered a review. The [interactive
display](compare.html) shows the measurements before and after
each change. No true classification is available for this source.

## Recompute the primary result

The [injections](injections.csv) list every one of the
{s["patterns"]:,} field visits that have an outside visit. Indexing
starts at zero. For each row with `flux50 = added` sum `days90_ticks`.
The numerator is **{p["added_ticks"]:,}**. Divide by
`{p["source_count"]} × ({windows.LAST} − {windows.FIRST} − 90) × 2³⁷`
(**{p["denominator_ticks"]:,}** ticks) for the unconditional result,
or by the sum of that column over all rows
(**{p["eligible_ticks"]:,}**) for conditional recovery. Use integer
arithmetic until the division. Some spreadsheets round large
integers on import.

Each row uses one set of fits for all durations because the same
single visit is changed. For each brightness, `none` means no alert,
`run` gives priority to the older list, `elsewhere` indicates a
different visit and `existing` repeats an unaltered alert at that
date. See [the exact integration argument](PROOF.md).

## Which results agree?

Astropy 7.2.4 and the [full public preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-c4cadf2)
agreed on **{s["fits"]:,} fits** ({s["original_fit_count"]:,} observed,
{s["injected_fit_count"]:,} injected) on CPython 3.12, Linux x86-64.
A separate dispatch check recorded every fit in Rust. The
[archived answers](evidence/stock.json.xz) cover **{s["edges"]:,} edge
values**. The [independent checks](audit.py) reproduce the masks,
selections, scores and calendar weights. This is an empirical
comparison on fixed inputs and carries no timing claim.
"""

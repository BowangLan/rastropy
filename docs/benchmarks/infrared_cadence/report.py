"""Turn verified counts, bootstrap intervals and paired job records into the WISE report."""

from docs.benchmarks.infrared_cadence import analysis, search, study, windows
from docs.benchmarks.infrared_controls.report import interval

REPO = "https://github.com/BowangLan/rastropy"


def conditional(value):
    return "—" if value is None else f"{value:.2%}"


def recovery(summary):
    all_rows = summary["groups"][0]["rows"]
    primary = search.PRIMARY
    year = all_rows[search.DURATION]
    pulse = year["effects"][primary]
    short = all_rows[search.SHORT]["effects"][primary]
    hours, rows, levels = [], [], []
    for row in all_rows:
        j = row["days"]
        point = row["effects"][primary]
        hours.append(
            f"| {j} | {row['none']:.2%} | {row['one']:.2%} | {row['all_inside']:.4%} | "
            f"{row['eligible']:.2%} ({interval(row['interval'])}) | {row['no_dates']} |"
        )
        rows.append(
            f"| {j} | {point['no_run']:.3%} | {point['other']:.3%} | "
            f"{point['recovered']:.2%} ({interval(point['interval'])}) | "
            f"{conditional(point['conditional'])} | {point['sources_recovered']} |"
        )
        effects = [f"{a['recovered']:.2%}" for a in row["effects"]]
        levels.append(f"| {j} | " + " | ".join(effects) + " |")
    return f"""# What can WISE see between visits?

[Design](METHOD.md) · [Integration proof](PROOF.md) · [Explore](compare.html) ·
[All settings](rates.csv) · [Exact calendar lengths](sources.csv)

Suppose a field source brightens in both infrared bands by half
its median flux. For a **365-day pulse**, the search recovered
**{pulse["recovered"]:.2%}** of possible start dates across {year["sources"]} field
sources. For **180 days** that fell to **{short["recovered"]:.2%}**.
The paired difference was **{100 * summary["contrast"]:.2f} percentage points**
(95% interval {interval(summary["contrast_interval"], " pp")}).

This is a test of synthetic signals on measured visits. The background
variability is unknown. The results do not estimate an astrophysical
flare rate or completeness of the original WISE catalog.

![Coverage and recovery by duration](calendar.svg)

## How much of the calendar was observable?

Of {summary["sources"]} sources, {summary["no_visits"]} had no usable visit,
{summary["no_fit"]} had fewer than two for an initial fit and {summary["too_short"]}
had fewer than three for a recovery. These counts overlap. We kept all
sources in the denominator. We weighted each source equally and
integrated the start time over its entire allowed interval.

To be eligible, a pulse must cover at least two visits and leave at
least one outside. The “all” column counts pulses covering all the
visits when there are at least two. The first four percentages
partition the calendar. The last column counts sources for which **no**
start time had enough coverage.

| Days | No visit | One visit | All inside | Eligible (95%) | No eligible date |
|---:|---:|---:|---:|---:|---:|
{chr(10).join(hours)}

## What did the detector recover?

For the one-year pulse, only **{year["eligible"]:.2%}** of start dates were
eligible. Of these, **{conditional(pulse["conditional"])}** led to a recovery.
A recovery needs a selected bright run in both bands, at least two
injected visits in the run and at least half of the union in common.

“No run”, “other run” and “found” use **all** starts as the denominator
and sum to eligibility before rounding. “If eligible” divides found
time by eligible time and is undefined (—) without coverage. “Ever”
counts sources with at least some recovered time. It says nothing
about the remaining fraction of the calendar for those sources.

| Days | No run | Other run | Found at +50% (95%) | If eligible | Ever |
|---:|---:|---:|---:|---:|---:|
{chr(10).join(rows)}

## Does a brighter signal help?

Each column adds a constant in **each** band, using that band's median
flux or median reported error. No dates, errors or quality flags
change. A measurement error does not include every kind of variability.
The intervals in [rates.csv](rates.csv) use 10,000 resamples of full
sources, paired across settings. They describe sensitivity to the
sources in this sample. They do not correct for selection or shared
systematics.

| Days | {" | ".join(analysis.LABELS)} |
|---:|---:|---:|---:|---:|---:|
{chr(10).join(levels)}
"""


def sampling(summary, matched):
    rows = []
    j, k = search.DURATION, search.PRIMARY
    for g in summary["groups"]:
        row = g["rows"][j]
        f = row["effects"][k]
        rows.append(
            f"| {g['name']} | {row['sources']} | {row['visits']:g} | {row['no_dates']} | "
            f"{row['eligible']:.2%} | {f['recovered']:.2%} | {conditional(f['conditional'])} |"
        )
    noise = summary["noise_visits"]
    a, b = matched["groups"]
    early, late = (g["rows"][j] for g in summary["groups"][-2:])
    original = early["effects"][k]["recovered"] - late["effects"][k]["recovered"]
    leave = [r["difference_without"] for r in matched["rows"] if r["weight"]]
    return f"""## How do the observing conditions compare?

The following comparisons use 365 days and +50% flux. The first four
visit groups partition the sample. Each error group requires at least
three visits. The split is the median ({summary["cut"]:.4%}) of the larger of
the two per-band ratios of median error to median flux.

| Group | Sources | Median visits | No eligible date | Eligible | Found | If eligible |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(rows)}

Of the {early["sources"]} lower-error sources, {noise["Lower errors"][-1]} had at least
16 visits. Among the {late["sources"]} higher-error sources, only {noise["Higher errors"][-1]}
did. The raw gap of **{100 * original:+.2f} percentage points** combines
measurement precision, coverage and other differences between objects.

## What if both groups had the same mix of visit counts?

![Original and reweighted error groups](errors.svg)

This **exploratory** check was added after seeing the group differences.
At each exact visit count, use the smaller of the two group sizes as
the common weight. Take the mean recovery within each count and group
using every available source. Average these means with the common
weights. Counts absent from either group get zero weight. See the
[integer totals and weights](balance.csv) and [calculation](balance.py).

Only {matched["shared"]} visit counts occur in both groups. Of the original
sources, {a["contributors"]} and {b["contributors"]} contribute. The weights sum to
{matched["weight"]} on each side. This changes the population being compared.

| Group after weighting | Eligible | Found | If eligible |
|---|---:|---:|---:|
| Lower errors | {a["eligible"]:.2%} | {a["recovered"]:.2%} | {conditional(a["conditional"])} |
| Higher errors | {b["eligible"]:.2%} | {b["recovered"]:.2%} | {conditional(b["conditional"])} |

The adjusted difference is **{100 * matched["difference"]:+.2f} percentage points**.
Omitting each shared visit count in turn gives differences from
{100 * min(leave):+.2f} to {100 * max(leave):+.2f} points. The sign is sensitive to
which counts remain. Visit dates and source properties still differ.
This comparison cannot show that larger errors improve detection.
"""


def paired_tables(costs):
    """Summarize paired experiment and fit times using the same controls for both WISE studies."""
    rows, controls = [], []
    for clock, label in (("cpu", "CPU"), ("wall", "Elapsed")):
        for prefix, stage in (("", "Experiment"), ("fit_", "Fitting")):
            row = costs[prefix + clock]
            a, b = (row["median"][arm] for arm in ("stock", "rust"))
            stable = row["decision"] != "Withheld"
            ratio = f"{row['ratio'][0]:.2f}× ({interval(row['ratio'], '', 2)})" if stable else "—"
            save = row["saving"]
            rows.append(
                f"| {label} | {stage} | {a:.3f} | {b:.3f} | {save[0]:.3f} "
                f"({interval(save, '', 3)}) | {ratio} | {row['decision']} |"
            )
            checks = row["checks"]
            controls.append(
                f"| {label} | {stage} | {interval(checks['stock'], '', 5)} "
                f"| {interval(checks['rust'], '', 5)} |"
            )
    m = costs["mib"]
    return f"""Times below are in seconds. The medians and paired comparisons use
eight rounds. The saving and ratio are medians of **within-round**
differences and ratios. We report 95% intervals from 10,000 paired
resamples, with CPU time as the primary clock.

| Clock | Stage | Astropy | Rastropy | Saved (95%) | Ratio (95%) | Decision |
|---|---|---:|---:|---:|---:|---|
{chr(10).join(rows)}

Each round also includes an independent repeat per solver.
Both repeat intervals must stay within 0.95 to 1.05 for a ratio
to be reported. We kept every measured round.

| Clock | Stage | Astropy / repeat (95%) | Rastropy / repeat (95%) |
|---|---|---:|---:|
{chr(10).join(controls)}

Median process peak memory was {m["stock"]:.1f} MiB with Astropy and
{m["rust"]:.1f} MiB with Rastropy. Memory includes interpreter and
setup costs. [Every visit](visits.csv) includes the unscored warm-up
and both repeats. See the [timing journal](evidence/journal.jsonl).
"""


def timing(data, summary, publication):
    h = data["header"]["host"]
    fields = data["reference"]["result"]
    return f"""## How much does a faster solver save?

The [recorded comparison]({REPO}/actions/runs/{publication["run"]})
ran on one logical CPU of a {h["model"]}. It used the
[full wheel]({REPO}/releases/tag/{study.TAG}) and the
[measuring revision]({REPO}/tree/{h["revision"]}).

![CPU time for the experiment and just the fits](timing.svg)

All **{summary["patterns"]:,} distinct eligible visit slices** ran at five
brightness levels and in two bands. An untimed dispatch check confirmed
**{summary["fits"]:,} Rust fits and zero fallbacks**. Both libraries agreed
on {fields["counts"][0]:,} boundaries and the detector results. Every
measured visit reproduced the reference fingerprints. The [archive](evidence/stock.json.xz)
retains the numerical results from Astropy. The matching Rust payload
had identical bytes. This is empirical evidence on the specified inputs.

The experiment starts with {summary["visits"]:,} prepared visits and includes
calendar integration, constructing signals, fitting, finding bright runs
and counting recoveries. It excludes loading photometry, verification,
bootstrap resampling and charts. Fitting is a subset of that work.

{paired_tables(data["costs"])}
## Reproduce a percentage

In [sources.csv](sources.csv), select a duration and add
`flux50_recovered_ticks` across all {summary["sources"]} sources. Divide by
the sum of `calendar_ticks` to get recovery for +50% flux. Divide by
the sum of `eligible_ticks` for conditional recovery when it is defined.
One tick is 1/{windows.TICKS:,} of a day. Durations have different
denominators because each pulse has to end by MJD {windows.LAST}.
"""

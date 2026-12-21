"""Render the preregistered outcomes and the full set of timing controls as Markdown."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_controls import coverage, graphic, science, verify

GITHUB = "https://github.com/BowangLan/rastropy"
DECISIONS = {
    "name": "No bare AllWISE ID",
    "identity": "No unique NEWS match within two arcseconds",
    "quality": "Catalog probability or photometry cut",
    "no-neighbor": "No eligible neighbor",
    "reserved": "All eligible neighbors already assigned",
    "paired": "Matched",
}


def share(num, den):
    if not den:
        return "—"
    return f"{num} / {den} ({num / den:.2%})"


def interval(bounds, unit="%", digits=2):
    scale = 100 if unit else 1
    return " to ".join(f"{x * scale:.{digits}f}{unit}" for x in bounds[-2:])


def observed(stats):
    c, sampling, joint = (stats[k] for k in ("counts", "sampling", "outcomes"))
    n = c["n"]
    ci = stats["intervals"]
    difference = interval(ci["difference"], " pp")
    alt = (
        f"Out of {n} pairs, {c['host_flag']} hosts and {c['field_flag']} nearby sources "
        f"triggered a flag. At the chosen visits {c['preexisting']} already overlapped. "
        "Injections at four times and eight times the median error led to "
        f"{c['hit4']} and {c['hit8']} recoveries."
    )
    return f"""# What does the flare search find in nearby sources?

[Design](METHOD.md) · [Pair table](outcomes.csv) · [Explore the light curves](compare.html)

**{share(c["field_flag"], n)}** nearby sources triggered a two-band
lead. Only {c["field_fit"]} had enough visits for a fit. Their true
variability is unknown. The 95% Wilson score interval for leads among
all matches is {interval(stats["wilson"])}.

Resampling a set containing no flags can only return zero flags.
The zero-width bootstrap interval below gives no information about
an unseen population. None of the rates here estimates the chance
of a false positive. We measured the chance of detecting an added
signal separately on the {c["attempted"]} eligible comparison curves.

<picture>
  <source media="(max-width: 640px)" srcset="outcomes-mobile.svg">
  <img src="outcomes.svg" alt="{alt}">
</picture>

## What did the unaltered observations show?

| Selection | All matched pairs | Paired 95% interval |
|---|---:|---:|
| Nearby source flagged | {share(c["field_flag"], n)} | {interval(ci["field_flag"])} |
| Published flare host flagged | {share(c["host_flag"], n)} | {interval(ci["host_flag"])} |
| Difference, host minus nearby | {100 * ci["difference"][0]:+.2f} pp | {difference} |

The intervals resample whole pairs. The difference is in percentage
points. The Wilson interval treats the nearby sources as independent
Bernoulli observations. Neither method accounts for spatial correlations
or selection effects.

| On the same pair | Nearby flagged | Nearby unflagged |
|---|---:|---:|
| Host flagged | {joint["both"]} | {joint["host"]} |
| Host unflagged | {joint["field"]} | {joint["neither"]} |

The peak in **{c["host_near"]} of {n}** hosts landed within 90 days
of its catalog date. For the other member of each pair, **{c["field_near"]}
of {n}** peaks fell within 90 days of the host's date. Those coincidences
can reflect shared observing windows. There is no independent flare label
for the nearby objects.

## How similar were the visits?

Both bands were fit for {c["host_fit"]} hosts and {c["field_fit"]} nearby
sources. In {c["both_fit"]} pairs both objects had enough visits to fit.
Every pair counts, including missing and short series. Below, signed
differences use host minus nearby source. Clean exposures include
observations in groups smaller than the required three exposures per visit.

| Per pair | Total | Mean | Median | Range |
|---|---:|---:|---:|---:|
{sampling_table(sampling)}

The match controls for proximity, color, brightness and formal errors.
Cadence, real variability, source type and correlated noise may differ.
The selected hosts already have reported flares. The difference between
the two groups cannot estimate survey completeness or contamination.
"""


def sampling_table(sampling):
    lines = []
    for k, title in (("visits", "Visits"), ("clean", "Clean exposures")):
        for side, name in (
            ("host", "host"),
            ("field", "nearby"),
            ("signed", "signed difference"),
            ("absolute", "absolute difference"),
        ):
            s = sampling[k][side]
            lines.append(
                f"| {title}, {name} | {s['total']:,} | {s['mean']:.2f} | {s['median']:g}"
                f" | {s['minimum']} to {s['maximum']} |"
            )
    return "\n".join(lines)


def injections(stats):
    totals = stats["counts"]
    a, n = totals["attempted"], totals["n"]
    rows = []
    for key, name in (
        ("preexisting", "Before injection"),
        ("hit4", "4×"),
        ("new4", "4× new"),
        ("hit8", "8×"),
        ("new8", "8× new"),
    ):
        value = totals[key]
        rows.append(
            f"| {name} | {share(value, n)} | {interval(stats['intervals'][key])} "
            f"| {share(value, a)} |"
        )
    bins = []
    for band in science.BINS:
        c = stats["strata"][band]
        bins.append(
            f"| {band} | {c['n']} | {c['attempted']} | {c['preexisting']} | {c['hit4']} "
            f"| {c['new4']} | {c['hit8']} | {c['new8']} |"
        )
    return f"""## Can the search recover two bright visits?

Of the {n} nearby sources, {a} had at least four usable visits.
Each injection added four or eight times each band's median error
at the same two preassigned interior visits. No time or uncertainty
changed. The remaining {n - a} sources count as misses.

A hit requires the selected run and the injection to share at least
half the visits in their union. A new hit requires that the original
lead did not already meet that test. An unrelated lead elsewhere in
the curve can still win. “Before injection” tests the same positions
on the unaltered light curves.

| Overlap | All pairs | Paired 95% interval | Eligible for an injection |
|---|---:|---:|---:|
{chr(10).join(rows)}

| Nearby visits | Pairs | Attempts | Before | 4× hits | 4× new | 8× hits | 8× new |
|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(bins)}

These trials test a fixed positive increment in the stacked data.
They omit the effect of additional photons on measurement uncertainty
and any dependence on a physical flare shape. Two successive visits
can be far apart in calendar time.
"""


def selection(meta, inputs):
    d = meta["decisions"]
    require(set(d) <= set(DECISIONS), "catalog decisions")
    lines = [f"| {name} | {d.get(k, 0)} |" for k, name in DECISIONS.items()]
    values = []
    for name, item in meta["comparisons"].items():
        values.append(
            f"| {name} | {item['minimum']:.4f} | {item['median']:.4f} "
            f"| {item['mean']:.4f} | {item['maximum']:.4f} |"
        )
    total, eligible, associated, nearest, clean, retained, visits = inputs["sizes"]
    return f"""## Which sources entered?

[NEWS queries](queries.json) returned {meta["neighbors"]:,} catalog
rows across {meta["centers"]} fields in {meta["batches"]} batches.
The row count includes any overlap of search areas. The matching step
considered {meta["options"]:,} [eligible alternatives](eligible.csv)
before reserving a name for a single host.

| First applicable outcome | Host count |
|---|---:|
{chr(10).join(lines)}

[All 823 decisions](selection.csv) · [Matched positions and photometry](pairs.csv)

| Catalog match | Minimum | Median | Mean | Maximum |
|---|---:|---:|---:|---:|
{chr(10).join(values)}

The differences use absolute values. Each ratio divides the larger
catalog error by the smaller one. Matching used the original data
at catalog precision. Values above are rounded for display.

[IRSA cone searches](field.json) returned {meta["exposures"]:,} rows
for the nearby sources. Combining these with {total - meta["exposures"]:,}
previously archived host exposures gave the following sequence.

| Stage | Rows |
|---|---:|
| All exposures | {total:,} |
| Eligible measurements | {eligible:,} |
| Associated measurements | {associated:,} |
| Nearest per object and timestamp | {nearest:,} |
| Clean exposures | {clean:,} |
| Exposures contributing to a visit | {retained:,} |
| Stacked visits | {visits:,} |
"""


def timing(data):
    c, rows = data["costs"], []
    repeats = []
    for name, key in (
        ("FITS to CSV", "cpu"),
        ("Fits only", "fit_cpu"),
        ("FITS to CSV", "wall"),
        ("Fits only", "fit_wall"),
    ):
        s = c[key]
        a, b = (s["median"][arm] * 1000 for arm in ("stock", "rust"))
        unit = "CPU" if key.endswith("cpu") else "Elapsed"
        ratio = (
            f"{s['ratio'][0]:.3f}× ({interval(s['ratio'], '', 3)})"
            if s["decision"] != "Withheld"
            else "—"
        )
        save = [v * 1000 for v in s["saving"]]
        rows.append(
            f"| {unit} | {name} | {a:.3f} | {b:.3f} | {save[0]:.3f} "
            f"({interval(save, '')}) | {ratio} | {s['decision']} |"
        )
        checks = s["checks"]
        repeats.append(
            f"| {unit} | {name} | {interval(checks['stock'], '', 5)} "
            f"| {interval(checks['rust'], '', 5)} |"
        )
    h = data["head"]["host"]
    m = c["mib"]
    orig = data["checks"]["results"]["original"]
    times = c["cpu"]["median"]
    alt = (
        f"Median CPU time for the FITS to CSV job was {graphic.duration(times['stock'])} "
        f"with Astropy and {graphic.duration(times['rust'])} with Rastropy. "
        f"{graphic.decision(c['cpu'])}."
    )
    return f"""## What did the faster fit save?

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="{alt}">
</picture>

The same program reads a local FITS file, stacks visits, runs
Bayesian Blocks, selects joint leads and writes a CSV. Only the
imported fitting function changes. The **{orig["fits"]:,} fits**
all reached Rust in every accelerated visit. The accelerated timer
includes recording which fits ran in Rust. No injection is timed.

Times are in milliseconds. The first two columns of numbers are
medians. Savings and ratios use the median of the eight within-round
comparisons and their paired 95% intervals. Subtracting or dividing
the rounded medians can give different results.

| Clock | Stage | Astropy | Rastropy | Saved (95%) | Ratio (95%) | Decision |
|---|---|---:|---:|---:|---:|---|
{chr(10).join(rows)}

Both implementations also ran independently a second time in each
round. A ratio is withheld if either repeat interval falls outside
0.95 to 1.05, even if the times appear far apart. Intervals below
compare the primary visit to its repeat. The decision uses the full
precision of each bound.

| Clock | Stage | Astropy repeat | Rastropy repeat |
|---|---|---:|---:|
{chr(10).join(repeats)}

The machine reported **{h["model"]}**. Each process used CPU
{h["cpus"][0]}, CPython 3.12.16, NumPy 2.5.5 and Astropy 7.2.4.
Median process peak memory was {m["stock"]:.1f} MiB for Astropy
and {m["rust"]:.1f} MiB for Rastropy, including preparation.
[All timed visits](visits.csv) include the unscored warm-up round.
[Full estimates](summary.json) retain both clocks and the decisions.

The paired design estimates variation across eight rounds on one
machine. It excludes downloads, interpreter startup, imports,
FITS conversion, verification and comparison with catalog dates.
Different input files and hardware can change the result.
"""


def parity(data):
    counts = data["checks"]["results"]
    sections = []
    for name, key in (("Observed", "original"), ("Nearby + 4×", "add4"), ("Nearby + 8×", "add8")):
        r = counts[key]
        edges, splits = r["counts"]
        sections.append(
            f"| [{name}](evidence/stock/{key}.csv) | {r['fits']:,} | {edges:,} | {splits:,} |"
        )
    return f"""## Did the method change any outcomes?

Both methods agreed byte for byte on the same host. We checked
the original and injected inputs, every fitted boundary, both
baselines, visit masks, final choices and all CSV fields. Every
accelerated fit used the public Rust implementation. A source with
fewer than two visits has no fit, with an empty candidate in the CSV.

| Input and results | Single-band fits | Returned edges | Fits with a split |
|---|---:|---:|---:|
{chr(10).join(sections)}

[Recorded visits and partitions](evidence/stock/replay.json.xz) include
both bands for all eligible objects. The [journal](evidence/journal.jsonl)
retains separate digests from the stock and Rust processes. Only one
copy of the identical CSVs and replay file is needed.
A separate scalar check reconstructs visit membership, block summaries
and peak choices. The `--refit` command checks each fit again with
Astropy from the saved visit values.

The agreement is empirical. Exact boundary agreement for these
curves cannot prove equivalence for every permitted input or turn
a detection into a verified physical event. The
[magnitude conversion](../infrared_survey/README.md#why-can-a-replay-differ-on-another-computer)
can change some low bits between processors. Recreate the fit from
the stored inputs when checking the same float values.

In a separate [untimed replay](photometry.json) we prepared the FITS
data again on an AMD EPYC system. The original measurement used a
Xeon Platinum 8573C. Of 21,446 two-band visit values, 1,026 fluxes
and 1,418 uncertainties changed in the lowest bits. Repeating stock
Astropy with the local inputs preserved all 2,798 boundary arrays,
variability flags, candidates and peak dates. Of the observed leads,
33 scores changed, by at most 2.14 × 10⁻¹⁵ in relative terms. For
the two injection levels 0 and 43 scores changed, respectively.
Consequently a CSV produced on another processor can differ even
when both runs use stock Astropy. The [diagnostic](photometry.py)
compares the stored and locally prepared inputs on your machine.

[Measurement source]({GITHUB}/tree/{verify.REVISION}) ·
[Workflow]({GITHUB}/actions/runs/{verify.RUN}) ·
[Data credit](METHOD.md#data-credit) · [Reproduce](README.md)
"""


def opportunity(details):
    rows = []
    for name, label in coverage.LABELS.items():
        values = details["retention"][name]
        h, c = values["host"], values["field"]
        rows.append(
            f"| {label} | {h['exposures']:,} | {h['sources']} "
            f"| {c['exposures']:,} | {c['sources']} |"
        )
    e = details["errors"]
    comparisons = []
    for s in details["subsets"]:
        label = f"≥ {s['minimum']}" if s["minimum"] else "Any"
        comparisons.append(
            f"| {label} | {s['pairs']} | {share(s['host'], s['pairs'])} "
            f"| {share(s['field'], s['pairs'])} "
            f"| {s['both']} | {s['host_only']} | {s['field_only']} | {s['neither']} |"
        )
    subset = details["subsets"][0]
    v = details["visits"]
    alt = f"Two visits or more for {v['host']['2']} hosts and {v['field']['2']} nearby sources."
    return f"""## How many sources had enough data?

We added this [secondary comparison](COVERAGE.md) after inspecting
the exposure and visit counts, before fitting the comparison sources.
All pairs entered the primary count. Among sources with enough
visits to fit, the fractions flagged were **{share(subset["host"], v["host"]["2"])}**
for published hosts and **{share(subset["field"], v["field"]["2"])}** for
nearby sources. These two denominators include different sets of objects.

<picture>
  <source media="(max-width: 640px)" srcset="coverage-mobile.svg">
  <img src="coverage.svg" alt="{alt}">
</picture>

Each row below counts exposures and unique sources remaining after
that step and every previous step. A source can retain many acceptable
exposures without three in the same visit.

| Through this step | Host exposures | Hosts | Nearby exposures | Nearby sources |
|---|---:|---:|---:|---:|
{chr(10).join(rows)}

Among NEOWISE exposures with finite W2 uncertainty after the
nearest-row rule, median W2 errors were **{e["host"]["median"]:.3f} mag**
for hosts ({e["host"]["n"]:,} exposures) and **{e["field"]["median"]:.3f} mag**
for nearby sources ({e["field"]["n"]:,} exposures). The upper limit for
an individual exposure was 0.2 mag. The medians weight each exposure
equally. A well-sampled source contributes more measurements.

### What if both members have enough visits?

Each row uses the same visit minimum for both sources. The four
rightmost columns partition that row. The rows are nested.

| Visits each | Pairs | Hosts flagged | Nearby flagged | Both | Host only | Nearby only | Neither |
|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(comparisons)}

A coverage restriction changes which objects enter the comparison.
It cannot supply the missing observations or explain why the
measurement errors differ. The paired search still uses the same
quality cuts and fits in every row.
"""


def render(data, meta):
    sections = [
        observed(data["stats"]),
        opportunity(data["coverage"]),
        injections(data["stats"]),
        selection(meta, data["inputs"]),
        timing(data),
        parity(data),
    ]
    return "\n".join(sections)

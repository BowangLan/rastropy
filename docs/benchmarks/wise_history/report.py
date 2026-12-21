"""Render the paired solver comparison and the separate choice of alert policy."""

from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.wise_history import study, verify

LEVELS = {
    "flux25": "+25% flux",
    "flux50": "+50% flux",
    "flux100": "+100% flux",
    "error4": "+4 × median error",
    "error8": "+8 × median error",
    "W1_only": "+50% in W1 only",
    "W2_only": "+50% in W2 only",
}
STAGES = {
    "total": "Full replay",
    "fit": "Check and fit",
    "review": "Classify",
    "write": "Write CSV",
}
CLOCKS = {"cpu": "CPU", "wall": "Elapsed"}


def span(x, places=2):
    mid, low, high = x
    return f"{mid:.{places}f} ({low:.{places}f} to {high:.{places}f})"


def measured(timing):
    c = timing["comparisons"]
    lines = [
        "| Clock | Stage | Call | Astropy s | Rastropy s | Paired ratio | Seconds saved |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for clock, unit in CLOCKS.items():
        for stage, title in STAGES.items():
            for arm, label in (("direct", "Import"), ("scope", "Scope")):
                entry = c[arm][stage][clock]
                m = entry["median"]
                ratio = span(entry["ratio"]) if entry["decision"] != "Withheld" else "Withheld"
                lines.append(
                    f"| {unit} | {title} | {label} | {m['astropy']:.4f} | {m[arm]:.4f} | "
                    f"{ratio} | {span(entry['saving'], 4)} |"
                )
    return "\n".join(lines)


def observed(info):
    rows = [
        "| Population | Count | All earlier | Blocks | Change with 95% interval |",
        "|---|---|---:|---:|---:|",
    ]
    metrics = {
        "alerts": "Flagged visits",
        "sources": "Flagged sources",
        "repeats": "Repeat alerts",
        "first": "First near date",
        "any": "Any near date",
        "earlier": "Near but earlier alert",
    }
    for group, name in (("host", "Flares"), ("field", "Field")):
        for key, title in metrics.items():
            item = info[group][key]
            rows.append(
                f"| {name} | {title} | {item['plain']} | {item['blocks']} | "
                f"{span(item['change'])} |"
            )
    return "\n".join(rows)


def pairs(info):
    rows = [
        "| Sample | Decision | Both | Blocks only | All earlier only | Neither |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for group, name in (("host", "Flares"), ("field", "Field")):
        g = info[group]
        for title, counts in (
            ("Visit alert", g["decisions"]),
            ("First near date", g["first"]["transitions"]),
            ("Any near date", g["any"]["transitions"]),
            ("Ever flagged", g["sources"]["transitions"]),
        ):
            rows.append(
                f"| {name} | {title} | {counts['retained']} | {counts['gained']} | "
                f"{counts['lost']} | {counts['neither']} |"
            )
    return "\n".join(rows)


def comparison(pulses):
    rows = [
        "| Days | Added signal | Eligible % | All earlier % | Blocks % | Difference in points |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for p in pulses:
        vals = p["all"]
        rows.append(
            f"| {p['days']} | {LEVELS[p['level']]} | {vals['eligible'][0]:.3f} | "
            f"{vals['plain'][0]:.3f} | {vals['blocks'][0]:.3f} | "
            f"{span(vals['change'], 3)} |"
        )
    return "\n".join(rows)


def render(science, timing):
    assert tuple(LEVELS) == search.LEVELS
    raw = timing["checks"]["astropy"]["result"]
    m = timing["head"]
    cpu = m["host"]["model"]
    high = " · ".join(f"{k} {timing['rss'][k]['peak']:.1f}" for k in study.ARMS)
    obs = science["observed"]
    p = science["primary"]
    allp, eligible = p["all"], p["observed"]
    letters = (
        ("no_visit", "No visit"),
        ("short", "Too little history"),
        ("neither", "Eligible but no new alert"),
        ("retained", "Both"),
        ("gained", "Only Blocks"),
        ("lost", "Only all earlier visits"),
    )
    parts = "\n".join(f"| {label} | {span(allp[key], 4)} |" for key, label in letters)
    return f"""# Which WISE visits changed the answer?

We replayed **{raw["updates"]:,} decisions** in time order within
each source. [Two baseline choices](METHOD.md) used identical
two-band measurements and uncertainty estimates. One models all
earlier visits as a single state. The other uses Bayesian Blocks
to choose a low-flux baseline. Neither uses the current flux to
set its own threshold.

## Did the code change any decisions?

The [hosted job](https://github.com/BowangLan/rastropy/actions/runs/{verify.RUN})
ran on one logical CPU of an {cpu}. Astropy, a Rastropy import and an
unchanged Astropy call inside a Rastropy scope matched on all
**{raw["boundaries"]:,} boundaries** from {2 * raw["updates"]:,} fits.
All three produced the same means, scatters, propagated errors, masks,
individual band decisions and joint alerts. The two diagnostic runs
reported Rust for every fit. We traced the untimed calls and checked
the hashes on all timed passes.

[Archive](record.json) · [Original Astropy boundaries](evidence/edges.json.xz)
· [Bayesian Blocks decisions](evidence/astropy.csv)
· [Single baseline decisions](evidence/plain.csv) · [Run journal](evidence/journal.jsonl)

The two implementations also agreed on this dataset in a separate
local check. Agreement on these visits is empirical. The
[calendar argument](METHOD.md#why-simulated-starts-need-no-extra-fits)
only justifies reusing the history up to the first affected visit.
See the [solver assumptions](../variability/PROOF.md) and
[adversarial calendar tests](../../../tests/test_wise_history_calendar.py).
This exercise does not establish equivalence for arbitrary input arrays.

## What took time?

Each row compares Astropy and Rastropy performing the same work, from
prepared visits through a closed CSV. The single baseline bypasses the
solver and is excluded. Stage rows show the separate costs. The trial
includes input checks and scope entry and exit. No row includes imports,
photometry, simulated pulses, the independent audit or report generation.

{measured(timing)}

The [timing plan](TIMING.md) used 12 scored rounds. Time columns are
separate medians. Ratios and savings use paired rounds with whole-round
resampling. Ranges are 95% percentile intervals. A withheld ratio means
at least one set of repeat controls fell outside the 5% tolerance.
[Timings](timings.csv) include the six excluded warm-ups and
72 scored runs. [Stage estimates](costs.json) retain both sets of
repeat medians and control intervals. The machine was shared.

Peak resident memory across scored executions in MiB, including setup,
was {high}.

## First alerts versus repeated alerts

Every row except flagged visits and repeats counts **sources** out of
582 per population. A match is within 90 days, inclusive, of the
catalog date. Each field uses the paired host's date. First means the
earliest alert anywhere in that source's archived history. A source can
have a matching alert later and miss on the first. An earlier alert
might itself be astrophysical. These are selected hosts with related
photometry. Agreement with the catalog is a consistency check.

{observed(obs)}

The contrasts resample whole source positions with replacement. The
paired counts make it possible to see changes in both directions.
The visit rows have 5,583 and 3,406 decisions respectively. All other
rows retain all 582 positions per population, including short and
empty records. See [all sources](sources.csv).

{pairs(obs)}

For **J120355.27+581945.3** the single baseline first triggered at
MJD 58808.66, near the reference MJD 58808.05. Bayesian Blocks had
already triggered at MJD 56984.63. It still flagged the matching visit.
This explains the one lost first-date match. No joint alerts on
unaltered visits were lost in this sample. That nesting is empirical.

## Can the first observation catch a flare?

The primary simulation adds 50% of each band's median flux on 582
field sources for 90 days. A hit requires a new two-band alert at
the **first affected visit**. We retain all possible start dates in
the denominator and report the conditional rates separately.

| Outcome | Share of all starts in % with 95% interval |
|---|---:|
{parts}

Of all starts, **{allp["eligible"][0]:.3f}%** had an affected visit
with at least two earlier observations. The single baseline recovered
{span(allp["plain"], 3)} percent of all starts. Blocks recovered
{span(allp["blocks"], 3)} percent. The paired change was
**{span(allp["change"], 4)} percentage points**. Conditional on eligible
starts, recovery went from {eligible["plain"][0]:.3f}% to
{eligible["blocks"][0]:.3f}%, a change of {span(eligible["change"], 3)}
percentage points.

{p["different"][1]} field sources gained some start time and
{p["different"][0]} lost some. The loss was on **J182419.03+430949.5**.
The unmodified visit had already triggered a Blocks alert. At that
visit adding flux could therefore earn credit only for the single
baseline. A different visit of this same source gained credit with
Blocks. [Per-visit weights](first_visits.csv) keep every field visit,
including dates with no eligible start. An existing alert gets no
credit, even if the source is still brighter after injection.

## All durations and amplitudes

{comparison(science["recovery"])}

The [full grid](settings.csv) stores integer units of 2⁻³⁷ day,
percent recovery for all and eligible starts, paired differences in
percentage points and percentile intervals. A one-band control can
trigger if the other band already exceeded its cutoff. These simulations
hold errors fixed and assume a rectangular pulse. They do not establish
a survey discovery rate or a false-positive rate.

Each interval in the science comparison uses the same 10,000 draws
of the 582 source positions. They describe this source mix, with no
adjustment for making multiple comparisons. Only 90 days at +50% in
both bands was the primary contrast. The analysis is conditional on
prepared visits, the selected pairs and the published dates.
"""

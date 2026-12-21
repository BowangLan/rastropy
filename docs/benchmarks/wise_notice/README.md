# How many alerts would an observer need to review?

A WISE flare can stay bright over several visits. With the same
Bayesian Blocks fits, sending an alert at the start of a bright run
and again after a significant rise cut **1,180 reports to 351**.
It also reduced the number of hosts with a report within 90 days of
their catalog date **from 203 to 140**. This rule trades 63 date
matches for 829 fewer reviews on these 582 hosts.

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="WISE review count and matched hosts. Every flag gives 1,180 and 203. Start and rise gives 351 and 140. Episode starts give 248 and 83. First per source gives 236 and 82.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_notice/compare.html)
and open it locally. Choose a reporting rule and a source. A cross
marks a visit the detector flagged but the observer never saw.

[All counts and 49 simulations](REPORT.md) · [Plan](METHOD.md) ·
[Detections by source](sources.csv) · [Individual observations](visits.csv) ·
[Data and credit](../infrared_controls/METHOD.md#data-credit)

## What happened to a missed flare?

Take **J083032.52+331842.0**. It triggered 16 consecutive flags.
Visit four was already bright in both bands, 194 days before the
catalog date. Visit five landed on that date. Its W2 flux rose by
8.79 times the combined error, but W1 rose by only 2.64 times.
The rule requires both increases to exceed five times the error.
The fifth visit produced no new report. This source starts the
interactive chart.

A gap of 194 days illustrates why a run of consecutive flags can
hide changes. The telescope did not observe the source continuously.
An unflagged visit resets our reporting rule. Time alone never does.

* Sending only the first report per episode retained 83 catalog
  matches. Allowing rises restored **57** of the other matches for
  103 additional reports.
* Compared with every flag, the paired 95% intervals for start and
  rise were **711–954 fewer reviews** and **49–78 fewer matches**.
  The [resampling](METHOD.md#verification-and-uncertainty) preserves
  all visits for each source. It describes this selected sample.
* All four policies reported the same 236 hosts at least once. They
  differed in **when** the observer received subsequent reports.
  The catalog uses related photometry. Matching a date does not
  establish a new discovery.

## What if a new flare arrives?

We added rectangular increases at every possible start time in
the archived survey window for **582 neighboring field sources**.
The main example adds 50% in both bands for 90 days. Start and rise
kept every new first-visit detection from Bayesian Blocks in this
scenario. Both rules reached **8.952% of possible starts**, or
**80.268%** where a visit saw the pulse and had enough history.

Only one field source had a previous flag that could suppress a later
report. All losses with start and rise came from that one source,
114089197. They occurred at two amplitudes (+25% and eight times the
median error), across seven durations each. The largest drop was
0.00768 percentage points. These results say little about fields
with frequent recurrent activity.

Choose **Show the missed simulated rise** in the chart to inspect
visit six of J182419.03+430949.5. A 25% increase creates a new
flag there. It does not trigger a second report after the previous
flag. Try 50% at the same visit to see the change. The
[simulated decisions](injected.csv) and [calendar totals](settings.csv)
cover all seven amplitudes.

## Compare Astropy and Rastropy

The earlier [replay of every decision](../wise_history/README.md)
took 13.96 CPU seconds with Astropy and 0.984 seconds with a direct
Rastropy import. Both found the same 81,398 boundaries in 17,978 fits
and gave the same 8,989 visit decisions. The additional reporting rule
sits after those decisions. Those timings exclude it. The number of
reviews measures potential human workload.

From a [checkout with the time-series extra](../../../README.md#install-with-uv),
write the four policy decisions for each visit and compare the CSVs.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python -m examples.wise_alerts "$out/astropy.csv"
uv run --locked --no-sync python -m examples.wise_alerts --rust "$out/rastropy.csv"
cmp "$out/astropy.csv" "$out/rastropy.csv"
```

The example uses the same prepared visits for both imports. Output
rows include neighboring sources, bringing the total to 1,181 flags.
The chart labels visits from one. Files use zero-based visit indices.
The fluxes and errors follow the [relative flux definition](../infrared_survey/METHOD.md).

To check the [streaming rule](../../../examples/wise_alerts.py)
against an independent grouping of consecutive flags, use a full
checkout. The first command regenerates all fitted histories with
stock Astropy, the direct import and the Rastropy scope. The second
verifies all charts and tables using the archived fits.

```sh
uv run --locked --no-sync python -m docs.benchmarks.wise_notice.review --git
uv run --locked --no-sync python -m docs.benchmarks.wise_notice.report --git --check
```

These are empirical checks of the recorded visits. The
[conditional argument](METHOD.md#what-about-a-newly-arriving-signal)
allows exact calendar integration at the first affected visit. The
[tests](../../../tests/test_wise_alerts.py) exercise machine-precision
cutoffs, missing visits, resets and all 16,384 sequences of seven
visits in a four-state model. The results depend on the archived
visit grouping, strict thresholds and the chosen pulse shapes.

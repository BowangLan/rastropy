# What could WISE have flagged using only past visits?

Replaying the same **8,989 decisions** took **13.96 CPU seconds with
Astropy** and **0.984 seconds with Rastropy**. Changing one import
made the full replay **14.32× faster** (95% paired interval
14.05–14.46×). Both wrote identical CSV files. Keeping the Astropy
import inside a Rastropy scope took 1.003 seconds, a 13.99× speedup.

<picture>
  <source media="(max-width: 640px)" srcset="timing-mobile.svg">
  <img src="timing.svg" alt="Total CPU seconds for Astropy, Rastropy import and Rastropy scope were 13.958, 0.984 and 1.003. The input checks and Bayesian Blocks fits alone took 13.171, 0.188 and 0.213 seconds.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_history/compare.html)
and open it locally to switch clocks, select a stage, or explore the
49 simulated flares. [All timings, outcomes and intervals](REPORT.md)
· [Decision files](evidence) · [Sources](sources.csv) · [Grid](settings.csv)

## What changed in the code?

```diff
-from astropy.stats import bayesian_blocks
+from rastropy.stats import bayesian_blocks
```

For each source we fit every history ending just before a new visit.
Once two earlier visits exist, we use Bayesian Blocks in each band
to identify the faint state. Both bands must brighten at the current
visit for an alert. The same 17,978 fits returned identical boundaries
with the same inputs in all three implementations. The replay starts
from prepared visits and ends with a closed CSV. The original exposures
are outside this measurement.

Fitting and checking the observations became **69.93× faster** with
the direct import. Classifying the visits still cost 0.778 seconds.
See the [time for each step](REPORT.md#what-took-time) before estimating
a gain in a pipeline that also handles exposure data.

The [next experiment](../wise_prefixes/README.md) measured both
review programs on the same machine. With batched review, switching
the fitting import reduced the full replay from 9.113 to 0.364 CPU
seconds. All 8,989 decisions stayed the same.

## Does the baseline matter?

A simpler detector can compare the current flux with the entire past
as a single group. Changing this choice changes the scientific result.
We kept it separate from the implementation comparison.

<picture>
  <source media="(max-width: 640px)" srcset="alerts-mobile.svg">
  <img src="alerts.svg" alt="Out of 582 catalog hosts, first alerts near the flare rose from 77 to 82 with Bayesian Blocks. Any match rose from 100 to 203. The number of hosts with alerts rose from 216 to 236 and flagged visits from 258 to 1,180.">
</picture>

* **One review per source** gave five more first alerts near a catalog
  flare. Six sources gained a match and one had an earlier trigger.
  The paired 95% interval for the difference spans zero to ten hosts.
* **Review every visit** gave 103 additional date matches, at the
  cost of 922 additional host alerts. Of these, 902 were additional
  repeats. One field source also triggered. Its nature is unknown.

The host catalog comes from related observations. A match means
within 90 days of its date. This is a replay conditional on the
[prepared visits](../infrared_controls/METHOD.md), including gaps and
empty histories. It cannot establish what a live survey would discover.

The [follow-up comparison](../wise_notice/README.md) tested two ways
to reduce the review queue. Sending reports at the start of a run
of flags and after significant rises retained 140 of 203 date matches
for 351 reports.

## What about flares between visits?

On 582 neighboring field sources we simulated a 90-day increase of
50% in both infrared bands. For **87.11% of possible start dates**
no visit fell in the pulse. For another 1.74% the first affected
visit lacked two earlier measurements.

| First affected visit | Entire history as one group | Bayesian Blocks | Change in percentage points |
|---|---:|---:|---:|
| All possible starts | 8.929% | 8.952% | +0.0233 |
| Enough earlier visits | 80.059% | 80.268% | +0.2085 |

The gain over all starts was small even though fitting was much faster.
The [exact start-date calculation](METHOD.md#why-simulated-starts-need-no-extra-fits)
explains how earlier histories can be reused. [All field visits](first_visits.csv)
show where the credit changes. Dates, errors, flare shapes and the
baseline rule limit the scope of this comparison.

## Run the example

From a source checkout with the [uv environment](../../../README.md#install-with-uv)
and the `timeseries` extra, use a new output directory.

```sh
d=$(mktemp -d)
uv run --locked --no-sync python -m examples.wise_history --paired "$d/astropy.csv"
uv run --locked --no-sync python -m examples.wise_history --paired --rust "$d/rastropy.csv"
cmp "$d/astropy.csv" "$d/rastropy.csv"
uv run --locked --no-sync python -m examples.wise_history --paired --single-block "$d/plain.csv"
```

The [example](../../../examples/wise_history.py) accepts a local
`--exposures` file in the [infrared example format](../../../examples/infrared_search.py).
Only the completed visit measurements enter the decision rule.
For the earlier analysis that also uses **future** measurements,
see the [retrospective study](../infrared_alerts/README.md).

## Reproduce the publication

Read the [science plan](METHOD.md) and the [timing plan](TIMING.md).
The [82 workers](evidence/journal.jsonl) used the
[previous Linux preview](../../releases/preview-20261221-c4cadf2/builds.json)
with CPython 3.12.16, NumPy 2.5.5 and Astropy 7.2.4. Check all
observed histories, thresholds, outputs, paired resamples and plots
without rerunning a timed fit. The `--git` option requires the
[measured commit](https://github.com/BowangLan/rastropy/tree/b28eed9b64dc3e6362753b3039da5255dca62ac2)
in your local history.

```sh
uv run --locked --no-sync python -m docs.benchmarks.wise_history.charts --check --git
uv run --locked --no-sync python -m pytest -q tests/test_wise_history*.py
```

For a separate measurement use a clean Linux x86-64 checkout and
a new directory. This downloads the pinned wheel. Keep the original
publication and the new journal separate.

```sh
d=$(mktemp -d)
bash docs/benchmarks/wise_history/measure.sh "$d/test" practice
bash docs/benchmarks/wise_history/measure.sh "$d/full"
```

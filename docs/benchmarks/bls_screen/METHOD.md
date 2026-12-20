# Does an early rejection test buy more complete eclipse searches?

We will rerun [the published-position experiment](../keller_sample/METHOD.md)
on the same 33 binaries and 428,950,215 periods per pass. The new filter
was developed after studying these curves, including short subsets of
their grids. This is a matched performance regression study. It cannot
independently validate a detector or measure the prevalence of eclipses.
The [frequency experiment](../bls_precision/README.md) shows why we must
retain the original trial periods.

## Fixed data, solution and controls

Use the original archived [epochs](../keller_sample/epochs.csv),
[application](../../../examples/keller_population.py),
[worker](../keller_sample/worker.py), period grids, durations, selection
rules, clocks, table order and allocation to five runners. Both the short
and long bands run on every star, even on failures of the variability
cut. Score the strongest joint peak with the original strict first-index
tie rule. Check the same position and period labels only after search.
Use Burdge periods for A4 and Keller for the other two groups. Report
Keller-only results separately. In this sample just five direct matches
were found with the primary references and the original full search.
The expected result is already known. The quantity at issue is cost.

Compare stock Astropy 7.2.4, the [preview source](https://github.com/BowangLan/rastropy/commit/282d7c7ab518daa4b544e36a3b1893454c7a4a98)
and the source at the measurement commit. Build each Rust wheel separately
using the same release flags, lockfiles, interpreter and compiler. Do
not import Rastropy in stock processes. Use one logical CPU and one
worker for every visit. Check the AVX2 and FMA flags, binaries, package
source difference, reference stack, Python version and thread environment.
This comparison measures the public scope including any internal choices
between dense and sparse kernels. No time is attributed to the filter
alone. The scope must report one accepted call per band and restore
all patched bindings. A delegated band invalidates the comparison.

Make two independent visits in fresh processes per implementation per
star. The second visit is a repeat control and can precede the first.
Use [the fixed schedule](study.py) seeded with 3912026, a six-row
Williams square on each runner and the first three rows of another
square for the three remaining targets. Do not drop slow stars, select
the faster repeat or replace a failed control. Fail closed on a new
warning, input mutation, state error or mismatch with **any** of the
original scientific fingerprints, layouts, decisions, winners or tied
masks. Keep partial journals. Require a complete set for aggregate
estimates. The smoke check rescales the first star's baseline to six
days. It is ineligible for any scientific or timing result.

## Timing rule and fixed budgets

Primary statistic for each of stock/current and preview/current is
the ratio of summed process CPU times for a complete pass. Include
reading the local CSV, initial cuts, both period arrays, model creation,
scope entry and exit, both full periodograms, peak choice, mask and
candidate extraction. Exclude Python startup, imports, input snapshots,
hashing, scoring against published labels and downloading data. Report
wall time, medians of per-star ratios and peak process RSS separately.
Use the [original estimator](../keller_sample/analysis.py), resampling
whole paired targets within runner, with the same 10,000 draws, seed
3832026 and linear percentile endpoints for all clocks and arms.
These intervals measure target mix sensitivity on the five hosts.
They do not cover changes in machine, population or observing season.

Qualify each ratio independently. Both corresponding primary/repeat
95% intervals must be within 0.95–1.05. Otherwise withhold the speed
claim. With stable controls call the method faster when the point
estimate exceeds 1.05 and its lower endpoint exceeds 1. Use the
analogous slower rule below 0.95 with the upper endpoint below 1.
Other estimates are inconclusive. Retain all repeats in the report.

Replay the same fixed random star order as the original study. At
5, 10, 15, 20, 30, 60, 120 and 240 CPU minutes, stop at the first
target whose **two** searches cannot finish in the remaining budget.
Report stars finished and direct matches under the one-frequency-step
criterion, with counts under both choices of reference. Evaluate the
independent repeats too. This is an accounting exercise. Actual queue
times, candidate review, labeling costs and population yield are open.

See [the proof and checks](PROOF.md) for what the numerical argument
establishes. To run one partition from the measurement revision, use
a clean checkout with the preview revision available locally, uv,
Rust and an output directory that does not yet exist.

```sh
bash docs/benchmarks/bls_screen/measure.sh /tmp/bls-practice smoke
bash docs/benchmarks/bls_screen/measure.sh /tmp/bls-part0 0
```

Repeat the second command with separate directories and shard IDs
1 to 4 to cover all stars. Allow several hours and at least 3 GiB of
available RAM per concurrent shard. Each runner builds both wheels.

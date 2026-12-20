# Can the time spent on seven candidates cover all 64?

Measure this question directly on the original detections of the
[Gaia DR2 sample](../eclipse_selection/RUN.md). The 64 stars were drawn
before any brightness or period tests. The 23,462 epochs already have
the [photometric and observing date cuts](../eclipse_selection/METHOD.md).
There are no injections or later data in this experiment. The
[recovery study](../eclipse_selection/ANALYSIS.md) tests the effect
of removing the variability cuts. Keep these timings separate.

This plan was written after observing the initial cut counts, some
individual search outputs, the behavior of the fallback on source
19 and the earlier [33 confirmed binaries](../keller_sample/README.md).
The measurements below use independent processes and new runs. We
know neither the true binary labels nor the false-positive rate in
the 64-source sample.

## What to run

Use the [same script](../../../examples/ztf_eclipses.py) to produce
a candidate CSV in all four cases. Use one logical CPU and one worker.
Each run reads an ordered eight-star file, checks the measurements,
aligns filter medians to r and evaluates all three variability cuts.
For the screened strategy require those cuts for admission. The full
strategy keeps all 64. With each strategy call Astropy 7.2.4 directly
or enable Rastropy around the same public power and mask calls.

| Selection | Stars processed | Stars searched | Periods per implementation per pass |
|---|---:|---:|---:|
| Three variability cuts | 64 | 7 | 81,684,671 |
| No variability cuts | 64 | 64 | 790,775,640 |

Use both grids at the [published spacing](../eclipse_grid/METHOD.md)
and all durations. Retain the first maximum, count ties, save the
winning exposure IDs and apply the same post-search cuts in both
strategies. Retain skips and rejections. A lead is a candidate to
inspect. Preselection also controls the amount of follow-up work.

## Paired measurement

- Split the sample into eight groups of eight. Take the seven indices
  passing the initial gates, then the remaining indices, in their
  respective original orders. Allocate round-robin across runners,
  then sort each batch by source index. This spreads screened work
  across seven runners. The eighth must read, check and write all
  eight stars even when none passes.
- Run each implementation and strategy twice per batch. Take rows
  of the [eight-arm Williams square](study.py) using seed 3922026,
  one row per runner. Each arm occupies every position once, with
  each ordered neighboring pair occurring once. Each visit starts
  in a fresh process, with fresh outputs, identical input and one
  release wheel per runner. Stock Astropy never imports Rastropy.
  Record every visit. Keep a partial journal on failure and reject
  incomplete runs, warnings, host changes and disagreements.
- Start after imports and before opening a local uncompressed CSV.
  Stop after the output CSV is closed. Include data preparation,
  screening, model and grid creation, scope entry and exit, search,
  first mask, multiplicity, no-fit counting, exposure IDs and writing.
  Exclude acquisition, initialization, splitting the sample into
  batches and later vetting. The file cache is uncontrolled.
- The [audit hooks](worker.py) pause the work clock only during extra
  verification. Retain the inclusive interval and verification time
  for each visit on both wall and process CPU clocks. Report
  work = inclusive time − verification time. Hooks can affect cache
  state and allocations. Peak process RSS includes verification,
  startup and imports. These measurements are for the checked script
  on this computer sample. They do not predict time on another CPU.

## Claims and checks

Compare **the same strategy** across implementations using the sum of
the eight primary CPU times and separately the sum of elapsed times.
Divide Astropy by Rastropy. Present all repeat totals too. The
decision of interest across strategies is the signed time remaining
after charging the 64-star Rastropy search against the seven-star
Astropy budget. Show the repeat independently. Never describe the
cross-strategy comparison as a speedup. Count extra leads and show
how much memory the largest visit required.

Resample the eight matched runner batches jointly with replacement,
10,000 rows of eight integer indices using NumPy `default_rng(3922026)`.
Report linear 2.5 and 97.5 percentiles. A timing claim requires both
primary-to-repeat ratio intervals to stay within [0.95, 1.05].
Otherwise withhold it. For equal work, apply the
[paired decision rule](../record_checks.py). For the budget contrast,
call the complete search affordable on this sample only if the lower
endpoint for the saving is positive and the repeat also fits. Require
the analogous negative evidence to conclude it exceeds the budget.
Otherwise report an inconclusive comparison. These intervals reflect
variation among these batches. They cannot estimate survey yield or
wall time on a cluster.

Check both directions of the comparison. The script must produce
byte-identical CSVs for the same strategy, and the two strategies
must return identical fits on shared stars. Before accepting each
result check model and argument state, layouts, independence, all
periods and defined fit fields, winning masks, all maximum indices
and all no-fit indices by SHA-256. Verify route and restoration. Use
the [same rules for undefined values](../eclipse_selection/completion/README.md)
as the supplementary search. Charge delegation in full. These are
empirical checks. See the [dense filter argument](../bls_screen/PROOF.md)
for the assumptions behind skipping windows.

## Reproduction

Use a clean checkout of the measurement commit with uv and Rust.
Set `out` to a new temporary parent. A short artificial rehearsal
checks the schedule and output without measuring the survey.

```sh
out=$(mktemp -d)
bash docs/benchmarks/eclipse_budget/measure.sh "$out/rehearsal" smoke
bash docs/benchmarks/eclipse_budget/measure.sh "$out/batch0" 0
```

Repeat with batch numbers 1 through 7 in new directories to run the
complete comparison. Each batch can take hours. The
[original data credits](../eclipse_selection/METHOD.md#data-credit)
apply to this sample.

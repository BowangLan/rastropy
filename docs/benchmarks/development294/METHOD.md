# FITS table measurements

This work made use of data from the H.E.S.S. DL3 public test
data release 1 (HESS DL3 DR1, H.E.S.S. collaboration, 2018).
Use the [original archive](https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/)
under its published terms. The [loader](archive.py) retains its README.
The archive is used only for software tests. The analysis makes no
claims about the sources.

## Inputs and operations fixed before timing

The three overlapping sizes are separate experiments on the same
workloads. Both use one pinned logical CPU, warm filesystem caches,
the uv lock and a release extension. Every operation includes FITS
opening and closing, entry and exit of any enabled scopes, analysis
and ECSV output to a new path. Writes close without fsync. Exclude
builds, imports, downloads, untimed audits, output checks and cleanup.
The RSS high-water mark includes all earlier work in the process.

* [H.E.S.S. quality checks](../../../examples/hess_table_audit.py)
  take the four Crab observations 23523, 23526, 23559 and 23592
  first, then fill out 32 and 105 observations in filename order.
  Open the original gzip files. Apply good time intervals and finite
  coordinate and energy checks. Count nonfinite response cells and
  report grid shapes and units. Write one summary row per observation.
  A and B use stock Astropy. C enables only `accelerate_fits_columns()`.
  D enables `accelerate_fits()`, including the header scanner.
* [Kepler-69](../../../examples/kepler_blocks.py) uses the
  [same data and analysis](../development293/METHOD.md) on 2, 5 and 17
  quarters. A and B use stock Astropy. C adds the previously published
  `accelerate_bayesian_blocks()` for segmentation. D also enables the
  new column scope during reading. C/D estimates the incremental effect
  of column processing. A/D measures the combined result. A separately
  recorded clock covers reading, selecting and normalizing measurements
  before segmentation. The fit and export are excluded from that clock.

[Qualification](qualify.py) uses fresh file opens under stock, columns
only and combined FITS scopes before timing. Compare delayed loading,
header card states, column definitions, listener relationships, array
types, layout, complete field bytes and conversion cache keys. Require
Rust dispatch for every binary table. Timed operations compare the
observed arrays or summaries and the full ECSV byte hash. Check warnings
and restored class bindings each time. No samples may be dropped.

## Analysis

For both workloads discard one audited warmup per arm. Use 12 paired
rounds, repeating ABDC, BCAD, CDBA and DACB three times. Each arm appears
equally often in each position. In every four rounds each ordered pair
appears once in consecutive positions within a round.

Measure wall and process CPU nanoseconds. Primary results use wall time.
Report per-arm medians, medians of paired ratios and 95% percentile
intervals from 10,000 resamples of whole rounds, using NumPy default_rng
seed 2942026. For a speed claim require the A/B interval wholly within
0.95–1.05 on the same clock, a median speedup above 1.05 and a lower
endpoint above 1. Require a lower endpoint of at least 100 for a 100×
claim. Use a median below 0.95 and upper endpoint below 1 for slowdown.
The intervals assume exchangeable rounds. They cannot account for all
host or data variation. Other than a single warmup check, the smoke
size contributes no results.

These operations cover parts of the Lightkurve and Gammapy workloads.
Neither replaces the original project analysis or changes its weight.

# Measuring clipping and combination of observed exposures

Use the first six [Palomar LFC bias exposures](https://doi.org/10.5281/zenodo.3254683)
by Tollerud and Craig, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Open all six with ADU units. Select the upper-left 256 × 256 and
1,024 × 1,024 regions, and all 4,128 × 2,080 detector positions including
overscan. These overlapping inputs contain 393,216, 6,291,456 and
51,517,440 measurements. Do not synthesize or repeat input rows.

## Clocks and calls

* **Files to master bias.** Start the clock before entering any scope.
  Open the images with `CCDData.read`, crop them, and combine with
  CCDProc's `combine(method="average", sigma_clip=True)` or
  `combine(method="median", sigma_clip=True)`, default
  masked reducers, two-sigma thresholds and `mem_limit=400000000`.
  Finish after scope teardown with the materialized master,
  uncertainty and mask. Also report the nested interval from the end
  of reading to the same end timestamp. Files may be page-cached.
  The additional `method="sum"` call checks correctness only.
* **Cube to statistics.** Start with the prepared float64 stack in
  memory. Calculate `sigma_clipped_stats` on axis zero in strips of
  at most 256 detector rows, one iteration of mean/std clipping with
  two-sigma bounds and population deviation. Retain every strip's
  mean, median and standard deviation until the clock stops. Include
  contiguous strip preparation and one scope entry and exit for the scoped role. Exclude FITS loading,
  stacking, comparison and hashing. The strip limit bounds temporary
  memory on the full detector and applies identically to every role.

These are three separate uses of a common input. The thresholds exercise
rejection with only six frames and do not prescribe a calibration method.
Keep the original Python calls unchanged except for the direct local
statistics function in the last column.

| Task | A | B | C | D |
|---|---|---|---|---|
| CCDProc | Original | Original repeat | Earlier alias in `accelerate_ccdproc` | Module lookup in `accelerate_ccdproc` |
| Astropy | Original | Original repeat | Original in `accelerate_sigma_clip` | `rastropy.stats.sigma_clipped_stats` |

The earlier alias invokes the original Python file and tile loop. The
scope accelerates the per-tile clipping and reduction. The module lookup
uses a single Rust call for all six images. This compares two paths
in one build. Neither role accelerates FITS decoding. The loaded interval
excludes entry and FITS input and includes teardown. The file interval
charges both entry and teardown. These are warm-cache experiments.

## Validation and timing

Use the pinned CCDProc environment with one logical CPU and one thread
per numeric pool. Disable online IERS refresh. Generate a separate stock
journal without importing Rastropy. Validate against [independent FITS
calculations](oracle.py) and compare all roles with that journal,
including inputs, output arrays, metadata and warnings. Require dispatch
counts in qualification and warmups. Timed draws do not collect dispatch
traces. Use a new output file for each attempt. Stop on any mismatch.
No automatic retry, trimming, outlier removal or sample replacement.
The twelve stock observations and twenty-four candidate observations
are for admission only. Their wall times are excluded regardless of
performance. The archival plan binds these records, the method,
environment, test results, wheel, source and verifier before measurement.

For each size and workflow use one warmup per role then eight balanced
rounds. Within each round use order A B D C, rotating all four role
indices by the round number modulo four. Each role appears twice
in each position. Every ordered pair occurs twice as within-round
neighbors. Record wall time, process CPU time and cumulative worker
peak RSS. Exclude imports, GC before each draw and verification after it.
There are 36 warmups and 288 timed calls across nine input/job pairs.
Run once the build, package suite and input checks have exited.
Do not add separate or nested clocks together.

Compute ratios of medians A/B, A/C, A/D and C/D. Use 10,000 bootstrap
resamples of complete four-role rounds, seed 243, for percentile 95%
intervals. Treat an improvement as directional only if its lower bound
exceeds one, the A/B control estimate lies in [0.95, 1.05] and the gain
exceeds 5% and twice the absolute control deviation. The strict 100×
criterion requires a lower bound of 100 and the entire control interval
inside [0.95, 1.05]. Keep failures in the report. No individual interval
establishes performance across machines or the full CCD calibration
recipe. The [workflow denominator](../../workflow-mix.md) is unchanged.

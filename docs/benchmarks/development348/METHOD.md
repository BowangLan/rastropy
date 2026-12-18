# Comparing direct Table.loc selection with stock Astropy

Run the [driver](measure.py) using the [pinned release build and four
Linux jobs](../../../.github/workflows/sdss-direct-loc.yml). Use one
logical CPU, a fresh interpreter per case, and rotate case order by job.
Keep all rounds. No timing exclusions or retries.

## Six cases

Use the [SDSS DR7 quasar catalog and photometry preparation](../development345/METHOD.md).
Request all targets by their observed names or by their zero-based
position in the source file. These integers are derived identifiers.
Each request follows redshift order and includes every band for that
quasar. The six cases overlap and give no estimate of user frequency.

| Quasars | Rows | Bands |
|---:|---:|---|
| 10,000 | 10,000 | g |
| 105,783 | 105,783 | g |
| 105,783 | 528,915 | u, g, r, i, z |

## Measurements and checks

Each visit reads a local FITS table, builds a fresh index on name or
row_id, selects with `table.loc[query]` and writes a new FITS file.
Primary endpoint is elapsed time from read through write. Time the
selection separately, including scope entry and exit. Also measure
the other stages and process CPU time. Archive cumulative process peak
RSS including checks. Startup, data preparation, explicit garbage
collection before each visit, validation and cleanup are outside the clocks.
The file system can cache data. No fsync is requested.

Use unmodified Astropy twice (Stock and Repeat). Both Rastropy settings
use the same release binary for batch lookup, index updates, packed
record gathering and FITS writing. List uses
`accelerate_index_lookup(direct=False)` and round-trips the row vector
through Python. Direct uses `accelerate_index_lookup()` to reuse it.
Both enable `accelerate_indexed_slicing()` during selection. The shared
Unicode conversion change is outside the incremental comparison.

Check restored methods, warnings, index state, non-aliasing, order
derived from source row number and band, query bytes and FITS hashes.
Record dispatch on one unscored audit round. Check counters and outputs
on every visit against Stock. Require the archived Astropy column,
position and file hashes from the [packed row study](../development347/README.md).
Validate the integer index independently using the ordered row numbers
and inverse selection permutation.

## Analysis

Use eight scored rounds in two randomized Williams blocks per host and
case. Each arm occurs in each position and immediately precedes every
other arm once per block. Seed Python random.Random with 348202612 plus
ten times the job slot plus the zero-based case number. Report median
milliseconds and the median of 32 within-round ratios. Resample whole
rounds within each fixed host using NumPy default_rng(348202612) and
shape (10000, 4, 8). Use central 95% percentile intervals. Withhold
speedups if the Stock / Repeat interval extends outside 0.95–1.05.
A gain needs a median above 1.05 and a lower bound above 1. A regression
needs a median below 0.95 and an upper bound below 1. Require a lower
bound above 100 to clear 100×. No new projects enter the ten-project
panel.

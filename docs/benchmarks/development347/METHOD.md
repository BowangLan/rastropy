# Measuring indexed row collection and the complete SDSS catalog job

Use the [SDSS DR7 inputs and oracle](../development345/METHOD.md), the
[locked uv and Rust build](../../../.github/workflows/sdss-record-gather.yml)
and [this driver](measure.py). Four Linux jobs each use one logical CPU.
Each catalog runs in a fresh interpreter. Rotate catalog order by job.
All times include the relevant context entry and exit. No timing
exclusions, retries, fsync or cold disk guarantee.

| Quasars | Rows | Measurements |
|---:|---:|---|
| 10,000 | 10,000 | g |
| 105,783 | 105,783 | g |
| 105,783 | 528,915 | u, g, r, i, z |

## Catalog retrieval

Each visit reads the FITS file, creates the index, finds all names in
redshift order, gathers the positions and writes another FITS file.
Use two unmodified Astropy visits (Stock and Repeat) and two settings
on the same Rust build.
Both use dense name lookup and the fixed FITS writer. The Columns
setting uses `accelerate_indexed_slicing(records=False)` for Astropy's
column-by-column gather with Rust list normalization and index relabeling.
The Records setting uses `accelerate_indexed_slicing()` to gather whole
records in Rust. Comparing Columns with Records isolates this change.

The primary measurement is elapsed time from read through write. Also
measure process CPU, each stage including the direct `table[positions]`
call and selection from lookup through gathering. Startup, catalog
preparation, explicit garbage
collection before each visit, audit, validation and cleanup are outside
the clocks. RSS is the process peak so far including validation.

Use one unscored audit round to require dispatch and restored bindings.
Keep all eight scored rounds in two randomized four-row Williams blocks.
Every setting appears once at each position and immediately precedes
every other setting once per block. Use random.Random with seed 347202612
plus ten times the job slot plus the zero-based catalog number. Require
the independent source-row oracle, list and scalar types, no warnings,
private result storage, index contents, column values and complete FITS
hashes as in the previous study. Compare every observation with the
previous archived Astropy results.

## Analysis

Report median milliseconds and the median of within-round ratios for each
clock. Resample whole rounds within each fixed host with replacement,
10,000 draws using NumPy default_rng(347202612), shape (10000, 4, rounds).
Use the central 95% percentile interval. If the Astropy / Repeat interval
extends outside 0.95–1.05, withhold speedups for that row. Otherwise a
gain requires a median above 1.05 and a lower bound above 1. A regression
requires a median below 0.95 and an upper bound below 1. Require a lower
bound above 100 to clear 100×. This experiment adds no votes to the ten
public projects and cannot establish workflow frequency.

# Measuring FITS output and the complete SDSS catalog job

Use the [SDSS DR7 inputs and oracle](../development345/METHOD.md), the
[locked uv and Rust build](../../../.github/workflows/sdss-fits-write.yml)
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
Use two unmodified Astropy visits (Stock and Repeat), the previous
settings (dense name lookup and indexed slicing) and those same settings
with `accelerate_fits_tables()` during output. All use one release build.
The two accelerated visits isolate the change to the writer.

The primary measurement is elapsed time from read through write. Also
measure process CPU, each stage including the write, and selection from
lookup through gathering. Gather is the within-visit difference between
selection and lookup. Startup, catalog preparation, explicit garbage
collection before each visit, audit, validation and cleanup are outside
the clocks. RSS is the process peak so far including validation.

Use one unscored audit round to require dispatch and restored bindings.
Keep all eight scored rounds in two randomized four-row Williams blocks.
Every setting appears once at each position and immediately precedes
every other setting once per block. Use random.Random with seed 346202612
plus ten times the job slot plus the zero-based catalog number. Require
the independent source-row oracle, list and scalar types, no warnings,
private result storage, index contents, column values and complete FITS
hashes as in the previous study. Compare every observation with the
previous archived Astropy results.

## Writer stress test

After the five-band case, repeat the selected rows eight times in memory.
This gives 4,231,320 rows, with the same schema and observation values.
This is a size test. The copies are not additional observations. Time
only `Table.write(path)` on this prepared table. Use Astropy twice and
the scoped writer once per round. After one audit round, run each of
the six permutations once in randomized order on each host. Use seed
346202712 plus the job slot. Check all column digests after every visit
and compare all output lengths and SHA-256 hashes, including across hosts.
Keep the stress result separate from end-to-end catalog times.

## Analysis

Report median milliseconds and the median of within-round ratios for each
clock. Resample whole rounds within each fixed host with replacement,
10,000 draws using NumPy default_rng(346202612), shape (10000, 4, rounds).
Use the central 95% percentile interval. If the Astropy / Repeat interval
extends outside 0.95–1.05, withhold speedups for that row. Otherwise a
gain requires a median above 1.05 and a lower bound above 1. A regression
requires a median below 0.95 and an upper bound below 1. Require a lower
bound above 100 to clear 100×. This experiment adds no votes to the ten
public projects and cannot establish workflow frequency.

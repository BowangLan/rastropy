# Stable sorting during SDSS quasar index construction

[Driver](measure.py) · [Four jobs](../../../.github/workflows/sdss-name-index.yml) · [Reference](../development349/README.md)

Use the hash-checked SDSS DR7 quasar catalog and the existing
[photometry preparation](../development335/measure.py). Retrieve every
quasar by name in redshift order and retain the order of each object's
bands. Input and output are FITS tables with 75-byte records. The
19-byte names start at offset 56.

| Rows | Input order | Contents |
|---:|---|---|
| 10,000 | Catalog | First 10,000 quasars, g band |
| 105,783 | Catalog | All quasars, g band |
| 528,915 | Catalog | All quasars, five bands |
| 105,783 | Redshift | The second case's output reused as input |

Expect the first three inputs to take the bounded Rust insertion
path and the fourth to exhaust the budget and delegate the sort.
Inputs overlap. The same objects recur across cases. No new project
votes or independent observations are inferred.

## Timing

The primary endpoint is elapsed time from the start of Table.read
through the return from Table.write, including index construction,
selection, and all scope entries and exits. Record four stage clocks
and process CPU times as secondary measures. In particular the
index clock includes all of Table.add_index, including the copies
and SortedArray construction still done by Astropy.

* Stock and Repeat run unmodified Astropy.
* Prior and Current enable accelerate_fits_tables separately around
  reading and writing. Both use accelerate_index_lookup and
  accelerate_indexed_slicing around the same Table.loc call.
* Only Current adds accelerate_column_sort around Table.add_index.
  All four run in the same build using the original Astropy imports.

Use one logical CPU and the locked uv environment. Rotate case order
across the four hosts and use a fresh process per case. Keep all rounds
and process peak RSS including validation. Local files can be cached by
the OS. No fsync. Exclude startup, input preparation, garbage collection
before each visit, validation and file removal from the clocks.

Check actual dispatch in an unscored warm-up round per host and case.
Disable dispatch collection during timings. Require matching index state
and column digests, selected positions, query bytes and output file hash.
Check for warnings, scope restoration, source changes and output aliasing.
Compare the three original cases with the prior study's stock observations.
For redshift order require the previous output's exact file hash before
reading, its sorted names and index permutation after reindexing, and the
same query, positions and output. Require all four output hashes to match
the [independent FITS calculation](../development346/oracle.py).

## Analysis

Use eight scored rounds in two randomized Williams blocks per host and
case. Each arm occurs in each position and immediately precedes every
other arm once per block. Seed Python random.Random with 350202612 plus
ten times the host slot plus the zero-based case number. Report median
milliseconds and the median of 32 within-round ratios. Resample whole
rounds within each fixed host using NumPy default_rng(350202612) and
shape (10000, 4, 8). Use central 95% percentile intervals. Withhold
speedups if the Stock / Repeat interval extends outside 0.95–1.05.
A gain needs a median above 1.05 and a lower bound above 1. A regression
needs a median below 0.95 and an upper bound below 1. Require a lower
bound above 100 to clear 100×.

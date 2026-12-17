# Unit parsing comparison

Use the same Astropy install in every arm of a job. Use fresh processes
on one pinned logical CPU for every visit, with BLAS, OpenMP and Rayon
limited to one thread. Build a locked release wheel, check the binary
against its wheel, and copy the installation to both accelerated
notebook roles. Keep downloaded data local. Include one unscored
validation round. Stop on a failed comparison and preserve the partial
run. Never discard a slow sample or automatically retry a failed job.

## FITS tables and unit strings

Use [the real Kepler inputs](../development215/notebook/data.json) in
their recorded order. Read the first, first eight and all 17 Kepler-69
long-cadence files from MAST. Separately read the full 546,856-row
[SDSS DR12Q superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits).
Use `Table.read` with HDU 1. Include file access, table creation and
warnings. Compare the row count, metadata representation, ordered column
names and types, units, descriptions, formats, data and mask digests,
shapes, strides, flags and warning categories, text, file names and lines.
Use the ordered metadata keys, value types and representations, checking
the FITS undefined singleton by identity. Two stock processes showed
different addresses in its ordinary representation during preparation.
Output observation and hashing touch all pages after the timer. Memory
mapping and the page cache can affect results.

In the same workers measure three supporting operations.

* The [literal corpus](literals.json) includes each one-string positional
  `Unit` call without keywords in the [pinned public call survey](../development229/SURVEY.md).
  Run the original 102 literals in the default registry. Record each
  value or `ValueError` and its text. Some projects enable their own units.
  The error cases demonstrate default registry behavior only.
* Also measure the accepted literals alone, in source order repeated
  32 times to reduce timer noise. Determine membership in Astropy before
  enabling a scope. Keep the original call-site multiplicities.
* For the FITS parsing measurement pass every nonempty column unit of the
  17 Kepler tables to `Unit` in FITS mode with `parse_strict="silent"`.
  File loading is outside this clock. Silent parsing can still perform
  a suggestion search. Compare the unit classes, names, ordered bases,
  powers and scales, including any unrecognized names.

Always run these seven operations in [the specified order](study.py).
Start each clock before entering a new scope. Stop it on exit. Exclude
interpreter launch, initial imports, validation, data preparation, garbage
collection immediately before each case, serialization and post-run checks.
Record process CPU time and peak worker RSS as well as wall time.
Profile dispatch in the validation round only. Compare all result digests
to the first stock visit. Use the original, repeat original and current
scope in all six permutations twice, shuffled with seed 2992026.

## Complete Lightkurve program

Keep the [original Kepler-69 notebook experiment](../development283/METHOD.md)
with the same seed, time boundaries, cached products, observer, terminal
checks, nine figures and all 17 code cells. Stock and control are two
fresh executions with the original dependencies. Previous uses the
transit search, clipping and binning scopes. Current adds unit parsing
for all cells, using the identical release wheel. Only its first visit
also captures the unit dispatcher counts. All visits must restore the
wrapped methods. The [wrapper](replay.py) enters the additional scope at
the first cell and closes it after the original observer returns.
The notebook source is unchanged.

Use the original two blocks of four balanced rounds, seed 2752026.
The elapsed clock includes startup, imports, input verification,
execution, plotting, observation and shutdown. Report the light-curve loading cell (8), the two
search cells and the complete process separately. Only the complete
process against stock can update the existing Lightkurve vote.

## Decision rule

Compute medians of within-round elapsed ratios. Bootstrap complete
paired rounds 10,000 times using seed 2992026 for tables and the
[original estimator](../development278/report.py) with seed 2782026
for the notebook. Take the 2.5th and 97.5th percentiles. Each endpoint
requires the entire stock/control interval inside [0.95, 1.05]. Otherwise
the comparison is inconclusive. A gain requires a median above 1.05
and lower bound above one. A regression requires a median below 1/1.05
and upper bound below one. A 100× claim requires a lower bound at least
100. These intervals assume exchangeable rounds within a job. The two
jobs can run on different processors. Repeated calls and overlapping
files add no project votes.

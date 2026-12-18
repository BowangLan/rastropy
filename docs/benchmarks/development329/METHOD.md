# Peak-to-peak magnitude in ZTF DR24

## Data and question

How much does accelerating Astropy's two grouped extrema help when
screening light curves for large changes in brightness? Use the same
[public ZTF DR24 tile](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet)
and [reader](../development321/worker.py) as the earlier
[scatter study](../development321/METHOD.md). These are overlapping
prefixes of one observation set. They add no votes to the ten projects.

Read 22,781, 128,610 or 899,259 source records. Require finite time,
magnitude and positive finite error and zero catflags. Keep sources with
at least 20 valid visits. Preserve rejected observations as NaNs.
Group by object ID. For each source compute the difference between its
largest and smallest usable magnitude and export sources with a range
of at least 0.5 mag to ECSV. This illustrative threshold is sensitive
to outliers. It does not classify variable stars.

## Comparisons fixed before measurement

Use four fresh interpreters per round. Stock and repeat each use
unmodified Astropy with no Rastropy import. The third uses the same
table code inside `rastropy.accelerate_tables(aggregate=True)`.
A separate fourth arm uses the packed `LightCurves` API to avoid
repeating IDs. That arm has a different interface and is reported
separately. Measure scope entry and exit, reading a local Parquet
file, table construction and grouping, both callbacks, subtraction,
selection and ECSV output. Exclude downloads, imports, validation
and process startup. The write clock includes subtraction, selection,
serialization and scope exit. Capture peak RSS over the entire process,
including checks. Do not flush operating system caches.

The [hosted job](../../../.github/workflows/ztf-range.yml) builds a
locked release for CPython 3.12.16 with uv. Pin each size to one logical
CPU, set native thread counts to one, record versions, input digest,
source hashes, extension hash, CPU model and wall and CPU nanoseconds.
Use one untimed round to verify dispatch. Run 12 timed rounds in three
[balanced blocks](../development275/schedule.py) with seed 2752026.
Keep every timed measurement. No outlier removal or automatic timing
retries. Compare within a size only.

Report medians of individual elapsed times. For each clock divide stock by
its paired alternative in every round and take the median. Use percentile
95% intervals of 10,000 bootstrapped medians of paired ratios, NumPy
default RNG seed 3292026. Withhold a speedup from the chart unless the
stock/repeat interval lies entirely in [0.95, 1.05]. Count a clear gain
only for a stable control, median above 1.05 and lower bound above 1.
Require a lower bound of at least 100 for the 100× threshold. Intervals
describe run variability on this host. Sizes, clocks and callbacks are
correlated.

## Verification

Every invocation checks both extrema using NumPy fmin and fmax reduceat
over input-order offsets before sorting results by ID. Check bytes,
shape and dtype of both extrema, ranges, selected rows and IDs. For
the table path also compare group state, boundaries and keys. Fail on
warnings, changed bindings, changed product digest, mismatched metadata,
unexpected dispatch, missing or contradictory clocks or changed inputs.
See [the driver](measure.py) for the exact observations. Run the commands
from the workflow with the checkout root and its src directory on
PYTHONPATH. The study accepts a local file, a tier and a JSON output path.

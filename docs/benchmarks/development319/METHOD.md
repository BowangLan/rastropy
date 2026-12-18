# SDSS bootstrap comparison protocol

This protocol separates two questions. How much time does `stats.bootstrap`
take on a prepared array? How much time does a complete redshift analysis
save? Each tier has both measurements. The prepared sample is separate
from the file cut. Each tier runs on its own single-CPU Linux runner.

| Tier | Prepared visual redshift range | Spectra | File cut | Selected spectra | Bins |
|---|---|---:|---|---:|---:|
| Medium | [4.7, 4.725) | 16 | [2.25, 2.275) | 7,441 | 1 |
| Large | [4.225, 4.25) | 64 | [2.2, 2.4) | 55,027 | 8 |
| Super | [2.25, 2.275) | 7,441 | [0, 5) | 283,225 | 199 |

Use the 546,856-row SDSS DR12Q superset with the same [selection
function](../../../examples/sdss_jackknife.py) as the jackknife study.
The statistic operates on `(Z_PIPE - Z_VI) / (1 + Z_VI)`.
For each prepared bin, run one call for each of `np.median`, `np.mean`
and `np.std` with 10,000 resamples, drawing a full bin with replacement.
For each [file analysis](../../../examples/sdss_bootstrap.py), include
opening FITS, selecting spectra, binning, taking 1,000 bootstrap medians
per bin, computing the central 16th and 84th percentiles and writing
ECSV. File cuts overlap. No independence across cuts is assumed.

Use four persistent processes per tier. Two run unmodified Astropy 7.2.4.
The third draws up to 524,288 indices at a time and applies a NumPy 2.5.5
reduction on axis 1. Only the fourth imports the Rastropy release wheel.
Include scope entry and exit in elapsed time. Warm the imports, filesystem
cache and all operations once per process with dispatch tracing for
Rastropy. Then run three randomized blocks of four balanced rounds,
without dispatch tracing. The [schedule](../development275/schedule.py)
fixes each arm's order. No timed sample is discarded or retried.

Before each clock, collect garbage and seed the legacy generator with
3192026, then draw one Gaussian to populate its cache. After each clock
require matching distribution bytes or matching table fields and ECSV
bytes, unchanged prepared input, restored bindings, no warnings,
identical MT19937 state including the cached Gaussian and the same next
256 random bytes. Fixing the seed makes changes in results detectable.
Variation across seeds is a separate correctness question. Record wall
and process CPU nanoseconds plus the worker's cumulative peak RSS in KiB.
RSS includes preparation and previous cases.

Report median wall times and the median of twelve within-round ratios.
Draw 10,000 paired resamples of the twelve rounds with
`np.random.default_rng(3192026)` and report the 2.5th and 97.5th
percentiles of the resampled medians. Withhold a speedup verdict unless
the entire duplicate-stock interval lies in [0.95, 1.05]. A lower
endpoint above 100 is required for a supported 100× result. The NumPy
comparison isolates the benefit of Rust from batching. These are
pointwise intervals on one host per tier, with no multiplicity correction
or population weighting. These runs contribute no new project votes.

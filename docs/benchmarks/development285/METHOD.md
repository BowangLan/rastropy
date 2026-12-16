# Omega Nebula measurement plan

One project from the existing panel, with the [same pinned Reproject
example, offline inputs and observer](../development269/METHOD.md).
The [public guide](https://docs.astropy.org/projects/reproject/en/stable/mosaicking.html)
places 2MASS observations on the same sky grid more than once. Reproject
[checks the reverse mapping by default](https://docs.astropy.org/projects/reproject/en/stable/api/reproject.reproject_interp.html).
The measurement uses that default in every arm.

## Cases

* The eight-tile case executes all 26 selected source units, including
  three coadds and rendering to PNG, PDF and SVG. The two- and four-tile
  cases compute two coadds each, with and without background matching.
  The clock includes reading the compressed files, grid selection,
  plotting where applicable, scope installation, all misses and exit.
  It excludes interpreter startup, package imports done during setup,
  the temporary download cache setup and comparison of results.
  Preserve all calls to `find_optimal_celestial_wcs`, reference WCSLIB
  projections, interpolation, the coordinate roundtrip check,
  background and rendering settings.
* In each interpreter after the mosaic, open a **fresh** scope and map
  every pixel of the selected output grid onto the first detector via
  [Astropy pixel_to_pixel](https://docs.astropy.org/en/stable/api/astropy.wcs.utils.pixel_to_pixel.html).
  Time the first and second call separately with no change in location,
  inputs or WCS, representing an unchanged grid across multiple planes.
  Scope lifetime, grid setup and observation are outside these individual
  clocks. Report both times and their sum. No new project votes accrue.
  A faster second call cannot qualify the full workflow.

## Controls and measurement

Use Linux x86-64, Python 3.12.16, the locked
[consumer](../development269/consumer/pyproject.toml) and one logical CPU,
one thread per numerical library. Use two separate stock processes that
never import Rastropy, a release wheel from `012dae8` with low-level WCS
reuse, and the new release wheel with complete mapping reuse. Use each
scope's default memory limit. All four use the original Astropy and
Reproject modules. Initialize a new interpreter per arm per round. Preload
the plotting font cache with one full untimed round kept as evidence.
Use two [balanced four-round blocks](../development275/schedule.py) per
tier. Do not discard timing outliers or change the number of rounds.
Compare only within a tier. Peak RSS is the high-water mark at the end
of the mosaic observer including setup. It excludes the later mapping
experiment. The cache counters measure retained input, key and output
bytes, excluding allocator overhead.

Every observation must match the first stock record on that machine.
For mosaics compare all named arrays by full-byte SHA-256 and layout,
WCS headers, requests, source steps, warning text, streams, RNG state
and plot bytes, using [the original observer](../../../benchmarks/m17.py).
For the two individual mapping calls include both strided views,
shared storage, input preservation and warnings. Check cache counts
and release, require finite positive CPU and elapsed timings and retain
the records. Source and input checks precede timing. A failed run
produces no eligible result.

Use the median of within-round wall time ratios with 10,000 bootstrap
resamples of rounds (NumPy `default_rng(2852026)`, 2.5% and 97.5%
percentiles). Require the whole stock/control interval inside 0.95–1.05.
For either stock or previous divided by current, call an improvement
when the median exceeds 1.05 and the lower bound exceeds 1. A median
below 0.95 and an upper bound below 1 indicate regression. Otherwise
treat as inconclusive. Only the full, controlled eight-tile guide with
lower bound at least 100 can qualify. Intervals describe one machine,
without correction for serial dependence or multiple comparisons.

## Reproduction

From a clean full clone with uv, Rust, Git and unzip, use a new
directory per experiment. Optional `M17_INPUTS` points to the original
verified download directory. The driver checks all hashes before using
those files. Keep the directory on a filesystem with room for two builds.

```sh
out=$(mktemp -d)
for tier in medium large super
do
    bash docs/benchmarks/development285/measure.sh "$out" "$tier"
done
```

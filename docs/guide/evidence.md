# Benchmarks, parity checks and open questions

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

- [Measurements and parity](#measurements-and-parity)
- [Reproduce the smoke, medium, large and super benchmarks](#reproduce-the-smoke-medium-large-and-super-benchmarks)
- [Earlier measurements and unresolved differences](#earlier-measurements-and-unresolved-differences)
- [More benchmarks and parity checks](#more-benchmarks-and-parity-checks)

## Measurements and parity

Timing and correctness are checked separately. The
[benchmark guide](../benchmarks.md) explains the inputs and repeat
controls. The [WCS example](../benchmarks/development360/PROOF.md)
distinguishes arithmetic proofs, tests against Astropy and open questions.

The [public-code survey](../benchmarks/development229/SURVEY.md)
uses ten astronomy packages. The [expanded comparison](../benchmarks/development254/CALLS.md)
selected 128 names found at 2,659 of 2,848 recognized direct call sites.
This measures static source occurrences. It cannot establish execution
frequency, native dispatch, or the fraction of astronomers reached.
The [original API comparisons](../../checks/public_api/README.md) exercised
260 names against Astropy in both backend modes. Of those
260 automatic comparisons, [six reached Rust](../../checks/public_api/dispatch.json)
on these small inputs without a scope. Two were aliases of the same
function. The other examples include calls handled entirely by Astropy.

## Reproduce the smoke, medium, large and super benchmarks

```sh
uv run --locked --no-sync python -m benchmarks.run --tier smoke --repeats 3 --output benchmark-results/smoke.json
uv run --locked --no-sync python -m benchmarks.run --tier medium --repeats 7 --memory
uv run --locked --no-sync python -m benchmarks.run --tier large --allow-expensive --timeout 3600 --memory
uv run --locked --no-sync python -m benchmarks.run --tier super --allow-expensive --max-memory-mib 8192 --timeout 14400 --memory
```

The larger suites can require hours and substantial RAM. See the
[benchmark guide](../benchmarks.md) for real-data options and limits.
Public checkouts include source, tests, selected measurement records and
study summaries. The [evidence guide](../public-evidence.md) explains
which historical archives and external datasets are separate.

## Earlier measurements and unresolved differences

### More benchmarks and parity checks

For repeated image grids, [`rastropy.reuse_pixel_mappings()`](../wcs-reuse.md)
retains Astropy's pixel coordinates in Rust. Use `--scope reproject`
for Reproject interpolation. The [eight-tile M17 guide](../benchmarks/development285/README.md)
took 13.18 s on stock Astropy and 7.57 s with reuse, including the first pass,
background matching and three plot formats. The mapping cache peaked at
129 MiB versus 514 MiB for [low-level WCSLIB reuse](../benchmarks/development269/README.md).
First calls can be slower. Check the [timings and memory](../benchmarks/development285/GUARD.md)
before enabling either scope.

For spectral lines, [`rastropy.accelerate_gaussians()`](../gaussians.md#spectral-lines)
accelerates `Gaussian1D` profiles and their analytic derivatives.
The first three rows below evaluate a prepared model over 4,057,462
wavenumbers from the IAG solar atlas. The last row includes selecting
features, fitting 495 windows and calculating residuals. Both versions
reported the same two fits that reached the iteration limit.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development312/profiles-mobile.svg">
  <img src="../benchmarks/development312/profiles.svg" alt="Solar spectrum compared with Astropy. A narrow line ran 18.23× as fast, three derivatives 11.20×, a broad line 1.21× and the complete survey 1.07×.">
</picture>

The [line-fitting study](../benchmarks/development312/README.md)
shows all three sample sizes, including a broad-profile slowdown in
the first build.

For continuum fits, [`rastropy.accelerate_polynomial_fits(models=True)`](../polynomial-fits.md)
also evaluates polynomials and builds the matrices used by Astropy's
linear fitter. The [complete Specutils guide](../benchmarks/development316/README.md)
took **163.49 ms with Astropy and 140.98 ms with Rastropy**, including
both plots and the H-alpha equivalent width. The existing Jacobian
optimization alone took 140.60 ms. The new option helped more on long
spectra. [Evaluating a cubic on 4,057,462 solar samples](../benchmarks/development316/REPORT.md)
ran 2.40× as fast as stock.

For CCD images, [`rastropy.accelerate_ccdproc()`](../ccdproc-spatial.md)
accelerates detector noise estimation, spatial medians and both
cosmic-ray methods in the reduction guide.
On large images with recurring detector levels the same scope can use
[sliding histograms](../ccdproc-spatial.md#images-with-repeated-pixel-values).
It selects an original pixel whenever a bin represents multiple values.
Use [`rastropy.accelerate_uncertainties()`](../ccdproc-spatial.md#propagating-independent-errors)
for independent standard deviations in Astropy CCDData and NDDataRef
arithmetic. The [40-round guide replay](../benchmarks/development328/README.md)
ran 6.56× as fast as stock with both scopes and `ccd_arithmetic=True`. Opening both for just
one noise estimate slowed the medium Palomar case. See the
[paired timings](../benchmarks/development306/REPORT.md).

For images of crowded fields, [`rastropy.accelerate_gaussians(photutils=True)`](../gaussians.md)
batches Gaussian sources while preserving catalog order. An [SDSS density
map](../benchmarks/development266/REPORT.md) with 8,192 sources took
4.70 s with stock Photutils and 19.17 ms with the scope. The full
105,783-source map ran 110.70× faster and used an extra 85.4 MiB of
peak process memory. The first [aperture guide](../benchmarks/development266/README.md)
timing was inconclusive. A [follow-up](../benchmarks/development296/README.md)
with 20 balanced rounds measured 1.131× over stock for the complete guide
including photometry and four file renders. The additional percentile
scope had no conclusive effect on that small image.

For detector images, use [`--scope image-limits`](../image-limits.md)
with Astropy's `ZScaleInterval`, `PercentileInterval`,
`AsymmetricPercentileInterval` or `simple_norm`.
The [CCD preview example](../../examples/ccd_previews.py)
computes the cuts on every pixel before generating thumbnails.
On [24 Palomar exposures](../benchmarks/development296/HOSTED.md),
the FITS and display scopes reduced median contact sheet time from
2.13 s to 0.56 s on a hosted CPU. The [local timings](../benchmarks/development296/REPORT.md)
had unstable stock controls.

For two-parameter hierArc cosmology sampling in emcee, use
[`--scope lens-ensembles`](../lens-ensembles.md) on its own.
In the [complete three-lens notebook](../benchmarks/development298/README.md),
one worker reduced median elapsed time from 182.19 s to 1.75 s,
including simulation and rendering. The paired speedup was **104.28×**
(95% interval 103.10–105.08×) on an AMD EPYC 9V74 with eight vector
lanes. Four CPUs measured 141.46×. The [timings](../benchmarks/development298/REPORT.md)
also cover three public chains with up to 3.63 million samples. Those
scans measured 3.00–7.93× on one CPU including file parsing.

For repeated [flat cosmology construction](../cosmology.md#constructing-many-flat-models),
use `--scope flat-models`. Add [`--scope hubble-scales`](../cosmology.md#lazy-hubble-quantities)
for h, Hubble distance and Hubble time. A loop building 16,384 DESI
models and reading these properties ran 104.50× faster. The
[three-lens notebook](../benchmarks/development281/README.md) also
enabled `--scope lensing` and `--scope lensing-distances` for lenstronomy.
It took 28.86 s compared with 216.24 s for stock, a paired gain of 7.49×.
All observations agreed within each host. Across hosts the stock log
probabilities differed by up to two binary64 steps. A
[stock-only check](../benchmarks/development281/BLAS.md#results)
reproduced both results on one machine by changing OpenBLAS settings.

For repeated two-distance likelihoods, add
[`--scope lensing-kde`](../cosmology.md#repeated-distance-likelihoods).
In a [new comparison](../benchmarks/development289/README.md) on one
runner, the complete notebook took 186.12 s with the original packages,
23.85 s with the four scopes above and 15.55 s with all five. The paired
speedup was **11.92× over stock** and **1.53× over the four scopes**.
The new scope accelerates lenstronomy. Try the
[public lens example](../scripts.md#two-distances-from-a-lens-posterior)
to compare the original and accelerated output files.

Add [`--scope lens-predictions`](../cosmology.md#lens-predictions-during-sampling)
to reuse flat-grid distances in hierArc 1.1.2. In a
[six-scope notebook comparison](../benchmarks/development295/README.md),
median times were 266.97 s for stock, 24.10 s with five scopes and
17.85 s with six. The paired gain was **14.91× over stock** and **1.36×
over five scopes**. The new scope had no conclusive effect on three
complete file-based scans of observed lenses. The
[timings](../benchmarks/development295/REPORT.md) include both
stock controls, all four tasks and the cost of parsing.

The [previous DESI study](../benchmarks/development280/README.md)
measured a 229.48× gain for constructing models and computing density
percentiles. Direct NumPy was faster still for densities alone.
The [DESI example](../scripts.md#cosmological-distances-from-desi-samples)
adds distances and saves the results with units.

The [earlier three-lens run](../benchmarks/development275/README.md)
used the density and distance grid scopes. Variation between stock
runs made its timing inconclusive. For 1,024 SDSS quasars,
`accelerate_absorption_distance()` measured 9.00× with a stable control.
The two larger samples had inconclusive controls.

The [earlier lensing profile](../benchmarks/development264/lensing/README.md)
preserves the dependency failure and an adapted sampler.
For radio imaging, see [HI4PI moments and Herschel reprojection](../benchmarks/development264/radio/README.md).
Both studies report adaptations and check the application outputs.
Open the [interactive timing report](../benchmarks/development264/results.html)
from a local checkout to inspect individual runs.
The [ten-project results](../workflow-notes/project-results.json)
keep both the original dependency failure and the later qualifying
lensing result with compatible versions.

For [time-series indexing](../benchmarks/development303/README.md), use
`uv run python -m rastropy --scope time-order --scope index-lookup --audit analysis.py`.
The [Kepler example](../../examples/kepler_time_lookup.py) retrieves observations
by timestamp. On 17 quarters, 2,088 exact event lookups with full row
retrieval measured 246× on an existing index. Including FITS input and ECSV
output measured 19.7×. Select by mask when the event flags are already
aligned with the table. See the [measurements](../benchmarks/development303/REPORT.md).

For [TESS source positions](../benchmarks/development302/README.md), use
`uv run python -m rastropy --scope photutils-centroids --audit analysis.py`.
The [example](../../examples/tess_centroids.py) follows candidate peaks across
consecutive exposures. `--scope cutouts` selects just the Astropy geometry
used by `Cutout2D`, `extract_array` and `add_array`. Use
`from rastropy.nddata import overlap_slices` for a direct import.

For pixel-integrated Gaussian models, use
[`rastropy.convolution.discretize_model`](../convolution.md#integrated-gaussians)
or `uv run python -m rastropy --scope gaussian-integration --audit analysis.py`.
The [artificial-star example](../../examples/m67_artificial_stars.py) reads the
M67 plate and measures aperture increments at known positions. See
[the results](../benchmarks/development301/REPORT.md) for timings and
the numerical differences from center sampling and oversampling.

For a velocity cube, wrap `moment0`, `moment1` and `linewidth_sigma` in
[`rastropy.accelerate_spectral_cube()`](../benchmarks/development300/README.md)
or run `uv run python -m rastropy --scope spectral-cube --audit analysis.py`.
The [HI4PI example](../../examples/hi4pi_moments.py) uses the optional
`spectral-cube==0.7.0` package. Reading the full 10.1-million-voxel
observation and making three maps measured 5.11× with automatic method
selection. The [earlier rendered tutorial](../benchmarks/development300/REPORT.md)
showed no clear gain from those scopes.

For compound unit strings or repeated FITS unit warnings, use
[`rastropy.accelerate_unit_parsing()`](../unit-parsing.md) around
the loop, or run `uv run python -m rastropy --scope unit-parsing --audit analysis.py`.
The scope preserves Astropy's `Unit` class and reads the live registry on every parse.

When a solver keeps constructing equivalent units, wrap its loop in
[`rastropy.reuse_unit_systems()`](../unit-systems.md). This reuses Astropy's
SI and CGS searches and keeps its quantity arithmetic. See the
[SDSS and Gammapy results](../benchmarks/development265/REPORT.md)
for full calculations, lookup timings and a control that builds the unit once.

For repeated observation times, use `rastropy.coordinates.get_sun` or
[keep existing imports](../coordinates.md#repeated-observation-times)
with `rastropy.accelerate_observing()`. The [NEOWISE benchmark](../benchmarks/development263/REPORT.md)
measured 124.01 seconds for stock Astropy, 1.28 seconds with observing
and time acceleration, and 0.847 seconds with [local imports](../coordinates.md#apparent-catalog-directions)
for 732,246 solar separations from a warm Parquet file. The 146.45×
local estimate missed the stock stability requirement. None of the
six full-task comparisons qualified for 100×. A separate [six-region
check](../benchmarks/development263/CHECKS.md) matched recorded scientific
results for 4,498,894 rows. A [strict time-series guard check](../benchmarks/development263/CHECKS.md#floating-point-environment)
failed in both full local wheel runs and passed in isolation.
The [solar ephemeris table](../benchmarks/development262/EPHEMERIS.md#results)
follow-up clocked 23.48 ms versus about 6.2 seconds for 65,536 rows.
It also missed the preregistered stock-control limit.

For binary FITS tables with numeric columns, use
[`accelerate_fits_columns()`](../fits-columns.md) around existing Astropy
reads. It also runs inside `accelerate_fits()` and eligible local Table reads.
The [H.E.S.S. file audit](../benchmarks/development294/README.md)
measured 1.16× with columns alone and 1.18× with the full FITS scope
across 105 compressed observations.

For light curves with uncertainties, the [Kepler example](../../examples/kepler_blocks.py)
uses `bayesian_blocks(time, flux, error, fitness="measures")`. Run it
with `--scope fits-columns --scope bayesian-blocks`. The
[Kepler-69 benchmark](../benchmarks/development294/README.md)
measured **253.08×** from FITS input to ECSV output on 17 quarters.
Accelerating the [fit](../benchmarks/development293/README.md) alone
gave 163.90× in the same run. The combined scopes reached 38.16× and
92.79× on the two smaller selections. See the
[supported domain](../robust-statistics.md#flux-measurements-with-uncertainties).

For unbinned photons, `with rastropy.accelerate_bayesian_blocks():`
accelerates eligible `bayesian_blocks` and `histogram(bins="blocks")` calls
through existing Astropy imports. See the [dispatch example](../robust-statistics.md#bayesian-blocks-contract).
In the [Fermi LAT study](../benchmarks/development261/REPORT.md),
reading 32,768 arrivals and building an adaptive table took a median
20.54 s with Astropy and 52.31 ms with Rastropy. The full 3.78-million-event
file grouped into complete minutes measured 5.47×. **None of the nine
timings qualified for 100×** because stock control variation exceeded
the preset limit. Separate untimed checks cover two million unbinned photons.

For numeric timestamps, `with rastropy.accelerate_time_strings():`
accelerates eligible calls to `Time.strftime`, `Time.strptime` and ISO
conversion on existing Astropy classes. See the [example](../time.md#parsing-and-formatting-numeric-timestamps)
and [NEOWISE and Fermi study](../benchmarks/development260/REPORT.md).
Across six warm file-to-ISO tasks the median speedups were 7.67× to
70.48×. None qualified for 100×. All six stock control intervals
exceeded the allowed variation.

The [ordered ZTF study](../benchmarks/development259/REPORT.md) measured
lookup and stable sorting together from warm local files to indexed
results. The six median speedups over Astropy ranged from 1.60× to 9.93×.
All six stock comparisons exceeded the preset variability limit.
The separate follow-up isolates the effect of adding indexed slicing.
The [installed-wheel checks](../benchmarks/development259/CHECKS.md#unresolved-local-failure)
include one unresolved x87 state failure in a time-series guard.

The [ZTF index study](../benchmarks/development258/REPORT.md) checked
120 workers across two tasks and three scales. Reading and selecting
262,144 targets from a 4.34-million-object catalog took a median 16.68 s
with Astropy and 2.15 s with the lookup scope. Across the six complete
tasks the observed ratios were 1.76× to 11.28×. None qualified for 100×.

For Python timestamps, `with rastropy.accelerate_datetime():` enables
batch conversion on existing Astropy `Time` and `TimeDelta` aliases.
The [datetime guide](../time.md#python-datetime-and-timedelta-batches)
shows how to check which operations used Rust. In the
[NEOWISE and Fermi benchmark](../benchmarks/development257/REPORT.md)
all 180 worker records matched the stock output checks. Reading 65,536
visits and returning UTC-aware Python datetimes took 23.01 s with Astropy
and 37.7 ms with Rastropy on one machine. The two independent Astropy
controls varied beyond the preset limit. None of the nine primary
comparisons qualified for a 100× claim.

The [ZTF and Palomar study](../benchmarks/development256/REPORT.md)
compared 183 timed workers against stock outputs. On 13,950,584 retained
visits the original-class scope reduced median file-to-selection time
from 366.79 s to 6.67 s. That is 55×. The two grouped callbacks alone
measured 143×. Stock controls exceeded the preset variability limit.
No comparison in that study qualified for a 100× claim.
Read the [conditional proof and unresolved gaps](../benchmarks/development256/PROOF.md)
and [stage timings](../benchmarks/development256/METRICS.md).

# Run existing Astropy scripts

[Profile a script](profile.md) to find out which Astropy calls take
time, which scopes could help and why a particular call ran in Astropy.
Use `uv run rastropy doctor` to check the time-series runtime.
On current source builds [add `--probe`](profile.md#verify-the-installed-build)
to run five offline comparisons with Astropy, including two deliberate
fallbacks.

[Benchmark an unchanged script](script-benchmark.md) to compare fresh Python
processes and verify their output files. For a single launch use
`--audit-file calls.json` to write the dispatch counts to a new file while
preserving stderr. Use either that option or `--audit`.

The launcher opens one or more selected Rastropy scopes around the top
level of a Python source file. The file can use ordinary Astropy imports.
After [installing with uv](../README.md#install-with-uv) in the project
containing your script, use its usual environment.

```sh
uv run python -m rastropy --scope tables-aggregate my_catalog.py visits.fits
uv run python -m rastropy --scope observing --scope time-scales --audit my_survey.py
uv run python -m rastropy --help
```

For [jackknife uncertainty estimates](statistics.md#delete-one-jackknife),
the [SDSS example](../examples/sdss_jackknife.py) reads the
[DR12Q superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits)
and writes a new table. The medium cut uses 7,441 measurements.

```sh
uv run python -m rastropy --scope jackknife --audit examples/sdss_jackknife.py Superset_DR12Q.fits estimates.ecsv --tier medium
```

Give each scope once, before the filename. The command enters scopes
from left to right. It exits them in reverse order, including on a Python
exception or `SystemExit`. A failed entry unwinds previously entered
scopes. Conflicting or unavailable scopes can refuse entry. Only choose
scopes relevant to your script. Each retains its own requirements for
dependencies, Python, array layouts, threading, state and supported
inputs. Selecting a scope can increase startup time on short jobs.

For an [emcee lens sampler](lens-ensembles.md), use `--scope lens-ensembles`
on its own. The example compares 32 scores from the same published
distance samples, including a byte comparison of both saved files.

For [time-indexed light curves](benchmarks/development303/README.md), use
`--scope time-order` around construction and `--scope index-lookup` for
`loc` and `loc_indices`. This example takes the original Kepler-69 FITS
files in chronological order and writes a new ECSV file.

```sh
uv run python -m rastropy --scope time-order --scope index-lookup --audit examples/kepler_time_lookup.py "$KEPLER_DIR"/*_llc.fits --output events.ecsv
```

Use `--scope wcs-headers` for [celestial image headers](wcs.md#reading-image-headers).
The following example takes a new output filename and one or more TESS
full-frame images. It records the four sky corners of each science and
uncertainty extension. The script also works on its own.

```sh
uv run python -m rastropy --scope wcs-headers --audit examples/tess_footprints.py sky.ecsv "$TESS_DIR"/*_ffic.fits
```

For [TESS frame sequences](benchmarks/development302/README.md),
`--scope photutils-centroids` enables the standard center-of-mass
callback in `photutils.centroids.centroid_sources`. The catalog path
expects the original function to be looked up after entering the scope.
The [example](../examples/tess_centroids.py) accepts one or more
camera 4, CCD 3 calibrated full-frame images in chronological order.

```sh
uv run --with photutils==3.1.1 python -m rastropy --scope photutils-centroids --audit examples/tess_centroids.py "$TESS_DIR"/*_ffic.fits --output positions.npz
```

For [artificial stars on the M67 plate](benchmarks/development301/README.md),
`--scope gaussian-integration` batches Gaussian pixel integrals requested
by Photutils and Astropy. The audit should show four `first panel` calls
for the four-source example on the tested runtime. Other sampling methods
leave this code idle.

```sh
uv run --with photutils==3.1.1 python -m rastropy --scope gaussian-integration --audit examples/m67_artificial_stars.py M6707HH.fits --count 4
```

For [CCD previews](image-limits.md), the FITS scope reads each image
and the display scope computes percentile limits on the full detector.
The [example](../examples/ccd_previews.py) needs Matplotlib and Pillow.
It writes a new file and prints the limits for each input.

```sh
uv run --with matplotlib --with pillow python -m rastropy --scope fits --scope image-limits --audit examples/ccd_previews.py sheet.png science1.fits science2.fits
```

## Why did Astropy handle this call?

Use `--explain` for a single run. It reports which backend handled
each instrumented operation and explains common time-series fallbacks.
For example, run one of the following commands on a script that
already imports Astropy.

```sh
uv run python -m rastropy --scope bayesian-blocks --explain light_curve.py
uv run python -m rastropy --scope transit-search --explain --audit-file calls.json search.py
```

The first command writes JSON to standard error. The second writes
to a **new** file. Put the capture outside the scope for the same
information in a notebook.

```python
import numpy as np
from astropy.stats import bayesian_blocks
import rastropy as rt

with rt.capture_dispatch(details=True) as calls, rt.accelerate_bayesian_blocks():
    time = np.arange(12.0)
    bayesian_blocks(time)
    bayesian_blocks(time, np.cos(time), 0.1, fitness="measures")

for (operation, backend, reason), n in calls.items():
    print(n, operation, backend, reason)
```

With the measured versions and standard floating-point controls,
the first call handles 12 arrival times in Astropy. The second fits
12 brightness measurements in Rust.

| Count | Operation | Backend | Reason |
| ---: | --- | --- | --- |
| 1 | `stats.bayesian_blocks` | `astropy` | event fitness requires 32 to 2,000,000 samples |
| 1 | `stats.bayesian_blocks` | `rust` | measures |

Choose the fitness that matches your observations. Changing the
likelihood, prior, grid or sample selection can change the inference.
The [Bayesian Blocks](robust-statistics.md#bayesian-blocks-contract)
and [transit search](transit-search.md#numerical-domain) guides give
the supported ranges. A reason describes the first failed check.
Some native checks share one reason, including numerical ambiguity
and grid limits. We keep the original warnings and exceptions.

* **`inactive`** counts a scope that could not install a hook, for
  example on an unsupported NumPy version. It counts scope entries,
  regardless of the number of later calls.
* **`astropy`** records a fallback or a rejection during input
  validation at an instrumented call. A grid that declines partway
  through counts once. The entire grid runs again under Astropy.
* **`rust`** identifies the accelerated operation. Astropy may still
  handle input preparation, units and result construction.
* **No entry** means no decision was recorded. For instance, the slow
  BLS method bypasses the fast kernel. Other examples include an
  earlier bound method or an exception before the hook.

The capture counts operation names, routes and reasons. The time-series
checks record no arrays or parameter values. A nested capture has its own
counts. The [differential tests](../tests/test_timeseries_diagnostics.py)
check rejected inputs, data mutations, warnings, exceptions, nested
contexts and restoration. These checks cover selected cases. They
cannot establish equivalence for every custom model or modified runtime.
Plain `--audit` and `capture_dispatch()` retain their original reporting.

## ZScale contact sheets

Build the release extension with uv and pass an output path followed by
matching primary images. [This script](../examples/zscale_sheet.py)
preserves file order, fits one shared interval on the full cube, then
samples every eighth pixel in each direction to make a grayscale PNG.

```bash
uv run --locked --no-sync --with pillow==13.0.0 python examples/zscale_sheet.py \
    original.png bias1.fits bias2.fits
uv run --locked --no-sync --with pillow==13.0.0 python -m rastropy \
    --scope image-limits --scope fits --audit examples/zscale_sheet.py \
    accelerated.png bias1.fits bias2.fits
cmp original.png accelerated.png
```

Pass `--per-frame` to fit each exposure separately, `--ext 1` to read
the first extension, or `--contrast 0.4` to adjust the fit. The printed
limits refer to every pixel before thumbnail sampling. Use a new output
path for each run. The [display scope](image-limits.md#zscale-display-limits)
can run on its own if your data are already in memory.

## Other script examples

For [Kepler-69 change points](benchmarks/development294/README.md),
the script reads chronological FITS quarters and writes an ECSV file
of block boundaries. Supply a fresh output filename.

```sh
uv run python -m rastropy --scope fits-columns --scope bayesian-blocks --audit examples/kepler_blocks.py "$KEPLER_DIR" edges.ecsv
```

The audit reports `binary header` for eligible
[numeric FITS tables](fits-columns.md). The example uses Astropy's
`fitness="measures"`. The dispatch audit
reports `measures` when the [Gaussian search](robust-statistics.md#flux-measurements-with-uncertainties)
ran in Rust. A different eligible mode uses event counts.

The names in `--help` map to the public Python context managers.
For example, `polynomial-fits` opens `accelerate_polynomial_fits()`,
`tables` opens `accelerate_tables()` and `reuse-unit-systems` opens
`reuse_unit_systems()`. The following choices set an extra option.

| Scope | Python call |
|---|---|
| `tables-aggregate` | `accelerate_tables(aggregate=True)` |
| `photutils-gaussians` | `accelerate_gaussians(photutils=True)` |
| `photutils-centroids` | `accelerate_cutouts(photutils=True)` |
| [`wcs-headers`](wcs.md#reading-image-headers) | `accelerate_wcs_headers()` |
| [`reproject`](wcs-reuse.md) | `reuse_pixel_mappings(reproject=True)` |
| [`reproject-bounded`](wcs-reuse.md#checking-small-fields) | `accelerate_pixel_mappings(reproject=True, max_bytes=256 * 2**20, bounded_roundtrip=True)` |
| [`reproject-mappings`](wcs-reuse.md#project-a-grid-once) | `accelerate_pixel_mappings(reproject=True, max_bytes=256 * 2**20)` |

Use the Python API for other options or to limit acceleration to part
of a script. Earlier imports, original bindings and nested scopes matter.
For instance, avoid selecting a scope already entered by the script.

## Rendering a FITS image

[The example](../examples/ccd_rgba.py) reads two-dimensional FITS primary
images, uses the central 99% of values for a square root stretch and
maps pixels to viridis. It keeps all RGBA planes in memory, then saves
one PNG per frame with the first FITS row at the bottom. Use fresh
output directories. To compare a single image from a checkout, run

```sh
uv run --locked --with matplotlib==3.11.2 python examples/ccd_rgba.py stock science.fits
uv run --locked --with matplotlib==3.11.2 python -m rastropy --scope fits --scope image-limits --scope image-rendering --audit examples/ccd_rgba.py fast science.fits
cmp stock/000.png fast/000.png
```

The [benchmark](benchmarks/development354/README.md) times the
in-memory render through the last frame. It excludes the PNG writer.
The largest sample retained 24 planes and used about 1 GiB peak RSS.

## Plotting a sky map

For a [sky map with automatic legend placement](benchmarks/development353/README.md),
compare the same [WCSAxes script](../examples/sky_legend.py) with and
without the plotting scope. It generates 65,536 positions offline.
Use `--table catalog.fits --ra RA --dec DEC` for your own columns in degrees.
The optional scope must cover the draw. It works on the pinned Matplotlib
stack with eligible scatter data. Fixed legend locations skip the search.

```sh
uv run --locked --with matplotlib==3.11.2 python examples/sky_legend.py stock.png
uv run --locked --with matplotlib==3.11.2 python -m rastropy --scope plot-legends --audit examples/sky_legend.py scoped.png
cmp stock.png scoped.png
```

## Make a sky map from a FITS table

Run the same [catalog script](../examples/catalog_counts.py) from the
repository root. Use the [DR12Q superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits)
and new output paths. The two maps should be byte identical.

```sh
uv run --locked --python 3.12 python examples/catalog_counts.py \
  Superset_DR12Q.fits original.fits
uv run --locked --python 3.12 python -m rastropy --audit \
  --scope fits-tables-masks examples/catalog_counts.py \
  Superset_DR12Q.fits accelerated.fits
cmp original.fits accelerated.fits
```

The audit should show `fits.table_read`, `rust` and `numeric masks`
on a [qualified runtime](benchmarks/development377/PROOF.md#preconditions).
Expect the same Astropy unit warnings on both runs for the DR12 file.
For a DESI Redrock file, pass `--hdu EXP_FIBERMAP --ra FIBER_RA --dec FIBER_DEC`
after the output path. Each row with valid coordinates contributes
one count. See [the charts](benchmarks/development377/README.md)
for times that include the table read and writing the map but exclude
process launch and imports.

## Build images from a table header

Use the two header scopes with a local SDSS DR12Q superset or DR16Q catalog.
Supply an unused directory name for each run.

```sh
uv run --locked --python 3.12 python examples/sdss_redshift_maps.py DR16Q_v4.fits stock
uv run --locked --python 3.12 python -m rastropy --audit \
  --scope fits-header-copies --scope fits-header-edits \
  examples/sdss_redshift_maps.py DR16Q_v4.fits accelerated
diff -qr stock accelerated
```

The [example](../examples/sdss_redshift_maps.py) writes 20 count images.
The original Astropy calls stay in the script. See the [measurements](benchmarks/development357/README.md)
for timings and the [domain](benchmarks/development357/PROOF.md) for what
the edit scope can accelerate.

## Read both detectors in one open file

This [script](../examples/fits_open_images.py) reads both science images
of a Hubble ACS/WFC exposure. Download the two ACS examples, select the
WFC file and compare the shapes from the two call patterns.

```bash
uv sync --locked --python 3.12
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.development373.inputs "$out" --group hst
script=examples/fits_open_images.py
file=$out/jd0q14ctq_flc.fits
uv run --locked --no-sync python "$script" shapes "$file" --ext 1 --ext 4 > "$out/one"
uv run --locked --no-sync python -m rastropy --scope fits-open --audit \
  "$script" shapes "$file" --ext 1 --ext 4 > "$out/lazy"
uv run --locked --no-sync python -m rastropy --scope fits-getdata --audit \
  "$script" shapes "$file" --ext 1 --ext 4 --getdata > "$out/separate"
cmp "$out/one" "$out/lazy"
cmp "$out/one" "$out/separate"
cat "$out/one"
```

Both lines should end with `(2048, 4096) >f4`. The first two runs use
one `fits.open` call. The third calls `fits.getdata` once per detector.
On a [supported build](fits-images.md#opening-an-image-once), `fits-open`
reports a primary and four image HDUs on the way to extension 4.
`fits-getdata` reports two direct lookups. The script also accepts
`flags` to count pixels with bit 256 set in extension 3 of each ACS exposure.

```bash
uv run --locked --no-sync python -m rastropy --scope fits-open --audit \
  "$script" flags "$out"/j*.fits
```

[Compare the two call patterns](benchmarks/development374/README.md) on
Hubble, JWST and TESS or [reproduce all timings](benchmarks/development374/METHOD.md#reproduce).

## Read a local FITS image

Use the [image script](../examples/fits_image_reads.py) on the Horsehead
Nebula from the [Astropy FITS tutorial](https://learn.astropy.org/tutorials/FITS-images.html).
This downloads one small file into a temporary directory. The audit goes
to standard error so the two output files can be compared directly.

```bash
uv sync --locked --python 3.12
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.development373.inputs "$out" --group horse
script=examples/fits_image_reads.py
uv run --locked --no-sync python "$script" shapes "$out/HorseHead.fits" > "$out/stock"
uv run --locked --no-sync python -m rastropy --scope fits-getdata --audit \
  "$script" shapes "$out/HorseHead.fits" > "$out/current"
cmp "$out/stock" "$out/current"
cat "$out/current"
```

Both lines end in `(893, 891) >i2`. On a [supported build](fits-images.md#reading-image-arrays)
the audit should show one Rust image lookup. Reading a shape can leave
almost all pixels untouched. To also read pixels and write a FITS cube,
use the ten TESS frames (about 355 MB) with the same script.

```bash
uv run --locked --no-sync python -m docs.benchmarks.development373.inputs "$out/tess" --group tess
uv run --locked --no-sync python "$script" crop "$out"/tess/*.fits --output "$out/stock.fits"
uv run --locked --no-sync python -m rastropy --scope fits-getdata --audit \
  "$script" crop "$out"/tess/*.fits --output "$out/current.fits"
cmp "$out/stock.fits" "$out/current.fits"
```

Each output is a new 10 × 64 × 64 array in detector coordinates.
This example does no sky alignment, photometry or calibration.

[Compare 15 tasks](benchmarks/development373/README.md) or
[repeat the complete timing protocol](benchmarks/development373/METHOD.md#reproduce).

## Sum unsigned CCD images

This example uses the five blue M13 exposures from the
[Astropy FITS tutorial](https://learn.astropy.org/tutorials/FITS-images.html).
It runs the same [Python script](../examples/fits_image_reads.py) twice.
Only the second command enables Rust decoding. Both runs add the pixels
in order into a 64-bit floating-point image and write it to a new FITS file.

```bash
uv sync --locked --python 3.12
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.development373.inputs "$out" --group m13
script=examples/fits_image_reads.py
uv run --locked --no-sync python "$script" sum "$out"/M13_blue_*.fits --output "$out/stock.fits"
uv run --locked --no-sync python -m rastropy --scope fits-getdata-unsigned --audit \
  "$script" sum "$out"/M13_blue_*.fits --output "$out/rastropy.fits"
cmp "$out/stock.fits" "$out/rastropy.fits"
```

On a [supported build](fits-images.md#reading-unsigned-images) the audit
reports five `unsigned copy` calls. `cmp` is silent when every byte agrees.
The sum assumes aligned images and does no calibration or registration.

## List the extensions in a directory

The [file inventory](../examples/fits_file_inventory.py) prints a summary
of every image and table. To try the same script with Astropy and Rastropy,
download the 10 Hubble COS files (11.76 MB) and compare the reports. The
script writes only to a new file when you pass `--output`.

```bash
uv sync --locked --python 3.12
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.development370.fetch_cos "$out"
script=examples/fits_file_inventory.py
uv run --locked --no-sync python "$script" "$out"/*.fits > "$out/original.txt"
uv run --locked --no-sync python -m rastropy --scope fits-info --audit \
  "$script" "$out"/*.fits --output "$out/summary.txt"
cmp "$out/original.txt" "$out/summary.txt"
head "$out/summary.txt"
```

On the [supported builds](fits-images.md#printing-fits-summaries) the
audit on stderr reports 10 Rust calls covering 28 HDUs. To work with the
rows in Python, use `fits.info(path, output=False)`.

[Compare timings for six archives](benchmarks/development372/README.md)
or [reproduce the 56-file report](benchmarks/development372/METHOD.md#reproduce).

## Read an exposure list from FITS headers

The [example](../examples/fits_exposure_inventory.py) reads the two
association tables from the [Hubble COS tutorial](https://spacetelescope.github.io/hst_notebooks/notebooks/COS/AsnFile/AsnFile.html).
For every member exposure it looks up the association ID, exposure
time in seconds, central wavelength and FP position. From the repository
root, use curl and the [small download helper](benchmarks/development370/fetch_cos.py)
to get just the 10 public files for this example (11.76 MB). The helper
checks file sizes and SHA-256 before reusing an existing download.

```bash
uv sync --locked --python 3.12
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.development370.fetch_cos "$out"
script=examples/fits_exposure_inventory.py
uv run --locked --no-sync python "$script" cos "$out"/*_asn.fits > "$out/original"
uv run --locked --no-sync python -m rastropy --scope fits-getheader --audit \
  "$script" cos "$out"/*_asn.fits > "$out/accelerated"
uv run --locked --no-sync python "$script" cos "$out"/*_asn.fits --open-once > "$out/once"
cmp "$out/original" "$out/accelerated"
cmp "$out/original" "$out/once"
cat "$out/accelerated"
```

All three print the same eight lines. The first line is
`LDIF01010 LDIF01TYQ 0.0 1280 1`. On the qualified stack the audit
reports 24 primary and 8 binary-table header reads in Rust. The two
`Table.read` calls stay with Astropy. Use `--scope fits-getheader` for
the direct reader alone. When the separate `--scope fits` replaces an
internal parser on Python 3.12, the direct path is ineligible. [Compare these approaches](benchmarks/development370/README.md)
or read the [input and version limits](fits-images.md#reading-editable-headers).

## FITS cards and header copies

This [small script](../examples/fits_metadata.py) needs no data downloads.
It unpacks the values, edits one duplicate keyword on a copy and checks
that the original stays unchanged. It uses only Astropy imports.

```sh
uv run --locked python examples/fits_metadata.py
uv run --locked python -m rastropy --scope fits-cards --scope fits-header-copies --audit examples/fits_metadata.py
```

Both runs print the same fields and finish with `Original 15 Edited 42`.
On the supported build the audit on stderr distinguishes Rust scalar
parsing, subsequent Python reads of cached fields and Rust header copies.
Use `--scope fits` separately for image and table I/O. See the
[card and table timings](benchmarks/development339/README.md),
[CCD export timings](benchmarks/development340/README.md) and
[version and input limits](benchmarks/development339/PROOF.md).

## Try the same file with and without the launcher

From a checkout, download the [SDSS DR20 spectrum](https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits)
used in the [Specutils study](benchmarks/development268/README.md).
The [example](../examples/sdss_trend.py) is a separate, weighted fit.
It reads the COADD table, excludes invalid values and nonpositive
inverse variances, scales log wavelength to [−1, 1] and fits a cubic
trend. It uses the square root of inverse variance to weight residuals.
It retains the row order and writes NaNs at excluded positions. This
simple trend is a diagnostic. It does not mask spectral lines.

```sh
uv sync --locked --python 3.12
out=$(mktemp -d)
curl -fsSL https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits -o "$out/spec.fits"
echo "6956775a6d003ffe13c9dd75d5e961209720b4ca7af057b8c9fb4a391337212c  $out/spec.fits" | sha256sum --check
uv run --locked --no-sync python examples/sdss_trend.py "$out/spec.fits" --output "$out/reference.npy"
uv run --locked --no-sync python -m rastropy --scope polynomial-fits --audit \
  examples/sdss_trend.py "$out/spec.fits" --output "$out/scoped.npy"
cmp "$out/reference.npy" "$out/scoped.npy"
```

On the locked Linux profile all 3,827 samples were usable. The audit
reported nine Rust Jacobians. Both runs printed identical coefficients
and the same Astropy warning about using a linear fitter. The residual
files matched byte for byte. Other versions may delegate or give
different numerical results. See the [supported domain](polynomial-fits.md).

## Cosmological distances from DESI samples

[desi_models.py](../examples/desi_models.py) reads the weight, H0 and
matter fraction columns from the [DESI DR1 full-shape chains](https://data.desi.lbl.gov/doc/releases/dr1/vac/full-shape-cosmo-params/).
It constructs a separate model for each row and writes the critical
and matter densities today and the angular diameter distance at the
requested redshift. The ECSV file retains units, row order, weights
and repeated samples. The default 256 draws are a quick check. These
radiation-free projections are illustrative and do not reproduce the
full sampled cosmologies or establish chain convergence.

The following downloads a 249 MB chain and checks the two output files.

```sh
out=$(mktemp -d)
base=https://data.desi.lbl.gov/public/dr1/vac/dr1/full-shape-cosmo-params/v1.0/cobaya/base
sample=desi-reptvelocileptors-fs-bao-all_schoneberg2024-bbn_planck2018-ns10
curl -fsSL "$base/$sample/chain.1.txt" -o "$out/chain.1.txt"
echo "a0ec1857d1c69fb0b8011862dcf6ed3a6a0b587de54e86d71d92e9c8e42b7142  $out/chain.1.txt" | sha256sum --check
uv run --locked --no-sync python examples/desi_models.py "$out/chain.1.txt" --output "$out/stock.ecsv"
uv run --locked --no-sync python -m rastropy --scope flat-models --audit \
  examples/desi_models.py "$out/chain.1.txt" --output "$out/scoped.ecsv"
cmp "$out/stock.ecsv" "$out/scoped.ecsv"
```

For other sizes or redshifts, pass the same `--rows` and `--redshift`
arguments to both scripts. See [the constructor requirements](cosmology.md#constructing-many-flat-models).
The [density benchmark](benchmarks/development280/METHOD.md) measures
a separate calculation with weighted quantiles. It excludes the distances
and ECSV output in this example.

To save `h`, Hubble distance and Hubble time as three additional
columns, use the same downloaded samples and enable both scopes.

```sh
uv run --locked --no-sync python examples/desi_models.py "$out/chain.1.txt" \
  --include-scales --output "$out/stock-scales.ecsv"
uv run --locked --no-sync python -m rastropy --scope flat-models \
  --scope hubble-scales --audit examples/desi_models.py "$out/chain.1.txt" \
  --include-scales --output "$out/scoped-scales.ecsv"
cmp "$out/stock-scales.ecsv" "$out/scoped-scales.ecsv"
```

The [property guide](cosmology.md#lazy-hubble-quantities) describes
the first-access checks and per-model cache.

## Observatory and spacecraft positions

The [observatory example](../examples/observatory_sites.py) uses Astropy's
`SiteRegistry.from_json` to construct an independent location for each
site. The [Fermi example](../examples/fermi_earth.py) reads the geographic
columns of a Fermi LAT spacecraft table and writes a new FITS table.
Here are commands to run both examples with and without the
[`geodetic` scope](coordinates.md#earth-fixed-positions).

```sh
out=$(mktemp -d)
sites=https://raw.githubusercontent.com/astropy/astropy-data/268364ef8954367a4d3defadd6bf5fc8b1445542/coordinates/sites.json
ft2=https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/spacecraft/lat_spacecraft_weekly_w510_p310_v001.fits
curl -fsSL --retry 3 "$sites" -o "$out/sites.json"
curl -fsSL --retry 3 "$ft2" -o "$out/w510.fits"
uv run --locked python examples/observatory_sites.py "$out/sites.json" "$out/stock.ecsv"
uv run --locked python -m rastropy --scope geodetic --audit examples/observatory_sites.py "$out/sites.json" "$out/fast.ecsv"
cmp "$out/stock.ecsv" "$out/fast.ecsv"
uv run --locked python examples/fermi_earth.py "$out/w510.fits" -o "$out/stock.fits"
uv run --locked python -m rastropy --scope geodetic --audit examples/fermi_earth.py "$out/w510.fits" -o "$out/fast.fits"
cmp "$out/stock.fits" "$out/fast.fits"
```

A fresh launch can include an extra conversion for the built-in Greenwich
site during import. The example exports 113 registry records. The LAT
example treats longitude and latitude as geodetic degrees and altitude
as WGS84 height in metres at the start of each interval. Its output is
Earth-fixed. The inertial `SC_POSITION` column uses a different frame.

For the same spacecraft script you can also speed up
[copying retained FITS columns](fits-columns.md#keeping-columns-after-a-fits-file-closes).
This scope has to cover file close. Use the paths above and a fresh destination.

```sh
uv run --locked python -m rastropy --scope geodetic --scope fits-close --audit examples/fermi_earth.py "$out/w510.fits" -o "$out/both.fits"
cmp "$out/stock.fits" "$out/both.fits"
```

On the qualified build the audit shows a geodetic conversion and a
Rust copy for the binary table. The earlier invocation enables only the
geodetic scope.

## Advance Gaia positions to a new epoch

Use the [Gaia example](../examples/gaia_motion.py) for the no-distance
propagation of ICRS directions. It requires a `GAIA` binary table,
`TIMESYS=TCB`, `RADESYS=ICRS`, a Julian year in `REFEPOCH`, an unscaled
signed 64-bit `SOURCE_ID` and binary64 `RA` and `DEC` in degrees plus
`PMRA` and `PMDEC` in mas/yr. The input RA rate includes cos(dec).
The output preserves IDs and order, with positions at the requested epoch.

The following compares a public 131,072-source subset. It downloads
the required byte ranges from the first tile only. Catching ERFA
warnings about missing distances is up to your application.

```bash
out=$(mktemp -d)
study=docs/benchmarks/development365
PYTHONPATH="$PWD" uv run --locked --extra parquet python -B "$study/stage.py" "$out/cache" "$out/data" medium
uv run --locked python examples/gaia_motion.py "$out/data/medium.fits" -o "$out/orig.fits"
uv run --locked python -m rastropy --scope space-motion --audit examples/gaia_motion.py "$out/data/medium.fits" -o "$out/fast.fits"
cmp "$out/orig.fits" "$out/fast.fits"
```

See the [scope and version limits](coordinates.md#stellar-proper-motion).
The [paired benchmark](benchmarks/development365/METHOD.md) uses the
Lightkurve 2.6.0 helper for the FITS job. That separate environment is
required only for the `--lightkurve` option.


## SDSS redshifts and distances

The [SDSS example](../examples/sdss_cosmic_time.py) uses a curved
`LambdaCDM` model. With `SDSS_CATALOGS` pointing at the verified
[original files](benchmarks/development366/METHOD.md#catalogs-and-inputs),
try the following on the DR12Q superset. Use `Z_VI` or `Z_PIPE` with
`--paired` to keep the same spectra in both runs. The example retains
all classes of targets passing the numeric redshift cuts.

```sh
out=$(mktemp -d)
input="$SDSS_CATALOGS/Superset_DR12Q.fits"
example=examples/sdss_cosmic_time.py
uv run --locked --python 3.12 python "$example" "$input" --field Z_VI --paired -o "$out/direct.fits"
uv run --locked --no-sync python "$example" "$input" --field Z_VI --paired --unique -o "$out/grouped.fits"
uv run --locked --no-sync python -m rastropy --scope curved-distances --audit \
    "$example" "$input" --field Z_VI --paired -o "$out/scoped.fits"
cmp "$out/direct.fits" "$out/grouped.fits"
cmp "$out/direct.fits" "$out/scoped.fits"
```

`--unique` is a separate, original Astropy strategy that computes only
once per distinct measured value and reconstructs the input order. The
scope accepts the original full array. [Supported model parameters,
input shapes and warnings](cosmology.md#curved-lambdacdm-distances)
determine whether an integral can run in Rust.

## Collecting ZTF coordinates

For two lists of numbers, use `--scope angle-lists`. The
[cone search](../examples/ztf_angle_lists.py) reads the first 16,384
object positions and saves 12,799 within 2° of the example ICRS center.
Set `ZTF_CATALOG` to the [verified DR24 partition](benchmarks/development361/METHOD.md).
The example imports Astropy directly. Run these commands on CPython 3.12.

```sh
out=$(mktemp -d)
uv run --locked --extra benchmark-data python examples/ztf_angle_lists.py "$ZTF_CATALOG" "$out/stock.fits"
uv run --locked --extra benchmark-data python -m rastropy --scope angle-lists --audit examples/ztf_angle_lists.py "$ZTF_CATALOG" "$out/scoped.fits"
uv run --locked --extra benchmark-data python examples/ztf_angle_lists.py "$ZTF_CATALOG" "$out/array.fits" --array
cmp "$out/stock.fits" "$out/scoped.fits" && cmp "$out/stock.fits" "$out/array.fits"
```

The audit should show one numeric list for Longitude and one for Latitude.
Add `--size large` or `--size super` to each call to use 131,072 or
899,259 objects. When you control the input, the `--array` example
keeps the columns together at the same float64 precision.

Use `--scope quantities` to collect individual sky positions. With the
[verified DR24 archive](benchmarks/development342/METHOD.md), run

```sh
uv run --locked --extra benchmark-data python examples/ztf_positions.py "$ZTF_CATALOG"
uv run --locked --extra benchmark-data python -m rastropy --scope quantities --audit examples/ztf_positions.py "$ZTF_CATALOG"
uv run --locked --extra benchmark-data python examples/ztf_positions.py "$ZTF_CATALOG" --array
```

The example prints the same three hashes for each route. Look for
`collection options` in the audit. The [timing charts](benchmarks/development342/README.md)
separate the constructor and complete catalog.

If a script constructs individual measurements in a loop, use
`uv run --locked python -m rastropy --scope quantities-scalars --audit script.py`.
This includes the collection scope. An audit entry for `Quantity.__new__`
with reason `scalar` or `scalar unit name` counts the individual numbers
handled by Rust. See [supported inputs](quantity-collection.md#creating-individual-measurements).

## Measuring projected pixel sizes

The [BASS example](../examples/legacy_pixel_scales.py) uses only NumPy
and Astropy. It reads CCD records from the [DR9 Legacy Surveys](https://www.legacysurvey.org/dr9/files/#survey-ccds-camera-dr9-fits-gz),
keeps records with no quality flags, builds two-axis TAN models and
writes two scales in arcseconds and one area in square arcseconds per
detector. These sizes describe the projection plane at the reference
pixel. Use the image WCS for questions involving optical distortion.

Run from the project root on Python 3.12. Both commands write new files.

```sh
file=survey-ccds-90prime-dr9.fits.gz
curl -fsSL --retry 3 "https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/$file" -o "$file"
echo "70f7ed15b0356de3fac65d10bbeaab8b989baa89106c469ad70e2b32505f2cd1  $file" | sha256sum -c -
uv run --locked python examples/legacy_pixel_scales.py "$file" original.fits --tier medium
uv run --locked python -m rastropy --scope wcs-axes --audit \
    examples/legacy_pixel_scales.py "$file" scoped.fits --tier medium
cmp original.fits scoped.fits
```

Use `medium`, `large` or `super` for 1,024, 16,384 or 132,312 accepted
records. Each eligible record gives one `column norms` event for scales
and one `axis metadata` event inside the area calculation. The
[timings](benchmarks/development360/README.md) omit audit logging.

For an existing script, call `utils.proj_plane_pixel_scales(w)` through
the `astropy.wcs.utils` module. A function imported by value before the
block retains the old binding. For a cube, pass `w.celestial` to get
only the two sky scales. See the [assumptions and fallback cases](benchmarks/development360/PROOF.md).

## Copying a sky projection

Run the [standalone example](../examples/wcs_copies.py) on CPython 3.12
with Astropy 7.2.4. It moves the reference pixel of a cutout and checks
that the original sky position is unchanged.

```sh
uv run --locked python examples/wcs_copies.py
uv run --locked python -m rastropy --scope wcs-copies --audit examples/wcs_copies.py
```

In your own code, start with an ordinary Astropy WCS. A call such as
`pixel_to_world` populates the coordinate metadata used in this example.

```python
import rastropy

original = w.deepcopy()
with rastropy.accelerate_wcs_copies():
    accelerated = w.deepcopy()
```

The scope preserves the C projection copy and avoids constructing a
temporary blank WCS. A `celestial components` entry in the audit means
Rust copied the cached coordinate metadata. A `direct initialization`
entry alone means Python handled the remaining fields. SIP and other
distorted projections use the ordinary Astropy path. For repeated calls,
put the scope around the loop. Use this scope on its own or alongside
Gammapy region copies. With `accelerate_frame_copies()` the outermost
copy scope takes precedence. See [the timing charts](benchmarks/development341/README.md)
and [the supported domain](benchmarks/development341/PROOF.md).

## Gammapy spectrum sensitivity

For an existing Gammapy 2.2 analysis with a shared source normalization
and ON/OFF spectra, the [sensitivity scope](benchmarks/development292/README.md)
can reuse predicted counts within each search. Install the optional
consumer dependencies in your project, then run the script as usual.

```sh
uv add --python 3.12 "gammapy==2.2" "astropy==7.2.4" "numpy==2.5.5" "scipy==1.18.1"
uv run python -m rastropy --scope gammapy-sensitivity --audit spectral_analysis.py
```

The scope can also enclose just the estimator call in Python.

```python
from rastropy import accelerate_gammapy_sensitivity, capture_dispatch

with capture_dispatch() as calls, accelerate_gammapy_sensitivity():
    flux_points = estimator.run(datasets=datasets)
print(calls)
```

Use one synchronous search at a time on the main thread. Keep exclusive
access to model and dataset state. The `rust` counts describe individual
normalization trials. A call with no supported trial can run entirely in
Gammapy. The [input contract](benchmarks/development292/PROOF.md) gives
the limits, including the single-model and cache assumptions.

### Updating blocks of fit parameters

For fits that frequently read or replace part of a covariance matrix,
add the [covariance scope](benchmarks/development314/README.md).
Use a fixed Gammapy 2.2 environment without Ray. Leave the import
system, working directory and installed packages unchanged while
the scope is open.

```sh
uv run python -m rastropy --scope gammapy-sensitivity --scope gammapy-covariance --audit spectral_analysis.py
```

The covariance scope also works on its own. The parameter group
must use the original Parameter objects. A changed block can clear
correlations with parameters outside the group. See the
[update rules and fallback behavior](benchmarks/development314/PROOF.md).

### Scanning a spectral normalization

The [offline example](../examples/gammapy_profile.py) uses the original
Gammapy `Fit.stat_profile` call. With the
[Gammapy 2.2 environment](benchmarks/development317/PROOF.md#recheck)
and the release extension in `src/rastropy`, compare all 12 values.

```sh
consumer=docs/benchmarks/development292/consumer
export PYTHONPATH="$PWD/src:$PWD"
out=$(mktemp -d)
"$consumer/.venv/bin/python" examples/gammapy_profile.py > "$out/stock"
"$consumer/.venv/bin/python" -m rastropy --scope gammapy-fits --audit \
  examples/gammapy_profile.py > "$out/scoped"
cmp "$out/stock" "$out/scoped"
```

For this spectrum expect one reference evaluation and 11 Rust calls.
The first evaluation checks the cached response against Gammapy.
Use the scope on the main thread with fixed counts, masks and response,
exclusive access to the datasets and no callbacks. See the
[assumptions and fallback rules](benchmarks/development317/PROOF.md).
To run the [Crab analysis](benchmarks/development317/METHOD.md) with
all three optimizations, add `--scope gammapy-fits` to the covariance
command above, before the script name.

### Sharing a spectral model

When several ON/OFF spectra share one `SkyModel` with a single scale
parameter, `datasets.models` can use Rust to copy the shared variance.
In Python use `with rastropy.accelerate_gammapy_covariance(shared_model=True):`.
On the command line, `gammapy-shared-model` includes covariance block
acceleration. This is the configuration in the
[complete Crab analysis](benchmarks/development320/README.md).

```sh
uv run python -m rastropy --scope gammapy-sensitivity --scope gammapy-shared-model \
  --scope gammapy-fits --audit spectral_analysis.py
```

Look for `gammapy.Datasets.models` with reason `shared variance` in the
audit output. The getter can replace the child covariance arrays and
update the normalization error. See [supported inputs and state checks](benchmarks/development320/PROOF.md)
before enabling the option.

### Batching sensitivity trials

For a fixed ON/OFF response, use the original Gammapy estimator and
opt into a grid within a single search. In Python this is
`with rastropy.accelerate_gammapy_sensitivity(batch=True):`.
The corresponding CLI scope includes the single-trial fallback.

Compare the [five-sigma example](../examples/gammapy_sensitivity.py)
with and without the scope using the [locked consumer](benchmarks/development292/consumer/pyproject.toml).
From the repository root, with a release extension in `src/rastropy`, run

```sh
consumer=docs/benchmarks/development292/consumer
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --project "$consumer" python examples/gammapy_sensitivity.py
uv run --locked --project "$consumer" python -m rastropy \
  --scope gammapy-sensitivity-grid --audit examples/gammapy_sensitivity.py
```

The output gives the fitted normalization. The second command adds a
dispatch report on standard error. Look for reason `grid` on the
`gammapy.ParameterSensitivityEstimator.ts_asimov` operation.
Counts include repeated calls at the solver's bracket endpoints.

With the [tutorial and H.E.S.S. files](benchmarks/development322/METHOD.md)
available, the full configuration is

```sh
uv run python -m rastropy --scope gammapy-sensitivity-grid \
  --scope gammapy-shared-model --scope gammapy-fits --audit spectral_analysis.py
```

Use the main thread, unmodified dependencies and exclusive access to
the model and observations throughout the search. Read the
[input and state requirements](benchmarks/development322/PROOF.md)
before enabling this experimental option.

### Fitting a flux point spectrum

[Run the example](../examples/gammapy_flux.py) to compare two fresh
27-bin spectra without downloading survey files. Use the locked
Gammapy environment and a release extension from the repository root.

```sh
uv sync --locked --python 3.12.16
uv run --locked --no-sync maturin develop --locked --release --skip-install
consumer=docs/benchmarks/development292/consumer
PYTHONPATH="$PWD/src" uv run --locked --project "$consumer" --python 3.12.16 python examples/gammapy_flux.py
```

The script checks the fitted parameters, covariance matrix, statistic
array, total and number of evaluations. It prints the spectral index,
chi-square and dispatch counts. An unsupported environment may run
entirely in Gammapy.

For your own data, keep the usual fit call inside the scope.

```python
from gammapy.modeling import Fit
import rastropy

with rastropy.accelerate_gammapy_fits(flux_points=True):
    result = Fit().run([flux_points_dataset])
```

Run default Minuit on the main thread with exclusive access to a single
dataset, fixed observations and a fixed, independent reference spectrum.
The first trial uses Gammapy. Eligible subsequent trials reuse the
reference fluxes or the likelihood interpolation coefficients until the
fit ends. The [Crab comparison](benchmarks/development332/README.md)
times six fits and both plots. See the [limits](benchmarks/development332/PROOF.md)
for the supported models and assumptions.

### Joint spectrum fits

The [example](../examples/gammapy_joint.py) scans the same 13 power-law
indices for four simulated ON/OFF observations. Each has its own exposure,
counts and mask. The script imports only NumPy and Gammapy. After the
[release build above](#fitting-a-flux-point-spectrum), run the same file
twice from the repository root.

```sh
consumer=docs/benchmarks/development292/consumer
out=$(mktemp -d)
uv run --locked --project "$consumer" --python 3.12.16 python examples/gammapy_joint.py > "$out/stock"
PYTHONPATH="$PWD/src" uv run --locked --project "$consumer" --python 3.12.16 python -m rastropy \
    --scope gammapy-shared-model --scope gammapy-joint --audit examples/gammapy_joint.py > "$out/scoped"
cmp "$out/stock" "$out/scoped"
```

The audit on standard error distinguishes accelerated calls from fallback.
On the pinned Linux build, Gammapy evaluated the first four likelihoods
and Rust the remaining 48. Rastropy reused 36 integrals. The files include
the statistic at every scan point and the restored parameter value.

Use the same two scopes with the usual `Fit().run(datasets)` for a joint
Minuit fit. Set `joint=True` on `accelerate_gammapy_fits` in Python.
The launcher leaves the separate flux point option off. The
[H.E.S.S. tutorial comparison](benchmarks/development333/README.md)
also enables flux points and batched sensitivity. See the [input and
state assumptions](benchmarks/development333/PROOF.md) before using
the scopes in your own analysis.

## Selecting energy bands from sky regions

The [example](../examples/gammapy_regions.py) makes a background map
from twelve circular sky regions and selects nine bands. It uses
synthetic counts and an explicit WCS. With a release build and the
[locked Gammapy environment](benchmarks/development292/consumer/uv.lock),
run both versions from the repository root.

```sh
export PYTHONPATH="$PWD/src:$PWD"
python_fit=docs/benchmarks/development292/consumer/.venv/bin/python
"$python_fit" examples/gammapy_regions.py
"$python_fit" -m rastropy --scope gammapy-regions --audit examples/gammapy_regions.py
```

Look for nine Rust calls labelled `CompoundSkyRegion`. When using
`Datasets` in a spectrum analysis, the same scope works around a loop
or a single energy selection.

```python
import rastropy

original = datasets.slice_by_energy(low, high)
with rastropy.accelerate_gammapy_regions():
    accelerated = datasets.slice_by_energy(low, high)
```

Gammapy selects the bins and constructs the new geometries. Rust copies
eligible circles and compound regions, including shared coordinates and
metadata. Explicit replacement regions pass through unchanged. Custom
copy hooks, cycles and unsupported cached state use Gammapy. See the
[copy contract](benchmarks/development338/PROOF.md) and
[measurements on H.E.S.S. data](benchmarks/development338/README.md).

## Fitting a shared source normalization

Run the [self-contained example](../examples/gammapy_minuit.py) after
building the release extension from the repository root.

```sh
consumer=docs/benchmarks/development292/consumer
uv sync --project "$consumer" --locked --python 3.12.16
PYTHONPATH="$PWD/src:$PWD" uv run --project "$consumer" --locked --no-sync python -m examples.gammapy_minuit
```

The example constructs four ON/OFF spectra twice and checks the fitted
normalization, objective, evaluation count and actual Rust dispatch.
On fresh inputs, replace `fit.optimize(datasets=spectra)` with the
following block.

```python
import rastropy

with (
    rastropy.accelerate_gammapy_covariance(shared_model=True),
    rastropy.accelerate_gammapy_fits(minuit_batch=True),
):
    result = fit.optimize(datasets=spectra)
```

Use the standard Minuit backend in one thread with no callbacks. The
observations must share a single source normalization. Minuit picks each
trial value. Rust batches eligible spectra at that value. The separate
`batch=True` switch applies to scans and confidence searches.
[Compare the measured fits](benchmarks/development351/README.md) and
[check eligibility](benchmarks/development351/PROOF.md).

## Scanning a shared source normalization

Use Gammapy’s `Fit.stat_profile` when several ON/OFF spectra share one
`ScaleSpectralModel`. Here `datasets` is a Gammapy `Datasets` containing
the observations. Set up independent copies of your inputs to benchmark
both versions from the same cache state.

```python
import numpy as np
from gammapy.modeling import Fit
import rastropy

scale = datasets.models[0].spectral_model
scale.norm.scan_values = np.linspace(0.45, 1.85, 25)
with (
    rastropy.accelerate_gammapy_covariance(shared_model=True),
    rastropy.accelerate_gammapy_fits(batch=True),
):
    profile = Fit().stat_profile(datasets=datasets, parameter=scale.norm)
```

Remove the two scopes to run the original method. The first trial
uses Gammapy. On eligible subsequent trials Rust combines observations
at one normalization, applies each mask separately and sums in dataset
order. The option also applies to SciPy confidence searches. Use one
thread without callbacks and leave all inputs fixed during each call.
See the [full conditions](benchmarks/development337/PROOF.md) and
[measurements for 4, 32 and 256 spectra](benchmarks/development337/README.md).

## Two distances from a lens posterior

The [lens example](../examples/lens_posterior.py) reads all 67,570
SDSS J1206+4332 samples, fits one two-dimensional Gaussian KDE and
evaluates 32 Hubble constants using Astropy angular diameter distances.
It writes the Hubble constant, deflector distance, time-delay distance
and log density. Use the example as a numerical diagnostic. The
[H0LiCOW analysis](https://arxiv.org/abs/1907.04869) has additional
data, priors and model assumptions.

From the repository root, use the original method name in lenstronomy
1.14.0. The [scope guide](cosmology.md#repeated-distance-likelihoods)
also covers the renamed method in 1.14.1.

```sh
uv sync --locked --python 3.12
out=$(mktemp -d)
data="$out/J1206_final.csv"
curl -fsSL https://raw.githubusercontent.com/shsuyu/H0LiCOW-public/57cf97357e16a94ba0065472bd4185cfbc604aa3/h0licow_distance_chains/J1206_final.csv -o "$data"
echo "bda60de628658ec43e95a812b8c43b9003acc51ede2b8fb745ce1b3c0acb8dab  $data" | sha256sum --check
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
uv run --locked --no-sync --with lenstronomy==1.14.0 python \
  examples/lens_posterior.py J1206 "$data" "$out/stock.txt"
uv run --locked --no-sync --with lenstronomy==1.14.0 python -m rastropy \
  --scope flat-models --scope hubble-scales --scope lensing-kde --audit \
  examples/lens_posterior.py J1206 "$data" "$out/scoped.txt"
cmp "$out/stock.txt" "$out/scoped.txt"
```

On an eligible build, the KDE audit shows one preparation and 31
reuses. Pass `RXJ1131` or `PG1115` with the corresponding
[observed file](benchmarks/development289/METHOD.md#real-two-distance-data)
to use a larger posterior.

## Stacking matched FITS catalogs

[Legacy Surveys DR9](https://www.legacysurvey.org/dr9/files/) publishes
photometric redshifts in the same order as its sweep catalogs.
The [example](../examples/legacy_photoz.py) checks `RELEASE`, `BRICKID`
and `OBJID` before calling `astropy.table.hstack`. It selects positive
median photo-z and positive r-band flux with a photo-z standard
deviation below 0.1. These example cuts exercise the code. Choose
scientific cuts for your analysis.

Download the matching northern [sweep](https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/sweep/9.0/sweep-180p045-190p050.fits)
and [photo-z table](https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/north/sweep/9.1-photo-z/sweep-180p045-190p050-pz.fits).
The pair is about 1 GB. Use a new directory for the outputs.

```sh
photo=sweep-180p045-190p050.fits
z=sweep-180p045-190p050-pz.fits
out=$(mktemp -d)
uv run --locked --no-sync python examples/legacy_photoz.py "$photo" "$z" "$out/stock.fits"
uv run --locked --no-sync python -m rastropy --scope hstack --audit examples/legacy_photoz.py "$photo" "$z" "$out/fast.fits"
cmp "$out/stock.fits" "$out/fast.fits"
```

Both commands keep 264,833 of 2,014,996 rows. Astropy preserves the
survey's nonstandard `nanomaggy` label and warns when writing those
FITS columns. With the supported stack the audit reports one
`table.hstack` call in Rust. To use less memory, add `--project` at
the end of each command. This selects 19 fields before stacking
instead of keeping all 129. Both versions save the same 16 fields.
See [stacking limits](benchmarks/development362/PROOF.md) and
[timings for both column choices](benchmarks/development362/README.md).

## Variability in a FITS catalog

The [visit example](../examples/visit_scatter.py) reads a single binary
table with an integer `objectid` and a floating `mag` column. Each ID
should refer to observations in one band. It computes five statistics per
object and explicitly transfers the magnitude unit to each output column.
Use different output paths for the two runs. Existing files are protected.

```sh
uv run python examples/visit_scatter.py visits.fits --output reference.ecsv
uv run python -m rastropy --scope tables-aggregate --audit \
    examples/visit_scatter.py visits.fits --output candidate.ecsv
cmp reference.ecsv candidate.ecsv
```

For the [masked statistics](grouped-statistics.md#missing-visits),
use at least 128 groups with a valid measurement in each. The example
reads with `memmap=False` so Astropy can construct the FITS column mask.
Smaller tables and unsupported inputs still run through Astropy.

## Copying tables with long provenance lists

Use the [metadata scope](metadata-copies.md) if your script makes independent
copies of spectra or catalogs with large lists or tuples of event IDs.

```sh
uv run python -m rastropy --scope metadata-copies --audit spectra.py
```

The audit counts nonempty dictionaries handled at Astropy copy sites.
A single call can include an entire sequence or delegate expensive objects
such as WCS to Python. Check [copy timings](benchmarks/development276/REPORT.md)
for your representation and include scope setup when timing short jobs.

## What the command preserves

* Arguments after the filename belong to the script, including a literal
  `--`. To run a filename beginning with a dash, put `--` before it.
  Working directory and environment variables follow the calling process.
* The launcher compiles the file's bytes, respecting Python source
  encodings. It creates a fresh `__main__` module, supplies the original
  script spelling in `sys.argv[0]` and sets `__file__` to an absolute path.
  The script directory replaces the module search path's initial
  entry unless safe path mode is enabled.
* By default the launcher prints no statistics. `--audit` appends one
  JSON record to standard error with counts from `capture_dispatch()`.
  An empty list means no dispatch was recorded. Some scopes use their
  own counters and nested capture contexts can receive calls instead.
  Compare scientific results separately. To measure speed, include both
  stock controls, disable auditing and use the [benchmark runner](benchmarks.md).
* The scopes exit before interpreter shutdown. Registered `atexit`
  functions can still see the script and its arguments. They execute
  outside the scopes. Abrupt process termination can bypass cleanup.

Use trusted source files on the main thread in a synchronous process.
The launcher already imported Rastropy and its dependencies. Import order,
loaded modules, `sys.orig_argv`, traceback frames, profiling hooks and
temporary binding identities can differ from direct Python execution.
Child processes, asynchronous tasks, custom import machinery, stdin,
packages and interactive shells are outside the supported script contract.
The [subprocess tests](../tests/test_script.py) compare observed behavior
on finite examples. They do not prove equivalence for arbitrary programs.

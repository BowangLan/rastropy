<img src="assets/icon.svg" width="64" height="64" alt="">

# Rastropy

Rastropy accelerates selected **Astropy** calculations in Rust. You can
import a function directly or keep existing Astropy imports and enable
a `with` block. Astropy handles inputs outside the supported range.

[Install with uv](#install-with-uv) · [Time two calls](#compare-on-your-computer) ·
[Compare common calls](#common-astropy-calls) · [Try your script](#run-an-existing-astropy-script) ·
[Ten projects](#how-fast-are-the-ten-projects) · [Eclipses](#what-changes-in-the-search) ·
[Bayesian Blocks](#try-bayesian-blocks) · [All charts](#benchmark-gallery)

## Astropy vs. Rastropy

The same Kepler flare search took **30.46 seconds with Astropy** and
**138 milliseconds with Rastropy**. Both found the same 5,974 candidates.
For a search that also reads and processes infrared exposures, the
whole job went from **920 to 208 milliseconds**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/method_overview/times-mobile.svg">
  <img src="docs/benchmarks/method_overview/times.svg" alt="Astropy to Rastropy. ZTF eclipse searches fell from 407.47 to 31.38 CPU minutes on 64 candidates and 197.86 to 19.81 on 33 binaries. Bayesian Blocks searches fell from 920 to 208 ms on WISE data, 17.94 min to 10.04 s on two million simulations, and 30.46 s to 138 ms on Kepler data.">
</picture>

[Compare the code and timing intervals](docs/benchmarks/method_overview/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/method_overview/compare.html)
and open it locally to switch clocks or explore the ten public projects.

These are five selected searches. In the broader
[ten-project comparison](#how-fast-are-the-ten-projects),
**one of ten** reached 100× end to end.

<details>
<summary>Times, speedups and links to each experiment</summary>

| Same work on one CPU | Astropy | Rastropy | Paired speedup |
|---|---:|---:|---:|
| [Search 64 Gaia candidates in ZTF photometry, CSV to CSV](docs/benchmarks/eclipse_budget/README.md) · CPU | 407.47 min | 31.38 min | **12.99× faster** |
| [Search 33 ZTF binaries](docs/benchmarks/bls_screen/README.md) · CPU | 197.86 min | 19.81 min | **9.99× faster** |
| [Search 823 infrared flare hosts from FITS to CSV](#how-fast-is-the-whole-infrared-search) · elapsed | 920 ms | 208 ms | **4.42× faster** |
| [Screen two million simulated light curves](#what-about-millions-of-short-light-curves) · elapsed | 17 min 56 s | 10.04 s | **107.35× faster** |
| [Find candidate flares in Kepler observations](#how-fast-is-bayesian-blocks) · CPU | 30.46 s | 138 ms | **223.03× faster** |

Each pair uses the same data and settings. The ZTF totals sum times
from several machines with one CPU per process. The simulations start
from prepared arrays. Speedups use paired measurements, so dividing
the displayed times can give a different value.

</details>

**What changes in Python?** For the flare searches, switch one import
and keep the arguments unchanged.

```diff
-from astropy.stats import bayesian_blocks
+from rastropy.stats import bayesian_blocks
```

For eclipse searches, [wrap the existing `model.power` call](#what-changes-in-the-search)
in `with rt.accelerate_transit_search(workers=1):`.

## Install with uv

Use **Linux x86-64, Linux ARM64 or Apple Silicon** with standard
CPython 3.11–3.13. Both previews include the compiled Rust extension.

| Your environment | What Rastropy accelerates | Install |
|---|---|---|
| Astropy 7.2.4 | Time series and the [other supported calls](#common-astropy-calls) | [Full preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-730d964) below |
| Astropy 8.0.3 | Bayesian Blocks and fast `BoxLeastSquares.power` only | [Time-series preview](docs/wheels.md#use-astropy-803) |

For the full preview, run these commands in an empty directory.

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-730d964/timeseries.txt
.venv/bin/rastropy doctor --probe
```

**How do I know Rust ran?** The [offline check](docs/profile.md#verify-the-installed-build)
compares five calls with Astropy. Three should run in Rust. Ten event
times and seven trial periods deliberately trigger Astropy fallback.
Match the printed native SHA-256 to the
[build records](docs/benchmarks/demo_local/v2/README.md#find-your-installation) to identify your build.

### Compare on your computer

Use the installed wheel to make a **side-by-side chart** for two
Astropy calls on 897 real ZTF measurements. The data come with the
wheel. Both commands work offline.

```sh
.venv/bin/rastropy demo --out my-times
.venv/bin/rastropy demo --check my-times
```

Open `my-times/compare.html`. Switch between CPU and elapsed time,
inspect the eclipse and see which calls ran in Rust.
[Download the chart for 18 installations](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/demo_local/installations.html)
and open it locally to choose a platform, Python and Astropy version.

| One Linux x86-64 build · CPU per call | Astropy 7.2.4 | Rastropy | Paired speedup |
|---|---:|---:|---:|
| `bayesian_blocks` · 33 boundaries | 80.42 ms | 0.338 ms | **238.78×** |
| `BoxLeastSquares.power` · 8,193 periods | 595.90 ms | 38.66 ms | **15.41×** |

This [Python 3.12 build check](docs/benchmarks/demo_local/v2/README.md)
includes scope entry and exit. With the same wheel on a
[fresh Linux runner](docs/benchmarks/demo_local/public/README.md),
the speedups were **151.2×** and **10.43×**. All 18 fresh installations
matched Astropy. Both methods were measurably faster on the 12 Linux
installations. All six macOS runs varied too much to quote a ratio.

The [demo](docs/benchmarks/demo_local/README.md) checks all boundaries
and all eight periodogram arrays. The periods are near a **known**
eclipse. See the [full search on 33 stars](#how-many-eclipsing-binaries-can-you-search-in-30-minutes)
for recovery with both complete bands.

<details>
<summary><strong>Build from source, check your platform or reproduce earlier previews</strong></summary>

Run your script with `.venv/bin/python`, or profile it with
`.venv/bin/rastropy profile analysis.py`. The profile runs the script,
including any file writes. See [installation options](docs/wheels.md)
for `pip`, a one-off `uv run` or adding the wheels to a locked project.

The wheels require glibc 2.28+ on Linux or macOS 11+ on Apple Silicon.
Dependencies can require a newer system. On unsupported platforms
the requirements file may skip every wheel. Check the output of
`rastropy doctor` before running your script.

<details>
<summary><strong>Build from Git or run the repository examples</strong></summary>

Building from Git requires Rust and a C compiler. To follow the
current branch in an existing project, run

```sh
uv add --python 3.12 "rastropy[timeseries] @ git+https://github.com/BowangLan/rastropy.git"
uv run rastropy doctor --probe
```

To try the repository examples from a checkout, run

```sh
git clone --depth 1 https://github.com/BowangLan/rastropy.git
cd rastropy
uv sync --python 3.12 --locked --extra timeseries
uv run --locked --no-sync rastropy doctor --probe
```

Keep the uv lockfile to reproduce the revision. Use a full clone for
historical benchmark checks that read earlier commits. Add
`--extra parquet` for optional Parquet examples.

</details>

The full source build supports Astropy 7.2 through 7.x. Its
`timeseries` extra selects **Astropy 7.2.4**. Both preview builds
use **NumPy 2.5.5** (2.4.6 on Python 3.11). The separate
[Astropy 8 build](docs/benchmarks/astropy8_replay/README.md)
uses stock Astropy for everything outside the two time-series
methods. Use standard floating-point settings.
Some paths also require particular CPU features.

Both previews use [`730d964`](https://github.com/BowangLan/rastropy/tree/730d964e29db5f0040efd771f47c5f72b6d80781).
They include the weighted and ARM64 eclipse optimizations. The
full build includes the [state restoration fix](docs/default-mean.md#declining-a-late-invalid-value)
for experimental binning. Full floating-point state parity remains open.

<details>
<summary>Reproduce the earlier preview measurements</summary>

To repeat the ZTF and WISE download checks with
[`c4cadf2`](https://github.com/BowangLan/rastropy/tree/c4cadf29df8933ca400925d7597bca636fa50e4f), use the earlier wheels
in a separate environment. They predate `rastropy demo`.

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-c4cadf2/timeseries.txt
.venv/bin/rastropy doctor --probe
```

Both previous builds matched the local Astropy in [18 fresh installations](docs/benchmarks/doctor_check/DOWNLOADS.md).
The WISE search found identical block boundaries on every machine.
Some candidate scores varied across machines even with the same wheel.
The [portable WISE example](docs/benchmarks/wise_platform/README.md)
lets you fit the same 11,076 visits with both libraries. Sharing the
prepared inputs reproduced the same file across all three platforms.

Use the [earlier Astropy 7 build](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-b6811fd)
in a separate environment to repeat the 97-star comparison.

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd/timeseries.txt
.venv/bin/rastropy doctor
```

All [nine earlier Astropy 7 downloads](docs/benchmarks/release_replay/README.md#results-from-the-public-downloads)
passed installation checks. On Python 3.12 each platform also
matched its installed Astropy on 6,535,967 periods
for J1637+4917. Transit times differed by at most
[1.2 picoseconds on this grid](docs/benchmarks/release_replay/README.md#how-big-was-the-arm-difference)
between ARM64 and x86-64. Both selected the same 15 observations. The linked wheels
include the [ARM64 correction](docs/benchmarks/arm_timeseries/README.md).
On Linux x86-64 the [Python 3.12 wheel replay](docs/benchmarks/release_replay/README.md#check-many-stars-on-linux-x86-64)
also matched the archived Astropy results on **97 stars and 1.22 billion
periods**. Rust handled 193 of 194 grids. One grid with invalid fits
went to Astropy. The timings above used Linux x86-64.

The [comparison on three platforms](docs/benchmarks/astropy8_cost/README.md)
used the [earlier Astropy 8 preview](https://github.com/BowangLan/rastropy/releases/tag/timeseries8-20261221-7e4200f).
It ran the same infrared
search **4.32× faster on Linux x86-64**, **5.05× on Linux ARM64**
and **3.87× on Apple Silicon** by CPU time. For the same 6.54 million
eclipse periods, the gains were 13.34× and 1.09× on the two Linux
hosts. The Apple eclipse repeats were too variable to quote a ratio.
All nine installations agreed with their local Astropy references.

</details>

**Running on ARM64?** The [ARM64 Rust optimization](docs/benchmarks/arm_bls/README.md)
skips windows that cannot beat the best eclipse fit. In a separate test
on Linux ARM64 the same search took **202.76 CPU seconds with Astropy**,
**186.50 with the earlier preview** and **50.15 with the new build**
(**4.04× faster** than Astropy). Both tied peaks and the same 15
observations survived. The new Apple Silicon times varied too much
to quote a speedup.

<details>
<summary>Compare Astropy, the earlier preview and the new ARM64 build</summary>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/arm_bls/comparison-mobile.svg">
  <img src="docs/benchmarks/arm_bls/comparison.svg" alt="The ARM64 search took 202.76, 186.50 and 50.15 CPU seconds on Linux and 135.67, 128.97 and 28.30 on Apple Silicon. The Apple repeats were unstable.">
</picture>

[Compare rounds and clocks](docs/benchmarks/arm_bls/README.md) ·
[Check the peak, intervals and memory](docs/benchmarks/arm_bls/REPORT.md)

</details>

<details>
<summary>Would moving the same search to another CPU change which observations fall inside an eclipse?</summary>

In a separate weighted search of **897 observations**, the same 16
fell inside the winning eclipse on all three platforms. Astropy and
Rastropy matched on every trial on each host. Comparing x86 and ARM,
**449 of 12,740,073 trials** changed which observations fell inside.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/doctor_check/windows-mobile.svg">
  <img src="docs/benchmarks/doctor_check/windows.svg" alt="At one trial, 43 measurements fall in both windows, four appear only on x86 and three only on ARM. Both fits used the same 48 observations.">
</picture>

[What changed and why](docs/benchmarks/doctor_check/PHASE.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/doctor_check/compare.html)

</details>

</details>

## Common Astropy calls

**10 of 11 common calls were faster on the inputs below.** The
speedups ranged from **1.27×** for `Table.read` to **27.84×** for
`fits.info`. The scalar `Quantity` loop took **15% more time** with
the default collection scope. A [three-way comparison](docs/benchmarks/development379/README.md)
found **2.60×** for creating and collecting 4,096 objects with
`scalars=True`. The scalar loop alone failed its repeat checks.
None of these 11 cases reached 100×. Among
[ten project workflows](#how-fast-are-the-ten-projects), one did.

Here’s the change for `fits.getval`. Reading the detector name from
15 JWST files took **13.85 ms with Astropy** and **0.689 ms with
Rastropy**. Both versions read each file once.

```python
from astropy.io import fits
import rastropy as rt

# paths is a list of local JWST FITS files.
original = [fits.getval(path, "DETECTOR") for path in paths]

with rt.accelerate_fits_getval():
    fast = [fits.getval(path, "DETECTOR") for path in paths]

assert fast == original
```

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py)
builds the header to look up the keyword. [Rastropy](src/rastropy/_fits_getval.py)
uses [Rust](rust/src/fits_getval.rs) to read a simple value directly
from a supported primary header. For example, a header missing
`EXTEND` goes through Astropy. The block restores the original
function on exit.

**Shorter bars are faster.** Each row compares the same inputs on
one CPU. Blue is Astropy. Red shows the Rastropy function to put
after `with rt.` and the time for the whole block.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development378/overview-mobile.svg">
  <img src="docs/benchmarks/development378/overview.svg" alt="Paired speedups for 11 common calls. fits.open 2.27×, Table.read 1.27×, fits.getdata 1.74×, Table 4.67×, fits.getheader 10.52×, SkyCoord 3.51×, fits.getval 20.01×, WCS 3.70×, fits.info 27.84×, scalar Quantity 0.87× (slower), Unit 11.47×.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development378/compare.html)
and open it locally to see the code side by side, sort by speedup
or show time saved. [Read the numbers as a table](docs/benchmarks/development378/REPORT.md) ·
[Find the Rust implementation](docs/benchmarks/development378/README.md)

We picked these calls from [public notebooks and libraries](docs/benchmarks/development378/SOURCES.md)
before timing them. The names appear in 184 of 214 notebooks with
direct calls. Only 29 use the measured argument forms throughout.
Those counts describe code in the sample. They don’t tell us how
many astronomers would see the same speedups.

<details>
<summary><strong>See more calls, including time spent on file I/O, and compare the code</strong></summary>

### How much of the speedup survives file I/O?

For the 750,414-row SDSS DR16Q catalog, building an image from a
table header was **11.83× faster**. The full job went from **486 ms to
303 ms** and wrote 20 byte-identical FITS maps.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development357/intro-mobile.svg">
  <img src="docs/benchmarks/development357/intro.svg" alt="DR16Q main median times for Astropy and Rastropy. Header.strip() 8.745 ms vs 0.187 ms, 47.15×. fits.PrimaryHDU(…) 10.047 ms vs 0.853 ms, 11.83×. Catalog → 20 FITS maps 486.474 ms vs 303.176 ms, 1.61×.">
</picture>

**Shorter bars are faster.** Compare blue (Astropy) and red (Rastropy)
within a row. The first row times a header edit. The second includes
that edit in the image constructor. The last includes reading, binning
and writing the files. Speedups are medians of paired runs.

### What changes in my code?

Try both calls on a small example. The chart above uses the larger
SDSS input.

```python
import numpy as np
from astropy.io import fits
import rastropy as rt

image = np.zeros((64, 128), dtype="i4")
columns = [fits.Column(name=f"Z{i}", format="D") for i in range(8)]
table = fits.BinTableHDU.from_columns(columns)

# Original Astropy
original = fits.PrimaryHDU(image, header=table.header)

# Rastropy runs the header copy and edit in Rust.
with rt.accelerate_fits_header_copies(), rt.accelerate_fits_header_edits():
    fast = fits.PrimaryHDU(image, header=table.header)

assert fast.header.tostring() == original.header.tostring()
```

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/header.py#L1567-L1617)
removes structural cards one at a time and updates their positions after
each removal. [Rastropy](src/rastropy/_fits_header_copy.py) copies the
cards and [updates positions](src/rastropy/_fits_header_edits.py) in [one Rust pass](rust/src/fits_header_copy.rs).
Astropy builds the HDU and writes the file in both runs.

[Run the same script](docs/scripts.md#build-images-from-a-table-header) ·
[Compare three catalogs](docs/benchmarks/development357/README.md) ·
[Inspect the timing intervals](docs/benchmarks/development357/REPORT.md)

**How often is it 100× faster?** [One of ten selected projects](#how-fast-are-the-ten-projects)
cleared 100×. The share of all astronomers’ workflows is unknown.
The [JWST example](#how-fast-is-reading-fits-keywords) shows why the
baseline matters. Grouping exposures from a fixed archive ran **128.2×**
as fast as repeated `fits.getval` calls and **2.59×** as fast as reading
each Astropy header once.

### How fast is each Astropy call?

The red line names the Rastropy block to use. The caption explains
what Rust does. A dot marks the end of a very short bar.

<picture>
  <source media="(max-width: 640px)" srcset="assets/method-timings-mobile.svg">
  <img src="assets/method-timings.svg" alt="Astropy call and Rastropy scope, with speedup over stock Astropy. TESS WCS with accelerate_wcs_headers 10.23×, Kepler series.loc with accelerate_index_lookup 245.96×, NANOGrav Time with accelerate_time_scales 116.74×, SDSS jackknife mean with accelerate_jackknife 529.55×, ordered TimeSeries with accelerate_time_order 5.45×. The same scope on shuffled times uses Astropy’s sort and gives 1.00×.">
</picture>

A 10× speedup saves 90% of the original time. In the last two rows,
ordered timestamps take a faster path and shuffled timestamps fall back
to Astropy’s sort.

<details>
<summary>Find the Rastropy block and Rust implementation for each call</summary>

Keep the original call inside the corresponding `with rastropy.…():`
block. The links explain which inputs can use Rust.

| Original call | Rastropy scope | Work done in Rust |
|---|---|---|
| `ccd.multiply(gain)` | [`accelerate_uncertainties(ccd_arithmetic=True)`](docs/benchmarks/development328/README.md) | Multiply both pixels and their independent errors |
| `fits.PrimaryHDU(image, header=h)` | [`accelerate_fits_header_copies()` and `accelerate_fits_header_edits()`](docs/benchmarks/development357/README.md) | [Copy and strip structural cards](rust/src/fits_header_copy.rs) |
| `fits.getval(path, "GRATING")` | [`accelerate_fits_getval()`](docs/fits-images.md#reading-one-keyword-from-each-exposure) | [Scan the primary header](rust/src/fits_getval.rs) and read a simple string directly |
| `fits.open(path)` | [`accelerate_fits_open()`](docs/fits-images.md#opening-an-image-once) | [Read image dimensions and offsets](rust/src/fits_getheader/info.rs) for [Astropy’s lazy HDUs](src/rastropy/_fits_open.py). Astropy owns the file and pixels. [Compare both calls](#should-i-open-the-file-once) |
| `ZScaleInterval().get_limits(image)` | [`accelerate_image_limits()`](docs/image-limits.md#zscale-display-limits) | [Select valid pixels](rust/src/zscale.rs) for [Astropy’s contrast fit](src/rastropy/_zscale.py). [Compare the fit and the full PNG job](#how-fast-is-zscale) |
| `fits.getdata(path, ext=1)` | [`accelerate_fits_getdata()`](docs/fits-images.md#reading-image-arrays) | [Locate the image in Rust](rust/src/fits_getheader/info.rs) and let [Astropy map or copy its pixels](src/rastropy/_fits_getdata.py). [Compare both](#how-fast-is-reading-fits-images) |
| `fits.getdata(path)` on unsigned CCD data | [`accelerate_fits_getdata(unsigned=True)`](docs/fits-images.md#reading-unsigned-images) | [Check the FITS offset](rust/src/fits_getheader/info.rs) and [decode signed storage into unsigned pixels](rust/src/fits_image.rs). [Compare JWST, M13 and Palomar](#how-fast-is-reading-unsigned-fits-data) |
| `fits.getheader(path, ext=1)` | [`accelerate_fits_getheader()`](docs/fits-images.md#reading-editable-headers) | [Check file layout and scan the cards](rust/src/fits_getheader.rs) for [fresh, editable headers](#how-fast-is-reading-editable-fits-headers) |
| `fits.info(path)`, `fits.info(path, output=False)` | [`accelerate_fits_info()`](docs/fits-images.md#printing-fits-summaries) | [Count cards and read dimensions and formats](rust/src/fits_getheader/info.rs) for every HDU. Astropy prints the summary or returns tuples |
| `w.celestial`, `utils.proj_plane_pixel_scales(w)` | [`accelerate_wcs_axes()`](docs/benchmarks/development360/PROOF.md) | [Restore selected axis metadata or calculate column norms](rust/src/wcs_axes.rs) |
| `SkyCoord(ra, dec, unit="deg")` | [`accelerate_angle_lists()`](docs/benchmarks/development361/README.md) | [Collect two Python lists](rust/src/angle_lists.rs) before Astropy builds the frame |
| `EarthLocation.from_geodetic(lon, lat, h)` | [`accelerate_geodetic()`](docs/coordinates.md#earth-fixed-positions) | [Convert geographic coordinates and heights to Earth-fixed x, y, z](rust/src/geodetic.rs) |
| `m.lookback_time(z)`, `m.comoving_distance(z)`, `m.absorption_distance(z)` | [`accelerate_curved_distances()`](docs/cosmology.md#curved-lambdacdm-distances) | [Integrate a LambdaCDM model at catalog redshifts](rust/src/curved_distance.rs) |
| `stars.apply_space_motion(new_obstime=t)` | [`accelerate_space_motion()`](docs/coordinates.md#stellar-proper-motion) | [Convert positions and proper motions for ERFA](rust/src/space_motion.rs) |
| `WCS(header)` | [`accelerate_wcs_headers()`](docs/benchmarks/development304/README.md) | [Prepare the image header](rust/src/wcs_header.rs#L256) |
| `table.add_index("name")` | [`accelerate_column_sort()`](docs/benchmarks/development350/README.md) | [Order nearly sorted byte strings](rust/src/index_order.rs) |
| `hstack([photometry, redshifts])` | [`accelerate_hstack()`](docs/benchmarks/development362/README.md) | [Resolve duplicate names and copy row-matched columns](rust/src/hstack.rs) |
| `Table(records)`, `QTable(records)` | [`accelerate_table_records()`](docs/table.md#copying-columns-from-structured-arrays) | [Copy many fields at once](rust/src/hstack.rs#L128) from a structured NumPy array or FITS record |
| `hdus.close()` | [`accelerate_fits_close()`](docs/fits-columns.md#keeping-columns-after-a-fits-file-closes) | [Copy retained binary fields](rust/src/hstack.rs) when Astropy releases a mapped record |
| `Table.read(path)` | [`accelerate_fits_tables()`](docs/benchmarks/development349/README.md) | [Check packed fields for missing values](rust/src/fits_valid.rs) |
| `Table.read(path, hdu=…)` or `Table.read(path)` | [`accelerate_fits_tables(masks=True)`](docs/benchmarks/development377/README.md) | [Build numeric masks](rust/src/fits_masks.rs) even when a field contains NaNs |
| `rows.write(path)` | [`accelerate_fits_tables()`](docs/benchmarks/development346/README.md) | [Pack numeric and byte string columns into FITS records](rust/src/fits_pack.rs) |
| `table.loc_indices[names]` | [`accelerate_index_lookup()`](docs/benchmarks/development345/README.md) | [Find matching rows for ASCII catalog names](rust/src/index_lookup.rs#L267) |
| `table.loc[names]`, `table.loc[ids]` | [`accelerate_index_lookup()` and `accelerate_indexed_slicing()`](docs/benchmarks/development348/README.md) | Reuse the [Rust search result](rust/src/index_lookup.rs) for slicing |
| `table[positions]` | [`accelerate_indexed_slicing()`](docs/benchmarks/development347/README.md) | [Gather packed records](rust/src/record_gather.rs) and [update the copied index](rust/src/index_dense.rs) |
| `series.loc[keys]` | [`accelerate_index_lookup()`](docs/benchmarks/development303/README.md) | [Look up times in a prebuilt index](rust/src/index_lookup.rs#L475) |
| `Time(…).to_value(…)` | [`accelerate_time_scales()`](docs/time-scales.md#julian-dates-in-text-columns) | [Convert decimal MJD text to JD text](rust/src/time_text.rs#L290) |
| `stats.jackknife_stats(x, np.mean)` | [`accelerate_jackknife()`](docs/statistics.md#delete-one-jackknife) | [Compute leave-one-out means](rust/src/jackknife.rs#L44) |
| `SkyCoord(lines, unit="deg")` | [`accelerate_angle_parsing()`](docs/angle-parsing.md#combined-sky-positions) | Parse pairs of decimal coordinates |
| `SkyCoord(names, unit=(u.hourangle, u.deg))` | [`accelerate_angle_parsing()`](docs/benchmarks/development324/README.md#sdss-quasar-names) | Parse compact J-prefixed names |
| `TimeSeries(time=t)` | [`accelerate_time_order()`](docs/benchmarks/development303/ORDER.md) | Check whether times are already sorted |

To see which calls used Rust or fell back, add
`rastropy.capture_dispatch() as calls` to the `with` statement and
inspect `calls` afterward. See the [Kepler lookup example](docs/benchmarks.md#astropy-methods-and-rastropy-scopes).

</details>

<details>
<summary>See the original and accelerated Kepler lookup and TESS header code</summary>

For **2,088 Kepler events** in a prepared time index, the lookup took
**2.62 s with Astropy and 10.64 ms with Rastropy**.

```python
import rastropy

original = series.loc[keys]             # Astropy       2.62 s
with rastropy.accelerate_index_lookup():
    accelerated = series.loc[keys]      # Rastropy     10.64 ms
```

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/index.py#L1155-L1207)
searches for each time in a Python loop. [Rastropy](src/rastropy/table/_time_lookup.py)
sends all the times to [one Rust call](rust/src/index_lookup.rs#L475).
Astropy builds the result in both cases.

That lookup was **245.96×** faster. A [separate file benchmark](#how-long-does-each-file-job-take)
that reads 17 FITS files, builds the series, selects events and writes ECSV
measured **19.73×**. Those runs used different CPUs, so compare each with
its own Astropy baseline.

For the TESS header, `WCS(header)` took **8.286 ms with Astropy**
and **0.807 ms with Rastropy**. Rust prepares the FITS cards and
distortion coefficients. Astropy still constructs the sky projection.

```python
from astropy.wcs import WCS
import rastropy

# Use the same astropy.io.fits.Header for both calls.
original = WCS(header)                  # Stock Astropy
with rastropy.accelerate_wcs_headers():
    accelerated = WCS(header)           # Same call with Rastropy
```

</details>

### How much faster is the whole job?

**Dots show the call alone. Squares show the job with file I/O.**
Each step to the right is a tenfold speedup. The two benchmarks use
separate runs on different hosts and can have different inputs.

<picture>
  <source media="(max-width: 640px)" srcset="assets/survey-speedups-mobile.svg">
  <img src="assets/survey-speedups.svg" alt="Rastropy speedups over Astropy for the call alone and a related file job. TESS WCS with accelerate_wcs_headers 10.23× and 2.73×. Kepler series.loc with accelerate_index_lookup 245.96× and 19.73×. NANOGrav Time with accelerate_time_scales 116.74× and 55.00×. SDSS jackknife mean with accelerate_jackknife 529.55× and 58.55×.">
</picture>

**Try the interactive charts.** Download [four surveys](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/quick-compare.html)
or [all 514 comparisons](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/compare.html)
and open the saved HTML in your browser. Both work offline. Search the
[full dashboard](docs/compare.html) by method, scope, survey or project.
Expand a row for its timing interval and source report. In 414 examples,
blue marks the original call and red marks the same call with Rastropy.

<details>
<summary>Compare the four jobs in seconds and milliseconds</summary>

### How long does each file job take?

Compare the bars within each row. Each pair reads the same local files
and writes the same output format.

<picture>
  <source media="(max-width: 640px)" srcset="assets/file-timings-mobile.svg">
  <img src="assets/file-timings.svg" alt="File-to-file speedups over stock Astropy. TESS sky footprints with accelerate_wcs_headers 2.73×, Kepler event selection with accelerate_index_lookup 19.73×, NANOGrav date conversion with accelerate_time_scales 55.00× and SDSS estimates with accelerate_jackknife 58.55×.">
</picture>

Each speedup is the median of paired runs after warm-up on one CPU.
The [benchmark guide](docs/benchmarks.md#astropy-methods-and-rastropy-scopes)
links the calls, input sizes, measured revisions and confidence intervals.
Explore [three SDSS sample sizes](#how-does-the-sdss-job-scale),
[smooth a radio cube](docs/benchmarks/development315/README.md) or
[compare a complete image mosaic with its final pass](#where-does-the-time-go-in-an-image-mosaic).
For detector data, see [how 24 FITS frames become color images](#how-fast-is-displaying-a-fits-image).

</details>

### Why does the same call have different speedups?

These are the **same 324,424 SDSS spectra**. Only the redshift column
changes. The visual estimates (`Z_VI`) have 4,835 distinct values. The
pipeline estimates (`Z_PIPE`) have 316,538. Rust can reuse an integral
when it sees exactly the same redshift again during a call.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development366/matched-mobile.svg">
  <img src="docs/benchmarks/development366/matched.svg" alt="Astropy versus Rastropy for 324,424 spectra. lookback_time took 1,619.111 vs 3.305 ms with visual redshifts, 490.29×, and 1,623.986 vs 91.147 ms with pipeline redshifts, 17.80×. The full file jobs sped up 50.77× and 10.66× respectively.">
</picture>

```python
from astropy.cosmology import LambdaCDM
import rastropy as rt

# z is the selected array of redshifts. Use a fresh model for each run.
model = LambdaCDM(70.0, 0.3, 0.65, Tcmb0=2.7255)
original = model.lookback_time(z)
model = LambdaCDM(70.0, 0.3, 0.65, Tcmb0=2.7255)
with rt.accelerate_curved_distances():
    fast = model.lookback_time(z)
```

The first two rows time `lookback_time` on a prepared model. Each file
job also reads and filters the catalog, builds the model, calculates two
distances and writes the results. For `Z_VI`, grouping repeated values
in Astropy first cuts the job from **4.364 s to 152 ms**. Rastropy takes
**86 ms**, or **1.76×** faster than that grouped version. All three
write identical FITS bytes.

[Compare all five samples](docs/benchmarks/development366/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development366/compare.html) ·
[See the measured calls](examples/sdss_cosmic_time.py)

</details>

## Run an existing Astropy script

Keep your Astropy imports. Run the script **once** to see which calls
take time and which scopes may help. The profiler writes its report
to standard error. Your script still writes its usual outputs.

```sh
uv run rastropy profile analysis.py
```

For example, the [ZTF walkthrough](docs/profile.md#try-it-on-public-ztf-observations)
fits 84 light curves from 33 published binaries. Profiling
[the original script](examples/ztf_blocks.py) suggests `bayesian-blocks`.
With that scope, 82 fits ran in Rust. Astropy handled the two curves
with just one observation. Both saved identical CSV files. The
[timing chart and checks](docs/benchmarks/adoption/README.md) show
why the benchmark withheld a speedup claim for this run.

```sh
uv run rastropy --scope bayesian-blocks --explain analysis.py
uv run rastropy --scope polynomial-fits --audit analysis.py spectrum.fits
uv run rastropy --help
```

Pass script arguments after the filename. Omit `--audit` for the script's
usual output. The [script guide](docs/scripts.md) includes a runnable
[SDSS example](examples/sdss_trend.py), combined scopes and limitations.

### Time your own script

For a **repeatable** script, the following command tries the most
expensive matching scope automatically. It executes the script up to
22 times in fresh processes. Use absolute input paths, relative
output names and no external side effects.

```sh
uv run rastropy profile --compare my-comparison analysis.py
```

Open `my-comparison/compare.html` for the timings, decisions and
output checks. [What the profiler sees](docs/profile.md) explains
how to select a different scope and when a speedup is withheld.

<details>
<summary><strong>Try FITS, WCS and a local benchmark of 23 calls</strong></summary>

For existing scripts that create many `astropy.wcs.WCS` objects from
celestial image headers, use `--scope wcs-headers`. The
[TESS footprint example](examples/tess_footprints.py) writes sky
corners to ECSV. The [constructor contract](docs/wcs.md#reading-image-headers)
describes supported TAN, TAN-SIP and SIN images.

For sky axes and projected pixel sizes, use `--scope wcs-axes`.
The [WCS guide](docs/benchmarks/development360/PROOF.md) shows which
calculations still use WCSLIB, NumPy and Astropy.

The [script benchmark](docs/script-benchmark.md)
produces a chart and checks output bytes in fresh Python processes. Use a
repeatable script, absolute input paths and relative output names. This
example uses the [DR12Q superset](docs/script-benchmark.md#try-it-with-the-sdss-catalog).

```sh
uv run --locked --python 3.12 python -m rastropy.benchmark \
  --scope fits-header-copies --scope fits-header-edits --out benchmark-results/my-maps \
  examples/sdss_redshift_maps.py "$PWD/Superset_DR12Q.fits" maps
```

Open `benchmark-results/my-maps/compare.html` to see the timings.
[Compare four complete script runs](docs/script-benchmark.md#results-with-a-fresh-python-process),
including Python startup. With the DR12Q input, the maps took 253 ms
with Astropy and 242 ms with Rastropy, below the 5% threshold for a clear
gain. The 283,225-spectrum jackknife script took **24.04 s vs. 1.09 s**
with the earlier build. [Compare the latest in-process results](#how-does-the-sdss-job-scale).

<details>
<summary>Run the 23-call local benchmark on generated data</summary>

**Chart 23 calls on your machine** from a clone with uv. The
[local benchmark](examples/benchmark_methods.py) uses small synthetic
inputs, checks selected outputs byte for byte and reports which
operations used Rust during warm-up.

```sh
uv run --locked --python 3.12 python -m examples.benchmark_methods
```

Open `benchmark-results/methods/methods.svg`. Two rows compare stable sorting of the same
65,536 names before and after shuffling. The catalog rows compare
5,120 measurements by name and by integer ID in two byte orders.
The last three rows show how reading a single missing value changes
the FITS path and how long writing the table takes. A dash means two stock
runs differed too much to report a reliable ratio.
[How the local benchmark works](docs/benchmarks.md#make-a-local-comparison)

</details>

</details>

## How fast are the ten projects?

The three-lens notebook took **182.19 s with Astropy and 1.75 s with
Rastropy**. It is the only one of the [ten selected projects](docs/workflow-mix.md)
to clear 100×. The partial H I tutorial improved by 7%.

<picture>
  <source media="(max-width: 640px)" srcset="assets/workflow-timings-mobile.svg">
  <img src="assets/workflow-timings.svg" alt="Original packages versus Rastropy. lenstronomy 104.28×, ccdproc 6.56×, Gammapy 10.21×, Lightkurve 2.30×, reproject 2.53×, SunPy 1.58×, Specutils 1.16×, photutils 1.12×, Astroplan 1.96×, spectral-cube 1.07×. The last two runs used a correction or only part of the tutorial.">
</picture>

The top bar shows the program using unmodified Astropy and the original
astronomy package. The lower bar uses Rastropy to speed up selected
calls in that same program. Compare bars within a row because hosts and
versions vary. The [times, confidence intervals and reports](docs/workflow-timings.md)
show what each run included.

Rastropy is experimental. The projects have equal weight and actual
usage frequencies are unknown. The original target of 100× for 90% of
workflows remains unmet. We track it separately from
[time saved and signal recovery](docs/research-priorities.md).

## What is covered

| Area | Interfaces and limits |
|---|---|
| Catalogs | [Reads and joins](docs/table.md), [FITS bit fields](docs/fits-bits.md), [ECSV](docs/ecsv.md), [grouped statistics](docs/grouped-statistics.md), [stacking](docs/stacking.md) |
| Images | [FITS](docs/fits-images.md), [Gaussian models and Photutils](docs/gaussians.md), [convolution](docs/convolution.md), [CCD reductions](docs/exposure-reductions.md), [cosmic rays](docs/ccdproc-spatial.md), [WCS](docs/wcs.md), [pixel sizes](docs/benchmarks/development360/PROOF.md) |
| Spectra | [Polynomial continuum fits](docs/polynomial-fits.md), [spectral conversions](docs/spectral-units.md) |
| Positions | [Coordinates](docs/coordinates.md), [numeric lists](docs/coordinate-batches.md#lists-of-numbers-or-angles), [observing times](docs/coordinates.md#repeated-observation-times), [sky searches](docs/sky-search.md), [angle parsing](docs/angle-parsing.md) |
| Time series | [Time](docs/time.md), [scale changes](docs/time-scales.md), [binning](docs/downsampling.md), [period searches](docs/lomb-scargle.md) |
| Numerical methods | [Cosmology](docs/cosmology.md), [units](docs/spectral-units.md), [robust estimators](docs/robust-statistics.md) |

Of the 103 entries in the [API inventory](docs/api-inventory.md), 49 have
a guarded native path, 47 can use native work for part of the operation,
and 7 delegate entirely to Astropy. These counts describe available paths.
They do not measure how often a workload uses them.

[Which methods appear in real code?](docs/benchmarks/development368/README.md)
We counted calls in 313 public notebooks and ten libraries. The
[compatibility suite](checks/public_api/README.md#including-public-notebooks)
compares 290 distinct names in automatic and forced-reference modes.
The timings above use explicit acceleration scopes.

## Time-series searches

### What changes in the search?

Keep the Astropy `BoxLeastSquares` model, trial periods and durations.
The `with` block selects the Rust search and restores Astropy on exit.
Here is a smaller example with a simulated eclipse every 0.05 days.

```python
import numpy as np
from astropy.timeseries import BoxLeastSquares
import rastropy as rt

t = np.sort(np.random.default_rng(42).uniform(0, 365, 600))
model = BoxLeastSquares(t, np.where(t % 0.05 < 0.001, 0.8, 1.0))
periods, durations = np.linspace(0.04, 0.06, 1001), [0.001]

# Original Astropy
original = model.power(periods, durations, method="fast")

# Rastropy on one CPU
with rt.accelerate_transit_search(workers=1) as scope:
    fast = model.power(periods, durations, method="fast")

np.testing.assert_array_equal(fast.power, original.power)
print(fast.period[fast.power.argmax()], scope.accepted, scope.restored)
```

On the tested build, this prints `0.05 1 True`.
[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/methods.py)
prepares the inputs and builds the result in both cases.
[Rastropy](docs/transit-search.md) can skip repeated windows with the
same observations. [Run the full example](examples/keller_population.py)
or [see the code for 11 common calls](#common-astropy-calls).

### How many eclipsing binaries can you search in 30 minutes?

We searched **33 known systems** across 428,950,215 trial periods
at the frequency spacing used by
[Keller et al.](https://arxiv.org/abs/2105.14028). Astropy and both
Rust builds returned the same periodograms, peaks and eclipse masks.
The new search saved **178 CPU minutes** compared with Astropy
and **10½ minutes** compared with the previous Rust search.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/bls_screen/comparison-mobile.svg">
  <img src="docs/benchmarks/bls_screen/comparison.svg" alt="Astropy took 197.86 CPU minutes, the earlier Rust build 30.31 and Rastropy 19.81. In 30 CPU minutes the same order reached 4, 32 and 33 stars respectively. Both Rust builds reached all five period matches.">
</picture>

With **30 CPU minutes**, Astropy finished four stars and Rastropy
finished all 33 in the same order. Given time to finish, both
matched 5 of the 15 in-range periods in Keller's Table 1.
Four others had a matching tied peak. We took the first maximum
and counted a match if it fell within one frequency step.
These known systems cannot establish a discovery rate.

[Adjust the time budget](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_screen/compare.html)
or [explore all 33 folded light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/keller_sample/compare.html)
by saving either HTML file and opening it locally.
[See the paired measurements](docs/benchmarks/bls_screen/README.md),
including the increase in peak memory from 893 to 985 MiB.

<details>
<summary><strong>Explore the ZTF search, follow-up observations, alternative scores and tied peaks</strong></summary>

<details>
<summary>Earlier results and the effect of the initial cuts</summary>

The [first study](docs/benchmarks/keller_sample/README.md) took
239.9 CPU minutes with Astropy and 31.4 with Rastropy, **7.65× faster**.
The chart below uses that study's computers and builds. The comparison
above ran both Rust implementations alongside Astropy on fresh hosts.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/keller_sample/budget-mobile.svg">
  <img src="docs/benchmarks/keller_sample/budget.svg" alt="In the earlier study one CPU hour reached eight stars and two matches with Astropy, all 33 and five matches with Rastropy.">
</picture>

The initial variability cuts would have excluded **J1724+6044**,
one of the five direct matches. Both studies searched all 33.

</details>

**Does numerical precision matter?** A separate [frequency rounding
experiment](docs/benchmarks/bls_precision/README.md) kept all 428,950,215
trials. Storing frequencies in 32 bits changed which observations fell
inside the eclipse for six stars. Both grids matched the same five
published periods. Rastropy keeps the periods you supply.

**What if we spend the saved time on a finer grid?** We kept all
428,950,215 original trials and searched 1,715,800,744 in total.
Rastropy finished the larger job in **73.99 CPU minutes**. Astropy
took **209.53** on the original grid. The first peak matched **3 of
15** published periods on the finer grid, down from **5 of 15**.
The two implementations agreed on every shared trial.

<details>
<summary>Compare grid sizes and see why two tied peaks changed the count</summary>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/bls_resolution/comparison-mobile.svg">
  <img src="docs/benchmarks/bls_resolution/comparison.svg" alt="The fourfold search fit the original CPU budget. Direct matches fell from five to three. Nine systems on each grid had at least one matching maximum.">
</picture>

Two systems kept the same winning observations even as an earlier
equal peak moved outside tolerance. One other system lost a match
and another gained one. We report minutes for these different grids.
The speedups above compare identical work.

</details>

[See all 33 binaries](docs/benchmarks/bls_resolution/README.md) ·
[Download the interactive light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_resolution/compare.html)

**Can the fitted periods predict later eclipses?** In a
[follow-up on 9,656 separate ZTF observations](docs/benchmarks/eclipse_update/README.md),
adding four years of photometry improved the dimming contrast on
22 of 33 stars. All three fits matched five published periods.
None of the 99 predictions passed the phase test. The
[observing dates and window widths](docs/benchmarks/PHASE.md)
made a pass impossible for 96 of them.

### What about depth signal-to-noise?

The timings above use Astropy's default `objective="likelihood"`.
With `objective="snr"` on both sides, the same 33 binaries took
**355.55 CPU minutes in Astropy and 19.04 in Rastropy**. That’s
**18.68× faster** on the measured Linux x86-64 build. The [timed
revision](https://github.com/BowangLan/rastropy/tree/755b9ec0f39d075112bafef047ff6d246664f161)
used the depth SNR optimization included in the current previews.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/bls_objective/timing-mobile.svg">
  <img src="docs/benchmarks/bls_objective/timing.svg" alt="Depth SNR on 428,950,215 periods. Astropy took 355.55 CPU minutes, earlier Rust 31.44 and Rastropy 19.04.">
</picture>

The objective changes the scientific answer. Switching from likelihood
to depth SNR recovered one additional published period, **6 of 15**
instead of **5 of 15**. Both libraries agreed for each objective.
The initial variability screen would have excluded the extra match.

<details>
<summary>See the two eclipse fits for J1513+7037</summary>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/bls_objective/j1513-mobile.svg">
  <img src="docs/benchmarks/bls_objective/j1513.svg" alt="The likelihood fit covers 76 percent of a cycle and misses the period. Depth SNR covers 5.7 percent and recovers it.">
</picture>

The SNR objective refits every phase and duration. Sorting a likelihood
result by `depth_snr` can miss the best SNR window.

On [45,673 later observations](docs/benchmarks/score_forecast/README.md),
the SNR window selected fainter points more consistently for eight
stars, less consistently for four and equally often for 21. For
J1513+7037 the predicted dip stood out more clearly, but the observing
dates made a pass on the separate phase test impossible.

</details>

[Try both scores and check the build](docs/benchmarks/bls_objective/README.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_objective/compare.html)

### What if each measurement has an error bar?

Pass `dy=error` to Astropy's `BoxLeastSquares` and keep the same
`power` call. On 33 ZTF binaries, the two implementations agreed
on every periodogram, tie and mask. Each row sums CPU time for
428,950,215 trial periods, including reading and preparation.

| Same weighted calculation | Astropy | Rastropy | Speedup vs. Astropy |
|---|---:|---:|---:|
| [Likelihood](docs/benchmarks/weighted_bls/LIKELIHOOD.md) | 210.71 min | 23.40 min | **9.00×** |
| [Depth SNR](docs/benchmarks/weighted_bls/SNR.md) | 376.50 min | 23.20 min | **16.23×** |

Giving more weight to precise measurements changed which periods
won. Among 15 known systems in range, likelihood matches fell from
**five to one** and depth SNR matches from **six to three**.

<details>
<summary>See which published periods still matched</summary>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/weighted_bls/recovery-mobile.svg">
  <img src="docs/benchmarks/weighted_bls/recovery.svg" alt="Only J1758+7642 matches under all four settings. The chart separates a match on the first maximum from a match at a later equal peak.">
</picture>

For J1637+4917 the winning peak moved four frequency steps. For four
other systems, at least one score switched to a box longer than 70%
of the orbit. These results describe selected binaries.

</details>

[Compare the times, code and refits](docs/benchmarks/weighted_bls/README.md) ·
[Explore both weights on your computer](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/weighted_bls/compare.html)

How much time can the Rust code still save? On the [same 33 complete
searches](docs/benchmarks/bls_complete/README.md), moving from AVX2
to AVX-512 saved **120 CPU seconds** for weighted likelihood and
**102 seconds** for weighted depth SNR. Neither equal-weight result
cleared the 5% threshold. This comparison uses two Rust builds.
The [source build](docs/benchmarks/bls_dispatch/README.md) now makes
that switch for eligible weighted fits on supported Linux x86-64 CPUs.
The `730d964` preview wheels use AVX2 on those machines.

We also checked [all four predictions on later dates](docs/benchmarks/score_forecast/README.md).
Depth SNR picked out fainter points on average under both weighting
choices. None passed the separate phase test. For 100 of the 132
predictions the observing dates alone made a pass impossible.

### What if the winning dip is wider than half an orbit?

In the weighted likelihood search, rejecting wide winners after the
fit left **one** published period match in 15 known binaries.
Limiting the fitted duration during the search gave **three**.
It also increased the number of candidates to inspect from eight
to 15. Both libraries agreed for each policy.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/half_orbit/comparison-mobile.svg">
  <img src="docs/benchmarks/half_orbit/comparison.svg" alt="Matching the first peak and passing the later cuts among 15 binaries. Matches rose from 1 to 3 with weighted likelihood and 5 to 6 with equal-weight likelihood. Depth SNR stayed at 3 with errors and 6 without.">
</picture>

[Inspect both new matches](docs/benchmarks/half_orbit/README.md) ·
[Compare fits on the same observations](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/half_orbit/compare.html)

The earlier variability screen would still have excluded one of
the two. Neither passed the later phase test. Changing the search
can affect which candidates reach an astronomer even when changing
the implementation preserves every answer.

### What would searching more stars buy you?

In [64 ZTF light curves](docs/benchmarks/eclipse_selection/README.md),
we added eclipses at three depths. Both implementations recovered
**5 of the 64 shallow signals** after the initial variability cuts
and **9 of 64** when we searched every star. The 47 extra searches
took 36.12 CPU minutes with Rastropy. Each dot below marks a signal
the cuts would have hidden.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/eclipse_selection/recoveries-mobile.svg">
  <img src="docs/benchmarks/eclipse_selection/recoveries.svg" alt="Across the same 64 stars, screened versus full searches recovered 5 versus 9, 19 versus 21 and 35 versus 36 as the injected eclipses deepened. With a magnitude limit at the middle depth, the counts were 17 and 19.">
</picture>

In the **original observations**, the extra searches yielded one
lead. It failed the phase test on later data. [Explore all 64 stars](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_selection/compare.html)
by saving the HTML file and opening it locally. It starts on a
simulated signal that passed the later test despite failing the
initial variance cut.

### How much time does screening save?

On the original 23,462 measurements, Astropy and Rastropy wrote
**identical candidate lists**. With the initial cuts, searching
seven stars was **13.31× faster** in Rastropy. Searching all 64
was **12.99× faster**, saving **6 hours 16 minutes** of CPU time.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/eclipse_budget/budget-mobile.svg">
  <img src="docs/benchmarks/eclipse_budget/budget.svg" alt="From CSV to CSV, seven stars took Astropy 41.39 CPU minutes and Rastropy 3.11. All 64 took 407.47 and 31.38 minutes respectively. Only the full search flagged a lead. It failed the later phase test.">
</picture>

Could Rastropy search all 64 in the time Astropy spent on seven?
It finished **10 minutes under budget** on this sample. Across
resampled batches the 95% interval ran from 7.7 minutes over to
24.5 minutes under. Allow for that uncertainty when planning a search.

[Count the trial periods before running](docs/benchmarks/eclipse_budget/README.md) ·
[Check the repeats and memory use](docs/benchmarks/eclipse_budget/REPORT.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_budget/compare.html)
and open it locally to inspect a star or switch clocks.

<details>
<summary><strong>Other light curves</strong> · Kepler, short ZTF grids, simulations and a single eclipse</summary>

### How much faster are different searches?

Finding changes in the brightness of Kepler-69 and saving the intervals took
**17.85 seconds with Astropy and 70.5 milliseconds with Rastropy**.
Both produced the same 328 boundary values and byte-identical ECSV files.
That result covers one star. The complete Lightkurve transit notebook
saved a similar amount of time at a much smaller speedup.

<picture>
  <source media="(max-width: 640px)" srcset="docs/science/light-curves-mobile.svg">
  <img src="docs/science/light-curves.svg" alt="Astropy vs. Rastropy. Kepler transit notebook 32.50 s to 14.16 s, 2.30×. ZTF 64 white dwarf candidates 21.05 s to 57.0 ms, 368.92×. Kepler Bayesian Blocks 17.85 s to 70.5 ms, 253.08×. ZTF 32 stars 14.48 s to 137 ms, 106.05×.">
</picture>

Blue shows the original packages, including Astropy. Red shows the same
job with Rastropy. The ZTF clocks start with selected data in memory.
The 368.92× result is for a small grid of just 512 periods.
Both Kepler jobs read local files. Each pair uses one logical CPU.
[Inspect the times and 95% intervals](docs/science/README.md) or
[download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/science/compare.html)
to sort by seconds saved and inspect every paired run.

### Does a faster fit find the same flares?

In the [original study](docs/benchmarks/populations/README.md),
searching 434,164 Kepler measurements of **GJ 1243** took
**56.59 s with Astropy and 0.228 s with Rastropy** (247.29×).
Both wrote the same 5,974 candidate intervals. The two detectors
in the [flare study](docs/benchmarks/populations/README.md) illustrate
why agreement with Astropy and recovery of known events are separate
questions. A simple threshold recovered more catalog entries under
a loose rule. Bayesian Blocks matched more under the stricter rule.

With the earlier Rust solver, speedups were **10.50×**
for noise alone, **22.66×** for one excursion and **339.06×** for
frequent changes. The [new solver](#how-fast-is-bayesian-blocks)
improves the first two cases. [Compare the original workloads](docs/benchmarks/populations/README.md)
or [download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/populations/compare.html)
to separate fitting time from reading, preparation and output.

### Can it recover a published eclipse?

The **368.92×** result above covers periods from 1 to 40 days.
[Keller et al.](https://arxiv.org/abs/2105.14028) searched much shorter
periods, from 0.004 to 0.1 days. Their search took about a week on 32
cores after filtering to 16,916 sources.

Searching [6,535,967 periods](docs/benchmarks/eclipse_grid/README.md)
for **ZTF J1637+4917** took **172.13 s with Astropy and 19.90 s
with Rastropy** (8.66×). The full search saved 152 seconds per run
on one CPU. Peak memory rose from 527 to 588 MiB.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/eclipse_grid/elapsed-mobile.svg">
  <img src="docs/benchmarks/eclipse_grid/elapsed.svg" alt="Full-grid Astropy vs. Rastropy search times. Observed ZTF J1637+4917 172.13 s to 19.90 s, 8.66×. Injected eclipses 7.33 s to 2.18 s, 3.37× and 216.96 s to 31.06 s, 7.02×.">
</picture>

The methods agreed on every fitted array and eclipse mask. **Both missed
the published period under the one-step rule.** Their first maximum
was 1.22 frequency steps away. A tied peak was 0.22 steps away and
selected the same 15 observations. Both synthetic injections passed.
[Download the interactive folds](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/eclipse_grid/compare.html)
to compare the two peaks. See the [original experiment](docs/benchmarks/keller-bls/README.md)
and [research priorities](docs/research-priorities.md) for what this
can tell us about a larger search. The [33-system search](docs/benchmarks/keller_sample/README.md)
uses a longer observing window for this star. Its first peak matched.

</details>

</details>

### Try Bayesian Blocks

This small example finds the start and end of a dip. The direct
Rastropy import works without changing any Astropy bindings.

```python
import numpy as np
from astropy.stats import bayesian_blocks
from rastropy.stats import bayesian_blocks as fast_blocks
import rastropy as rt

time = np.arange(120, dtype=float)
flux = np.repeat([1.0, 0.98, 1.0], 40)

# Original Astropy
original = bayesian_blocks(time, flux, 0.003, fitness="measures")

# Rastropy, with the same inputs and uncertainty
with rt.capture_dispatch(details=True) as calls:
    fast = fast_blocks(time, flux, 0.003, fitness="measures")

np.testing.assert_array_equal(fast, original)
print(fast.tolist())  # [0.0, 39.5, 79.5, 119.0]
for (operation, backend, reason), count in calls.items():
    print(operation, backend, reason, count)
```

On the measured setup this prints `stats.bayesian_blocks rust measures 1`.
If you see `astropy`, the next field explains why. An existing script can
use `--scope bayesian-blocks --explain` to
[check the same decisions](docs/scripts.md#why-did-astropy-handle-this-call).

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/bayesian_blocks.py)
evaluates every possible start for the next interval.
[Rastropy](rust/src/measure_blocks.rs) skips starts that cannot improve
the fit, allowing for rounding. The [Kepler benchmark](docs/benchmarks/development294/README.md)
also accelerates FITS column access. To keep your original import, use
`with rt.accelerate_bayesian_blocks():` around the Astropy call.
For Gaussian measurements, Rust can now handle as few as **two visits**.
For photon arrivals it still needs at least 32 distinct times.
[Conditions and fallbacks](docs/robust-statistics.md#flux-measurements-with-uncertainties) ·
[Kepler script](examples/kepler_blocks.py)

### How fast is Bayesian Blocks?

On **observed Kepler data**, a quarter of Kepler-69 took 264 ms with
Astropy and 7.30 ms with Rastropy (36.16×). The GJ 1243 flare search
went from 30.46 s to 138 ms (223.03×). Both implementations returned
the same 5,974 candidates. Of 6,107 catalog flares, 4,527 overlapped a
candidate by at least two samples. Those counts depend on the detector.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/gaussian_pruning/cost-mobile.svg">
  <img src="docs/benchmarks/gaussian_pruning/cost.svg" alt="Complete Gaussian Bayesian Blocks jobs on one CPU. With observed Kepler data, 15.05× to 36.60× for one quarter and 223.03× for a flare search. Simulations ranged from 227.16× for ten quiet short series to 979.13× for one quiet long series.">
</picture>

The biggest gain came on a **simulation**. For 50,000 observations
of a constant source with noise, the new solver took 13.52 ms, down
from 2.04 s with the earlier Rust solver and 13.20 s with Astropy.
All three kept a single interval. After injecting a dip, all three
found the start exactly and placed the end eight observations late.

[Compare the two Rust solvers and Astropy](docs/benchmarks/gaussian_pruning/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/gaussian_pruning/compare.html) ·
[See the original sparse simulation](docs/benchmarks/variability/README.md)

<details>
<summary><strong>Compare infrared flare searches, quiet stars and two million short light curves</strong></summary>

### How fast is the whole infrared search?

Changing one import in a search of **317,755 real WISE exposures**
made the Bayesian Blocks fits **80.48× faster**. Reading the FITS file,
preparing visits, finding flares and writing the CSV brought the
whole-job gain to **4.42×**. Keeping the original import and putting
the loop inside `rt.accelerate_bayesian_blocks()` also gave 4.42×.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/infrared_survey/speed-mobile.svg">
  <img src="docs/benchmarks/infrared_survey/speed.svg" alt="Astropy vs. Rastropy on 823 known infrared flare hosts. Complete job from FITS to CSV fell from 920 to 208 milliseconds. Fitting both bands went from 722 to 8.95 milliseconds.">
</picture>

Both wrote identical candidate files. **225 of 823 hosts** matched
a published peak within 90 days. Shuffling the same visits gave
a median of 10 matches. These were known flare hosts, so the
experiment cannot measure a survey false alarm rate.

[Compare the code, data and recovery by visit count](docs/benchmarks/infrared_survey/README.md) ·
[Download the interactive light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_survey/compare.html) ·
[Check why another CPU can change the CSV](docs/benchmarks/infrared_survey/README.md#why-can-a-replay-differ-on-another-computer)

### How often did the search flag nearby sources?

We paired 582 of those hosts with nearby sources of similar catalog
brightness, color and uncertainty. On **439,871 exposures**, the
full search took **1.73 CPU seconds with Astropy and 404 ms with
Rastropy**. Both flagged the same 116 hosts and no nearby sources.
Only 278 nearby sources had enough visits to fit. Their true
variability is unknown.

<details>
<summary>Compare the times, coverage and recovery of injected flares</summary>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/infrared_controls/comparison-mobile.svg">
  <img src="docs/benchmarks/infrared_controls/comparison.svg" alt="The full FITS-to-CSV search was 4.29 times faster with Rastropy. The Bayesian Blocks fits alone were 80.10 times faster.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/infrared_controls/coverage-mobile.svg">
  <img src="docs/benchmarks/infrared_controls/coverage.svg" alt="Of 582 pairs, 565 hosts and 278 comparison sources retained at least two usable visits.">
</picture>

On the 241 comparison curves with at least four visits, we brightened
two consecutive visits in both bands. Both methods recovered **4 of
241** events at four times the median error and **141 of 241** at
eight times. Zero unaltered flags cannot establish a false-positive
rate without labels.

</details>

[See the observations and timing intervals](docs/benchmarks/infrared_controls/README.md) ·
[Download the interactive matched light curves](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_controls/compare.html)

### Would WISE have seen a flare between visits?

We moved simulated flares through the observing gaps of all 582
field sources. For a 50% brightening lasting 365 days, the search
recovered **17.34% of possible start dates**. At 180 days it
recovered **0.71%**. A one-year flare had enough observations
for our test only 20.48% of the time.

The [95,490 fits](docs/benchmarks/infrared_cadence/README.md) took
**86.48 CPU seconds with Astropy and 733 ms with Rastropy**.
Creating signals, fitting and scoring the results on prepared visits
took **91.88 and 6.12 seconds** respectively. Both programs placed
the same 567,479 boundaries.

<details>
<summary>Compare the 117.48× fitting gain with 14.98× for the experiment</summary>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/infrared_cadence/timing-mobile.svg">
  <img src="docs/benchmarks/infrared_cadence/timing.svg" alt="Median CPU time on prepared WISE visits. The paired speedup was 117.48× for Bayesian Blocks and 14.98× including pulse generation and recovery checks.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/infrared_cadence/calendar-mobile.svg">
  <img src="docs/benchmarks/infrared_cadence/calendar.svg" alt="No 30- or 90-day pulse covered enough visits. Recovery rose from 0.71% at 180 days to 22.06% at 730 days.">
</picture>

The [interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_cadence/compare.html)
lets you change the start date, duration and brightness. Save the file
and open it locally. These are artificial signals on measured dates.

</details>

**What if only one visit caught the flare?** A separate
[review list](docs/benchmarks/infrared_alerts/README.md) kept the
original candidates and recovered **9.57%** of all 90-day starts,
up from zero. Astropy and Rastropy agreed on all 57,154 fits.
The [single-visit experiment](docs/benchmarks/infrared_alerts/TIMING.md)
took **50.66 CPU seconds with Astropy and 3.28 with Rastropy**,
including selection and recovery counts.

**What if the review code changes too?** In a [separate comparison](docs/benchmarks/wise_batch/README.md)
with both solvers using the same batched review, 57,154 fits and the
recovery counts took **48.86 CPU seconds with Astropy and 1.36 with
Rastropy**. That’s **35.71× faster**. On 823 observed hosts, including
reading the FITS data and writing the candidates, the gain was **5.70×**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/wise_batch/comparison-mobile.svg">
  <img src="docs/benchmarks/wise_batch/comparison.svg" alt="Switching just the Bayesian Blocks solver in the WISE file search took it from 1,739 to 367 ms with original review, or 1,663 to 292 ms with batched review. The injection experiment went from 50.47 to 3.34 seconds or 48.86 to 1.36 seconds respectively.">
</picture>

[Compare one change at a time](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_batch/compare.html)
by saving the chart and opening it locally.

<details>
<summary>Compare both rules and inspect 16 additional alerts on real hosts</summary>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/infrared_alerts/timing-mobile.svg">
  <img src="docs/benchmarks/infrared_alerts/timing.svg" alt="The WISE single-visit experiment ran 15.49 times faster. Bayesian Blocks alone ran 114.96 times faster.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/infrared_alerts/recovery-mobile.svg">
  <img src="docs/benchmarks/infrared_alerts/recovery.svg" alt="With a 50 percent brightening in both bands, reviewing single visits raised recovery for simulated 180-day events from 0.71% to 18.38%.">
</picture>

For a 90-day flare only 12.79% of starts had a visit inside and another
outside. The extra review found 74.81% of those. On unmodified data,
15 of the 16 additional host alerts fell within 90 days of the catalog
date. These dates come from related observations.
When we [split the exposures](docs/benchmarks/wise_split/README.md)
between two light curves, only **5 of 16** alerts picked the original
visit in both halves.

[Explore the dates and one-band controls](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_alerts/compare.html)
or [run the example on 317,755 exposures](docs/benchmarks/infrared_alerts/README.md#compare-the-methods-on-your-machine).

</details>

### Can a WISE alert use only earlier visits?

The [past-only replay](docs/benchmarks/wise_history/README.md)
checks a new measurement against earlier visits in both infrared bands.
Changing one import took it from **13.96 to 0.984 CPU seconds**
(14.32×), with the same 8,989 decisions. Keeping the Astropy import
and entering one Rastropy scope took 1.003 seconds.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/wise_history/timing-mobile.svg">
  <img src="docs/benchmarks/wise_history/timing.svg" alt="WISE alert replay. The direct import accelerated fitting 69.93 times and the whole replay 14.32 times. Using a scope gave 62.23 and 13.99 times.">
</picture>

[Explore the alerts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_history/compare.html)
offline. Compared with treating the whole history as one group,
Bayesian Blocks flagged **922 more visits** on 582 catalog hosts.
Only five more hosts had their first alert near the catalog date.
The choice of baseline changes that result. Switching solvers preserves it.

**How many alerts need review?** Reporting the start of each bright
episode and significant rises reduced [1,180 reports to 351](docs/benchmarks/wise_notice/README.md).
Hosts with a report near the catalog date fell from 203 to 140.
[Inspect the visits](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_notice/compare.html)
to see where the rule skipped a peak. This step comes after the timed search.

### What about millions of short light curves?

Screening **two million simulated sources** took **17 min 56 s with
Astropy and 10.04 s with Rastropy** (107.35×). Both returned the
same 7,338,268 boundaries and flagged the same 1,537 of 500,000
noise-only sources. The times cover fitting and detection on
prepared arrays. One NEOWISE galaxy supplied the cadence and errors.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/sparse_dispatch/screening-mobile.svg">
  <img src="docs/benchmarks/sparse_dispatch/screening.svg" alt="Astropy vs. Rastropy, screening 16,000, 200,000 and 2,000,000 simulated light curves. Paired speedups of 117.88×, 132.03× and 107.35×. Both recovered 41.2% of flashes, 83.1% of plateaus and 74.1% of dips at four times the median visit error.">
</picture>

At eight visits per source the gain was **60.83×**. At 22 visits it
was **141.41×**. With the same Rust solver, cheaper Python checks
reduced the combined time from 15.51 s to 10.04 s.
[Compare all three implementations](docs/benchmarks/sparse_dispatch/README.md)
or [download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/sparse_dispatch/compare.html)
to change the number of visits, clock or signal strength.

</details>

## Benchmark gallery

Expand a topic for the code, input sizes and comparisons. The
[method index](docs/benchmarks.md#astropy-methods-and-rastropy-scopes)
lists elapsed times and intervals for the overview charts.

<details>
<summary><strong>FITS input and output</strong> · TESS images, Hubble headers, JWST keywords, catalogs and Fermi event flags</summary>

### Should I open the file once?

For science and error images from **15 JWST exposures**, the answer
depends on the reader. Astropy took **19.44 ms** opening each file once
and **35.14 ms** making separate `fits.getdata` calls. With Rastropy the
same two approaches took **8.37 ms** and **2.59 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development374/overview-mobile.svg">
  <img src="docs/benchmarks/development374/overview.svg" alt="Same-call speedups for 15 JWST files. With one, two and five planes per file, fits.open improved 2.18×, 2.33× and 2.19×. Separate fits.getdata calls improved 11.45×, 13.58× and 3.07×.">
</picture>

For **all five images per file** in this run, accelerated `fits.open` took
**16.17 ms**, compared with **38.80 ms** for the default `getdata` scope.
The default delegates the scaled quality image to Astropy. See the
[newer unsigned reader](#how-fast-is-reading-unsigned-fits-data) for a
separate comparison that handles this plane in Rust.

```python
from astropy.io import fits
import rastropy as rt


def read_five(paths):
    result = []
    for path in paths:
        with fits.open(path) as hdus:
            result.extend(hdus[i].data for i in (1, 2, 3, 4, 5))
    return result


original = read_five(paths)
with rt.accelerate_fits_open():
    fast = read_five(paths)
```

[Rust](rust/src/fits_getheader/info.rs) reads the image dimensions and
offsets. [Rastropy](src/rastropy/_fits_open.py) passes them to Astropy's
own image constructors and can decode the header when requested. Astropy
still controls file lifetime and pixel conversion. On five scaled M13
frames the new scope fell back and took longer, **12.21 ms vs. 10.86 ms**.
The general `accelerate_fits()` scope took **7.16 ms**.

[Try both on Hubble data](docs/scripts.md#read-both-detectors-in-one-open-file) ·
[Charts for 15 tasks](docs/benchmarks/development374/README.md) ·
[All five methods and intervals](docs/benchmarks/development374/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development374/compare.html)

### How fast is reading unsigned FITS data?

Reading the quality flags from 15 JWST exposures took **22.48 ms with
Astropy** and **3.64 ms with Rastropy**. Reading all five image planes
from each file with separate `fits.getdata` calls went from **98.65 ms
to 8.81 ms**. That **11.21×** comparison keeps the same 75 calls in
both runs. The 60 unscaled planes can stay memory mapped.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development376/overview-mobile.svg">
  <img src="docs/benchmarks/development376/overview.svg" alt="Same getdata calls using Astropy and Rastropy. JWST quality flags 6.17×, all five planes 11.21×. The M13 sum and export failed the repeat check. Image levels across 24 Palomar files improved 1.26×.">
</picture>

```python
from astropy.io import fits
import rastropy as rt

# The DQ extension is HDU 3 in these NIRSpec files.
original = [fits.getdata(p, ext=3) for p in paths]
with rt.accelerate_fits_getdata(unsigned=True):
    accelerated = [fits.getdata(p, ext=3) for p in paths]
```

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/image.py#L781-L829)
casts the stored signed words to unsigned and subtracts the offset.
[Rust](rust/src/fits_image.rs) flips the sign bit and reverses byte
order in one pass. Both return writable unsigned arrays.

The extra work matters. Counting flagged JWST pixels ran **5.54×** as
fast. Reading and averaging six Palomar biases and saving the mean
ran **1.17×** as fast.

**15 of 16 tasks were faster on both hosted runners.** Reading the five
JWST planes per file ran **11.21×** as fast on AMD and **11.78×** on
Intel. The M13 export matched every byte but failed the first timing
repeat check, so we can’t count it as a replicated gain.
On a [shared development machine](docs/benchmarks/development376/SECOND.md),
only the nonmapped M13 read passed the repeat check for both methods.

[Try the same script both ways](docs/scripts.md#sum-unsigned-ccd-images) ·
[Compare the two hosted runs](docs/benchmarks/development376/CONFIRMATION.md) ·
[All 16 tasks](docs/benchmarks/development376/README.md) ·
[Times and intervals](docs/benchmarks/development376/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development376/compare.html)

### How fast is reading FITS images?

The same ten TESS frames illustrate why the next line of code matters.
Mapping the science images took **7.82 ms with Astropy** and **1.14 ms
with Rastropy**. Copying all 177.54 MB of science pixels took **63.68 ms**
and **54.71 ms**. Writing a 64 × 64 cutout from each frame to a new
FITS cube took **9.49 ms** and **2.96 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development373/overview-mobile.svg">
  <img src="docs/benchmarks/development373/overview.svg" alt="Astropy versus Rastropy on ten TESS files. The image scope maps the arrays 6.88× as fast, copies the full arrays 1.16× as fast and writes a cutout cube 3.20× as fast.">
</picture>

```python
from astropy.io import fits
import rastropy as rt

original = fits.getdata(path, ext=1)
with rt.accelerate_fits_getdata():
    fast = fits.getdata(path, ext=1)
```

**FITS** is the general `accelerate_fits()` scope. Rust splits header
cards and can convert unsigned images. **Image** locates the plane in
Rust and lets Astropy map or copy the array. Mapping can defer pixel
reads. To copy every pixel, add `memmap=False` to both calls.

For the five scaled M13 images, the general scope was **1.46×** as
fast as Astropy. The image scope delegated to Astropy and took
about 5% longer. These timings use warm local files.

[Try it on the Horsehead Nebula or TESS](docs/scripts.md#read-a-local-fits-image) ·
[Hubble, JWST, TESS and M13 charts](docs/benchmarks/development373/README.md) ·
[Times and intervals](docs/benchmarks/development373/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development373/compare.html)

### How fast is listing FITS extensions?

Writing one report for **56 FITS files** took **75.03 ms with Astropy**
and **2.76 ms with Rastropy**. The new reader ran **27.13×** as fast
and wrote identical text for all 222 headers.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development372/overview-mobile.svg">
  <img src="docs/benchmarks/development372/overview.svg" alt="Write a FITS inventory with Astropy in 75.03 ms, Rastropy card splitting in 62.50 ms or the dedicated Rastropy summary reader in 2.761 ms. Printing Hubble summaries ran 22.45× as fast and TESS ran 23.01× as fast.">
</picture>

```python
from astropy.io import fits
import rastropy as rt

# Original Astropy
original = fits.info(path, output=False)

# Rastropy reads the summary fields in Rust
with rt.accelerate_fits_info():
    fast = fits.info(path, output=False)

assert fast == original
```

Omit `output=False` to print the summary. **Cards** splits header
cards in Rust and lets Astropy build each HDU. **Summary** skips
that construction. Astropy formats the report in both cases. The
files total 5.63 GB, of which 1.91 MB are headers. This benchmark
covers metadata on a warm local filesystem.

[Try 10 Hubble files](docs/scripts.md#list-the-extensions-in-a-directory) ·
[See all six archives](docs/benchmarks/development372/README.md) ·
[Timings and intervals](docs/benchmarks/development372/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development372/compare.html)

### How fast is reading FITS keywords?

For **15 JWST NIRSpec exposures**, the default Rust reader took
**0.81 ms** to select three matching files. The same 78
`fits.getval` calls in Astropy took **44.48 ms**. Both checked the
files on every lookup. Keeping each Astropy header in memory took
**10.40 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development369/overview-mobile.svg">
  <img src="docs/benchmarks/development369/overview.svg" alt="Three JWST tasks. Rastropy rereading headers ran 28.15×, 55.13× and 58.34× as fast as repeated Astropy getval calls. For all 15 groups, Astropy took 727.2 ms with getval or 14.73 ms with one read per header. Rastropy took 12.47 ms rereading or 5.67 ms with fixed files.">
</picture>

```python
from astropy.io import fits
import rastropy as rt

# The same ordered paths to local rate files
original = [fits.getval(p, "DETECTOR") for p in paths]
with rt.accelerate_fits_getval():
    fast = [fits.getval(p, "DETECTOR") for p in paths]
assert fast == original
```

**Reread** checks the primary header bytes each time. **Fixed** uses
`assume_immutable=True` to keep up to 64 validated headers. Use it only
when paths, contents and read access stay unchanged. It helps most on
the last task, which rescans all files for each exposure. Reading
just one keyword per file was faster in the default mode.

[Compare against one read per file](docs/benchmarks/development369/README.md#what-if-i-already-read-each-header-once) ·
[Selection and grouping code](examples/jwst_exposure_groups.py) ·
[Intervals and repeat checks](docs/benchmarks/development369/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development369/compare.html)

### How fast is reading editable FITS headers?

The [Hubble COS example](examples/fits_exposure_inventory.py) reads two
association tables and four headers per exposure. Astropy took **39.25 ms**.
Rastropy took **15.29 ms** with the same calls, a **2.58×** speedup.
If you already open each file once, the gain was **1.46×**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development370/overview-mobile.svg">
  <img src="docs/benchmarks/development370/overview.svg" alt="Hubble exposure list with Astropy getheader, one open per file, Rastropy card scan and Rastropy direct reads. 39.25, 22.34, 30.23 and 15.29 ms. Reading 409 catalog column definitions took 14.39, 14.47, 13.34 and 10.42 ms.">
</picture>

```python
from astropy.io import fits
import rastropy as rt

original = fits.getheader(path, ext=1)
with rt.accelerate_fits_getheader():
    fast = fits.getheader(path, ext=1)
assert fast.tostring() == original.tostring()
```

**Scan** uses Rust for the cards inside Astropy’s file reader.
**Direct** reads the requested header blocks in Rust and returns
fresh Astropy headers. The timings cover metadata on local files.

[Compare four sets of headers](docs/benchmarks/development370/README.md#how-much-time-goes-into-creating-the-headers) ·
[Run the Hubble example](docs/scripts.md#read-an-exposure-list-from-fits-headers) ·
[Intervals and repeat checks](docs/benchmarks/development370/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development370/compare.html)

### How fast is importing every FITS column?

A **1,440,615-row** SDSS catalog took **4.489 s with Astropy** and
**1.209 s with Rastropy** to become an independent Table. The **3.72×**
speedup includes opening the file, copying 97 fields and decoding
the seven text fields.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development367/overview-mobile.svg">
  <img src="docs/benchmarks/development367/overview.svg" alt="SDSS DR16 superset. File to Table 3.72× and Table(rows) 3.77×. File to retained FITS columns 2.18× and hdus.close() 2.19×.">
</picture>

```python
from astropy.io import fits
from astropy.table import Table
import rastropy as rt

# Astropy
original = Table(fits.getdata(path, 1, memmap=True))

# Rastropy
with rt.accelerate_table_records(), rt.accelerate_fits_text():
    fast = Table(fits.getdata(path, 1, memmap=True))
```

The first two rows compare this import and its constructor. The last two
measure a separate task that keeps low-level FITS columns after closing
the file. Compare each pair of bars within its own row.

[Four catalogs and both code paths](docs/benchmarks/development367/README.md) ·
[Copying alone vs. decoding](docs/benchmarks/development367/catalog.svg) ·
[Intervals and three withheld ratios](docs/benchmarks/development367/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development367/compare.html)

### How much do FITS reads and writes cost?

For **528,915 rows of SDSS photometry**, the full job took **3.087 s
with Astropy** and **124.446 ms with Rastropy**. Both produced the
same FITS bytes. The first three rows include building the index
and selecting quasars by name. The last row only reads and rewrites
a larger file made by repeating the five-band data eight times.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development349/job-mobile.svg">
  <img src="docs/benchmarks/development349/job.svg" alt="Astropy versus Rastropy. Full jobs at 10,000, 105,783 and 528,915 rows ran 27.65×, 87.33× and 26.53× as fast. Reading and rewriting 4,231,320 repeated rows ran 2.27× as fast.">
</picture>

**Prior** already uses Rust for lookup, slicing and packing FITS
records. The new version checks for missing values in Rust and
avoids copying the output columns again during cleanup. These changes
gave **1.054×** over Prior on five bands. On 105,783 rows, building
the index was slower after the new read and the overall gain was
below 5%.

For file I/O alone, keep the Astropy Table import and wrap the calls.

```python
from astropy.table import Table
import rastropy

with rastropy.accelerate_fits_tables():
    catalog = Table.read("photometry.fits")
    catalog.write("copy.fits")
```

[Full code with selection](docs/benchmarks/development349/README.md) ·
[Read and write timings](docs/benchmarks/development349/REPORT.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development349/compare.html)

### How fast is reading a catalog with missing values?

`Table.read(path)` took **1.385 s with Astropy** and **696 ms with
Rastropy** on a Legacy Surveys file with 2,014,996 rows. Both versions
returned the same seven masked columns. The new option uses Rust to
find missing numbers and leaves text and integer masks to Astropy.

```python
from astropy.table import Table
import rastropy as rt

original = Table.read(path)
# Use the table, then free it before the next large read.
del original

with rt.accelerate_fits_tables(masks=True):
    fast = Table.read(path)
```

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development377/read-mobile.svg">
  <img src="docs/benchmarks/development377/read.svg" alt="FITS reads with masks=True. Fermi 1.14×, Legacy 1.99×, DR16 superset 1.23×, DR16Q 1.43× and DR12 superset 1.39×. The three smallest tables took slightly longer, all within 5%.">
</picture>

Including binning and writing a FITS sky map, the Legacy job took
**1.485 s vs. 795 ms**. The files matched byte for byte. See
[the whole jobs](docs/benchmarks/development377/README.md#reading-binning-and-writing-a-sky-map)
or [compare both Rastropy settings](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development377/compare.html).

### How fast is writing a FITS table?

This earlier study isolates the writer. It used the column-by-column
gather on a different set of hosts.

Writing **105,783 SDSS rows** took **13.145 ms with Astropy** and
**7.328 ms with Rastropy**. The same call writes the same bytes.
Rust packs numeric values and fixed-width byte strings into their
on-disk order. Astropy builds the header and writes the file.

```python
import rastropy

rows.write("original.fits")             # Astropy
with rastropy.accelerate_fits_tables():
    rows.write("accelerated.fits")      # Same table with Rastropy
```

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development346/write-mobile.svg">
  <img src="docs/benchmarks/development346/write.svg" alt="Writing FITS files. For 10,000 rows 1.54×, 105,783 rows 1.81×, 528,915 rows 1.70× and 4,231,320 rows of repeated measurements 2.10× as fast as Astropy.">
</picture>

The last row repeats the five-band data eight times to test a
317 MB file. These are repeated measurements of the same quasars.

**How much does that save in the full job?** For 105,783 rows, reading
FITS, building an index, selecting by name and writing the result took
**1.801 s with Astropy**, **33.339 ms with Rust selection** and
**27.640 ms with Rust selection and output**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development346/job-mobile.svg">
  <img src="docs/benchmarks/development346/job.svg" alt="SDSS FITS input to output. For 10,000 rows 24.52×, 105,783 rows 69.23× and 528,915 rows 13.61× as fast as Astropy.">
</picture>

**Selection** uses the earlier Rust lookup and row gathering. **Rastropy**
adds the new writer. On the same hosts that change gave another **1.24×**
at 105,783 rows. The 69.23× speedup over Astropy is the median of 32
paired ratios. It includes the lookup and slicing improvements.

[Full example and limits](docs/benchmarks/development346/README.md) ·
[Times and intervals](docs/benchmarks/development346/REPORT.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development346/compare.html)

### How much faster is FITS metadata handling?

**Copying 14 Palomar headers took 0.983 ms with Astropy and 0.326 ms
with Rastropy.** The improvement shrinks when Astropy also builds the
HDU lists. The final row reads the files, writes to memory and verifies
checksums and all 120,207,360 pixels.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development339/overview-mobile.svg">
  <img src="docs/benchmarks/development339/overview.svg" alt="FITS methods with Astropy and Rastropy. Card unpacking noisy repeat, Table reading noisy repeat, Header copying 3.05×, CCD export 1.20×, Verified round trip 1.37×.">
</picture>

```python
import rastropy

original = header.copy()
with rastropy.accelerate_fits_header_copies():
    accelerated = header.copy()
```

For `tuple(card)` and `Table.read()`, Rastropy adds `accelerate_fits_cards()`
to the FITS and unit parsing scopes. For `Header.copy()` and
`CCDData.to_hdu()`, only header copying changes. The last row also
uses `accelerate_fits()`, which accounts for the measured file-level gain.
“Noisy repeat” means the two stock Astropy runs varied too much to
report a speedup. Both Kepler table measurements above had this issue.

[Compare Kepler and SDSS](docs/benchmarks/development339/README.md) ·
[Compare three CCD sizes](docs/benchmarks/development340/README.md) ·
[Download the interactive FITS charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development339/compare.html)

For packed binary table flags such as Fermi LAT event classes, keep
Astropy imports and run `uv run python -m rastropy --scope fits-bits --audit script.py`.
The [Fermi example](examples/fermi_flags.py) reads the flags, selects
events and writes a new FITS binary table. See the [file benchmarks](docs/benchmarks/development288/README.md)
for read and export measurements and independent checks on the output bytes.

</details>

<details>
<summary><strong>Catalogs and tables</strong> · hstack, name lookup, row selection and table creation</summary>

### How fast is combining matched catalogs?

For **2,014,996 Legacy Surveys DR9 objects**, `hstack` combined 129
columns in **1.552 s with Astropy** and **0.521 s with Rastropy**.
The full FITS job took **1.897 s** and **0.867 s** respectively,
including ID checks, a quality cut and saving 264,833 objects.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development362/overview-mobile.svg">
  <img src="docs/benchmarks/development362/overview.svg" alt="Rastropy compared with Astropy on 2,014,996 DR9 objects. hstack ran 2.99× as fast with 129 columns and 2.05× with 19. The complete FITS job ran 2.19× and 1.22× as fast respectively.">
</picture>

`hstack` aligns rows by position. The [example](examples/legacy_photoz.py)
checks every `RELEASE`, `BRICKID` and `OBJID` first. Rust resolves duplicate
names and copies the data. Astropy merges the metadata.

```python
from astropy.table import hstack
from examples.legacy_photoz import prepare
import rastropy

# photo and redshift are the two DR9 tables.
tables = prepare(photo, redshift, project=False)
original = hstack(tables, join_type="exact", table_names=["photo", "z"])
with rastropy.accelerate_hstack():
    fast = hstack(tables, join_type="exact", table_names=["photo", "z"])
```

**Only need a subset?** Setting `project=True` selects 19 columns before
stacking. That alone cut the stock job to **532 ms**. With Rastropy it
took **440 ms**. All four versions wrote identical FITS bytes.

[Compare three sizes](docs/benchmarks/development362/README.md) ·
[Open the interactive chart locally](docs/benchmarks/development362/compare.html) ·
[Run both versions with uv](docs/scripts.md#stacking-matched-fits-catalogs)

### How fast is building a name index?

For **105,783 SDSS quasars in catalog order**, Astropy built the index
in **2.346 ms**. Rastropy took **1.461 ms**. Rust puts the fixed-width
names in order and keeps ties stable. Astropy creates the index in
both cases. Use a fresh table for each call because indexing changes it.

```python
from astropy.table import Table
import rastropy

original = Table.read(path)
accelerated = Table.read(path)

original.add_index("name")               # Astropy
with rastropy.accelerate_column_sort():
    accelerated.add_index("name")        # Rastropy
```

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development350/large-mobile.svg">
  <img src="docs/benchmarks/development350/large.svg" alt="105,783 SDSS quasars in catalog order. Building the name index ran 1.61× as fast with Rastropy, selecting rows with Table.loc ran 257.71× as fast and the complete FITS job ran 105.37× as fast.">
</picture>

The **105.37×** result includes FITS input, indexing, selection and
output. Most of the time saved came from `Table.loc`. The median
speedup on each of four hosts was **93.23×, 87.82×, 113.74× and
148.12×**. Just two hosts cleared 100×. With the same input rows
already arranged by redshift, the sort fell back to Astropy and the
full job ran **59.65×** as fast. These are paired speedups, so dividing
the two median times can give a different number.

[Compare both input orders and see all four scopes](docs/benchmarks/development350/README.md) ·
[Host results](docs/benchmarks/development350/REPORT.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development350/compare.html)

### How fast is Table.loc?

In a separate run on **105,783 SDSS quasars**, returning indexed rows by
name took **2.484 s in Astropy** and **9.805 ms in Rastropy**.
Both calls select the same objects in the requested order.

```python
import rastropy as rt

original = table.loc[names]               # Astropy
with rt.accelerate_index_lookup(), rt.accelerate_indexed_slicing():
    selected = table.loc[names]           # Rastropy
```

**List** shows the previous Rastropy approach. It builds a Python list
of row numbers between the Rust search and the table slice. **Rastropy**
now passes the array directly. Speedups on the right compare Rastropy
with stock Astropy. Shorter bars mean less time.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development348/large-mobile.svg">
  <img src="docs/benchmarks/development348/large.svg" alt="105,783 SDSS rows. Select by name 255.65× and run the corresponding FITS job 96.54× as fast as Astropy. Select by big-endian row ID 544.07× and run the corresponding FITS job 260.40× as fast.">
</picture>

**FITS to FITS** includes reading, indexing, selecting and writing.
Switching from List to direct transfer sped up the full name job by
**1.19×**. Its speedup over Astropy was **96.54×** across 32 paired
rounds on four hosts.

**Byte order matters.** The IDs above are big-endian integers read
from FITS. On a prepared index with native integers, selecting the same
105,783 targets ran **107.17×** as fast as Astropy in a separate
[byte-order study](docs/benchmarks/development348/ORDER-RESULTS.md).

[All sizes and code](docs/benchmarks/development348/README.md) ·
[Raw timings and intervals](docs/benchmarks/development348/REPORT.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development348/compare.html)

### How fast is selecting rows from a FITS table?

For **105,783 SDSS quasars**, selecting rows by name took **2.540 s with
Astropy** and **13.103 ms with Rastropy**. If you already have the row
numbers, you only need the first operation in the chart.

```python
import rastropy

original = table[positions]             # Astropy     117.330 ms
with rastropy.accelerate_indexed_slicing():
    selected = table[positions]         # Rastropy      5.646 ms
```

Astropy gathers one column at a time. On packed tables, Rust reads
whole rows and separates the fields. **Columns** shows the earlier
Rastropy path with Rust index updates and Astropy column slicing.
The speedups on the right compare **Rastropy** with **Astropy**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development347/large-mobile.svg">
  <img src="docs/benchmarks/development347/large.svg" alt="SDSS DR7, 105,783 rows. Gather known positions 20.24×, select by name 186.48× and read, index, select and write FITS 89.26× as fast as Astropy.">
</picture>

**Select by name** includes the Rust name lookup. **FITS to FITS**
also includes reading, indexing and writing the result. The full job
ran **89.26×** as fast as Astropy across 32 paired rounds on four
hosts. All output files matched Astropy byte for byte.

With five bands per quasar, gathering 528,915 rows took **649.269 ms
with Astropy**, **97.333 ms with Columns** and **37.255 ms with
Rastropy**. That’s **2.61×** as fast as the previous gather.

[Compare all three sizes and see the code](docs/benchmarks/development347/README.md) ·
[Timings and intervals](docs/benchmarks/development347/REPORT.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development347/compare.html)

## How fast is lookup by catalog name?

This earlier study isolates the name search. It used Astropy for output
on a different set of hosts. The [FITS writer study](#how-fast-is-writing-a-fits-table)
compares the two output methods on the same machines.

Selecting **105,783 SDSS quasars** by name took **4.183 s with Astropy**
and **21.463 ms with Rastropy**. That’s **183.80×** for the returned
table. Including FITS input, index construction and output gives **75.21×**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development345/large-mobile.svg">
  <img src="docs/benchmarks/development345/large.svg" alt="SDSS DR7, one measurement per quasar. Look up row numbers 398.70×, return the table 183.80× and run the whole FITS job 75.21× as fast as Astropy.">
</picture>

**Astropy** searches the sorted index once per name. **Ordered** uses
Rastropy’s earlier Rust binary search. **Rastropy** now groups equal
names once per call and finds each group by its full name. Both Rust
versions convert the position list once for all columns. Astropy
constructs the returned table. The example uses `records=False` to
reproduce the column slicing used for these measurements.

```python
import rastropy

table.add_index("name")

# Astropy
positions = table.loc_indices[names]          # 4.012 s
original = table[positions]                   # 4.183 s including lookup

# Same calls with Rastropy
with rastropy.accelerate_index_lookup():
    positions = table.loc_indices[names]      # 9.908 ms
with rastropy.accelerate_indexed_slicing(records=False):
    selected = table[positions]               # 21.463 ms including lookup
```

Each chart row includes the work above it. Speedups are medians of
32 paired ratios across four hosts. Requesting five bands per quasar
returns 528,915 rows. The search still ran **143.42×** as fast as
Astropy, while copying more rows brought selection to **35.69×** and
the full job to **16.45×**.

[Compare three sizes](docs/benchmarks/development345/README.md) ·
[Check parity](docs/benchmarks/development345/PROOF.md) ·
[Run the example](docs/table.md#batch-lookup-by-catalog-name) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development345/compare.html)

<details>
<summary>Earlier study of gathering rows after an ordered search</summary>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development336/large-mobile.svg">
  <img src="docs/benchmarks/development336/large.svg" alt="SDSS DR7, one measurement per quasar. Gathering rows 10.69×, selecting by name 62.73× and the whole FITS job 39.01× as fast as Astropy.">
</picture>

In this [earlier experiment](docs/benchmarks/development336/README.md),
**Lookup** used the ordered search alone. **Rastropy** also accelerated
row gathering. The [original search study](docs/benchmarks/development335/README.md)
shows the cost of searching separately. Use the new chart above for
a direct comparison between the search algorithms on the same hosts.

</details>

## How fast is Table construction from rows?

For 528,915 SDSS band measurements, `Table(rows=rows)` took **3.834 s
with Astropy** and **0.150 s with Rastropy**. The same FITS job,
including reading, sorting the Python rows by redshift and writing a
new table, took **4.727 s** and **1.052 s** respectively.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development334/super-mobile.svg">
  <img src="docs/benchmarks/development334/super.svg" alt="SDSS DR7, five bands on 105,783 quasars. Astropy Row input 24.73×, complete FITS job 4.50×, tuples 8.19× and dictionaries 14.40×.">
</picture>

The first row is part of the FITS job. The last two use the same
values supplied as tuples or dictionaries. Each speedup is the median
of 48 paired ratios across four hosts.

```python
from astropy.table import Table
import rastropy

original = Table(rows=rows)
with rastropy.accelerate_table_rows():
    accelerated = Table(rows=rows)
```

For rows from one numeric table, Astropy looks up each cell individually.
[Rust](rust/src/table_rows.rs) checks the indices in one pass and
NumPy gathers each column. Astropy builds the table. You can also use
`from rastropy.table import Table` to enable the same path directly.

[Compare three sizes](docs/benchmarks/development334/README.md) ·
[Try the example with uv](docs/table.md#constructing-tables-from-rows) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development334/compare.html)

</details>

<details>
<summary><strong>Coordinates and units</strong> · SkyCoord, EarthLocation, QTable and units</summary>

## How fast is SkyCoord with two Python lists?

For 899,259 ZTF positions, `SkyCoord` took **32.28 s with Astropy**
and **487 ms with Rastropy**. The entire 2° search went from
**32.84 s to 1.06 s**. Both wrote the same 420,574 matches, byte for
byte, on the test machine.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development361/overview-mobile.svg">
  <img src="docs/benchmarks/development361/overview.svg" alt="Astropy vs. Rastropy on ZTF DR24. SkyCoord from lists 66.49×, full Parquet to FITS search 31.05× and a separate QTable from individual angles 49.34×.">
</picture>

```python
from astropy.coordinates import SkyCoord
import rastropy

original = SkyCoord(ra, dec, unit="deg", frame="icrs")
with rastropy.accelerate_angle_lists():
    accelerated = SkyCoord(ra, dec, unit="deg", frame="icrs")
```

Astropy normally converts each value to an angle. [Rust](rust/src/angle_lists.rs)
collects each list in one pass, then Astropy builds the frame. The search
includes that call. The last row measures a separate table construction.

**Already have arrays?** Keep them. With the same precision, stock
Astropy took **130 ms** for the entire search using NumPy arrays.

[Compare all three sizes](docs/benchmarks/development361/README.md) ·
[Check input limits](docs/coordinate-batches.md#lists-of-numbers-or-angles) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development361/compare.html)

## How much faster are Earth-fixed positions?

`EarthLocation.from_geodetic` converts longitude, latitude and height
to Cartesian coordinates. For **113 observatories**, Rastropy cut
the time for individual conversions from **17.74 ms to 2.27 ms**.
Reading the registry, assigning site names and writing ECSV took
**25.91 ms with Astropy and 10.36 ms with Rastropy**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development363/overview-mobile.svg">
  <img src="docs/benchmarks/development363/overview.svg" alt="Astropy versus Rastropy. For 113 sites, individual conversions ran 7.81× as fast and JSON to ECSV ran 2.50× as fast. For 4,076,144 Fermi positions, one conversion ran 1.90× as fast and FITS to FITS ran 1.06× as fast.">
</picture>

With only the coordinate scope, **4,076,144 Fermi LAT positions** took 154 ms with
Astropy and 81 ms with Rastropy. The full FITS job took 1.429 s and
1.348 s respectively. The next comparison also speeds up FITS close.
All output files matched byte for byte.

```python
from astropy.coordinates import EarthLocation
import rastropy as rt

# Longitude and latitude in degrees, height in metres.
point = (-155.47, 19.82, 4139.0)
original = EarthLocation.from_geodetic(*point)
with rt.accelerate_geodetic():
    fast = EarthLocation.from_geodetic(*point)
assert original.value.tobytes() == fast.value.tobytes()
```

**If you only need positions**, try passing arrays first. For the
same 113 sites, one vector call in original Astropy took 178 µs,
versus 17.74 ms for 113 scalar calls. That **99.92×** gain comes
from batching. Rust brought the same vector call down to **23 µs**
(7.69×). A vector alone leaves out registry names and aliases.

[Compare five inputs](docs/benchmarks/development363/README.md) ·
[Original and accelerated scripts](docs/scripts.md#observatory-and-spacecraft-positions) ·
[Parity and limitations](docs/benchmarks/development363/PROOF.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development363/compare.html)

### Which change speeds up the Fermi job?

With the same eight input files on one machine, the **full job ran
1.42× as fast**, saving 29.8% of the time. The largest gain came from
copying FITS columns when closing each file.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development364/overview-mobile.svg">
  <img src="docs/benchmarks/development364/overview.svg" alt="4,076,144 Fermi LAT rows. Original Astropy vs. Rastropy. HDUList.close 595 ms vs 279 ms, 2.13×. EarthLocation.from_geodetic 132 ms vs 90 ms, 1.46×. Full FITS job 1.217 s vs 0.864 s, 1.42×.">
</picture>

The first two rows measure one scope at a time. The last uses both.
At 17,061 rows the full job showed no clear gain. This follow-up timed
all settings together on a different machine from the earlier trial.

```python
from examples.fermi_earth import track
import rastropy as rt

# Same ordered spacecraft files and two fresh output paths
original = track(paths, "stock.fits")
with rt.accelerate_geodetic(), rt.accelerate_fits_close():
    fast = track(paths, "both.fits")
```

[Compare each scope at four sizes](docs/benchmarks/development364/README.md) ·
[When the copies run](docs/fits-columns.md#keeping-columns-after-a-fits-file-closes) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development364/compare.html)

## How fast is moving Gaia positions to a new epoch?

For **6,306,468 stars**, Astropy's `SkyCoord.apply_space_motion` took
**6.00 s**, falling to **5.41 s** with Rastropy. Rust converts the
positions and rates. Astropy still handles time scales, propagation
through ERFA and the returned coordinates.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development365/overview-mobile.svg">
  <img src="docs/benchmarks/development365/overview.svg" alt="Astropy vs. Rastropy for 6,306,468 Gaia DR3 stars. FITS to FITS 6.803 s vs 6.092 s, 1.11×. Lightkurve correction 6.568 s vs 5.868 s, 1.12×. apply_space_motion 6.000 s vs 5.409 s, 1.11×. represent_as 1.876 s vs 0.526 s, 3.57×.">
</picture>

The **3.57×** speedup applies to the inner conversion only. Reading a
FITS catalog, applying Lightkurve's correction from J2016 to J2025 and
saving the positions took **6.80 s vs 6.09 s**. Every output file matched
byte for byte. These timings overlap.

```python
from astropy.time import Time
import rastropy as rt

# stars is an ICRS SkyCoord with proper motions and an observation epoch.
target = Time(2025.0, format="jyear", scale="tcb")
original = stars.apply_space_motion(new_obstime=target)
with rt.accelerate_space_motion():
    fast = stars.apply_space_motion(new_obstime=target)
```

[Compare four catalog sizes](docs/benchmarks/development365/README.md) ·
[Inputs and warning behavior](docs/coordinates.md#stellar-proper-motion) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development365/compare.html)

## How fast is collecting positions with units?

**The full ZTF catalog ran 2.46× as fast.** Reading 899,259 positions,
building individual degree pairs, collecting them in radians and
transforming to Galactic coordinates took **4.987 s with Astropy**
and **2.026 s with Rastropy**. If you can keep the numeric columns
together, vectorized Astropy finished in **130 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development343/total-mobile.svg">
  <img src="docs/benchmarks/development343/total.svg" alt="Full ZTF catalog for 16,384, 131,072 and 899,259 positions. Rastropy ran 2.63×, 3.13× and 2.46× as fast as Astropy. Array skips creating individual objects.">
</picture>

**What changed?** Prior Rastropy accelerated the constructor. The new
scope also covers `list(degrees)`. Rust checks the current unit as each
position is requested. NumPy builds a view that shares the original
storage. On the full catalog this step alone ran **1.06×** as fast as
Astropy. The full job's **1.048×** gain over prior Rastropy fell below
the study's 1.05× threshold.

```python
from astropy import units as u
import rastropy

points = list(degrees)                  # Astropy, one Quantity per position
original = u.Quantity(points, unit=u.rad)
with rastropy.accelerate_quantities():
    points = list(degrees)              # Rastropy accelerates both calls
    result = u.Quantity(points, unit=u.rad)
```

<details>
<summary>Compare the time spent building the list</summary>

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development343/iteration-mobile.svg">
  <img src="docs/benchmarks/development343/iteration.svg" alt="Building the list of degree pairs ran 1.16×, 1.10× and 1.06× as fast as Astropy across the three catalog sizes.">
</picture>

</details>

[Compare iteration and the full job](docs/benchmarks/development343/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development343/compare.html) ·
[Check iterator behavior](docs/benchmarks/development343/PROOF.md)

### What if I already have a list?

The earlier [constructor study](docs/benchmarks/development342/README.md)
placed only the collection call inside the scope.
For 899,259 ZTF positions already stored as individual Quantities,
`u.Quantity(points, unit=u.rad)` took **3,020 ms with Astropy** and
**45.66 ms with Rastropy**. The paired speedup was **69.15×**
(95% interval 57.22–74.14×).

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development342/collect-mobile.svg">
  <img src="docs/benchmarks/development342/collect.svg" alt="Collecting 16,384, 131,072 and 899,259 paired ZTF positions. Rastropy ran 40.21×, 62.47× and 69.15× as fast as Astropy.">
</picture>

**Astropy** checks the list in Python before stacking. **Prior**
accelerates stacking. **Rastropy** now [checks and gathers the pairs in
Rust](rust/src/quantity.rs) in the same pass. Astropy still converts
degrees to radians.

```python
from astropy import units as u
import rastropy

original = u.Quantity(points, unit=u.rad)
with rastropy.accelerate_quantities():
    result = u.Quantity(points, unit=u.rad)
```

**Already have numeric columns?** Keep them together. The purple
**Array** measurement uses `degrees.to(u.rad)` on a single Quantity.
It took **0.660 ms** for the same conversion. Dots mark very short bars.

Reading the catalog, creating the individual objects, collecting them
and transforming to Galactic coordinates took **5.107 s with Astropy**
and **2.134 s with Rastropy**. The full job ran **2.37×** as fast.
The array path skipped the list and took **133.56 ms** in total.

[Compare all three catalog sizes](docs/benchmarks/development342/README.md#from-parquet-to-galactic-coordinates) ·
[Open the offline chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development342/compare.html) ·
[Try the example](docs/benchmarks/development342/README.md#reproduce) ·
[Check parity](docs/benchmarks/development342/PROOF.md)

## How fast is SkyCoord on text?

For 262,144 ZTF positions, `SkyCoord` took **17.245 s with Astropy**
and **0.162 s with Rastropy**. Rust parses the list of strings directly.
Astropy builds the coordinate object. The paired speedup was **106.93×**
with a 95% interval of 104.55–107.37×.

```python
from astropy.coordinates import SkyCoord
import rastropy

# One string per position, such as "13.98378400 -27.63908200".
original = SkyCoord(lines, unit="deg")
with rastropy.accelerate_angle_parsing():
    accelerated = SkyCoord(lines, unit="deg")
```

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development324/sky-positions-mobile.svg">
  <img src="docs/benchmarks/development324/sky-positions.svg" alt="SkyCoord with accelerate_angle_parsing ran 106.93× as fast as Astropy on 262,144 decimal ZTF positions. The whole file job ran 33.17× as fast. The Galactic latitude selection on 105,783 SDSS quasar names ran 100.32× as fast.">
</picture>

The ZTF file job includes reading text, transforming to Galactic coordinates
and writing results. It took **0.532 s** with Rastropy. If the file has
two numeric columns, NumPy and stock Astropy completed it in **0.402 s**.

The SDSS job starts with quasar names in memory. Both versions selected
the same 73,277 objects. Its interval of **98.66–101.17×** crosses 100×.
See [all three ZTF sizes, the SDSS code and faster format-specific readers](docs/benchmarks/development324/README.md).

</details>

<details>
<summary><strong>Sky projections</strong> · WCS headers, pixel sizes and coordinate copies</summary>

### How fast are sky axes and projected pixel sizes?

Extracting the sky axes of an HI4PI radio cube took **40.14 µs in
Astropy** and **18.61 µs with Rastropy**. Adding a pixel scale
calculation gave a combined speedup of **2.23×**. Planning a mosaic
of eight 2MASS images showed no clear gain.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development360/overview-mobile.svg">
  <img src="docs/benchmarks/development360/overview.svg" alt="Astropy vs Rastropy. HI4PI sky axes 2.16×, axes plus pixel scales 2.23×, Herschel pixel area 1.99×, 2MASS mosaic planning 1.01× with no clear gain, BASS FITS job 8.552 s vs 6.388 s or 1.34×.">
</picture>

```python
from astropy.wcs import utils
import rastropy as rt

# w is the Astropy WCS of the cube.
original = utils.proj_plane_pixel_scales(w.celestial)
with rt.accelerate_wcs_axes():
    accelerated = utils.proj_plane_pixel_scales(w.celestial)
```

**Astropy** uses temporary axis names to track the selection. **Rastropy**
uses [Rust](rust/src/wcs_axes.rs) to restore the names and sizes and to
compute the scale of each axis. WCSLIB still selects the axes. These
calls use image headers and leave pixel intensities untouched.

The **BASS** job includes FITS input, selection, 132,312 detector models
and a byte-identical FITS export. If you only need sizes from normalized
linear matrices, [a NumPy rewrite](docs/benchmarks/development360/README.md#when-can-i-skip-the-wcs-loop)
was faster still at **312 ms**. It skips WCS construction and validation.

[Run the FITS example](docs/scripts.md#measuring-projected-pixel-sizes) ·
[All 15 timings](docs/benchmarks/development360/REPORT.md) ·
[Interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development360/compare.html)

### How fast is copying a sky projection?

Each batch cycles through the sky projections of four H.E.S.S. observations.
For **16,384 copies**, Astropy took **1.800 s**, the earlier Rastropy
frame scope took **1.195 s** and the WCS scope took **0.887 s**.
The median paired speedup over Astropy was **2.11×** (95% interval 1.97–2.26×).

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development341/copies-mobile.svg">
  <img src="docs/benchmarks/development341/copies.svg" alt="Astropy, earlier frame copies and Rastropy WCS copies. 256 copies 2.04×, 2,048 copies 2.07×, 16,384 copies 2.11×.">
</picture>

**Astropy** builds a blank WCS and copies cached sky coordinates in
Python. **Prior** uses `accelerate_frame_copies()`. **Rastropy** uses
[Rust](rust/src/wcs_components.rs) to copy supported coordinate metadata
and lets Astropy copy the projection. A change to the copy’s reference
pixel leaves the original intact.

```python
import rastropy

original = w.deepcopy()
with rastropy.accelerate_wcs_copies():
    accelerated = w.deepcopy()
```

[Try the example](docs/scripts.md#copying-a-sky-projection) ·
[Switch baselines](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development341/compare.html) · [Review the copy checks](docs/benchmarks/development341/PROOF.md)

</details>

<details>
<summary><strong>Images</strong> · ZScale limits, FITS previews, CCD arithmetic and cosmic-ray removal</summary>

### How fast is ZScale?

For **six Palomar bias frames**, computing a shared display range took
**29.98 ms in Astropy and 1.15 ms with Rastropy**. The whole job,
from opening the files to closing a grayscale PNG, took **140.70 ms
and 83.61 ms**. The two runs wrote identical files.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development375/overview-mobile.svg">
  <img src="docs/benchmarks/development375/overview.svg" alt="Six Palomar frames. One shared ZScale fit sped up 26.11× and the complete preview 1.68×. With six individual fits, the limits sped up 5.70× and the preview 1.59×.">
</picture>

```python
from astropy.visualization import ZScaleInterval
import rastropy as rt

# cube has shape (6, 4128, 2080) and dtype uint16.
original = ZScaleInterval().get_limits(cube)
with rt.accelerate_image_limits():
    accelerated = ZScaleInterval().get_limits(cube)
```

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/visualization/interval.py#L321-L382)
copies valid pixels before taking a sample. [Rust](rust/src/zscale.rs)
goes straight to the sampled pixels on unmasked integers. Astropy sorts
them and fits the contrast in both cases. The PNG jobs also use
`rt.accelerate_fits()` to read the images.

If you already slice the integers yourself, keep that comparison in
mind. [A NumPy slice](docs/benchmarks/development375/outcome.py#L14-L26)
took **1.00 ms** for the same fit. Masked floats require a scan. On a
Hubble exposure with 481,126 flagged pixels, Rastropy was **3.78×**
as fast as the manual approach and **3.77×** as fast as stock Astropy.

[Compare 18 tasks](docs/benchmarks/development375/README.md) ·
[Try a contact sheet](docs/scripts.md#zscale-contact-sheets) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development375/compare.html)

## How fast is CCD arithmetic?

Subtracting a background and applying gain to **8.59 million Palomar
pixels** took **74.33 ms with Astropy and 29.92 ms with Rastropy**.
The same call took 55.82 ms with the prior CCD mode on this host.
The new Rust loop checks and computes up to 384 pixels at a time.

```python
import rastropy

# ccd and sky are Astropy CCDData images. gain is in electrons per ADU.
original = ccd.subtract(sky).multiply(gain)
with rastropy.accelerate_uncertainties():
    errors = ccd.subtract(sky).multiply(gain)
with rastropy.accelerate_uncertainties(ccd_arithmetic=True):
    accelerated = ccd.subtract(sky).multiply(gain)
```

**Errors** accelerates the standard deviations. **Prior** and **Current**
also compute pixels in Rust with `ccd_arithmetic=True`. Speedup compares
Current with Astropy. Each clock includes scope setup and teardown on
images already in memory.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development328/calibrate-mobile.svg">
  <img src="docs/benchmarks/development328/calibrate.svg" alt="Sky subtraction and gain correction with accelerate_uncertainties. Current CCD mode ran 1.84×, 1.97× and 2.47× as fast as Astropy on the medium, large and full frames.">
</picture>

[Compare the four operations](docs/benchmarks/development328/README.md#individual-operations)
or download the [interactive timings](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development328/compare.html).
Stock repeat timings were unstable for three isolated operations, so
those charts omit the ratios.

The full [31-statement guide](docs/benchmarks/development328/REPORT.md)
took 81.31 ms with stock packages, 13.11 ms with prior CCD mode and
12.39 ms with current CCD mode. Both Rastropy runs use the default
cosmic-ray filters.
[Supported inputs and parity limits](docs/benchmarks/development328/PROOF.md)

## How fast is cosmic-ray removal?

**45.47× as fast as stock on the full Palomar exposure.** CCDProc
took **14.49 s** to clean 8.59 million pixels. Rastropy took **1.98 s**
with its default filters and **319.39 ms** with the optional Rust detector.
All three returned identical cleaned pixels and masks on one CPU.

```python
import ccdproc
import rastropy

# ccd is an Astropy CCDData image in ADU. Settings are for this exposure.
original = ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)
with rastropy.accelerate_ccdproc(fused_lacosmic=True):
    accelerated = ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)
```

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development331/regions-mobile.svg">
  <img src="docs/benchmarks/development331/regions.svg" alt="Stock CCDProc versus Rastropy filters and the fused Rust detector. With accelerate_ccdproc(fused_lacosmic=True), cosmic-ray removal ran 45.29× as fast as stock on 512 by 544 pixels, 48.60× on 1,536 by 1,568 and 45.47× on the full Palomar frame. The reduction guide ran 6.92× as fast as stock but took longer than with the default filters.">
</picture>

**CCDProc** uses the original Astro-SCRAPPY detector. **Filters** runs
its median filters in Rust. **Fused** also runs detection and repairs
in Rust. After the first pass, Rust revisits only regions where a hit
could affect the result. On the full frame this ran **1.49×** as fast as
the earlier Rust detector. Peak process memory was 708.1 MiB
for stock and 377.2 MiB for the fused run.

**Use the default filters for the small guide example.** It needs
one pass. The 31 statements took 11.84 ms with the default filters,
11.77 ms with the previous fused build and 13.05 ms with the new one.
The [project chart](#how-fast-are-the-ten-projects) uses the
[default detector with CCD arithmetic](docs/benchmarks/development328/README.md).

[Compare image sizes and Rust versions](docs/benchmarks/development331/README.md) ·
[Timing intervals and memory](docs/benchmarks/development331/REPORT.md) ·
[Supported settings](docs/ccdproc-spatial.md#tiled-detector)

</details>

<details>
<summary><strong>Variable stars</strong> · ZTF light curves and grouped catalog calculations</summary>

## How fast is a variability search?

The [ZTF DR24 benchmark](docs/benchmarks/development321/README.md)
measures how much each source varies in brightness. It marks rejected
visits with NaNs and uses the original Astropy table API.

```python
import numpy as np
import rastropy

# grouped is an astropy.table.Table already grouped by object ID.
original = grouped.groups.aggregate(np.nanstd)
with rastropy.accelerate_tables(aggregate=True):
    accelerated = grouped.groups.aggregate(np.nanstd)
```

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development321/ztf-scatter-mobile.svg">
  <img src="docs/benchmarks/development321/ztf-scatter.svg" alt="Grouped standard deviation with missing ZTF visits. For 5,138 sources 90.44×, for 28,089 sources 140.83×, for 195,600 sources 168.73×.">
</picture>

On 195,600 sources this call took **18.60 s with Astropy and 0.11 s
with Rastropy**. Including Parquet input, filtering, grouping, selection
and ECSV output, the same job took **26.83 s and 1.59 s**.
See [complete job times](docs/benchmarks/development321/README.md#parquet-to-ecsv)
and [six-hour Kepler bins](docs/benchmarks/development321/README.md#kepler-69).

### How fast is a peak-to-peak brightness measurement?

On the same survey region, use `grouped.groups.aggregate(np.nanmin)`
for the brightest magnitude and `np.nanmax` for the faintest. The file
job includes both calls. It reads the visits, groups them by source and
writes the 121,390 sources whose magnitudes span at least 0.5 mag.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development329/range-super-mobile.svg">
  <img src="docs/benchmarks/development329/range-super.svg" alt="Astropy and Rastropy for 15,944,659 ZTF visits. groups.aggregate(np.nanmin) 87.35×, groups.aggregate(np.nanmax) 87.43×, Parquet to ECSV 12.84×.">
</picture>

Across 15,944,659 visits, the complete job took **19.18 s with Astropy**
and **1.48 s with Rastropy**. The paired speedup was **12.84×**.
[Compare three input sizes](docs/benchmarks/development329/README.md)
or [download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development329/compare.html).

## Try a catalog calculation

```python
import numpy as np
from astropy.stats import biweight_location, biweight_scale
from astropy.table import Table
from rastropy import accelerate_tables, capture_dispatch

rng = np.random.default_rng(42)
visits = Table({
    "objectid": np.repeat(np.arange(1_000), 40),
    "mag": rng.normal(18.0, 0.2, 40_000).astype("f4"),
    "hmjd": rng.uniform(60_000, 60_365, 40_000),
})
visits["mag"].unit = "mag"

with capture_dispatch() as calls, accelerate_tables(aggregate=True):
    sources = visits.group_by("objectid")
    centers = sources.groups.aggregate(biweight_location)
    scatter = sources.groups.aggregate(biweight_scale)

print(centers[:3], scatter[:3], calls)
```

For direct imports, `from rastropy.table import Table` provides a subclass
with guarded grouping and aggregation. The scope above keeps the original
class. Scopes can temporarily replace module or class attributes. Use them
on the main thread in a synchronous region. Imports made earlier can bypass
some scopes. Use `rastropy.use_backend("astropy")` as a context manager
to compare against delegated behavior, or set
`RASTROPY_DISABLE_ACCELERATION=1` before running a program.

For tables with long lists of exposure or event identifiers in `meta`,
use [metadata copying](docs/metadata-copies.md). The local `Table.copy()`
and `QTable.copy()` can batch these copies in Rust. Existing scripts
can keep Astropy imports and opt in with `--scope metadata-copies`.

For batches of integer catalog IDs, add an index with
`catalog.add_index("objectid")` and use `catalog.loc[ids]` or
`catalog.loc_indices[ids]` inside `with rastropy.accelerate_index_lookup():`.
The [indexing guide](docs/benchmarks/development258/PROOF.md) covers duplicate
matches, missing keys, composite indices and the Gammapy observation test.

To select visits from the example above and order them by observation
time, combine the three scopes around standard Astropy operations.

```python
import rastropy

targets = np.arange(199, -1, -1, dtype=np.int64)
with (
    rastropy.accelerate_index_lookup(),
    rastropy.accelerate_column_sort(),
    rastropy.accelerate_indexed_slicing(),
):
    visits.add_index("objectid")
    selected = visits[visits.loc_indices[targets]]
    ordered = selected[selected.argsort("hmjd", kind="stable")]

assert len(ordered) == 8_000
assert np.all(np.diff(ordered["hmjd"]) >= 0)
```

The [sorter](docs/benchmarks/development259/PROOF.md) accelerates
explicitly stable numeric sorts and eligible index construction. Indexed
slicing can speed up copying an index to the reordered rows. Each scope
can delegate to Astropy when a call falls outside its supported domain.
If you plan to edit an indexed key after reordering, see the
[copy and reindex example](docs/benchmarks/development259/CHECKS.md#editing-a-reordered-table).
Astropy 7.2.4 can retain a reference to the earlier table's column.

</details>

<details>
<summary><strong>Uncertainty estimates</strong> · jackknife and bootstrap on SDSS spectra</summary>

## Estimate uncertainty without a dense resampling table

For a one-dimensional array of measurements, the
[jackknife implementation](docs/statistics.md#delete-one-jackknife)
computes means, sums, medians, variances and standard deviations in
linear space. Default variance and standard deviation still require
quadratic work. To keep Astropy imports, use `--scope jackknife` or
retrieve the function inside the scope.

```python
import numpy as np
from astropy import stats
import rastropy

offsets = np.random.default_rng(9).normal(size=2048)
with rastropy.accelerate_jackknife(), rastropy.capture_dispatch() as calls:
    estimate, bias, error, interval = stats.jackknife_stats(offsets, np.mean)
print(estimate, error, interval, calls)
```

Check dispatch on a bounded sample first. Unsupported statistics,
data types and runtimes use Astropy, which can allocate a very large
matrix. The [SDSS example](examples/sdss_jackknife.py) and
[measurements](docs/benchmarks/development359/README.md) cover
spectral redshift differences from FITS input through ECSV export.

### How does the SDSS job scale?

Each run reads the same 546,856-row FITS file, selects the spectra shown
below and writes an ECSV table. Each redshift bin gets three jackknife
estimates. For **55,027 spectra** the job took **6.765 s with Astropy,
146 ms with the previous build and 65 ms with the new Rust kernel**.
The paired speedup over Astropy was **104.50×**. For the largest
selection, 283,225 spectra, it was **58.55×**.

Compare each row separately. These are in-process times on one CPU
per size. Blue shows stock Astropy. Green shows the earlier Rust build
and red shows the new one. The ratio compares blue with red.

<picture>
  <source media="(max-width: 640px)" srcset="assets/sdss-files-mobile.svg">
  <img src="assets/sdss-files.svg" alt="SDSS FITS to ECSV. Astropy, prior and current Rastropy. Current vs Astropy. For 7,441 spectra 25.50×, 55,027 spectra 104.50× and 283,225 spectra 58.55×.">
</picture>

**Why does the statistic matter?** On one prepared bin, changing only
the second argument of `stats.jackknife_stats` changes the speedup
substantially. Rust finds the middle values once and reuses them for
every median. The standard deviation still needs a pass over the
remaining values for every deletion. The new kernel processes up to
eight deletions at a time, preserving the order of additions within
each. For one standard deviation estimate that brought the earlier
Rust time of 17.77 ms down to 7.90 ms.

<picture>
  <source media="(max-width: 640px)" srcset="assets/sdss-stats-mobile.svg">
  <img src="assets/sdss-stats.svg" alt="Astropy, prior and current Rastropy on 7,441 prepared SDSS residuals. Current vs Astropy. Mean 529.55×, median 3172.07×, standard deviation 26.38×.">
</picture>

[Compare both Rust builds](docs/benchmarks/development359/README.md)
or inspect [paired timings, intervals and memory](docs/benchmarks/development359/REPORT.md).
All 283,225 leave-one-out variances matched independently materialized
NumPy rows. [Proof and limits](docs/benchmarks/development359/PROOF.md)
explain what this establishes. The
[earlier study](docs/benchmarks/development309/README.md) also includes
a streaming NumPy alternative.

### How fast is bootstrap resampling?

On 16 SDSS quasar spectra, `stats.bootstrap` took **171.138 ms in
Astropy and 1.315 ms in Rastropy** for 10,000 standard deviations.
That’s **129.81×** the speed of the original call. Vectorized NumPy
was much closer at **1.11×** the Rastropy time. Batching the draws
accounts for much of the gain.

<picture>
  <source media="(max-width: 640px)" srcset="assets/bootstrap-small-mobile.svg">
  <img src="assets/bootstrap-small.svg" alt="Astropy bootstrap versus accelerate_bootstrap on 16 spectra. Standard deviation 129.81× and mean 78.29×. The stock median repeat was too noisy to report a speedup.">
</picture>

Each pair uses the same initial random state. The dash means the two
Astropy timings varied beyond the [stability limit](docs/benchmarks/development319/METHOD.md).
To compare the results yourself, seed both runs identically.

```python
import numpy as np
from astropy import stats
from astropy.utils import NumpyRNGContext
import rastropy

x = np.linspace(-0.01, 0.01, 16)  # Small example with synthetic residuals
with NumpyRNGContext(42):
    original = stats.bootstrap(x, bootnum=10000, bootfunc=np.std)
with NumpyRNGContext(42), rastropy.accelerate_bootstrap():
    accelerated = stats.bootstrap(x, bootnum=10000, bootfunc=np.std)
assert original.tobytes() == accelerated.tobytes()
```

The same call measured **36.88×** on 64 spectra and **1.47×** on
7,441 spectra. Reading a FITS catalog, bootstrapping medians for 199
redshift bins and exporting ECSV took **10.75 s with Astropy and 3.38 s
with Rastropy**. See the [full comparison](docs/benchmarks/development319/README.md)
and [supported inputs](docs/statistics.md#bootstrap-resampling).

</details>

<details>
<summary><strong>Transit searches and planning</strong> · periods, exposure windows and predictions</summary>

### Catalogs, exposure windows and transit predictions

On a [ZTF DR24 catalog with 2,483,883 visits](docs/benchmarks/development274/README.md),
the same PyArrow loader and Astropy calls took 159.21 seconds with stock
Astropy and 1.26 seconds inside `accelerate_tables(aggregate=True)`.
The median speedup was **126.17×** with a paired 95% interval of
119.38–133.14×. Switching to the [Rust reader](docs/table.md#keeping-rejected-visits-in-place)
as well gave 225.13×. Both smaller sizes had inconclusive controls.
This is one survey analysis on one machine. The broader workflow target
remains open.

For masked photometry, try the [FITS example](docs/scripts.md#variability-in-a-fits-catalog)
with `uv run python -m rastropy --scope tables-aggregate --audit examples/visit_scatter.py visits.fits`.
The [earlier ZTF DR24 study](docs/benchmarks/development273/README.md) compared
grouped standard deviation, MAD, sigma clipping and source selection.
All 90 runs matched within size. On 2,065,706 visits the observed median
fell from 159.91 to 2.63 seconds including file preparation. Variation
between independent Astropy controls made the speed comparison inconclusive.
In a separate [full-tile FITS check](docs/benchmarks/development273/FITS.md),
all five statistics matched stock Astropy for all 195,600 eligible objects.

### How fast is a transit search?

**Searching 32 ZTF light curves took 14.48 seconds with Astropy and
0.137 seconds with Rastropy** on one CPU. The paired speedup was
106.05× with a 95% interval of 104.93–106.37×. The same search ran
85.88× as fast for one star and 93.99× as fast for eight.

Blue shows Astropy, teal shows the prior Rust search and red shows
the new version. Rust sorts the occupied phase bins by position and
input order. It can then check four possible transit windows at once.
On 32 stars the new search was 1.52× as fast as the previous one.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development355/ztf-mobile.svg">
  <img src="docs/benchmarks/development355/ztf.svg" alt="Astropy, prior Rastropy and current Rastropy for ZTF field 558. 1 star 85.88×. 8 stars 93.99×. 32 stars 106.05×.">
</picture>

Both versions call Astropy's `BoxLeastSquares.power`. With an existing
model, trial periods and durations, the only code change is the scope.

```python
import rastropy

original = bls.power(periods, durations, method="fast")
with rastropy.accelerate_transit_search(workers=1):
    accelerated = bls.power(periods, durations, method="fast")
```

The chart includes converting magnitudes to flux, searching 2,048
periods per star, selecting the strongest signal and computing a mask
and fitted model. It starts with the selected light curves in memory.
The [second sample](examples/short_transits.py) comes from four other
ZTF fields and uses 512 periods and shorter transit durations.

For 64 white dwarf candidates, runtime fell from 21.05 seconds to
57 ms. The paired speedup was **368.92×** with a 95% interval of
366.10–372.79×. Both tests used one logical CPU per job. The 512
trial periods cover 1–40 days. The [published eclipse search](docs/benchmarks/keller-bls/README.md)
uses much shorter periods and millions of trials.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development355/holdout-mobile.svg">
  <img src="docs/benchmarks/development355/holdout.svg" alt="Astropy, prior Rastropy and current Rastropy for White dwarf candidates. 4 candidates 240.52×. 16 candidates 333.45×. 64 candidates 368.92×.">
</picture>

Use `uv run python -m rastropy --scope transit-search --audit search.py`
to keep existing Astropy imports. See the [timings and paired intervals](docs/benchmarks/development355/REPORT.md),
[parity checks](docs/benchmarks/development355/PROOF.md) and
[interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development355/compare.html).
These are targeted searches on sparsely sampled stars. The [complete
Kepler-69 notebook](#how-much-faster-are-sky-maps-and-light-curves)
also loads files and plots the results. Its measured gain remains 2.30×.

### Exposure windows and transit predictions

For time arithmetic, use [UTC exposure windows](docs/time-offsets.md).
A column of photon times plus a row of offsets produces an array of
start, midpoint and end times. The same Rust path supports single dates
and paired durations. The UTC calculation advances in atomic time so
a window can cross a leap second.
The [Fermi exposure study](docs/benchmarks/development277/README.md)
measured 5.38× to 8.27× over Astropy on a GitHub runner. For 3,776,789
photons the complete calculation took 0.698 seconds and used 545 MiB
peak RSS including verification. All three controls passed. The
[synthetic edge check](docs/benchmarks/development277/BOUNDARIES.md)
shows when UTC arithmetic in both libraries gives a different decision
from comparing endpoints in mission seconds.

For repeated transits, use the [Kepler example](docs/time-scales.md#predict-transit-windows).
It keeps Astropy imports and uses Rust to scale and combine two-part
dates. For all 8,054 DR25 signals, the calculation of 3,959,855 windows
took 0.451 seconds with the scope and 1.918 seconds with stock Astropy.
The [paired comparison](docs/benchmarks/development282/REPORT.md)
measured 4.25× for this calculation. CSV loading and FITS output were
outside the timer.

For observing plans, `uv run python -m rastropy --scope observing plan.py`
reuses exact dates across a full night and short exposure checks.
The [Astroplan study](docs/benchmarks/development271/README.md) records
the original tutorial failure, the corrected scheduler and visibility
windows for up to 1,024 SDSS targets.

For repeated observations, [`rastropy.coordinates.get_body`](docs/bodies.md)
shares the Sun or Moon light-time calculation across identical instants.
Existing Astropy and Astroplan scripts can use `--scope observing --scope time-scales`.
The [lunar illumination study](docs/benchmarks/development270/README.md)
checks the original Astroplan calculation, both accelerated paths
and a NumPy alternative on up to 732,246 NEOWISE detections.

For new image grids, import [`pixel_to_pixel`](docs/wcs-reuse.md#project-a-grid-once)
from `rastropy.wcs.utils` or run an existing Astropy script with
`--scope pixel-mappings`. Each call projects the input positions
in blocks without saving coordinates. Use `--scope reproject-mappings`
to reuse checked mappings and sample supported FITS image planes in Rust.
Eligible grids with at least
262,144 positions can use up to four workers by default.
Use `rastropy.accelerate_pixel_mappings(workers=1)` for a serial run.

</details>

<details>
<summary><strong>Solar coordinates</strong> · SunPy projections and coordinate grids</summary>

For solar images and coordinate cubes, keep your existing Astropy imports
and run `uv run python -m rastropy --scope geometry --audit script.py`.
The [geometry scope](docs/solar-geometry.md) handles eligible conversions,
rotations, translations, longitude wrapping, norms, dot products and cross products.

### How fast are solar coordinate methods?

**SunPy’s full example took 8.28 s with Astropy and 5.24 s with
Rastropy** on one CPU. The biggest saving on the prepared grid came
from converting Cartesian positions to angles and distances. That
call fell from 2.18 s to 396 ms, a **5.50× speedup**.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development330/sunpy-mobile.svg">
  <img src="docs/benchmarks/development330/sunpy.svg" alt="Speed over Astropy on one CPU. SunPy reprojection 1.58×. Four calls in one scope 3.27×. points.transform(matrix) 1.11×. rotated.norm() 1.00×. S.from_cartesian(rotated) 5.50×. sky.to_cartesian() 1.21×.">
</picture>

The first row includes the FITS read, both reprojections and both plots.
The remaining rows time a separate calculation on 16,777,216 positions
sampled from the same SDO/AIA image. The combined row includes the four
calls below it. Rust handles rotation and both conversions. Astropy
computes the norm directly from its packed coordinate array.
`S` stands for Astropy’s `SphericalRepresentation`.

[Compare all three grid sizes](docs/benchmarks/development330/README.md) ·
[Download the offline solar chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development330/compare.html)

<details>
<summary>Earlier benchmark for adding the observer position</summary>

**In the earlier origin shift study, reprojection took 6.25 s with Astropy and 4.25 s with
Rastropy** on one CPU. The first row includes reading the AIA image,
both reprojections and both plots. The other rows time one Astropy
operation on positions sampled from that image. Rust adds the observer
position and writes the three output arrays directly.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development310/solar-mobile.svg">
  <img src="docs/benchmarks/development310/solar.svg" alt="SunPy on one CPU. The full example ran 1.47× as fast. Adding the observer position had unstable stock timings at 1 million positions and ran 1.27× and 1.31× as fast at 4 and 17 million positions.">
</picture>

The [solar benchmark](docs/benchmarks/development310/README.md) also
compares the previous Rastropy build. Adding Rust translations alone
showed no clear improvement to the whole example. An [earlier study](docs/benchmarks/development279/README.md)
tested up to four workers and found some differences between hosts
in Astropy's viewing angles and warnings.

</details>

The same geometry scope handles [angular offsets](docs/coordinates.md#angular-offsets)
from a field center or between matched catalogs. In a
[ZTF study](docs/benchmarks/development307/README.md) of up to 4,339,839
objects, prepared matched offsets ran **2.45×** and **2.11×** faster on
the two smaller samples. The largest sample had an unstable control for
that operation. In that earlier build, only the medium sample cleared
the 5% improvement threshold for the full calculation.

The geometry scope now also handles [first-time neighbor searches](docs/sky-search.md#first-match-on-large-catalogs).
In the [follow-up benchmark](docs/benchmarks/development308/README.md),
the full calculation including catalog construction, matching, selection
and offsets ran **1.45× to 1.51×** as fast as stock across all three cuts.
SciPy retains the public tree and resolves close ties. No cached-query
gain over stock met the same rule.

The [Fermi LAT study](docs/benchmarks/development276/README.md) checked
624 table copies across three sizes up to 3,776,789 events. All passed
the state and isolation checks. **All 12 speed comparisons were
inconclusive** because repeated stock timings varied too much.
The same Rust scope preserved selected science at all 19 checkpoints of
a Gammapy Crab analysis. Generated names, timestamps and related
checksums differed. See the [copy contract](docs/metadata-copies.md)
for the assumptions and the limits of the solver and graph tests.

### Drawing a second coordinate grid

For WCSAxes, keep `ax.get_coords_overlay("fk5")` and the canvas draw
inside `with rastropy.accelerate_wcs_overlays():`. The
[radio example](examples/radio_overlay.py) uses the same plotting code
in both runs. [Run it with uv](docs/benchmarks/development318/README.md#use-the-same-astropy-calls)
and compare the two PNG files.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development318/batches-mobile.svg">
  <img src="docs/benchmarks/development318/batches.svg" alt="Matching FK5 to Galactic batches with and without accelerate_wcs_overlays. 512 positions 24.00×, 48,000 positions 6.88×, 65,536 positions 2.99×, 1,048,576 positions 4.28× and 5,153,387 positions 4.12×.">
</picture>

These bars time **coordinate transforms only**. If you can combine
small batches, [one stock call](docs/benchmarks/development318/README.md#what-if-i-only-need-the-coordinates)
can be faster. For all 5,153,387 positions, one Astropy call took
517 ms, Astropy in batches took 1,606 ms and Rastropy in batches
took 390 ms. The [H I tutorial through the velocity plot](docs/benchmarks/development318/REPORT.md)
went from 597 ms to 556 ms with rendering included.

</details>

<details>
<summary><strong>Gamma-ray spectra</strong> · Gammapy fitting, covariance and region copies</summary>

### Where did Gammapy save time?

The full H.E.S.S. Crab spectrum tutorial took **100.79 s with Gammapy
and Astropy** and **9.87 s with Rastropy**. That’s **10.21× as fast**
across eight hosts (95% interval 9.44–10.77×). **Prior** shows the same
Rastropy build with Minuit batching off.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development351/tutorial-mobile.svg">
  <img src="docs/benchmarks/development351/tutorial.svg" alt="Gammapy with Astropy, prior Rastropy and Rastropy with Minuit batching. Full tutorial 10.21×, both estimators 16.47×, 132 Minuit fits 8.78×, energy slices 0.94× with no clear gain.">
</picture>

The two estimators include all 132 fits and 41 energy slices. Turning
on batching reduced fit time from **1.310 s to 1.131 s** (1.18× as fast
as Prior). The full tutorial gained only **1.5%** over Prior, below the
study’s 5% threshold. Energy slicing showed no clear gain over stock.

**What changed in `fit.optimize()`?** Gammapy evaluates each observation
separately. At each eligible trial value, Rastropy sends all observations
through [Rust](rust/src/wstat.rs) together, keeping each spectrum’s mask
and summation order. Minuit still picks the next value. Use a fresh
fitter and fresh spectra for each run because fitting changes the model.

This example uses four synthetic spectra from the repository.

```python
from gammapy.modeling import Fit
from examples.gammapy_minuit import observations
import rastropy

fit, spectra = Fit(), observations()
original = fit.optimize(datasets=spectra)

fit, spectra = Fit(), observations()
with (
    rastropy.accelerate_gammapy_covariance(shared_model=True),
    rastropy.accelerate_gammapy_fits(minuit_batch=True),
):
    accelerated = fit.optimize(datasets=spectra)
```

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development351/fits-mobile.svg">
  <img src="docs/benchmarks/development351/fits.svg" alt="Standalone Fit.optimize with 27 energy bins. Rastropy was 6.46× as fast on 4 spectra, 5.29× on 32 spectra and 6.01× on 256 spectra.">
</picture>

The timed standalone fits use four observed spectra and repeat them for
the larger sizes. At 256 spectra, one fit took **4.341 s** with Gammapy
and Astropy, **0.808 s** with Rastropy’s earlier WStat and covariance
options, and **0.722 s** with batching. These timings include scope costs.

[Run the example](docs/scripts.md#fitting-a-shared-source-normalization) ·
[Switch baselines](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development351/compare.html) ·
[See all timings](docs/benchmarks/development351/REPORT.md) ·
[Check parity and limitations](docs/benchmarks/development351/PROOF.md)

<details>
<summary>Earlier comparison of Gammapy map copies</summary>

The H.E.S.S. Crab spectrum tutorial ran **9.90× as fast** with Rastropy
(95% interval 9.68–10.26×). All 107 statements took **96.08 s** with
Gammapy and Astropy, **9.74 s** with the earlier Rastropy settings and
**9.61 s** with map copies enabled.
The map option alone had **no clear effect** on the full analysis
(1.015×, 95% interval 0.999–1.024×).

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development344/tutorial-mobile.svg">
  <img src="docs/benchmarks/development344/tutorial.svg" alt="Gammapy with Astropy, earlier Rastropy and Rastropy with map copies. Full tutorial 9.90×, Both estimators 15.94×, Energy slices 1.01×.">
</picture>

The 41 energy selections inside the two estimators took **22% more time**
with the map option than with the earlier settings (0.819×, 95% interval
0.786–0.884×). The option stays off by default. If energy selection
dominates your work, keep `maps=False`.

**What changed in `RegionNDMap.copy()`?** Gammapy copies each map’s
geometry with Python. [Rust](rust/src/region_copy.rs) now copies the
sky region and energy axis together. Gammapy still builds the result.

```python
import rastropy

original = counts.copy()
with rastropy.accelerate_gammapy_regions(maps=True), rastropy.accelerate_wcs_copies():
    accelerated = counts.copy()
```

For **16,384** calls to `RegionNDMap.copy()`, time fell from **4.743 s**
with Gammapy and Astropy to **3.131 s** with Rastropy. That’s **1.53×**
as fast (95% interval 1.50–1.61×). The previous copy settings took
**3.928 s**, so the map option alone gave **1.27×** (1.24–1.34×).

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development344/copies-mobile.svg">
  <img src="docs/benchmarks/development344/copies.svg" alt="Gammapy with Astropy, earlier Rastropy and Rastropy with map copies. 256 copies 1.51×, 2,048 copies 1.53×, 16,384 copies 1.53×.">
</picture>

The batches repeat four observed count maps. They measure copy volume
separately from the full analysis. [Switch baselines](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development344/compare.html) ·
[See all timings](docs/benchmarks/development344/REPORT.md) · [Review the checks](docs/benchmarks/development344/PROOF.md)

</details>

<details>
<summary>Earlier measurement of sky region copies</summary>

The [Crab spectrum tutorial](docs/benchmarks/development338/README.md)
took **103.00 s with Gammapy and Astropy** and **10.73 s with Rastropy**.
Across eight hosts the median paired speedup was **9.47×**
(95% interval 9.22–9.81×). The two flux estimators accounted for
95.28 s of the original run. They took 6.43 s with Rastropy.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development338/tutorial-mobile.svg">
  <img src="docs/benchmarks/development338/tutorial.svg" alt="Gammapy with Astropy, previous Rastropy and Rastropy with region copies. The full tutorial ran 9.47× as fast as Gammapy, both estimators together 14.81× and their 41 energy selections 1.13×.">
</picture>

**Gammapy** selects the energy bins and copies each sky region with
Python. **Prior** already speeds up spectrum fitting, sensitivity
searches and covariance. **Rastropy** adds [Rust copies of sky regions](rust/src/region_copy.rs).
Gammapy still builds the geometry and Astropy handles the angles.

The 41 energy selections took 1.63 s with Gammapy, 2.33 s with Prior
and 1.49 s with region copies. That’s **1.53× as fast as Prior** for
selection. Across the full tutorial the added option gave 1.04×,
below the study’s 5% threshold. To try this option on its own, keep
the original call and wrap it in a scope.

```python
import rastropy

original = datasets.slice_by_energy(low, high)
with rastropy.accelerate_gammapy_regions():
    accelerated = datasets.slice_by_energy(low, high)
```

[Run a small example](docs/scripts.md#selecting-energy-bands-from-sky-regions) ·
[Compare 4, 16 and 64 spectra](docs/benchmarks/development338/README.md#selecting-27-energy-bins) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development338/compare.html) ·
[See the parity checks](docs/benchmarks/development338/PROOF.md)

</details>

<details>
<summary>Earlier measurement of batched WStat</summary>

The [batching study](docs/benchmarks/development337/README.md) measured
9.27× for the full tutorial, 14.19× for both estimators, 14.40× for
the original bins and 13.89× for the regrouped bins relative to stock.
With `batch=True`, Rust combines four observations for a shared
normalization. Batching alone gave 1.028× over the preceding scopes.
[Try a normalization scan](docs/scripts.md#scanning-a-shared-source-normalization).

</details>

<details>
<summary>Earlier measurement of joint fitting alone</summary>

In the [earlier study](docs/benchmarks/development333/README.md),
the full tutorial took 109.53 s with Gammapy and 12.30 s with Rastropy
(8.98×). The joint fit ran 6.36× as fast as stock. Adding `joint=True`
to the previous scopes improved the fit **3.67×** and the whole tutorial
**1.10×** on those hosts. [Try the 13-point index scan](docs/scripts.md#joint-spectrum-fits).

</details>

</details>

<details>
<summary><strong>Plotting</strong> · FITS images, sky maps and light curves</summary>

### How fast is displaying a FITS image?

**Turning 24 Palomar FITS exposures into full-resolution color images
took 4.13 seconds with Astropy and Matplotlib and 1.36 seconds with
Rastropy.** All 206,069,760 pixels matched an
[independent reconstruction](docs/benchmarks/development354/PROOF.md#checking-the-detector-images).
The clock stops when the color planes are ready in memory. Saving
PNGs would take additional time.

Blue runs the original packages. Teal adds earlier Rastropy settings
for FITS and percentile limits. Red also uses Rust to apply the
square root stretch and look up colors. That last change saved
**1.09 seconds** on the largest job. The Photutils guide uses Gaussian
rendering in place of FITS reading. Its additional gain from the
new scope was only 0.5%, below the 5% reporting threshold.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development354/overview-mobile.svg">
  <img src="docs/benchmarks/development354/overview.svg" alt="Original packages compared with prior and current Rastropy. Photutils aperture guide 1.12×, FITS to color for one frame 2.59×, eight frames 2.61×, 24 frames 3.05×.">
</picture>

These are the two display calls for a detector array `image`. The
normalization object and palette are the same for both paths.

```python
from astropy.visualization import simple_norm
from matplotlib import colormaps
import rastropy as rt

norm = simple_norm(image, "sqrt", percent=99, clip=True)
cmap = colormaps["viridis"]

# Original Astropy and Matplotlib
intensity = norm(image)
rgba = cmap(intensity, bytes=True)

# Same calls with Rastropy
with rt.accelerate_image_rendering():
    intensity = norm(image)
    rgba = cmap(intensity, bytes=True)
```

The first row includes FITS input and limit selection. The next
two show time spent inside the calls above, summed over 24 exposures.
Each row compares times on its own scale.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development354/super-mobile.svg">
  <img src="docs/benchmarks/development354/super.svg" alt="24 Palomar frames with stock, prior and current settings. Complete job 3.05×, Astropy ImageNormalize 1.91×, Matplotlib color lookup 1.82×.">
</picture>

[Try a FITS file](docs/scripts.md#rendering-a-fits-image) ·
[Compare sizes and memory](docs/benchmarks/development354/README.md) ·
[Download interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development354/compare.html) ·
[Assumptions and CPU differences](docs/benchmarks/development354/PROOF.md)

### How much faster are sky maps and light curves?

**The ZTF map took 1.17 seconds with stock Astropy and Matplotlib
and 0.67 seconds with Rastropy.** Both read the same catalog, project
899,259 positions with Astropy WCSAxes and produce the
[same PNG](docs/benchmarks/development353/sky/field.png).

The change is in Matplotlib’s automatic legend search. Matplotlib still
chooses the position. Rastropy keeps scatter coordinates in arrays and
uses Rust to count the points under each candidate. The first row
measures the whole job. The next two time individual operations on a
prepared figure or array. **75.35×** applies to ten point counts.
The complete map ran **1.75×** faster.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development353/field-mobile.svg">
  <img src="docs/benchmarks/development353/field.svg" alt="ZTF field with stock Astropy and Matplotlib versus Rastropy. Full map to PNG 1.75×, legend placement 3.51×, ten point counts 75.35×.">
</picture>

For an existing plot with `ax.legend(loc="best")`, keep the scope
open through the draw. These are alternative ways to save a fresh figure.

```python
import rastropy as rt

# Original Astropy WCSAxes plot with Matplotlib
canvas.print_png(output)

# Same call with Rust point counts
with rt.accelerate_plot_legends():
    canvas.print_png(output)
```

**The full Kepler-69 transit notebook fell from 32.50 to 14.16 seconds.**
Blue shows unmodified Lightkurve, Astropy and Matplotlib. Teal uses
Rastropy for transit searches, clipping, binning, units and FITS.
Red adds the plotting scope, saving another **3.25 seconds** over teal.
The other rows time parts of the same notebook. The masked transit
cell is one of the five scatter cells.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development353/kepler-mobile.svg">
  <img src="docs/benchmarks/development353/kepler.svg" alt="Kepler-69 with stock packages, prior Rastropy and plotting enabled. Speedups over stock for the full notebook 2.30×, five scatter cells 3.00×, masked transits 3.92×, transit search cells 6.33×.">
</picture>

[Try the same script both ways](docs/scripts.md#plotting-a-sky-map) ·
[Compare three field sizes](docs/benchmarks/development353/README.md) ·
[Download interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development353/compare.html) ·
[Timing intervals](docs/benchmarks/development353/REPORT.md) ·
[Parity limits](docs/benchmarks/development353/PROOF.md)

</details>

<details>
<summary><strong>Mosaics and radio cubes</strong> · Reproject mapping and HI4PI smoothing</summary>

### Where does the time go in an image mosaic?

**The complete M17 guide took 13.75 s with Astropy and Reproject
and 5.44 s with Rastropy.** That is **2.53×** on one CPU. The final
coadd alone reached **15.94×** because it reused sky coordinates.
A coadd combines overlapping images into one view of the sky.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development356/breakdown-mobile.svg">
  <img src="docs/benchmarks/development356/breakdown.svg" alt="Mean seconds for three coadds, plot exports and other work. Astropy + Reproject took 13.74 s (10.13, 3.00, 0.61). Rastropy · WCS took 5.78 s (2.35, 2.92, 0.51). Rastropy · WCS + color took 5.50 s (2.38, 2.57, 0.55).">
</picture>

The bars share a seconds scale. The segments use **means** so the
parts add up. The next chart uses **medians** and paired speedups.
Blue runs the original packages. Teal adds WCS acceleration for
coordinates and image sampling. Red adds Rust color conversion.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development356/guide-mobile.svg">
  <img src="docs/benchmarks/development356/guide.svg" alt="Astropy and Reproject, prior Rastropy and current Rastropy for M17 · Eight-tile mosaic. Whole guide 2.53×. First coadd 1.96×. Final coadd 15.94×. Save three plots 1.17×.">
</picture>

The [original guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
uses Astropy to project each exposure. Rastropy can [check the return
trip](rust/src/wcs_roundtrip.rs), reuse coordinates and
[combine scaling with color lookup](rust/src/display.rs) when plotting.
All 36 visits reproduced the reference arrays and PNG, SVG and PDF bytes.

```python
from runpy import run_path
import rastropy as rt

# Run each version in a fresh process with the same local inputs.
run_path("mosaic.py", run_name="__main__")  # Original script
with (
    rt.accelerate_wcs_headers(),
    rt.accelerate_pixel_mappings(
        reproject=True, workers=1, max_bytes=256 * 2**20, bounded_roundtrip=True
    ),
    rt.accelerate_image_rendering(fused=True),
):
    run_path("mosaic.py", run_name="__main__")  # Same script with Rastropy
```

Adding rendering to the WCS settings cut the median guide time from
**5.76 to 5.44 s** and reduced peak memory from **765 to 705 MiB**.
Stock peaked at **630 MiB**. Skip the rendering scope on jobs without
plots. It added 27 ms on the two-image reduction. The bounded return
check remains opt-in because its [numerical assumptions](docs/benchmarks/development352/PROOF.md)
are still open.

[Compare color calls at three sizes](docs/benchmarks/development356/README.md) ·
[Switch baselines offline](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development356/compare.html) ·
[Read the paired timings](docs/benchmarks/development356/REPORT.md)

<details>
<summary>Earlier study of the coordinate return check</summary>

**Eight 2MASS images of the Omega Nebula took 13.12 seconds with
Astropy and Reproject, 6.92 seconds with the previous Rastropy settings
and 5.87 seconds with the bounded return check.** All three ran on one CPU.
The first row covers the whole guide, from local files through three
mosaics and their plots. Both coadds below it are included in that time.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development352/guide-mobile.svg">
  <img src="docs/benchmarks/development352/guide.svg" alt="Astropy and Reproject versus prior and current Rastropy on eight M17 images. The complete guide ran 2.23× as fast as stock. The first coadd ran 1.96× as fast and the cached final coadd ran 15.15× as fast.">
</picture>

[Reproject](https://github.com/astropy/reproject/blob/v0.21.0/reproject/_wcs_utils.py)
normally maps each pixel back to check that it returns within one pixel.
Astropy still computes the forward projection. On small fields,
[Rust](rust/src/wcs_roundtrip.rs) checks the return using geometry.
The two Rastropy configurations differ only in `bounded_roundtrip`.

```python
import rastropy as rt
from reproject import reproject_interp

# One call from the mosaic. Keep the scopes open for all passes.
original = reproject_interp((image, detector), target, shape_out=shape)
with rt.accelerate_wcs_headers(), rt.accelerate_pixel_mappings(
    reproject=True, workers=1, max_bytes=256 * 2**20, bounded_roundtrip=True
):
    accelerated = reproject_interp((image, detector), target, shape_out=shape)
```

The new check made the **first pass 1.66× faster than prior Rastropy**
and the **whole job 1.18× faster**. Both configurations already reuse
coordinates for the final pass. Peak process memory was **631 MiB for
stock and 770 MiB for either Rastropy configuration**. The return check
is opt-in because its numerical error assumptions remain open.

[Try the same script](docs/wcs-reuse.md#checking-small-fields) ·
[Compare two, four and eight images](docs/benchmarks/development352/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development352/compare.html) ·
[Review the error bounds](docs/benchmarks/development352/PROOF.md)

</details>

<details>
<summary>Earlier study of sampling directly from saved coordinates</summary>

The [M17 guide](docs/benchmarks/development311/README.md) combines eight
2MASS exposures into a mosaic of the Omega Nebula. The first row includes
reading the files, projecting the images and rendering three plots.
The second row zooms in on the final pass **already included** in the first.
Rust can read the saved coordinates directly on this pass, while sampling
the current image pixels.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development311/guide-mobile.svg">
  <img src="docs/benchmarks/development311/guide.svg" alt="Eight M17 tiles on one CPU. The full guide ran 1.88× as fast as stock Astropy. The final pass with background matching ran 13.71× as fast.">
</picture>

With header preparation and image sampling enabled on one CPU, peak
memory rose from **631 to 766 MiB**. The [paired results](docs/benchmarks/development311/REPORT.md)
also compare the previous Rastropy build. Reading saved coordinates
directly sped up the final pass by 1.16×. Its effect on the full guide
fell below the 5% threshold for a gain.

</details>

### Smoothing radio images

For spatial smoothing, pass the callback from `reuse_fft_kernels()`
to `spectral-cube`. The [HI4PI smoothing example](examples/hi4pi_smooth.py)
uses Astropy's `convolve_fft` by default. Add `--reuse` for Rastropy.
On the full cube, reading, smoothing and writing took **838 ms with
Astropy and 388 ms with Rastropy**. A specialized NumPy callback took
371 ms. Compare [all three sizes and both baselines](docs/benchmarks/development315/README.md).

```python
with rastropy.reuse_fft_kernels() as convolve_fft:
    smoothed = cube.spatial_smooth(
        kernel, convolve=convolve_fft, parallel=False, num_cores=1, use_memmap=False
    )
```

</details>

## Measurements and parity

Timing and correctness are checked separately. The
[benchmark guide](docs/benchmarks.md) explains the inputs and repeat
controls. The [WCS example](docs/benchmarks/development360/PROOF.md)
distinguishes arithmetic proofs, tests against Astropy and open questions.

The [public-code survey](docs/benchmarks/development229/SURVEY.md)
uses ten astronomy packages. The [expanded comparison](docs/benchmarks/development254/CALLS.md)
selected 128 names found at 2,659 of 2,848 recognized direct call sites.
This measures static source occurrences. It cannot establish execution
frequency, native dispatch, or the fraction of astronomers reached.
The [public API comparisons](checks/public_api/README.md) now exercise
all 260 recorded names against Astropy in both backend modes. Of the
260 automatic comparisons, [six reached Rust](checks/public_api/dispatch.json)
on these small inputs without a scope. Two were aliases of the same
function. The other examples include calls handled entirely by Astropy.

<details>
<summary>Reproduce the smoke, medium, large and super benchmarks</summary>

```sh
uv run --locked --no-sync python -m benchmarks.run --tier smoke --repeats 3 --output benchmark-results/smoke.json
uv run --locked --no-sync python -m benchmarks.run --tier medium --repeats 7 --memory
uv run --locked --no-sync python -m benchmarks.run --tier large --allow-expensive --timeout 3600 --memory
uv run --locked --no-sync python -m benchmarks.run --tier super --allow-expensive --max-memory-mib 8192 --timeout 14400 --memory
```

The larger suites can require hours and substantial RAM. See the
[benchmark guide](docs/benchmarks.md) for real-data options and limits.
Public checkouts include source, tests, selected measurement records and
study summaries. The [evidence guide](docs/public-evidence.md) explains
which historical archives and external datasets are separate.

</details>

<details>
<summary>Earlier measurements, controls and unresolved differences</summary>

### More benchmarks and parity checks

For repeated image grids, [`rastropy.reuse_pixel_mappings()`](docs/wcs-reuse.md)
retains Astropy's pixel coordinates in Rust. Use `--scope reproject`
for Reproject interpolation. The [eight-tile M17 guide](docs/benchmarks/development285/README.md)
took 13.18 s on stock Astropy and 7.57 s with reuse, including the first pass,
background matching and three plot formats. The mapping cache peaked at
129 MiB versus 514 MiB for [low-level WCSLIB reuse](docs/benchmarks/development269/README.md).
First calls can be slower. Check the [timings and memory](docs/benchmarks/development285/GUARD.md)
before enabling either scope.

For spectral lines, [`rastropy.accelerate_gaussians()`](docs/gaussians.md#spectral-lines)
accelerates `Gaussian1D` profiles and their analytic derivatives.
The first three rows below evaluate a prepared model over 4,057,462
wavenumbers from the IAG solar atlas. The last row includes selecting
features, fitting 495 windows and calculating residuals. Both versions
reported the same two fits that reached the iteration limit.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/development312/profiles-mobile.svg">
  <img src="docs/benchmarks/development312/profiles.svg" alt="Solar spectrum compared with Astropy. A narrow line ran 18.23× as fast, three derivatives 11.20×, a broad line 1.21× and the complete survey 1.07×.">
</picture>

The [line-fitting study](docs/benchmarks/development312/README.md)
shows all three sample sizes, including a broad-profile slowdown in
the first build.

For continuum fits, [`rastropy.accelerate_polynomial_fits(models=True)`](docs/polynomial-fits.md)
also evaluates polynomials and builds the matrices used by Astropy's
linear fitter. The [complete Specutils guide](docs/benchmarks/development316/README.md)
took **163.49 ms with Astropy and 140.98 ms with Rastropy**, including
both plots and the H-alpha equivalent width. The existing Jacobian
optimization alone took 140.60 ms. The new option helped more on long
spectra. [Evaluating a cubic on 4,057,462 solar samples](docs/benchmarks/development316/REPORT.md)
ran 2.40× as fast as stock.

For CCD images, [`rastropy.accelerate_ccdproc()`](docs/ccdproc-spatial.md)
accelerates detector noise estimation, spatial medians and both
cosmic-ray methods in the reduction guide.
On large images with recurring detector levels the same scope can use
[sliding histograms](docs/ccdproc-spatial.md#images-with-repeated-pixel-values).
It selects an original pixel whenever a bin represents multiple values.
Use [`rastropy.accelerate_uncertainties()`](docs/ccdproc-spatial.md#propagating-independent-errors)
for independent standard deviations in Astropy CCDData and NDDataRef
arithmetic. The [40-round guide replay](docs/benchmarks/development328/README.md)
ran 6.56× as fast as stock with both scopes and `ccd_arithmetic=True`. Opening both for just
one noise estimate slowed the medium Palomar case. See the
[paired timings](docs/benchmarks/development306/REPORT.md).

For images of crowded fields, [`rastropy.accelerate_gaussians(photutils=True)`](docs/gaussians.md)
batches Gaussian sources while preserving catalog order. An [SDSS density
map](docs/benchmarks/development266/REPORT.md) with 8,192 sources took
4.70 s with stock Photutils and 19.17 ms with the scope. The full
105,783-source map ran 110.70× faster and used an extra 85.4 MiB of
peak process memory. The first [aperture guide](docs/benchmarks/development266/README.md)
timing was inconclusive. A [follow-up](docs/benchmarks/development296/README.md)
with 20 balanced rounds measured 1.131× over stock for the complete guide
including photometry and four file renders. The additional percentile
scope had no conclusive effect on that small image.

For detector images, use [`--scope image-limits`](docs/image-limits.md)
with Astropy's `ZScaleInterval`, `PercentileInterval`,
`AsymmetricPercentileInterval` or `simple_norm`.
The [CCD preview example](examples/ccd_previews.py)
computes the cuts on every pixel before generating thumbnails.
On [24 Palomar exposures](docs/benchmarks/development296/HOSTED.md),
the FITS and display scopes reduced median contact sheet time from
2.13 s to 0.56 s on a hosted CPU. The [local timings](docs/benchmarks/development296/REPORT.md)
had unstable stock controls.

For two-parameter hierArc cosmology sampling in emcee, use
[`--scope lens-ensembles`](docs/lens-ensembles.md) on its own.
In the [complete three-lens notebook](docs/benchmarks/development298/README.md),
one worker reduced median elapsed time from 182.19 s to 1.75 s,
including simulation and rendering. The paired speedup was **104.28×**
(95% interval 103.10–105.08×) on an AMD EPYC 9V74 with eight vector
lanes. Four CPUs measured 141.46×. The [timings](docs/benchmarks/development298/REPORT.md)
also cover three public chains with up to 3.63 million samples. Those
scans measured 3.00–7.93× on one CPU including file parsing.

For repeated [flat cosmology construction](docs/cosmology.md#constructing-many-flat-models),
use `--scope flat-models`. Add [`--scope hubble-scales`](docs/cosmology.md#lazy-hubble-quantities)
for h, Hubble distance and Hubble time. A loop building 16,384 DESI
models and reading these properties ran 104.50× faster. The
[three-lens notebook](docs/benchmarks/development281/README.md) also
enabled `--scope lensing` and `--scope lensing-distances` for lenstronomy.
It took 28.86 s compared with 216.24 s for stock, a paired gain of 7.49×.
All observations agreed within each host. Across hosts the stock log
probabilities differed by up to two binary64 steps. A
[stock-only check](docs/benchmarks/development281/BLAS.md#results)
reproduced both results on one machine by changing OpenBLAS settings.

For repeated two-distance likelihoods, add
[`--scope lensing-kde`](docs/cosmology.md#repeated-distance-likelihoods).
In a [new comparison](docs/benchmarks/development289/README.md) on one
runner, the complete notebook took 186.12 s with the original packages,
23.85 s with the four scopes above and 15.55 s with all five. The paired
speedup was **11.92× over stock** and **1.53× over the four scopes**.
The new scope accelerates lenstronomy. Try the
[public lens example](docs/scripts.md#two-distances-from-a-lens-posterior)
to compare the original and accelerated output files.

Add [`--scope lens-predictions`](docs/cosmology.md#lens-predictions-during-sampling)
to reuse flat-grid distances in hierArc 1.1.2. In a
[six-scope notebook comparison](docs/benchmarks/development295/README.md),
median times were 266.97 s for stock, 24.10 s with five scopes and
17.85 s with six. The paired gain was **14.91× over stock** and **1.36×
over five scopes**. The new scope had no conclusive effect on three
complete file-based scans of observed lenses. The
[timings](docs/benchmarks/development295/REPORT.md) include both
stock controls, all four tasks and the cost of parsing.

The [previous DESI study](docs/benchmarks/development280/README.md)
measured a 229.48× gain for constructing models and computing density
percentiles. Direct NumPy was faster still for densities alone.
The [DESI example](docs/scripts.md#cosmological-distances-from-desi-samples)
adds distances and saves the results with units.

The [earlier three-lens run](docs/benchmarks/development275/README.md)
used the density and distance grid scopes. Variation between stock
runs made its timing inconclusive. For 1,024 SDSS quasars,
`accelerate_absorption_distance()` measured 9.00× with a stable control.
The two larger samples had inconclusive controls.

The [earlier lensing profile](docs/benchmarks/development264/lensing/README.md)
preserves the dependency failure and an adapted sampler.
For radio imaging, see [HI4PI moments and Herschel reprojection](docs/benchmarks/development264/radio/README.md).
Both studies report adaptations and check the application outputs.
Open the [interactive timing report](docs/benchmarks/development264/results.html)
from a local checkout to inspect individual runs.
The [ten-project results](docs/workflow-notes/project-results.json)
keep both the original dependency failure and the later qualifying
lensing result with compatible versions.

For [time-series indexing](docs/benchmarks/development303/README.md), use
`uv run python -m rastropy --scope time-order --scope index-lookup --audit analysis.py`.
The [Kepler example](examples/kepler_time_lookup.py) retrieves observations
by timestamp. On 17 quarters, 2,088 exact event lookups with full row
retrieval measured 246× on an existing index. Including FITS input and ECSV
output measured 19.7×. Select by mask when the event flags are already
aligned with the table. See the [measurements](docs/benchmarks/development303/REPORT.md).

For [TESS source positions](docs/benchmarks/development302/README.md), use
`uv run python -m rastropy --scope photutils-centroids --audit analysis.py`.
The [example](examples/tess_centroids.py) follows candidate peaks across
consecutive exposures. `--scope cutouts` selects just the Astropy geometry
used by `Cutout2D`, `extract_array` and `add_array`. Use
`from rastropy.nddata import overlap_slices` for a direct import.

For pixel-integrated Gaussian models, use
[`rastropy.convolution.discretize_model`](docs/convolution.md#integrated-gaussians)
or `uv run python -m rastropy --scope gaussian-integration --audit analysis.py`.
The [artificial-star example](examples/m67_artificial_stars.py) reads the
M67 plate and measures aperture increments at known positions. See
[the results](docs/benchmarks/development301/REPORT.md) for timings and
the numerical differences from center sampling and oversampling.

For a velocity cube, wrap `moment0`, `moment1` and `linewidth_sigma` in
[`rastropy.accelerate_spectral_cube()`](docs/benchmarks/development300/README.md)
or run `uv run python -m rastropy --scope spectral-cube --audit analysis.py`.
The [HI4PI example](examples/hi4pi_moments.py) uses the optional
`spectral-cube==0.7.0` package. Reading the full 10.1-million-voxel
observation and making three maps measured 5.11× with automatic method
selection. The [earlier rendered tutorial](docs/benchmarks/development300/REPORT.md)
showed no clear gain from those scopes.

For compound unit strings or repeated FITS unit warnings, use
[`rastropy.accelerate_unit_parsing()`](docs/unit-parsing.md) around
the loop, or run `uv run python -m rastropy --scope unit-parsing --audit analysis.py`.
The scope preserves Astropy's `Unit` class and reads the live registry on every parse.

When a solver keeps constructing equivalent units, wrap its loop in
[`rastropy.reuse_unit_systems()`](docs/unit-systems.md). This reuses Astropy's
SI and CGS searches and keeps its quantity arithmetic. See the
[SDSS and Gammapy results](docs/benchmarks/development265/REPORT.md)
for full calculations, lookup timings and a control that builds the unit once.

For repeated observation times, use `rastropy.coordinates.get_sun` or
[keep existing imports](docs/coordinates.md#repeated-observation-times)
with `rastropy.accelerate_observing()`. The [NEOWISE benchmark](docs/benchmarks/development263/REPORT.md)
measured 124.01 seconds for stock Astropy, 1.28 seconds with observing
and time acceleration, and 0.847 seconds with [local imports](docs/coordinates.md#apparent-catalog-directions)
for 732,246 solar separations from a warm Parquet file. The 146.45×
local estimate missed the stock stability requirement. None of the
six full-task comparisons qualified for 100×. A separate [six-region
check](docs/benchmarks/development263/CHECKS.md) matched recorded scientific
results for 4,498,894 rows. A [strict time-series guard check](docs/benchmarks/development263/CHECKS.md#floating-point-environment)
failed in both full local wheel runs and passed in isolation.
The [solar ephemeris table](docs/benchmarks/development262/EPHEMERIS.md#results)
follow-up clocked 23.48 ms versus about 6.2 seconds for 65,536 rows.
It also missed the preregistered stock-control limit.

For binary FITS tables with numeric columns, use
[`accelerate_fits_columns()`](docs/fits-columns.md) around existing Astropy
reads. It also runs inside `accelerate_fits()` and eligible local Table reads.
The [H.E.S.S. file audit](docs/benchmarks/development294/README.md)
measured 1.16× with columns alone and 1.18× with the full FITS scope
across 105 compressed observations.

For light curves with uncertainties, the [Kepler example](examples/kepler_blocks.py)
uses `bayesian_blocks(time, flux, error, fitness="measures")`. Run it
with `--scope fits-columns --scope bayesian-blocks`. The
[Kepler-69 benchmark](docs/benchmarks/development294/README.md)
measured **253.08×** from FITS input to ECSV output on 17 quarters.
Accelerating the [fit](docs/benchmarks/development293/README.md) alone
gave 163.90× in the same run. The combined scopes reached 38.16× and
92.79× on the two smaller selections. See the
[supported domain](docs/robust-statistics.md#flux-measurements-with-uncertainties).

For unbinned photons, `with rastropy.accelerate_bayesian_blocks():`
accelerates eligible `bayesian_blocks` and `histogram(bins="blocks")` calls
through existing Astropy imports. See the [dispatch example](docs/robust-statistics.md#bayesian-blocks-contract).
In the [Fermi LAT study](docs/benchmarks/development261/REPORT.md),
reading 32,768 arrivals and building an adaptive table took a median
20.54 s with Astropy and 52.31 ms with Rastropy. The full 3.78-million-event
file grouped into complete minutes measured 5.47×. **None of the nine
timings qualified for 100×** because stock control variation exceeded
the preset limit. Separate untimed checks cover two million unbinned photons.

For numeric timestamps, `with rastropy.accelerate_time_strings():`
accelerates eligible calls to `Time.strftime`, `Time.strptime` and ISO
conversion on existing Astropy classes. See the [example](docs/time.md#parsing-and-formatting-numeric-timestamps)
and [NEOWISE and Fermi study](docs/benchmarks/development260/REPORT.md).
Across six warm file-to-ISO tasks the median speedups were 7.67× to
70.48×. None qualified for 100×. All six stock control intervals
exceeded the allowed variation.

The [ordered ZTF study](docs/benchmarks/development259/REPORT.md) measured
lookup and stable sorting together from warm local files to indexed
results. The six median speedups over Astropy ranged from 1.60× to 9.93×.
All six stock comparisons exceeded the preset variability limit.
The separate follow-up isolates the effect of adding indexed slicing.
The [installed-wheel checks](docs/benchmarks/development259/CHECKS.md#unresolved-local-failure)
include one unresolved x87 state failure in a time-series guard.

The [ZTF index study](docs/benchmarks/development258/REPORT.md) checked
120 workers across two tasks and three scales. Reading and selecting
262,144 targets from a 4.34-million-object catalog took a median 16.68 s
with Astropy and 2.15 s with the lookup scope. Across the six complete
tasks the observed ratios were 1.76× to 11.28×. None qualified for 100×.

For Python timestamps, `with rastropy.accelerate_datetime():` enables
batch conversion on existing Astropy `Time` and `TimeDelta` aliases.
The [datetime guide](docs/time.md#python-datetime-and-timedelta-batches)
shows how to check which operations used Rust. In the
[NEOWISE and Fermi benchmark](docs/benchmarks/development257/REPORT.md)
all 180 worker records matched the stock output checks. Reading 65,536
visits and returning UTC-aware Python datetimes took 23.01 s with Astropy
and 37.7 ms with Rastropy on one machine. The two independent Astropy
controls varied beyond the preset limit. None of the nine primary
comparisons qualified for a 100× claim.

The [ZTF and Palomar study](docs/benchmarks/development256/REPORT.md)
compared 183 timed workers against stock outputs. On 13,950,584 retained
visits the original-class scope reduced median file-to-selection time
from 366.79 s to 6.67 s. That is 55×. The two grouped callbacks alone
measured 143×. Stock controls exceeded the preset variability limit.
No comparison in that study qualified for a 100× claim.
Read the [conditional proof and unresolved gaps](docs/benchmarks/development256/PROOF.md)
and [stage timings](docs/benchmarks/development256/METRICS.md).

</details>

## Contributing

Build with `uv sync --locked --extra parquet` after changing Rust. Use
`cargo fmt --check`, `uv run --no-sync ruff check src tests benchmarks`,
and `PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked`.
New fast paths should compare with stock Astropy, including state changes,
warnings, error paths, and dispatch boundaries.

[BSD 3-Clause license](LICENSE) · [Third-party notices](src/rastropy/THIRD_PARTY_NOTICES.txt)

# <img src="assets/icon.svg" width="32" height="32" alt=""> Rastropy

Speed up selected Astropy calls with Rust. Change an import or wrap
your existing code in a `with` block. Unsupported inputs use Astropy.

[Install](#install-with-uv) · [Try it](#compare-on-your-computer) ·
[Verify your light curve](docs/verify-light-curve.md) ·
[Common calls](#common-astropy-calls) · [Benchmark gallery](#benchmark-gallery)

## Astropy vs. Rastropy

A search for Kepler flares took **30.46 seconds with Astropy** and
**138 milliseconds with Rastropy**. Both found the same 5,974 candidates.

<picture>
  <source media="(max-width: 640px)" srcset="docs/benchmarks/method_overview/times-mobile.svg">
  <img src="docs/benchmarks/method_overview/times.svg" alt="Astropy to Rastropy. ZTF eclipse searches fell from 407.47 to 31.38 CPU minutes on 64 candidates and 197.86 to 19.81 on 33 binaries. Bayesian Blocks searches fell from 920 to 208 ms on WISE data, 17.94 min to 10.04 s on two million simulations, and 30.46 s to 138 ms on Kepler data.">
</picture>

[Compare the code and timing intervals](docs/benchmarks/method_overview/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/method_overview/compare.html)
and open it locally to switch clocks or explore the ten public projects.

Each pair includes the same work. For the
[infrared survey](docs/guide/blocks.md#how-fast-is-the-whole-infrared-search),
reading files and processing exposures brought the whole-job speedup
to **4.42×**.

These are five selected searches. In the broader
[ten-project comparison](#how-fast-are-the-ten-projects),
**one of ten** reached 100× end to end.

<details>
<summary>Times, speedups and links to each experiment</summary>

| Same work on one CPU | Astropy | Rastropy | Paired speedup |
|---|---:|---:|---:|
| [Search 64 Gaia candidates in ZTF photometry, CSV to CSV](docs/benchmarks/eclipse_budget/README.md) · CPU | 407.47 min | 31.38 min | **12.99× faster** |
| [Search 33 ZTF binaries](docs/benchmarks/bls_screen/README.md) · CPU | 197.86 min | 19.81 min | **9.99× faster** |
| [Search 823 infrared flare hosts from FITS to CSV](docs/guide/blocks.md#how-fast-is-the-whole-infrared-search) · elapsed | 920 ms | 208 ms | **4.42× faster** |
| [Screen two million simulated light curves](docs/guide/blocks.md#what-about-millions-of-short-light-curves) · elapsed | 17 min 56 s | 10.04 s | **107.35× faster** |
| [Find candidate flares in Kepler observations](docs/guide/blocks.md#how-fast-is-bayesian-blocks) · CPU | 30.46 s | 138 ms | **223.03× faster** |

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

For eclipse searches, [wrap the existing `model.power` call](docs/guide/eclipses.md#what-changes-in-the-search)
in `with rt.accelerate_transit_search(workers=1):`.
[Try Bayesian Blocks](docs/guide/blocks.md#try-bayesian-blocks) ·
[Profile your script](#run-an-existing-astropy-script) ·
[Compare ten projects](#how-fast-are-the-ten-projects)

## Install with uv

Use **Linux x86-64, Linux ARM64 or Apple Silicon** with standard
CPython 3.11–3.13. The wheels include the compiled Rust extension.

| Your environment | What Rastropy accelerates | Install |
|---|---|---|
| Astropy 7.2.4 | Time series and the [other supported calls](#common-astropy-calls) | [PyPI release](https://pypi.org/project/rastropy/0.13.0/) below |
| Astropy 8.0.3 | Bayesian Blocks and fast `BoxLeastSquares.power` only | [Time-series preview](docs/wheels.md#use-astropy-803) |

For the PyPI release, run these commands in an empty directory.
The `timeseries` extra pins Astropy and NumPy for the two time-series methods.

```sh
uv venv --python 3.12
uv pip install --only-binary :all: "rastropy[timeseries]==0.13.0"
.venv/bin/rastropy doctor --probe
```

**How do I know Rust ran?** The [offline check](docs/profile.md#verify-the-installed-build)
compares five calls with Astropy. Three should run in Rust. Ten event
times and seven trial periods deliberately trigger Astropy fallback.
The [PyPI build checks](https://github.com/BowangLan/rastropy/actions/runs/52842337381)
and the [earlier preview measurements](docs/benchmarks/demo_local/v2/README.md#find-your-installation)
use different builds labeled 0.13.0. Keep the printed native SHA-256 with your results.

**Have your own observations?** [Check one light curve](docs/verify-light-curve.md)
against Astropy before switching. The check compares every boundary or all
eight periodogram arrays and reports when Astropy handled both calls.

### Compare on your computer

Use the installed wheel to make a **side-by-side chart** for two
Astropy calls on 897 real ZTF measurements. The data come with the
wheel. Both commands work offline.

```sh
.venv/bin/rastropy demo --out my-times
.venv/bin/rastropy demo --check my-times
```

Open `my-times/compare.html`. Switch between CPU and elapsed time,
inspect the eclipse and see which calls ran in Rust. The table and chart
below use the [preview builds](docs/wheels.md).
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
eclipse. See the [full search on 33 stars](docs/guide/eclipses.md#how-many-eclipsing-binaries-can-you-search-in-30-minutes)
for recovery with both complete bands.

[Build from source and reproduce earlier releases](docs/guide/setup.md) ·
[Use a different environment](docs/wheels.md)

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

[Compare the Python and Rust implementations](docs/guide/calls.md) ·
[Separate calculation time from file I/O](docs/guide/calls.md#how-much-of-the-speedup-survives-file-io)

## Run an existing Astropy script

Keep your existing imports. After installing the wheel, use the
[profiler](docs/profile.md) to see which calls take time and which
scopes might help. Each command **runs your script**, including file
writes. The second enables only Bayesian Blocks and explains which
calls used Rust and which stayed in Astropy.

```sh
.venv/bin/rastropy profile analysis.py
.venv/bin/rastropy --scope bayesian-blocks --explain analysis.py
```

In the [ZTF example](docs/benchmarks/adoption/README.md), Rust handled
82 light curves and Astropy handled the two with just one observation.
Both versions wrote identical CSV files. The timing controls were too
noisy to quote a speedup. [Compare your own script](docs/guide/scripts.md#time-your-own-script).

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

## Benchmark gallery

| I want to… | Open the guide |
|---|---|
| Search for eclipses | [Box least squares on 33 known binaries](docs/guide/eclipses.md) · [What a width limit changes](docs/benchmarks/half_orbit/README.md) |
| Find flares and changes in brightness | [Bayesian Blocks](docs/guide/blocks.md) · [One million observations](docs/guide/blocks.md#how-long-does-a-single-million-point-fit-take) · [Who gets an alert?](docs/benchmarks/wise_notice/README.md) |
| Work with large files | [FITS headers, images and tables](docs/guide/fits.md) · [Catalog joins and lookups](docs/guide/catalogs.md) |
| Process images and coordinates | [Coordinates, units and WCS](docs/guide/coordinates.md) · [Detector images and mosaics](docs/guide/images.md) |
| Compare complete analyses | [SunPy](docs/guide/solar.md) · [Gammapy](docs/guide/spectra.md) · [Ten projects](docs/workflow-timings.md) |
| Check the evidence | [Parity, limits and benchmark commands](docs/guide/evidence.md) · [Research priorities](docs/research-priorities.md) |

[Browse all guides](docs/guide/README.md) ·
[Search 514 comparisons offline](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/compare.html)
by saving the HTML file and opening it locally.

## Contributing

Build with `uv sync --locked --extra parquet` after changing Rust. Use
`cargo fmt --check`, `uv run --no-sync ruff check src tests benchmarks`,
and `PYO3_PYTHON="$PWD/.venv/bin/python" cargo test --locked`.
New fast paths should compare with stock Astropy, including state changes,
warnings, error paths, and dispatch boundaries.

[BSD 3-Clause license](LICENSE) · [Third-party notices](src/rastropy/THIRD_PARTY_NOTICES.txt)

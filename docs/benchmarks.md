# Reliable workflow benchmarks

Start with [time saved in four Kepler and ZTF jobs](science/README.md)
and the [million-period eclipse test](benchmarks/keller-bls/README.md).
See [Astropy and Rastropy side by side](benchmarks/method_overview/README.md)
or [compare weighted eclipse searches](benchmarks/weighted_bls/README.md)
across 33 ZTF binaries.
Compare [ten astronomy projects](workflow-timings.md) or jump to
[Astropy methods and Rastropy scopes](#astropy-methods-and-rastropy-scopes).

Run from the repository root with `uv run python -m benchmarks.run --help`.
The benchmark is an experiment, not a test asserting a desired speedup.

## Astropy methods and Rastropy scopes

Start with the [11 common calls](benchmarks/development378/README.md).
Each has the same argument form in both runs. The interactive chart
puts the two code samples next to each other and shows both timings,
the repeat checks and the cost of one complete batch. The [source
survey](benchmarks/development378/SOURCES.md) explains the ordering.

The [common-call comparison](../README.md#common-astropy-calls) shows the
Astropy method, the corresponding Rastropy scope and the work Rust
performed. Each pair of time bars uses its own linear scale.
The [survey chart](../README.md#how-much-faster-is-the-whole-job)
puts the call and file-job ratios on one logarithmic axis. Each step
means a tenfold speedup over stock Astropy on that task.

Open [the four-survey comparison](quick-compare.html) locally to see
the Astropy call, its Rastropy scope and a related file-based job.
Choose TESS, Kepler, NANOGrav or SDSS. Each speedup compares two runs
of the same task. The method and the complete job have separate clocks
and inputs. Time saved is one minus the reciprocal of the paired speedup.

Open [`docs/compare.html`](compare.html) from a local checkout to switch
between the 11 common calls and an extra `Quantity` case,
other methods, file-based jobs, ten projects,
[eight FITS tables and their sky maps](benchmarks/development377/README.md),
[unsigned CCD and quality images](benchmarks/development376/README.md),
[ZScale limits and FITS previews](benchmarks/development375/README.md),
[one FITS open vs. separate image reads](benchmarks/development374/README.md),
[mapping FITS images, copying pixels and writing cutouts](benchmarks/development373/README.md),
[printing FITS summaries and returning HDU rows](benchmarks/development372/README.md),
[Hubble, JWST and survey headers](benchmarks/development370/README.md),
[JWST keyword reads](benchmarks/development369/README.md),
[stacking Legacy Surveys DR9 catalogs](benchmarks/development362/README.md),
[ZTF cone searches and scalar angles](benchmarks/development361/README.md),
[sky projections and detector sizes](benchmarks/development360/README.md),
[SDSS name lookup](benchmarks/development345/README.md) and [table construction](benchmarks/development334/README.md),
[SDSS bootstrap estimates](benchmarks/development319/README.md),
[ZTF and Kepler light curves](benchmarks/development321/README.md),
[ZTF brightness ranges](benchmarks/development329/README.md),
[CCD arithmetic](benchmarks/development328/README.md),
[cosmic-ray cleaning](benchmarks/development331/README.md) and
[ZTF positions and SDSS quasar names](benchmarks/development324/README.md). Search all tabs
by name, even inside collapsed examples. For example,
`TESS WCS` finds both the header constructor and the file job. Press
Escape in the search box to return to the previous tab. Search for
`ZTF range` to compare both callbacks and the file job across three sizes.
The [brightness range chart](benchmarks/development329/compare.html)
also works as a standalone HTML download. Expand a row with
Enter or Space to see the matching code or measurement details.
The page is self-contained. The report links go to GitHub.
Run `uv run --locked python -m scripts.compare_benchmarks` to regenerate
it from the archived paired measurements.

Use the same input and the same Astropy import for both runs. The second
call below uses Rust to locate exact matches in an existing index. Astropy
still selects and returns the rows.

```python
from astropy.time import Time
from astropy.timeseries import TimeSeries
import rastropy as rt

t = Time([59000, 59001, 59001, 59002], format="mjd", scale="tdb")
series = TimeSeries(time=t, data={"flux": [1., 3., 2., 4.]})
keys = [t[3], t[1]]

original = series.loc[keys]
with rt.accelerate_index_lookup(), rt.capture_dispatch() as calls:
    accelerated = series.loc[keys]
assert list(original["flux"]) == list(accelerated["flux"]) == [4., 3., 2.]
print(calls)
```

`capture_dispatch()` makes it possible to check which implementation ran.
The [Kepler example](../examples/kepler_time_lookup.py) uses survey files.
The same pattern works with these other scopes. Use functions such as
`stats.jackknife_stats` through their module inside the scope so an earlier
local import does not bypass the replacement.

| Original Astropy call | Scope to use with `rt` | What Rust does for supported inputs |
|---|---|---|
| `fits.open(path)` | [`accelerate_fits_open()`](fits-images.md#opening-an-image-once) | [Identify lazy image HDUs and materialize their headers](benchmarks/development374/README.md) |
| `ZScaleInterval().get_limits(image)` | [`accelerate_image_limits()`](image-limits.md#zscale-display-limits) | [Select valid samples for Astropy’s contrast fit](benchmarks/development375/README.md) |
| `fits.getdata(path, ext=3)` | [`accelerate_fits_getdata(unsigned=True)`](fits-images.md#reading-unsigned-images) | [Decode unsigned pixels and check quality flags](benchmarks/development376/README.md) |
| `fits.getdata(path, ext=1)` | [`accelerate_fits_getdata()`](fits-images.md#reading-image-arrays) | [Locate unscaled image pixels for Astropy to map or copy](benchmarks/development373/README.md) |
| `fits.info(path)` | [`accelerate_fits_info()`](fits-images.md#printing-fits-summaries) | [Read the counts, dimensions and formats for each HDU](benchmarks/development372/README.md) |
| `fits.getheader(path, ext=1)` | [`accelerate_fits_getheader()`](fits-images.md#reading-editable-headers) | Check file layout and return the requested cards for a fresh editable header. [Two Astropy and two Rastropy approaches](benchmarks/development370/README.md) |
| `fits.getval(path, key)` | [`accelerate_fits_getval()`](fits-images.md#reading-one-keyword-from-each-exposure) | Check bytes in a bounded primary header and return simple strings. [Repeated lookups and one read per file](benchmarks/development369/README.md) |
| `Table(records)`, `QTable(records)` | [`accelerate_table_records()`](table.md#copying-columns-from-structured-arrays) | Read several fields from each block of rows and give each column independent storage. [Copying and text conversion](benchmarks/development367/README.md) |
| `hdus.close()` | [`accelerate_fits_close()`](fits-columns.md#keeping-columns-after-a-fits-file-closes) | Copy fixed fields into independent arrays when the record is released. [Four SDSS catalogs](benchmarks/development367/retained.svg) |
| `EarthLocation.from_geodetic(lon, lat, height)` | [`accelerate_geodetic()`](benchmarks/development363/README.md) | Convert east longitude, geodetic latitude and height to Earth-fixed Cartesian coordinates |
| `m.lookback_time(z)`, `m.comoving_distance(z)`, `m.absorption_distance(z)` | [`accelerate_curved_distances()`](cosmology.md#curved-lambdacdm-distances) | Integrate the LambdaCDM model in batches and reuse identical redshifts within a call. [Five SDSS comparisons](benchmarks/development366/README.md) |
| `stars.apply_space_motion(new_obstime=t)` | [`accelerate_space_motion()`](benchmarks/development365/README.md) | Project unit-spherical positions and proper motions. Astropy still propagates with ERFA. |
| `hstack(tables, join_type="exact")` | [`accelerate_hstack()`](benchmarks/development362/README.md) | Resolve shared column names and copy fields from row-matched tables |
| `SkyCoord(ra, dec, unit="deg")` | [`accelerate_angle_lists()`](benchmarks/development361/README.md) | Collect two Python lists of decimal coordinates for Astropy |
| `grouped.groups.aggregate(np.nanmin)` or `np.nanmax` | [`accelerate_tables(aggregate=True)`](benchmarks/development329/README.md) | Select the brightest or faintest magnitude per source, skipping rejected visits |
| `ccd.subtract(sky).multiply(gain)` | [`accelerate_uncertainties(ccd_arithmetic=True)`](benchmarks/development328/README.md) | Compute pixels and propagate independent standard deviations |
| `list(degrees)` | [`accelerate_quantities()`](benchmarks/development343/README.md) | Check the live unit and yield each position on demand |
| `u.Quantity(points, unit=u.rad)` | [`accelerate_quantities()`](benchmarks/development342/README.md) | Check and gather individual measurements in order |
| `WCS.deepcopy()` | [`accelerate_wcs_copies()`](benchmarks/development341/README.md) | Copy celestial coordinate metadata and preserve shared references |
| `w.celestial`, `utils.proj_plane_pixel_scales(w)` | [`accelerate_wcs_axes()`](benchmarks/development360/README.md) | Restore sky-axis metadata or compute projected column lengths |
| `WCS(header)` | [`accelerate_wcs_headers()`](benchmarks/development304/README.md) | Prepare FITS cards and SIP coefficients |
| `SkyCoord(lines, unit="deg")` | [`accelerate_angle_parsing()`](benchmarks/development324/README.md) | Parse pairs of decimal coordinates from strings |
| `SkyCoord(names, unit=(u.hourangle, u.deg))` | [`accelerate_angle_parsing()`](benchmarks/development324/SDSS.md) | Parse compact J-prefixed quasar names |
| `table.add_index("name")` | [`accelerate_column_sort()`](benchmarks/development350/README.md) | Order nearly sorted fixed-width byte names |
| `Table.read(path)` | [`accelerate_fits_tables()`](benchmarks/development349/README.md) | Check whether FITS masks would be empty |
| `rows.write(path)` | [`accelerate_fits_tables()`](benchmarks/development346/README.md) | Pack scalar numeric and byte string fields into binary FITS records |
| `table.loc_indices[names]` | [`accelerate_index_lookup()`](benchmarks/development345/README.md) | Search for catalog names in a batch |
| `table.loc[names]`, `table.loc[ids]` | [`accelerate_index_lookup()` and `accelerate_indexed_slicing()`](benchmarks/development348/README.md) | Pass Rust positions directly to the table slice |
| `table[positions]` | [`accelerate_indexed_slicing()`](benchmarks/development347/README.md) | Collect packed rows, separate the fields and update the copied index |
| `series.loc[keys]` | [`accelerate_index_lookup()`](benchmarks/development303/README.md) | Find exact times in an existing index |
| `Time(dates, format="mjd", scale="utc").to_value("jd", subfmt="bytes")` | [`accelerate_time_scales()`](time-scales.md#julian-dates-in-text-columns) | Parse and format decimal dates |
| `stats.jackknife_stats(x, np.mean)` | [`accelerate_jackknife()`](statistics.md#delete-one-jackknife) | Compute delete-one means in linear space |
| `stats.bootstrap(x, bootnum=10000, bootfunc=np.std)` | [`accelerate_bootstrap()`](statistics.md#bootstrap-resampling) | Gather resamples and reduce each row in draw order |
| `TimeSeries(time=t)` | [`accelerate_time_order()`](benchmarks/development303/ORDER.md) | Check chronological order to avoid sorting |
| `points.transform(matrix)` and `rotated.norm()` | [`accelerate_geometry()`](benchmarks/development330/README.md) | Read packed xyz values directly, permute signed axes and compute distances |
| `SphericalRepresentation.from_cartesian(rotated)` and `sky.to_cartesian()` | [`accelerate_geometry()`](solar-geometry.md) | Convert each direction and skip trigonometry for fully missing positions |
| `positions + observer` or `positions - observer` | [`accelerate_geometry()`](solar-geometry.md) | Convert the right operand to the left unit per axis and write the Cartesian components |
| `Gaussian1D(...)(x)` and `model.fit_deriv(x, *params)` | [`accelerate_gaussians()`](gaussians.md#spectral-lines) | Evaluate a line and its analytic derivatives on a spectrum |

### In-memory operations

The links in both tables lead to the measurements behind the
[README charts](../README.md#astropy-vs-rastropy). Times are medians per
operation in milliseconds. The final column gives the median paired
speedup and its 95% bootstrap interval.

| Input and operation | Astropy (ms) | Rastropy (ms) | Speedup [95% interval] |
|---|---:|---:|---:|
| [TESS · one TAN-SIP header](benchmarks/development304/REPORT.md#time-per-constructor) | 8.286 | 0.807 | 10.230× [10.064, 10.308] |
| [Kepler · 2,088 event times](benchmarks/development303/REPORT.md#retrieval-and-export) | 2,615.776 | 10.636 | 245.964× [231.240, 273.547] |
| [NANOGrav · 829,357 MJD byte strings to JD](benchmarks/development305/REPORT.md#direct-numpy-output) | 2,976.780 | 25.522 | 116.738× [115.242, 117.973] |
| [SDSS · jackknife mean of 7,441 residuals](benchmarks/development359/REPORT.md#mean) | 122.473 | 0.231 | 529.555× [526.930, 541.262] |
| [TimeSeries · 1,048,576 ordered simulated times](benchmarks/development303/REPORT.md#time-per-constructor) | 126.797 | 23.312 | 5.449× [5.415, 5.462] |
| [TimeSeries · the same times shuffled](benchmarks/development303/REPORT.md#time-per-constructor) | 183.858 | 184.066 | 0.999× [0.993, 1.003] |

The shuffled data triggers Astropy's sort. The interval spans 1× and the
timing difference is inconclusive.

### How much of the gain survives file I/O?

| Complete local job | Astropy (ms) | Rastropy (ms) | Speedup [95% interval] |
|---|---:|---:|---:|
| [TESS · ten FITS images to 80 sky corners](benchmarks/development304/REPORT.md#time-per-complete-operation) | 164.655 | 60.184 | 2.733× [2.728, 2.749] |
| [Kepler · 17 FITS files to event ECSV](benchmarks/development303/REPORT.md#retrieval-and-export) | 1,955.276 | 98.983 | 19.730× [19.212, 20.240] |
| [NANOGrav · 829,357 dates in ASCII files](benchmarks/development305/REPORT.md#direct-numpy-output) | 3,663.042 | 66.551 | 55.002× [54.702, 55.401] |
| [SDSS · 283,225 spectra in 199 bins](benchmarks/development359/REPORT.md#fits-through-ecsv) | 17,967.158 | 307.289 | 58.553× [58.140, 58.701] |

TESS reads the headers and skips the image pixels. Kepler includes
building the series and event list. If the flags already identify the
rows, direct masking was faster still at 76 ms versus 99 ms with scoped
lookup. SDSS reads the full 546,856-row catalog and estimates a mean,
median and standard deviation in each retained bin before writing ECSV.

These are warm runs on one logical CPU per benchmark. All used twelve
paired rounds. Ratios are computed within
rounds before taking the median, so dividing the displayed times can
give a slightly different answer. Studies used different runners and
source revisions. Compare each row against its own baseline. The rows
add no votes to the [ten-project comparison](workflow-mix.md).

Rebuild the figures from the saved rounds with
`uv run --locked python scripts/benchmark_charts.py`.
Use `--check` to verify them without changing any files.

## Make a local comparison

Run 23 examples on small synthetic inputs from the repository root.
Four calls use a 256² grid with missing positions outside a disk. They
measure the same operations as the [solar study](benchmarks/development330/README.md).
Each call has its own scope here. Packed norms stay with Astropy.
The next three measure minimum, maximum and standard deviation on the
same grouped magnitude column with missing visits. The local clocks
include entering and leaving the scope. The checks compare source IDs and
values against Astropy after each call.

Two examples call `names.argsort(kind="stable")` on the same 65,536
fixed-width byte names. The first swaps occasional neighbors in an
otherwise ordered list. The second shuffles the list. Each checks the
entire permutation, including the order within repeated names.

Three examples select the same 5,120 rows on indexes of
names, native integers and FITS-order integers. The local
`catalog_selection()` helper combines `accelerate_index_lookup()`
with `accelerate_indexed_slicing()`. Each visit checks the returned
record bytes and copied index against the expected row order.
The last three measure reading and writing an in-memory FITS table
of 131,072 rows. Compare the two reads to see why the presence of
one NaN sends masking back to Astropy. The checks compare data and
mask bytes for reads and the entire FITS output for writes.

The [example inputs](../examples/compare_methods.py) work offline with
the locked environment installed.

```sh
uv run --locked --python 3.12 python -m examples.benchmark_methods
```

Open `benchmark-results/methods/methods.svg` or `methods-mobile.svg`.
The same directory contains `methods.json` with the input sizes, build
information, warm-up dispatch counts and all clock readings in nanoseconds.
The summary gives times in milliseconds and dimensionless ratios.
`low` and `high` are the 95% bootstrap limits for the speedup.
Use `--out PATH` to keep runs separate. For just the correctness and
dispatch checks, run `uv run --locked python examples/compare_methods.py`.

The [benchmark](../examples/benchmark_methods.py) warms up both paths,
then runs stock Astropy twice and the Rastropy scope once per round.
Each of the six possible orders occurs four times in a seeded shuffle.
The clock includes scope entry and exit. Each call uses the same prepared
inputs. After timing, the benchmark checks dtype, shape and bytes for
the sky footprint, selected flux, converted dates, jackknife estimates,
sorted timestamps, parsed coordinates, latitude selection, rotations,
distances, spherical coordinates, reconstructed vectors and grouped measurements. These checks cover selected outputs. The dispatch trace
covers the warm-up only.

Bars show the median of 24 rounds. Each round averages one to twelve
calls per configuration depending on the example. The speedup is the
median of the paired ratios. A dash means the 95% bootstrap interval
for the two stock timings extends outside 0.95–1.05. “No clear gain”
means the speedup interval includes 1. “No Rust” means the scope
recorded no native work during warm-up.

The local run shares one Python process and uses your system's thread
settings. Small inputs can spend more time entering a scope than they
save. The [published measurements](#in-memory-operations) use larger
samples and separate timing protocols.

## Returning an indexed table directly

Search for `direct loc` in the dashboard or open the
[SDSS Table.loc study](benchmarks/development348/README.md). Choose
quasar names or integer row IDs to compare the same targets. The
**List** baseline uses the same release build with intermediate Python
row numbers. The [report](benchmarks/development348/REPORT.md) separates
selection on a prepared index from the file job. The
[example](table.md#direct-batch-selection-with-tableloc) shows both scopes.

## Building a name index

Search for `table.add_index` in the [dashboard](compare.html). The
[SDSS comparison](benchmarks/development350/README.md) times
`Table.add_index`, `Table.loc` and full FITS jobs separately.
Two files contain identical g-band measurements in different
orders. The redshift-ordered case includes the cost of trying
the Rust sort and returning to Astropy. The [paired report](benchmarks/development350/REPORT.md)
also compares the same read, lookup and write scopes with the new
sort switched off.

## FITS input and output in catalog jobs

Search for `table I/O` in the [dashboard](compare.html) to compare
[reads, writes and full jobs](benchmarks/development349/README.md).
The two Rastropy settings use the same direct lookup during selection.
The newest setting checks for missing values on read and avoids
duplicate copies when releasing the output table. The largest file
repeats SDSS records eight times and measures I/O alone.
The [survey comparison](benchmarks/development349/SURVEY-RESULTS.md)
keeps all three noisy Table.read results visible with speedups withheld.

## Selecting rows in packed FITS tables

Search the dashboard for `packed rows` to see the
[SDSS row selection charts](benchmarks/development347/README.md).
For each catalog size, the first comparison starts with known row
numbers. The second starts with quasar names and an existing index.
The third starts with a FITS file and ends with a new file. Each
includes the previous work. Choose **Columns** in the interactive
chart to isolate the speedup from copying whole records in Rust.
The [report](benchmarks/development347/REPORT.md) shows both baselines,
the repeat controls and the per-host results. See
[when packed rows qualify](table.md#selecting-packed-rows).

## Looking up targets by name

Search the dashboard for `grouped names` to see
[SDSS DR7 across three sizes](benchmarks/development345/README.md).
The first row of each size times `table.loc_indices[names]`. The
second also gathers rows. The third includes FITS input, indexing
and output. Switch the interactive chart to **Ordered** to compare
the two Rust search algorithms. The
[report](benchmarks/development345/REPORT.md) includes both clocks and
all repeat controls. The [example](table.md#batch-lookup-by-catalog-name)
uses ordinary Astropy imports.

The earlier studies isolate [ordered lookup](benchmarks/development335/README.md)
and [row gathering](benchmarks/development336/README.md), including an
explicit conversion to a NumPy array.

## Constructing catalogs from records

The [SDSS DR7 charts](benchmarks/development334/README.md) compare
`Table(rows=rows)` for already prepared Astropy Row objects, tuples
and dictionaries. The fourth clock covers reading FITS, sorting
the row objects by redshift, rebuilding the table and writing FITS.
The [first measurements](benchmarks/development334/REPORT.md) retain
eight unstable comparisons. The [four-host study](benchmarks/development334/RESULTS.md)
reports 48 paired rounds per size with the same code. The 528,915-row
FITS job ran 4.50× as fast as stock. See [input limits and an example](table.md#constructing-tables-from-rows).

## Jackknife uncertainty estimates

The [latest SDSS measurements](benchmarks/development359/README.md)
compare the original method to both the previous single-row Rust code
and the new parallel calculation. Both Rust versions compute variances
in two passes. The [script study](benchmarks/development358/README.md)
times the earlier build from Python launch to exit, including imports.

The [original SDSS study](benchmarks/development309/README.md) compares a
complete FITS-to-ECSV redshift analysis with independent estimates
of a mean, median and standard deviation. It includes two stock
processes and a streaming NumPy implementation. The [report](benchmarks/development309/REPORT.md)
records both time and peak process memory.

## High-precision decimal times

The [NANOGrav study](benchmarks/development305/README.md) compares
parsing MJD and exporting JD without collapsing the date into a single
float. See the [two campaigns](benchmarks/development305/REPORT.md)
for byte strings, Unicode, local file I/O and a capacity test on
4.15 million rows. All cases validate both parts of every Julian date.

## Celestial image headers

The [WCS study](benchmarks/development304/README.md) covers TAN, SIN
and TAN-SIP headers, a TESS footprint export and the complete M17 mosaic.
The [results](benchmarks/development304/REPORT.md) compare header preparation
on its own and in a pipeline with projection and interpolation enabled.
The pinned replay script verifies the original public data before timing.

## Time-series event matching

The [Kepler time index study](benchmarks/development303/README.md) measures
point retrieval, windows around desaturations, and FITS-to-ECSV export.
The [results](benchmarks/development303/REPORT.md) include direct masking,
repeated stock controls and separately measured construction of sampled
and binned series. A simulated 16.8-million-row event stream tests sparse
lookup. A shuffled simulation tests fallback.

## TESS centroid tracking and detector cutouts

The [TESS study](benchmarks/development302/README.md) compares prepared
catalogs, FITS-to-position measurements over one and ten exposures, and
cutout loops using Astropy and Photutils. Its [independent NumPy check](benchmarks/development302/independent.py)
uses the same integer candidate peaks. The [measurements](benchmarks/development302/REPORT.md)
include stock controls and keep the workloads separate.

## Integrated Gaussian sources and filters

The [M67 and SDSS study](benchmarks/development301/README.md) measures
injection and aperture photometry of 4, 16 and 64 artificial stars on
a digitized sky plate. Two other jobs read and smooth the complete
image and a spectrum. The [report](benchmarks/development301/REPORT.md)
compares identical integrated models with a second stock run. Center
sampling and oversampling have their own error measurements. See the
[proof obligations](benchmarks/development301/PROOF.md) for the conditions
under which the first quadrature panel can be used.

## Spectral moments and rendering

The [HI4PI study](benchmarks/development300/README.md) reads a real
survey cube and makes integrated intensity, velocity and linewidth maps.
The [timings](benchmarks/development300/REPORT.md) cover 489,516 to
10,125,000 voxels and two adaptations of the Learn Astropy tutorial.
The [method](benchmarks/development300/METHOD.md) compares each summation
strategy with its own reference. The [proof](benchmarks/development300/PROOF.md)
separates bounds on arithmetic and indexing from observed parity.

For spatial smoothing, compare [stock FFT convolution, NumPy reuse and
Rastropy](benchmarks/development315/README.md) on three cuts of that
same cube. The [example](../examples/hi4pi_smooth.py) passes either
Astropy's `convolve_fft` or the callback from `reuse_fft_kernels()` to
`SpectralCube.spatial_smooth`. Each trial reads and writes a FITS file.

## FITS to color images

The [full-resolution display study](benchmarks/development354/README.md)
measures one, eight and 24 Palomar exposures and all 35 blocks of
the aperture photometry guide. For the detector jobs, compare
`norm(image)` and `cmap(intensity, bytes=True)` with the same calls
in `accelerate_image_rendering()`. The [timing tables](benchmarks/development354/REPORT.md)
separate full work from nested calls, with matched controls and process
memory. See the [independent pixel check](benchmarks/development354/PROOF.md)
and [example CLI](scripts.md#rendering-a-fits-image).

## Sky maps and light curves

[See the comparisons](benchmarks/development353/README.md) or
[run the sky map script](scripts.md#plotting-a-sky-map).
For plots with `loc="best"`, `accelerate_plot_legends()` keeps scatter
points in arrays and counts overlaps in Rust. Matplotlib still decides
legend placement. Astropy still calculates the sky coordinates.
The [timings](benchmarks/development353/REPORT.md) separate the whole
WCSAxes draw from two diagnostics at 16,384 to 899,259 positions.
The same scope saved another 3.25 seconds in the complete offline
Lightkurve notebook with all earlier optimizations kept on.
See the [limits and proof obligations](benchmarks/development353/PROOF.md).

## Unit parsing and FITS metadata

The [unit study](benchmarks/development299/README.md) tests 102 examples
from downstream source code, one to 17 real Kepler files and the full
546,856-row SDSS DR12Q superset. Its [report](benchmarks/development299/REPORT.md)
compares the complete Lightkurve transit notebook with two stock runs
and the same release with the unit scope off. The
[proof obligations](benchmarks/development299/PROOF.md) cover the
suggestion filter, registry changes and limits of the grammar.

## Display intervals on full detector frames

The [Palomar and Photutils experiment](benchmarks/development296/README.md)
measures the complete aperture guide and an independent replica,
contact sheets made from 1, 8 and 24 exposures, overscan correction and
Astropy's full-resolution FITS-to-PNG converter. See the [timing tables](benchmarks/development296/REPORT.md),
[rank selection proof obligations](benchmarks/development296/PROOF.md) and
[example commands](image-limits.md).

## Strong lens predictions and cosmological sampling

The [shared-grid study](benchmarks/development298/README.md) compares
two Rust builds of the same emcee scope on the original notebook and
three public H0LiCOW distance chains. It records which vector width
each CPU supports. The [report](benchmarks/development298/REPORT.md)
separates full workflows from the sampling stage and accounts for file
parsing. The [numerical checks](benchmarks/development298/PROOF.md)
cover quadrature reuse, ordered sums and exponential rounding.

The [emcee study](benchmarks/development297/README.md) compares a
batch of independent cosmology proposals with stock and six individual
accelerators. The [report](benchmarks/development297/REPORT.md) includes
single-CPU and four-CPU timings, CPU cost, memory and the 100× budget
for each stage. The [verification guide](benchmarks/development297/PROOF.md)
distinguishes the arithmetic proofs from the 200 observed sampler
transitions and the stock rounding differences across machines.

The [hierArc study](benchmarks/development295/README.md) times a
three-lens notebook and three scans of published H0LiCOW chains with
67,570 to 3,626,960 samples. The [report](benchmarks/development295/REPORT.md)
includes the time left for sampling or scanning under the 100× goal
after accounting for setup and file parsing. The
[parity checks](benchmarks/development295/PROOF.md) cover all three
likelihood inputs, the posterior and CPU-dependent rounding.

## Writing binary FITS tables

The [SDSS writer comparison](benchmarks/development346/README.md) measures
output alone and three complete jobs that read, index, select and write
the photometry catalog. Search the dashboard for `accelerate_fits_tables`.
The separate 317 MB case repeats five-band observations for a memory
and throughput test. Its 4,231,320 rows are not unique observations.
The [report](benchmarks/development346/REPORT.md) includes the effect
of the writer over Rust selection, both wall and CPU time, the
Astropy repeat, and each host's peak memory use.

## FITS fields and header copies

[Interactive comparison](benchmarks/development339/compare.html) ·
[Run the example](scripts.md#fits-cards-and-header-copies) ·
[Parity and proof limits](benchmarks/development339/PROOF.md)

| Original Astropy operation | Rastropy scope | Measured work |
| --- | --- | --- |
| `tuple(card)` | `accelerate_fits_cards()` | [4,527 Kepler cards](benchmarks/development339/README.md) |
| `Table.read(path, hdu=1)` | Add the card scope to `accelerate_fits()` and `accelerate_unit_parsing()` | [Kepler files and SDSS DR12Q](benchmarks/development339/REPORT.md) |
| `header.strip()` | `accelerate_fits_header_edits()` | [Compact structural cards in SDSS headers](benchmarks/development357/README.md) |
| `fits.PrimaryHDU(image, header=template)` | Combine header copies and edits | [Image constructor and 20 written redshift maps](benchmarks/development357/REPORT.md) |
| `header.copy()` | `accelerate_fits_header_copies()` | [One, six and fourteen headers](benchmarks/development340/README.md) |
| `ccd.to_hdu()` | `accelerate_fits_header_copies()` | [Prepare Palomar images in memory](benchmarks/development340/REPORT.md) |
| Read, write and verify checksums | Add the copy scope to `accelerate_fits()` | [Up to 120,207,360 pixels](benchmarks/development340/README.md#read-write-to-memory-and-verify) |

The [FITS replay](benchmarks/development339/README.md#lightkurve-transit-search)
measures process launch through exit. The newer [plotting replay](benchmarks/development353/REPORT.md)
uses the same boundaries and supplies the
Lightkurve project result. File reads, nested cells and individual calls
are supporting measurements.

## FITS tables on Kepler and H.E.S.S.

The [numeric column study](benchmarks/development294/README.md) compares
two stock calls, a single scope and the combined scopes on the same data.
It includes a change point fit on up to 17 Kepler quarters and quality
checks on up to 105 compressed H.E.S.S. observations. The
[results](benchmarks/development294/REPORT.md) separate the effect of
faster FITS reading from the cost of fitting. See the
[protocol](benchmarks/development294/METHOD.md) and
[input limits](fits-columns.md).

## Kepler-69 change points

The [Gaussian Bayesian Blocks benchmark](benchmarks/development293/README.md)
measures FITS reading through ECSV output and the nested segmentation
on 2, 5 and 17 quarters. The full series has 58,938 measurements and
more than 1.7 billion candidate intervals in the stock search.
The [timings](benchmarks/development293/REPORT.md) include two stock
controls, paired intervals and process memory. See the
[pruning argument and boundary checks](benchmarks/development293/PROOF.md)
for a separate two-million-point analytic case.

## WCSAxes overlays on H I and Herschel maps

The [radio map charts](benchmarks/development318/README.md) compare the
same WCSAxes calls in batches and a single stock call on each sky grid.
The full field has 5,153,387 positions. The
[timing tables](benchmarks/development318/REPORT.md) also measure peak
RSS and paired rendering times. See the [input and epoch limits](benchmarks/development318/PROOF.md)
and [example](../examples/radio_overlay.py).

## H.E.S.S. Crab spectral analysis

The [Minuit charts](benchmarks/development351/README.md) compare
`fit.optimize(datasets=spectra)` with and without batching at 4, 32
and 256 spectra. The full 107-statement H.E.S.S. tutorial ran 10.21×
as fast with all scopes. [Switch the baseline](benchmarks/development351/compare.html)
to see the effect of `minuit_batch=True` alone. The [audit](benchmarks/development351/PROOF.md)
compares 2,690 local objective evaluations and checks the functions
retained by Minuit after fitting.

The [Gammapy count map charts](benchmarks/development344/README.md)
time `RegionNDMap.copy()` on four observed spectra and the complete Crab
tutorial. [Switch baselines](benchmarks/development344/compare.html)
to isolate `accelerate_gammapy_regions(maps=True)` from the existing
region and WCS scopes. The [audit](benchmarks/development344/PROOF.md)
checks aliasing, projection probes, arrays and mutation.

The [WCS copy charts](benchmarks/development341/README.md) time
`WCS.deepcopy()` in batches of 256, 2,048 and 16,384 requests on four
H.E.S.S. projections. The [offline comparison](benchmarks/development341/compare.html)
switches between stock Astropy and the earlier Rastropy copy path.
Choose **Tutorial** to compare all 107 statements of the Crab spectrum
analysis. The [copy audit](benchmarks/development341/PROOF.md) checks
projection values and object sharing separately.

The [energy selection charts](benchmarks/development338/README.md)
compare the original tutorial, the previous scopes and the addition of
`accelerate_gammapy_regions()`. The separate sweeps isolate this option
on 4, 16 and 64 spectra. Larger sweeps repeat the four observations.
[Run the small example](scripts.md#selecting-energy-bands-from-sky-regions)
or inspect [which region objects are checked](benchmarks/development338/PROOF.md).

The [Crab spectrum charts](benchmarks/development337/README.md)
separate the full tutorial (9.27×) from the two flux estimators it
contains (14.19× together). Both ratios compare all enabled scopes
against Gammapy and Astropy. Batching alone measured 1.028× over
the previous scopes for the tutorial. [Try a normalization scan](scripts.md#scanning-a-shared-source-normalization)
or [inspect the trial audit](benchmarks/development337/PROOF.md).

The [joint spectrum charts](benchmarks/development333/README.md)
compare stock Gammapy with Astropy, the previous Rastropy scopes and
the same scopes with `joint=True`. On eight hosts the full tutorial
ran 8.98× as fast as stock. The joint fit fell from 2.365 s to 0.392 s.
[Run an index scan](scripts.md#joint-spectrum-fits) without any downloads
of telescope data, [compare 4, 32 and 256 spectra](benchmarks/development333/REPORT.md#scanning-13-spectral-indices)
or [check the optimizer audit](benchmarks/development333/PROOF.md).

The [flux fitting charts](benchmarks/development332/README.md) compare
the same four observations with stock Gammapy and two Rastropy
configurations. The complete tutorial took 91.30 s, 12.65 s and 11.06 s
respectively. [Try the fit](scripts.md#fitting-a-flux-point-spectrum)
on 27 simulated energy bins or [inspect every trial check](benchmarks/development332/PROOF.md).

The [earlier Crab charts](benchmarks/development322/README.md) compare all 107
statements, both flux estimates and the 41 searches they contain.
The complete tutorial took 98.96 s with Gammapy 2.2 and 13.62 s with
Rastropy on four observations. Try the [five-sigma example](scripts.md#batching-sensitivity-trials)
and check the [trial assumptions](benchmarks/development322/PROOF.md).
The [synthetic scans](benchmarks/development322/SCALING.md) cover
up to 104,857,600 combinations of energy bins and normalizations.

See the earlier [model lookup and fit charts](benchmarks/development320/README.md),
[shared model option](scripts.md#sharing-a-spectral-model) and
[WStat study](benchmarks/development317/README.md). The
[offline profile example](scripts.md#scanning-a-spectral-normalization)
scans one synthetic spectrum.

The [first Gammapy study](benchmarks/development292/README.md) follows the original
four-observation tutorial through the joint and stacked fits, file round
trip and both flux estimates. The [protocol](benchmarks/development292/METHOD.md)
rotates two stock processes and the candidate across six hosts. It keeps
the [trial-by-trial check](benchmarks/development292/qualify.py) separate
from timing. See the [evidence and remaining gaps](benchmarks/development292/PROOF.md).

## Lens likelihoods and posterior sampling

The [cosmography study](benchmarks/development289/README.md) runs
the complete three-lens notebook and scans public H0LiCOW chains
with 67,570, 500,000 and 3,626,960 samples. The
[measurements](benchmarks/development289/REPORT.md) and
[interactive chart](benchmarks/development289/results.html) separate
full operations from sampling and computation. Compare the previous
scopes with the current scopes to isolate the change to lenstronomy.
The [stock-only replays](benchmarks/development289/NUMERICS.md)
explain the sensitivity of log densities to numerical library settings.

## Observing schedules

The [Astroplan experiment](benchmarks/development271/README.md) compares
the corrected Apache Point scheduler and SDSS follow-up windows with
the prior observing scope and two stock runs. Its [timing table](benchmarks/development271/REPORT.md)
reports Earth-position and rotation evaluations separately. The SDSS
workloads include stock Astropy with larger groups of targets.

## Lunar illumination

The [NEOWISE time series](benchmarks/development270/README.md)
compares Astroplan's geocentric lunar illumination at recorded detection
times. The [protocol](benchmarks/development270/METHOD.md) describes
five arms per round. The [results](benchmarks/development270/REPORT.md)
and [interactive chart](benchmarks/development270/results.html)
include wall time, CPU time, storage differences and peak memory.

## Repeated image grids

The [eight-image M17 guide](benchmarks/development356/README.md)
ran in 13.75 s with stock Astropy and Reproject, 5.76 s with WCS
acceleration and 5.44 s with image rendering added. The
[offline chart](benchmarks/development356/compare.html) compares
the whole job, individual passes, plot exports and separate
`Colorizer.to_rgba` calls on three real coadds. The rendering scope
added 27 ms in the two-image reduction without plots.

The [M17 return check](benchmarks/development352/README.md) compares
the same Reproject workflow with stock Astropy, prior Rastropy and
`bounded_roundtrip=True`. The eight-image guide took 13.12, 6.92 and
5.87 seconds respectively. The [offline chart](benchmarks/development352/compare.html)
switches between full jobs, first coadds and cached final coadds, with
either stock or the previous settings as the baseline. Try the
[example script](wcs-reuse.md#checking-small-fields) on two images.

The earlier [M17 mosaic charts](benchmarks/development311/README.md) compare
stock Astropy with Rastropy on a single CPU. The first chart includes
the initial coordinate transforms. The second isolates the final
background-matched mosaic, when the coordinates can be reused. The
[paired measurements](benchmarks/development311/REPORT.md) also show how
much of the gain comes from sampling the retained coordinates directly.

The [FITS sampling study](benchmarks/development291/README.md)
uses 2, 4 and 8 observed exposures. The [report](benchmarks/development291/REPORT.md)
compares new image interpolation with the same optimized mappings
and two stock processes. Separate sampling times cover 2.05 million,
8.30 million and 31.69 million positions per interpolation order.

The [parallel M17 measurements](benchmarks/development290/README.md)
compare the default worker policy with serial projection in the same
release wheel and with two independent stock runs. The [report](benchmarks/development290/REPORT.md)
includes CPU time, resident memory, elapsed time and dispatch counts.
The [interactive results](benchmarks/development290/results.html)
separate the full guide from its smaller cuts and the individual maps.

The [M17 study](benchmarks/development269/README.md) uses two, four and
eight observed 2MASS tiles. Its [protocol](benchmarks/development269/METHOD.md)
accounts for the first pass through the empty cache. The
[table](benchmarks/development269/REPORT.md) and
[interactive chart](benchmarks/development269/results.html) include
independent Astropy controls, coadd times and process peak memory.
See the [WCS contract](wcs-reuse.md) for key identity and fallback rules.

## Spectral line fitting

The [solar line study](benchmarks/development312/README.md) compares
the cost of a prepared Gaussian profile, its three derivatives and a full
survey of 4 to 495 fits. The [protocol](benchmarks/development312/METHOD.md)
uses 32,768 to 4,057,462 observed wavenumbers. Both the
[initial](benchmarks/development312/initial/REPORT.md) and
[revised](benchmarks/development312/REPORT.md) runs include a broad profile
to measure performance when the entire input contributes.

## Continuum fitting and equivalent width

The [current comparison](benchmarks/development316/README.md) measures
32 paired rounds of the complete Specutils guide. Its solar benchmarks
separate fitting and subtracting a cubic trend from evaluating a model
and constructing a basis matrix. See the [timings](benchmarks/development316/REPORT.md)
and [derivation and limits](benchmarks/development316/PROOF.md).

The [earlier spectroscopy study](benchmarks/development268/README.md) runs all
24 statements of the Specutils SDSS quickstart and compares complete
solar fits with the cost of their derivative matrices. The
[timings](benchmarks/development268/REPORT.md) and
[interactive report](benchmarks/development268/results.html) include
two stock controls, a vectorized NumPy alternative and peak RSS.
The [input contract](polynomial-fits.md) explains the recurrence,
memory layout and fidelity limits.

## Spatial medians and cosmic rays

The [adaptive detector comparison](benchmarks/development331/README.md)
shows how long CCDProc takes on three Palomar fields and a full
reduction guide. Open the [interactive chart](benchmarks/development331/compare.html)
locally and change the reference to stock CCDProc, the default Rastropy
filters or the prior Rust detector. All clocks in one row come from the
same host. The [paired results](benchmarks/development331/REPORT.md)
include an independent repeat of stock. Only the guide counts toward the
project target.

The [tiled detector study](benchmarks/development326/README.md) uses
the same exposure, reference package and reduction guide. Its
[time and memory tables](benchmarks/development326/REPORT.md) compare
stock CCDProc and both Rastropy configurations on each host. The
[detector contract](ccdproc-spatial.md#tiled-detector) describes the
optional argument and its fallback behavior.

The [L.A.Cosmic comparison](benchmarks/development325/README.md) separates
the full CCDProc guide, the public cleaning call and one internal median.
All three Palomar sizes use the same pinned exposure. The [report](benchmarks/development325/REPORT.md)
includes the same Rust build with its new filters switched off. Check
the [parity argument](benchmarks/development325/PROOF.md) for the exact
border rule and exclusions.

The [detector noise comparison](benchmarks/development306/README.md)
uses two stock workers and release builds before and after adding Rust
noise estimation and mask growth. It covers the complete CCDProc guide
and the same Palomar exposure at three sizes up to 8,586,240 pixels.
Compare the [paired timings](benchmarks/development306/REPORT.md)
and [interactive chart](benchmarks/development306/results.html).
The [arithmetic and indexing checks](benchmarks/development306/PROOF.md)
separate verified lemmas from empirical numerical parity.

The [CCDProc study](benchmarks/development267/README.md) times every
statement from the selected reduction guide and a separate pipeline on
three sizes of an observed Palomar exposure. The
[table](benchmarks/development267/REPORT.md) and
[interactive chart](benchmarks/development267/results.html) retain both
guide series, two stock arms, a single-filter control on the detector
data and peak RSS. The [API guide](ccdproc-spatial.md) covers use and
the [correctness note](benchmarks/development267/PROOF.md) explains
the rank algorithm and limits of the differential tests.

## Gaussian models and aperture photometry

The [Photutils study](benchmarks/development266/README.md) runs the
local-background example, including four plot files, then measures
Gaussian grid evaluation and ordered rendering of real SDSS positions at
three scales. The [table](benchmarks/development266/REPORT.md) and
[interactive report](benchmarks/development266/results.html) include
memory, individual timing rounds and the stability check. The
[API guide](gaussians.md) describes the supported inputs and proof obligations.

## SI and CGS conversion

Use `--cases unit_search_si unit_search_cgs` to compare fresh units, the
[reuse scope](unit-systems.md) and a fixed unit constructed outside the loop.
Use `--cases critical_density_grid --sdss-dr7 PATH` for the pinned survey
and `--cases gammapy_pwn` for the optional Gammapy 2.2 consumer. The
[experiment guide](benchmarks/development265/README.md) includes the uv
environment, input hash, [results](benchmarks/development265/REPORT.md) and
commands. The two application cases range from 100,000 to over ten million
model-data pairs across the medium, large and super tiers.

## Cosmology proposals

See the [paired measurements](benchmarks/development264/grid/README.md) and
[interactive report](benchmarks/development264/results.html) for the first
medium and large runs.

Run `uv run --locked --no-sync python -m benchmarks.run --tier medium --cases cosmology_proposals --seed 41 --repeats 8`
to compare repeated public model construction, present-day density,
dark energy fraction and angular diameter distances at three lens
redshifts. The benchmark uses the [CGS conversion scope](cosmology.md#repeated-model-construction)
on the original Astropy class and includes a direct Rastropy import as
an additional control. It requires the audited Astropy 7.2.4 setup.

| Tier | Independent proposals |
|---|---:|
| Smoke | 4 |
| Medium | 64 |
| Large | 1,024 |
| Super | 17,940 |
| Huge | 50,000 |
| Extreme | 100,000 |

The runner samples uniform, synthetic H0 and matter fractions within
the [lensing example's](benchmarks/development264/lensing/README.md)
prior bounds. Its redshifts are 0.8, 0.3 and 0.5. Super has the number of
models constructed during one adapted notebook replay. A grid sample
excludes KDE evaluation and chain updates. It has zero project votes.
Each case prepares its rows outside timing and compares the entire
five-column float64 result as bytes. The scoped call has to perform
one unit search, reuse the result for every subsequent proposal, and
restore the class. Timings include this assertion. The separate
`local_import` control can keep its thread's conversion across samples.

The two stock samples in a round act as a stability control. A failed
control makes a speed result inconclusive. Large and above require
`--allow-expensive`. Review `--max-memory-mib` before increasing the
default budget. Bound methods can keep cosmology models alive while
cyclic garbage collection is suspended during each sample. The estimate
reserves 400 MiB plus 128 KiB per proposal. It is a planning heuristic.

## FITS event flags

The [Fermi Pass 8 study](benchmarks/development288/README.md)
reads a 23-column event list and measures a separate selection and
export. The [protocol](benchmarks/development288/METHOD.md) describes
the stock repeat, previous build and independent binary decoder.
Use the [runnable example](fits-bits.md) to compare the full output
of a script with the same Astropy imports under either backend.

## Adaptive photon tables

The [Fermi study](benchmarks/development261/REPORT.md) compares
arrival times, adaptive energy histograms and one-minute counts
on the same event list. The [runner](benchmarks/development261/METHOD.md)
measures warm local FITS access through a table with physical units.
The [large-input checks](benchmarks/development261/CHECKS.md)
compare two searches on up to two million unbinned events.

## Python datetime and timedelta conversion

The [NEOWISE and Fermi study](benchmarks/development257/REPORT.md)
includes observed timestamps, lossless object checks, two independent
stock controls and six balanced timing rounds. The
[reproduction commands](benchmarks/development257/METHOD.md) cover
download, execution and audit. Read [all stage measurements](benchmarks/development257/METRICS.md)
for file-to-output, export, import and complete round trips.

## Combining bias frames in CCDProc

The [masked reductions study](benchmarks/development243/REPORT.md)
compares end-to-end CCDProc combination and Astropy clipped statistics
on observed detector data. It includes an
[independent reduction](benchmarks/development243/oracle.py), an
[integration check](benchmarks/development243/calibration.py)
through saved science images and
[replay commands](benchmarks/development243/REPRODUCE.md).

The [exposure stack study](benchmarks/development242/REPORT.md) measures
six observed LFC images through a master bias and uncertainty map. It
includes the default CCDProc callbacks and Astropy's compiled mean/std
alternative. See the [design](benchmarks/development242/design.md),
[measurements](benchmarks/development242/METRICS.md),
[parity checks](benchmarks/development242/PROOF.md) and
[uv replay](benchmarks/development242/REPRODUCE.md).

## Robust scatter in ZTF light curves

The [variability study](benchmarks/development241/REPORT.md) reads up to
18,700,759 visits, removes flagged observations, groups measurements and
selects candidates by robust scatter. On the full shard the table workflow
ran 16.72× faster with Rastropy and the grouped MAD step ran 172.11× faster.
Astropy on equal-length batches finished the file faster than either
table path. The build retains a [time-series state failure](benchmarks/development241/PROOF.md#exception-cleanup-state).
See the [measurement plan](benchmarks/development241/design.md),
[raw results and estimates](benchmarks/development241/METRICS.md),
[proof notes](benchmarks/development241/PROOF.md) and [uv replay](benchmarks/development241/REPRODUCE.md).

## From elapsed seconds to a photon catalog

The [Fermi and H.E.S.S. study](benchmarks/development240/REPORT.md)
compares two installed wheels with stock Astropy in each process.
It times FITS-order and native-order seconds separately and follows
the full file through event selection. See the [arithmetic checks](benchmarks/development240/PROOF.md),
[paired intervals](benchmarks/development240/METRICS.md) and
[uv replay](benchmarks/development240/REPRODUCE.md).

## Stacking event lists and light curves

The [Fermi LAT and ZTF study](benchmarks/development239/REPORT.md)
includes FITS through energy selection, separate prepared-table timings,
a full 18.7-million-observation Parquet shard and H.E.S.S. mutations.
See the [numerical and state checks](benchmarks/development239/PROOF.md),
[timings and control results](benchmarks/development239/METRICS.md)
and [uv replay](benchmarks/development239/REPRODUCE.md).

## Stellar period searches

The [Kepler-69 study](benchmarks/development237/REPORT.md) covers 1, 5
and 17 quarters. It measures one-, two- and four-harmonic searches
and Lightkurve file processing. See the [measurement plan](benchmarks/development237/design.md),
[paired comparisons](benchmarks/development237/METRICS.md), [independent peak checks](benchmarks/development237/raw/direct.json)
and [replay instructions](benchmarks/development237/REPRODUCE.md).

## Reading and verifying detector images

The [Hale camera study](benchmarks/development236/REPORT.md) times FITS
header reads, physical pixels, DATASUM creation and CCDData round trips
for one, six and fourteen exposures. See the [measurement plan](benchmarks/development236/design.md),
[results](benchmarks/development236/METRICS.md) and
[replay guide](benchmarks/development236/REPRODUCE.md).

## Timing photons across a leap second

The [Fermi LAT study](benchmarks/development235/REPORT.md) starts with
100,000, 1,000,000 and 3,776,789 observed events. It includes a Gammapy
selection, a raw mission-clock check, [paired timings](benchmarks/development235/METRICS.md)
and [instructions for replay](benchmarks/development235/REPRODUCE.md).

## Converting spectra

The [DESI study](benchmarks/development234/REPORT.md) tests spectral
unit conversion on up to 26,968,946 measured pixels. It includes
prepared Astropy arrays, Specutils spectra and a paired FITS read,
selection and conversion. See the [measurements](benchmarks/development234/METRICS.md),
[parity checks](benchmarks/development234/PROOF.md) and
[replay guide](benchmarks/development234/REPRODUCE.md).

## Exporting survey targets

The [coordinate formatting study](benchmarks/development233/REPORT.md)
times whole-file and filtered target lists on SDSS and ZTF.
It includes the time spent opening the catalog, selecting targets and
writing the output. The [measurements](benchmarks/development233/METRICS.md)
separate descriptive comparisons against two Astropy implementations
from runs with identical-code controls. See the
[parity checks](benchmarks/development233/PROOF.md) and
[replay guide](benchmarks/development233/REPRODUCE.md).

## FITS catalog columns and updates

The [SDSS and ZTF report](benchmarks/development232/REPORT.md)
covers three sizes from 131,072 to 2,475,295 rows. It compares
reading identifiers, editing a catalog and decoding FITS ASCII
numbers. An additional Fermi example checks Gammapy's actual use.
See [measurements](benchmarks/development232/METRICS.md),
[test scope](benchmarks/development232/PROOF.md) and
[replay instructions](benchmarks/development232/REPRODUCE.md).

## Reading and exchanging catalogs

The [ZTF read study](benchmarks/development231/REPORT.md) measures public
file reads and overwrite/read cycles on three sizes of the same masked
catalog. See the [raw records](benchmarks/development231/raw/),
[scope limits](benchmarks/development231/PROOF.md) and
[offline replay](benchmarks/development231/REPRODUCE.md#one-command-replay). The study also
compares Astropy's named ECSV engines and times two Specutils spectra.

## Writing a masked photometry catalog

The [ZTF study](benchmarks/development230/REPORT.md) measures an ECSV
export at three scales from 131,072 to 2,475,295 real observations.
A separate test includes writing and reading back a local file.
[Reproduction instructions](benchmarks/development230/REPRODUCE.md)
cover the offline inputs, two reference versions and the timing controls.

## Differential rotation of a solar image

The [single-CPU comparison](benchmarks/development310/README.md) shows
the complete gallery alongside `positions + observer` for 1, 4 and 16
samples per pixel. Its [timings](benchmarks/development310/REPORT.md)
include two independent stock runs and a previous build of Rastropy.
Only the complete gallery counts toward the ten-project goal.

The [original SunPy study](benchmarks/development229/REPORT.md) executes all
28 statements of the selected example, from local FITS input through
two reprojections and two rendered figures. It checks intermediate map
bytes and final scientific state. The [timing tables](benchmarks/development229/METRICS.md)
separate that whole run from 131,072, 1,048,576 and 4,194,304 element
component cases. [Replay instructions](benchmarks/development229/REPRODUCE.md)
include a fresh uv profile and an offline audit of the archived results.

## Detector binning, mask propagation and count maps

[Image block results](benchmarks/development227/METRICS.md) cover original
CCDProc and Photutils code, the Horsehead image and 512², 2048² and 4096²
simulations. The 14-frame run processed 120,207,360 observed pixels. Use
[the archived replay](benchmarks/development227/REPRODUCE.md) for the same
wheel, FITS inputs, controls and timing schedule. For an exploratory run
against the current build, use the following command.

```sh
uv run --locked --no-sync python -m benchmarks.run \
    --cases image_block_flux image_block_restore image_block_missing image_block_mask \
    --tier medium --repeats 31 --warmups 2 --seed 20261231 --memory \
    --output benchmark-results/image-blocks.json
```

`--image-side` selects a square simulation. `--image-fits` selects the
integer primary image for flux and restore only. The separate CCDProc
file case includes the FITS read and CCDData construction in the clock.

## Sky separation and field selection

The [fresh-tree study](benchmarks/development308/README.md) repeats
the full ZTF task with Rust nearest-neighbor queries. It separately
times prepared coordinates with and without a cached SciPy tree. The
[comparison](benchmarks/development308/REPORT.md) and
[interactive chart](benchmarks/development308/results.html) include
both previous-build and stock controls. See [tie and cache checks](benchmarks/development308/PROOF.md).

The [ZTF astrometric study](benchmarks/development307/README.md)
starts from 65,536 to 4,339,839 measured positions. It times the
complete in-memory match and residual calculation, then isolates
two ways of calling `spherical_offsets_to`. Review the
[tables](benchmarks/development307/REPORT.md),
[interactive comparisons](benchmarks/development307/results.html)
and [stock separation controls](benchmarks/development307/PROOF.md).

The [distance study](benchmarks/development226/REPORT.md) evaluates SDSS,
H.E.S.S. event lists and ZTF light curves, including a selection that
inspects 18,700,759 epoch flags. A separate matrix uses 100,000, 1,000,000
and 4,194,304 simulated positions for complete angles and strict cuts.
The three distance cases start with prepared coordinates. The fourth
case constructs coordinates from interleaved FITS-style columns in memory.

```sh
uv run --locked --no-sync python -m benchmarks.run \
    --cases sky_distance_events sky_distance_fields sky_distance_neighbors sky_batch_fits_cone \
    --tier medium --repeats 19 --warmups 1 --seed 20261216 --memory \
    --output benchmark-results/sky-distances.json
```

[Reproduction instructions](benchmarks/development226/REPRODUCE.md)
cover the archived wheel, exact output checks and the measured datasets.
[All time ratios](benchmarks/development226/METRICS.md) include the
Astropy repeat and alternative implementations where available.

## FITS and catalog coordinates

The [event-coordinate study](benchmarks/development225/REPORT.md) pairs
original and accelerated calls on H.E.S.S. observations, the complete
SDSS DR7 quasar table and simulated record layouts. The three synthetic
tiers contain 100,000, 1,000,000 and 4,194,304 rows. For a quick run
of the two construction cases and an angular selection, use

```sh
uv run --locked --no-sync python -m benchmarks.run \
    --cases sky_batch_fits_columns sky_batch_fits_records sky_batch_fits_cone \
    --tier medium --repeats 7 --warmups 1 --seed 20261216 --memory \
    --output benchmark-results/event-columns.json
```

The [reproduction instructions](benchmarks/development225/REPRODUCE.md)
cover the measured wheels, larger inputs, comparative controls and
independent numerical checks.

## Numeric SkyCoord construction

The [catalog study](benchmarks/development224/REPORT.md) measures
construction from ordinary float64 and float32 degree columns, lists
of existing coordinates and lists built inside the timed region.
The observed SDSS case includes reading a compressed table and
applying both angular and redshift selections. The
[results](benchmarks/development224/METRICS.md) include both reference
arms, a vectorized control and all inconclusive results.

```sh
uv run --locked --no-sync python -m benchmarks.run \
    --cases sky_batch_columns sky_batch_columns_f32 sky_batch_build \
    --tier large --repeats 15 --warmups 1 --seed 20261216 --memory \
    --allow-expensive --timeout 1800 --max-memory-mib 3072 \
    --output benchmark-results/new-coordinate-large.json
uv run --locked --no-sync python -m benchmarks.run \
    --cases sky_batch_sdss_table --tier medium \
    --sdss-dr7 docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz \
    --repeats 11 --warmups 1 --seed 20261216 --memory \
    --output benchmark-results/new-coordinate-table.json
uv run --locked --no-sync python -B docs/benchmarks/development224/verify.py
```

## Coordinate batches and survey target ranking

The [survey comparison](benchmarks/development223/REPORT.md) includes
SDSS DR7, a ZTF DR24 partition and synthetic catalogs with 100,000,
1,000,000 and 4,194,304 positions. Use `sky_batch` for list construction,
`sky_batch_join` for NumPy concatenation and `sky_batch_stack` for stacking.
All three accept the additional huge tier of 10 million positions.
The comparison uses original Astropy classes inside the optional scope,
two Astropy timing controls and a direct numeric-column implementation.

```sh
uv run --locked --no-sync python -m benchmarks.run \
    --cases sky_batch sky_batch_join sky_batch_stack \
    --tier medium --repeats 15 --warmups 1 --seed 20261216 --memory \
    --output benchmark-results/new-batch-medium.json
uv run --locked --no-sync python -m benchmarks.run \
    --cases sky_batch_join --tier super --repeats 7 --warmups 1 \
    --seed 20261216 --memory --allow-expensive --timeout 1800 --max-memory-mib 3072 \
    --output benchmark-results/new-batch-super.json
uv run --locked --no-sync python -m benchmarks.run \
    --cases sky_batch_sdss sky_batch_sdss_file --tier medium \
    --sdss-dr7 docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz \
    --repeats 13 --warmups 1 --seed 20261216 --memory \
    --output benchmark-results/new-batch-sdss.json
```

For actual recorded round counts, the balanced target-list trials, source and
input requirements, see [reproduction](benchmarks/development223/REPORT.md#reproduce).
The [auditor](benchmarks/development223/verify.py) independently checks
timings, saved outputs, field membership and target order.

## NumPy timestamps and solar flare data

The [time study](benchmarks/development222/REPORT.md) separates reading
an existing SunPy index from opening a FITS file and measuring a flare.
The companion benchmark uses 100,000, 1,000,000 and 4,194,304 timestamps
for medium, large and super. Each input spans four dates including the
2016 positive leap second. A huge tier provides ten million timestamps.

```sh
uv run --locked --no-sync python -m benchmarks.run --cases time_datetime64_input \
    --tier medium --repeats 15 --warmups 1 --seed 20261213 --memory
uv run --locked --no-sync python -m benchmarks.run --cases time_datetime64_input \
    --tier super --repeats 7 --warmups 1 --seed 20261213 --memory \
    --allow-expensive --timeout 1800 --max-memory-mib 3072
uv run --locked --no-sync python -B docs/benchmarks/development222/verify.py
```

The [raw results and intervals](benchmarks/development222/METRICS.md)
include inconclusive runs and a direct ERFA control. The
[SunPy driver](benchmarks/development222/fixed/goes.py) uses its own uv lock.

## Repeated nearest-neighbor matching

The [matching study](benchmarks/development221/REPORT.md) measures
sequential batches, a combined Astropy call, mutable and immutable
catalogs, and fresh runs with tree construction. Its separate ZTF
exercise retains all rows in one public DR24 partition. The SDSS driver
matches 256 name-derived directions against all 105,783 published rows.

```sh
uv run --locked --no-sync python -m benchmarks.run --tier medium --cases match_sdss match_sdss_stream \
    --sdss-dr7 docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz \
    --repeats 9 --warmups 1 --seed 20261213 --memory
uv run --locked --no-sync python -m benchmarks.run --tier super \
    --cases match_mutable match_immutable match_stream --seed 20261213 \
    --repeats 9 --warmups 1 --memory --allow-expensive --max-memory-mib 3072 --timeout 1800
```

For the exact per-case repeat counts, retained outputs, event journals
and processor affinity used in the report see the
[measurement script](benchmarks/development221/campaign.py).

## Text coordinates and catalog matching

[Measured inputs and timing rules](benchmarks/development220/REPORT.md)
include the complete compressed SDSS DR7 quasar file, a Galactic latitude
cut starting with the published names and three generated survey sizes.
Each case compares with a vectorized parser specific to the 19-byte layout.
The two SDSS cases require the pinned archive. The simulation needs no
download. Run the following from the project root in a locked environment.

```sh
uv run --locked --no-sync python -m benchmarks.run --tier medium --cases sky_names_sdss sky_names_galactic \
    --sdss-dr7 docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz \
    --repeats 5 --warmups 1 --memory --allow-expensive --max-memory-mib 3072 --timeout 1800
uv run --locked --no-sync python -m benchmarks.run --tier super --cases sky_names_match \
    --repeats 5 --warmups 1 --memory --allow-expensive --max-memory-mib 3072 --timeout 1800
```

## Quantity collections

The [iteration study](benchmarks/development343/README.md) places
`list(degrees)` and the constructor inside one scope. For 899,259
positions the full catalog ran 2.46× as fast as Astropy. The separate
iteration clock measured 1.06×. [View all timing intervals](benchmarks/development343/REPORT.md)
or check [sharing, metadata and iterator lifetime](benchmarks/development343/PROOF.md).

The [ZTF DR24 comparison](benchmarks/development342/README.md) measures
16,384, 131,072 and 899,259 observed position pairs. It times the
explicit-unit constructor inside the [file-to-catalog example](../examples/ztf_positions.py)
and includes vectorized Astropy for users who receive an array. Switch
baselines or timings in the [interactive version](benchmarks/development342/compare.html).

The [collection measurements](benchmarks/development219/REPORT.md) include
all costs of entering and leaving the original-class scope. A second
algorithm starts with the underlying numeric array. Its elapsed time,
including vectorized unit conversion, is reported separately.

```sh
uv run --locked --no-sync python -m benchmarks.run --tier medium \
    --cases quantity_flux quantity_spectra --memory --repeats 9
uv run --locked --no-sync python -m benchmarks.run --tier medium \
    --cases quantity_sdss quantity_sdss_from_values --memory --repeats 9 \
    --sdss-dr7 docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz
```

The generated cases use their own measurement and spectrum counts. To run
the large or super tiers, pass `--allow-expensive` and sufficient
`--max-memory-mib`. The [driver](benchmarks/development219/campaign.py)
specifies the original CPU, limits, output paths and paired schedules.

## Datasets and workloads

| Tier | Catalog / light-curve elements | Image dimensions | Ordinary PSF kernel |
| --- | ---: | ---: | ---: |
| smoke | 2,000 | 128 × 128 | 17 × 17 |
| medium | 100,000 | 512 × 512 | 65 × 65 |
| large | 1,000,000 | 2048 × 2048 | 129 × 129 |
| super | 10,000,000 | 4096 × 4096 | 257 × 257 |

The [fixed-width reader cases](benchmarks/development218/REPORT.md) use
512, 100,000, 500,000 and 1,500,000 decoded rows. Select `read_fixed` for
all six fields or `read_projected` for two. Run large and super with
`--allow-expensive` and set a sufficient memory budget. For the real
compressed catalog use the command below. Both read cases include
decompression. The comparison gate retains numeric results, byte views of
text columns with dtype in the key and any masks. It requires Rust dispatch.
The [audit](benchmarks/development218/verify.py) additionally verifies native
gzip or indexed-text dispatch and compares each output with the archived
[original reader benchmarks](benchmarks/development217/REPORT.md).

```sh
uv run --locked python -m benchmarks.run --tier medium --cases read_sdss read_sdss_all \
  --sdss-dr7 docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz \
  --repeats 7 --warmups 1 --memory --timeout 1800 --max-memory-mib 4096 \
  --output benchmark-results/sdss-reader.json
```

The [radius search cases](benchmarks/development216/REPORT.md) take two
catalogs. Select `sky_variable`, `sky_fixed` and `space_variable` explicitly.
The four tiers use 256 × 2,000, 10,000 × 100,000, 100,000 × 1,000,000 and
250,000 × 5,000,000 query and catalog rows. Large and super require
`--allow-expensive`. To use the observed catalog, select `--tier medium`
and `--sdss-dr7 docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz`.
The `sky_sdss`, `sky_sdss_cold` and `sky_sdss_pipeline` cases each use all
105,783 quasars. The first prepares the catalog tree, the second rebuilds
it on each call, and the third also times parsing, Planck18 radii and a
redshift cut. All require a native search at the correctness check.

For [box least squares transit searches](transit-search.md), the two cases
`transit_search` and `transit_search_snr` use 100,000 × 256, 1,000,000 × 1,024
and 2,000,000 × 4,096 sample-period pairs. The last size is capped by the
native sample limit. Both cases run six durations and require an observed
single-worker Rust dispatch. [Results and independent checks](benchmarks/development215/REPORT.md)
also cover the complete offline Lightkurve transit notebook.

For irregularly sampled stars, the [ZTF transit benchmarks](benchmarks/development355/README.md)
compare unmodified Astropy, an independent stock repeat and two Rust
builds on the same CPU. The two largest searches examine 32 stars at
2,048 periods each and 64 white dwarf candidates at 512 periods each.
They include flux conversion, trial selection, masks and models. The
[separate parity run](benchmarks/development355/PROOF.md) checks both
objectives and independently enumerates windows for selected periods.

The separate broad-PSF case uses 257 × 257 kernels (33 × 33 for smoke), useful
for expensive background/PSF smoothing. A broad smoothing kernel is intentionally
not presented as typical of every telescope PSF. Scientific use cases include
survey redshift-distance catalogs with four derived columns, noisy sky images
with a point source, contaminated light-curve scatter and cosmic-ray rejection,
Galactic transforms, spectral unit conversions, UTC/TAI timestamps, flux-selected
table sorting, FITS checksum reads and TAN WCS projection.

The [clipping matrix](benchmarks/development213/REPORT.md) uses
`clip_object` and `clip_statistics` at the catalog sample counts above.
An optional `--image-fits` replaces the generated samples with a complete
2D primary image. The additional cases `photutils_detection` and
`photutils_annuli` require an explicit case selection, that FITS option
and Photutils 3.1.1. All four include entry to and exit from the
[original class scope](sigma-clip.md) in every candidate time.

The [Kepler-69 comparison](benchmarks/development214/REPORT.md) adds
`flux_clip32` and `flux_clip64` for generated Quantity count rates, including
masked output and both bounds. Select `kepler_outliers` or `kepler_outliers_io`
explicitly with Lightkurve 2.6.0 and `--kepler-dir` pointing to the 17 pinned
FITS files. Both invoke the public `remove_outliers` method and include
scope setup and teardown. The latter also times FITS reading. Each requires
all quarters to use both native paths. The full notebook is a separate
correctness check.

Default fixtures use a recorded deterministic RNG seed, realistic units and
contamination, but are **synthetic**, not real observations. Real input support:

- `--image-fits PATH`: primary-HDU 2D image used for the image/FITS cases.
- `--catalog-fits PATH`: HDU 1 binary table with finite numeric redshift column
  `z`; all rows are used, without silently subselecting to the chosen tier.
- `--photometry-archive PATH --photometry-band g|all`: observed Sesar (2010)
  Stripe 82 epochs for grouped reductions and `epoch_catalog`. All valid
  measurements in the selected bands are used, regardless of tier or `--rows`.
  All-band work groups by both source and band. Magnitudes retain `mag` units;
  no observations are repeated or converted into invented fluxes. The
  [input contract and pinned provenance](photometry-data.md) describe quality
  filtering, original row keys and the external archive.
- `--ztf-parquet PATH [--ztf-row-groups 0 1 ...]`: original nested ZTF DR24
  photometry for `ztf_group`, `ztf_unique`, `ztf_catalog` and `ztf_catalog_io`.
  Only whole object row groups are selected; actual counts override synthetic
  tier sizes. Float32 magnitudes/errors retain their precision. The
  [ZTF input and workflow contract](ztf-benchmarks.md) states the proposed
  quality predicate, instrumental identity and external checksum-pinned input.

Input files are hashed (SHA-256) into the report. Generated inputs of both
backends share the same in-process arrays. Setup, RNG and fixture I/O are excluded
from algorithm timing. The FITS workload deliberately includes reads/copies and
checksum verification; OS page cache is warmed, so this is not a cold-disk test.
The catalog workflow includes table construction, allocation and units.
The new ZTF `catalog_io` case additionally includes warmed local Parquet
decoding, validation, selection and initial input-table construction on every
call. The other ZTF cases prepare that input table outside algorithm timing.

The 0.6 runner binds every observed input's resolved path, byte count and SHA
to coordinator metadata and checks that identity before setup and after each
timing/RSS worker. Hashing is outside the timed calls. It rejects nonregular
files without blocking on a FIFO, changes detected while hashing, and changed
bytes between workers. ZTF byte/metadata bounds precede full-file hashing.
Inputs must remain stable throughout the experiment: endpoint hashes are not
a proof against transient changes that are restored before the final check.
Historical reports retain their original, weaker input-checking contract.

## Validation without timing and recoverable outputs

`--gate-only` runs each selected case's full reference/candidate correctness
gate and applicable controls, then returns `status="validated"` and
`performance_measured=false`. It performs no warmups, timing rounds or RSS
workers. The coordinator rejects performance fields in validation-only results;
a completed correctness gate supplies no speedup distribution.

`--parity-artifacts-dir PATH` saves complete numerical gate outputs before
their comparison, outside measurement clocks, including failing values when
serialization succeeds. Each fresh case directory contains a manifest and
content-addressed NPY blobs with pickle disabled. Supported outputs are ordinary
numeric arrays/quantities, scalars and nested tuple/list/string-key dictionaries.
Tables, masked/object arrays and custom classes are rejected clearly. Numerical
values, dtype and shape can be recovered independently; live class, unit,
ownership, strides and alias observations remain producer records. The
coordinator checks manifest/blob integrity and its case, fixture, warning,
budget and source/runtime/input bindings.

`--events-dir PATH` records flushed gate, warmup and sampling boundaries,
including completed samples and their actual order. Journals survive a worker
timeout; an incomplete worker cannot qualify parity or performance. Use fresh
artifact and journal directories for each attempt. The
[observed inverse recipe](sdss-dr7-quasar-benchmarks.md) demonstrates all three
options while retaining every original catalog row.

## Measurement contract

Each case runs in a fresh child process. Correctness of output values, units,
dtype/shape, exact masks and warnings is checked against Astropy **before**
timing. A mismatch fails the experiment, never becoming a speed result. Backend
dispatch records distinguish native kernels from reference fallbacks.
After warmup, reference A, independent reference A/control, and candidate B calls
run in a seeded randomized order each round. Input conversion, Python dispatch,
allocation, native entry and kernel setup are inside the timings. There is no
cached reference output or cached kernel FFT in the timed candidate. GC is
disabled consistently only within timed calls, with collection between calls.
No outliers are deleted. Output deallocation occurs after the timer for both.

Applicable cases include separately named algorithm controls: existing Astropy
FFT convolution, NumPy integer-bin histograms, Astropy's existing extrema ufunc
`reduceat`, and vectorized NumPy reductions for regular synthetic cadence.
Controls pass the same output/warning gate before any timing, receive warmups
and join the randomized rounds. Regular-cadence controls require the declared
partition and are omitted for geometric or observed visit counts. Their paired
candidate/control intervals are descriptive; they have no separate
control/control noise screen. Large gains against Python per-group callbacks
must not be described as equivalent gains against these compiled alternatives.
ZTF's independent ragged control gathers groups of the same exact length into
original-precision C-order matrices and calls NumPy along rows. It uses no NaN
padding or payload promotion. Outside its warning-free bounded default-policy
domain it calls the original scalar reducer per group, preserving warning and
error-callback multiplicity. All preparation is part of the named control's
timing; no grouped matrix or summary is cached.

JSON records raw wall-clock samples, median, p95, MAD, median speedup,
nonparametric bootstrap 95% interval (2,000 resamples), and A/A ratio. The interval
is descriptive for these samples, not a proof of cross-machine performance.
Fewer than five samples or differences within max(5%, twice the observed A/A
ratio deviation) yield an **inconclusive** verdict. This noise rule is a simple
engineering screen; it does not replace a rigorous performance study or control
CPU frequency/thermal load. Use an idle machine and pin CPU affinity externally
when appropriate. Rust kernels run one thread; BLAS/OpenMP environment and CPU
affinity are recorded. Do not compare a debug build to an optimized reference.

`--memory` runs separate fresh reference/candidate processes, reports absolute
process peak RSS including imports and fixture setup, setup peak RSS, and peak
growth while calling. Growth is a high-water-mark difference, **not** a precise
allocation trace or exclusive kernel memory measurement. Linux uses KiB and
macOS bytes; this runner currently targets those platforms. All outputs are
materialized; no chunking-only candidate is compared with an eager reference.

Environment records include lock hash, dependency versions, platform, CPU
count/affinity, total memory, Rust/uv versions, git revision/dirty flag, seed and
thread settings. Raw reports belong in `benchmark-results/` by default; selected
measured reports live under `docs/benchmarks/` with their limitations intact.
When the optional PyArrow dependency is installed, its actual version and module
path are part of the runtime identity. Only the Rust extension's binary is
hashed directly; unchanged locked reference dependency installations remain an
environment assumption.

## Resource controls and scale

Every large/super result includes a **full measured Astropy reference**, never an
extrapolated baseline. Expensive baselines require `--allow-expensive`;
`--max-memory-mib` defaults to 2,048 and controls conservative estimates, not an
OS-enforced memory limit. Timed child processes have a configurable timeout.
Skips and failures are saved explicitly. Raising limits does not make the run
safe on a memory-constrained machine; choose a suitable host. Large and super
benchmarks may take hours because the unaccelerated direct convolution and
scalar quadrature baselines must actually run several times.

Report performance per case, not a single geometric mean mixing unrelated
workloads. A kernel exceeding 100× does not establish a 100× end-to-end pipeline,
and compatibility fallbacks do not count toward accelerated workflow coverage.

## Observed image provenance

The recorded observed-image experiment uses the 893 × 891-pixel Horsehead FITS
sample distributed through Astropy's data repository and used by its
[WCS documentation](https://docs.astropy.org/en/stable/wcs/wcstools.html).
Download it without modifying/resampling the image:

```sh
mkdir -p benchmark-results/inputs
curl -fL https://raw.githubusercontent.com/astropy/astropy-data/gh-pages/tutorials/FITS-images/HorseHead.fits \
  -o benchmark-results/inputs/HorseHead.fits
uv run python -m benchmarks.run --tier medium --cases image_psf fits_io \
  --image-fits benchmark-results/inputs/HorseHead.fits --repeats 5 --memory \
  --output benchmark-results/observed.json
```

The downloaded file SHA-256 is
`c4bcc0bccbadf1488e4e361c0d8f04255dc344ff401fd4827139b3354eafe863`.
The dataset is kept in the ignored input directory rather than redistributed
with the library. Its recorded element count takes precedence over the tier's
synthetic dimensions. FITS `checksum=True` verifies checksums when present; it
does not invent checksum cards for input files that omit them.

## Interpreting correctness and timing labels

The initial benchmark gate records `rtol=2e-11, atol=2e-8` for floating outputs, along with
exact dtype/shape, units and masks. This is deliberately an explicitly reported
benchmark tolerance; it does **not** establish every stricter per-module test
criterion at the benchmark's array size. For example, the MAD differential tests
require exact values and convolution tests use a scale-dependent epsilon bound.
Read the raw tolerance alongside each reported parity pass. These comparisons
are empirical checks on the generated/observed inputs, not proofs over a domain.

The raw `performance_verdict` is an engineering A/A-noise screen, not a test of
statistical significance. Inspect its bootstrap interval too: if that interval
spans 1×, the experiment is inconclusive about a speed difference, even when the
screen labels the median faster/slower. Reference-forwarded cases can fluctuate
on a shared host despite calling the same implementation. Five repetitions are
a starting point; independent repeats on dedicated hosts are needed before
turning small differences into performance claims.


## Expanded 0.2 experiments

The `expanded/` reports use the extended Rust paths and a stricter runner than
initial 0.1 results. The 0.1 source snapshot is preserved in the repository as
`initial-source.tar.gz`, verified against every measured source-file hash;
generated distributions, caches and downloaded observations were removed from
that snapshot. The old runner's statistics remain tied to its archived source.

New cases cover Planck18 distance/lookback/age with radiation and neutrinos,
default median clipping and global clipped summaries, per-source axis MAD,
sparse missing-pixel images, dense missing-data warning controls, and plain
ICRS/Galactic catalogs/separations/position angles. The full imaging pipeline
includes FITS reading, bad-pixel smoothing, background clipping, output writing,
checksum verification and persisted-value reading. Input generation is still
outside timing; pipeline I/O and conversion are inside. Output files may differ
in floating-point bytes/checksums, so the gate checks persisted values and each
file's own valid checksum rather than falsely asserting byte-identical files.

Per-case numeric gates now include exact MAD and clipping data/masks, clipped
summary rtol/atol 2e-12, convolution absolute64eps times valid image scale,
coordinate angle budgets and documented cosmology tolerances. Container types,
keys/order, scalar/Quantity/Angle classes, dtype/shape, units, NaN locations and
warnings are checked. Exact gates additionally compare zero signs. Pipeline
composition has its own recorded empirical budget because clipping input comes
from a preceding tolerance-equivalent convolution.

Confidence intervals now resample entire paired rounds. Faster/slower verdicts
require at least five rounds, a 95% interval excluding 1, A/A point ratio within
5% of 1, and an effect beyond the declared noise floor. Unstable small differences
remain inconclusive. Source content hashes are checked before and after each
worker, including memory workers; a changing implementation fails the run.

`--rows`, `--image-side` and odd `--kernel-width` override synthetic sizes.
Observed FITS inputs retain their actual dimensions/row counts; overrides do
not silently subset observations. Added `huge` defaults are 100 million elements
and 16384² images; `extreme` defaults are 1 billion and 32768². Those configurations
are supported by the harness, **not measured claims**. Memory estimates and
explicitly recorded skips precede allocation. Larger-host examples:

```sh
uv run python -m benchmarks.run --tier huge --cases cosmology_planck_distance \
  --allow-expensive --max-memory-mib 32768 --timeout 14400
uv run python -m benchmarks.run --tier extreme --cases coordinates \
  --allow-expensive --max-memory-mib 262144 --timeout 86400
```

The per-case `category`, `backend` and dispatch list report acceleration in this
selected, unweighted corpus. Multiple operations from one astronomy category
are not a population survey. Counts of cases touching Rust do not establish 90%
workflow coverage, end-to-end 100× gains, or independence from Astropy. Reference
anchors and sensitive-coordinate subsets are recorded as mixed execution.

Build-provenance assumption: run the documented `uv` commands from this
checkout, with its current installed extension, and do not rebuild or replace
the extension during measurement. Source guards cover repository Python/Rust
files and lockfiles; the native binary hash and build profile are recorded at
launch. They are not a concurrency proof for arbitrary loader/path shadowing or
external binary replacement. Future stronger runtime provenance guards should
compare every worker's loaded package paths and binary hash to the coordinator.

## Catalog and time experiments (0.3)

Additional cases measure integer source-ID grouping, first-detection uniqueness,
one-to-one outer joins, forward/inverse TAN transforms, biweight estimators,
adaptive photon-event segmentation and cold ISO/ISOT/YDAY/datetime64 conversion.
`survey_catalog` composes TAN astrometry, UTC timestamp formatting, a unit-aware
catalog and calibration join, including all allocation and construction. Catalog
and photon fixtures are synthetic survey models, not downloaded observations.

Formatting constructs a fresh Time object on every call, avoiding cached
representation lookups. Table operation baselines and candidates use the same
local Table subclass to compare exact output classes. The baseline forces
`use_backend('astropy')` throughout, including any reference helper callbacks
into the subclass. Both table-operation paths pay a backend-context entry. This
experiment measures operation parity within the shared subclass; it does not
hide the documented class-identity difference from original Astropy Table.
Forward WCS timing uses origin 1 so repeated rounds do not drift input values
through Astropy's observable origin-0 add/subtract mutation. Origin 0 parity and
post-call buffer changes are covered by differential tests instead.

Bayesian Blocks is quadratic. Its default smoke/medium/large/super tiers contain
256/1,000/5,000/10,000 photon arrival times, respectively, rather than the much
larger linear catalog counts. `--rows` overrides this explicitly. Huge/extreme
segmentation baselines require `--allow-expensive`; counts above the native
2,000,000-input domain use the reference. No million-event segmentation claim is
made. Memory estimates account for materialized UTF-32 date arrays and wide
joined catalogs; super formatting/pipelines may be explicitly skipped on this
host. A skipped workload is not a measured speedup.

Every worker, including RSS workers, now compares resolved package/native module
paths, dependency versions, build metadata and the actual native-file SHA-256
against the coordinator before work and against its initial identity afterward.
Repository source hashes are also rechecked. This detects normal loader shadowing
and binary replacement between checkpoints. It is not an adversarial race proof:
transient replacement restored between checks or arbitrary in-memory monkeypatching
remain outside the measurement assumptions. Historical 0.1/0.2 results retain
their original, weaker provenance contracts and archived source.

Width-stress table cases (`table_group_wide`, `table_unique_wide`,
`table_join_wide`) map compact IDs bijectively to positive 63-bit integers,
preserving repeated detections and join overlap while varying all eight key
bytes. Each raw description records actual min/max and varying-byte count.
These are synthetic distribution stresses, not a model of any survey's encoded
ID correlations or evidence of stable IDs across releases. They expose the
radix pass cost hidden by compact keys. The final runner also records memory,
timeout, expensive-baseline and case-selection controls, and rejects a native
build without release/opt-level-3/no-debug-assertion settings.


## Grouped reductions and direct time counts (0.4)

Grouped-median/std/variance/min/max cases time aggregation of an already grouped
three-column epoch catalog. Fixture construction and grouping are excluded from
those primitive cases. Epoch-catalog pipelines include grouping plus median and
scatter reductions, metadata/units and materialized output construction; no
reference aggregate or grouping result is reused inside those timed calls.
Both backends use the same local container class and an explicit backend context
so reference callbacks cannot accidentally invoke native reducers.

Default visits/source are 4 / 4 / 32 / 256 in smoke/medium/large/super tiers.
Every description records actual source/visit counts and group-size range.
`--epochs-per-source` overrides the cadence (1–1,000,000); the geometric option
`--group-distribution geometric` draws a bounded synthetic visit distribution,
truncated at 4,096 visits/group. These are different cadences, not observations
or a constant-group-size scaling experiment. Positive-63-bit and string-ID
pipelines expose key-distribution and reference-grouping costs. Mean and masked
median controls remain reference operations. All integer and Boolean outputs
now use exact comparisons regardless of floating tolerance, avoiding float64
promotion of large int64 IDs. Historical wide-ID outputs were independently
replayed under the original 0.3 binary with this stricter gate; see
[captured replay](benchmarks/catalog/strict_integer_replay.json).

Datetime64 cases still include fresh Time construction and reference ERFA fields,
but valid outputs now use native exact integer counts. Day/minute/ns dtype units
are tested. The reference's string construction remains inside its timing and
memory measurement. Leap-second errors retain the original NumPy conversion.

Uniform histogram cases additionally time NumPy's existing integer-bin algorithm;
signed image filters additionally time Astropy's existing FFT algorithm. These
controls pass the same value/dtype/warning gate before any timing. They receive
warmups and join randomized A/A/R rounds, with raw control samples and paired
candidate/control intervals. The control intervals are descriptive: there is no
separate control/control noise screen. The main speed verdict continues to use
Astropy A/A and the declared engineering screen. Controls separate algorithm
selection from Rust-versus-already-compiled implementation differences.

The 0.4 reports retain a primary source revision and a later cache/observational
revision in `source-index.json`. The initial ten-million-value histogram result
is retained even though a later disjoint-chunk refinement improves locality.
Revised histograms are rerun at medium, large and super sizes instead of
silently assigning old measurements to changed code. Integer-bin counts remain
exact and the eager input/output contract is unchanged.

Observed Stripe 82 cases use the pinned external archive's actual 27,161 valid
g measurements or 136,196 valid ugriz measurements. The all-band grouping key
includes band; the combined output has 2,415 source-band groups. Input loading,
quality filtering and fixture-table construction occur before timing. Primitive
cases additionally exclude grouping; `epoch_catalog` includes grouping and both
median/scatter aggregations. These small observations complement synthetic
large-data stress cases and are not labeled million-row observed surveys.

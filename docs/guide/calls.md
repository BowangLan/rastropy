# What changes in a Python call?

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

- [How much of the speedup survives file I/O?](#how-much-of-the-speedup-survives-file-io)
- [What changes in my code?](#what-changes-in-my-code)
- [How fast is each Astropy call?](#how-fast-is-each-astropy-call)
- [How much faster is the whole job?](#how-much-faster-is-the-whole-job)
- [How long does each file job take?](#how-long-does-each-file-job-take)
- [Why does the same call have different speedups?](#why-does-the-same-call-have-different-speedups)

### How much of the speedup survives file I/O?

For the 750,414-row SDSS DR16Q catalog, building an image from a
table header was **11.83× faster**. The full job went from **486 ms to
303 ms** and wrote 20 byte-identical FITS maps.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development357/intro-mobile.svg">
  <img src="../benchmarks/development357/intro.svg" alt="DR16Q main median times for Astropy and Rastropy. Header.strip() 8.745 ms vs 0.187 ms, 47.15×. fits.PrimaryHDU(…) 10.047 ms vs 0.853 ms, 11.83×. Catalog → 20 FITS maps 486.474 ms vs 303.176 ms, 1.61×.">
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
each removal. [Rastropy](../../src/rastropy/_fits_header_copy.py) copies the
cards and [updates positions](../../src/rastropy/_fits_header_edits.py) in [one Rust pass](../../rust/src/fits_header_copy.rs).
Astropy builds the HDU and writes the file in both runs.

[Run the same script](../scripts.md#build-images-from-a-table-header) ·
[Compare three catalogs](../benchmarks/development357/README.md) ·
[Inspect the timing intervals](../benchmarks/development357/REPORT.md)

**How often is it 100× faster?** [One of ten selected projects](../../README.md#how-fast-are-the-ten-projects)
cleared 100×. The share of all astronomers’ workflows is unknown.
The [JWST example](fits.md#how-fast-is-reading-fits-keywords) shows why the
baseline matters. Grouping exposures from a fixed archive ran **128.2×**
as fast as repeated `fits.getval` calls and **2.59×** as fast as reading
each Astropy header once.

### How fast is each Astropy call?

The red line names the Rastropy block to use. The caption explains
what Rust does. A dot marks the end of a very short bar.

<picture>
  <source media="(max-width: 640px)" srcset="../../assets/method-timings-mobile.svg">
  <img src="../../assets/method-timings.svg" alt="Astropy call and Rastropy scope, with speedup over stock Astropy. TESS WCS with accelerate_wcs_headers 10.23×, Kepler series.loc with accelerate_index_lookup 245.96×, NANOGrav Time with accelerate_time_scales 116.74×, SDSS jackknife mean with accelerate_jackknife 529.55×, ordered TimeSeries with accelerate_time_order 5.45×. The same scope on shuffled times uses Astropy’s sort and gives 1.00×.">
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
| `ccd.multiply(gain)` | [`accelerate_uncertainties(ccd_arithmetic=True)`](../benchmarks/development328/README.md) | Multiply both pixels and their independent errors |
| `fits.PrimaryHDU(image, header=h)` | [`accelerate_fits_header_copies()` and `accelerate_fits_header_edits()`](../benchmarks/development357/README.md) | [Copy and strip structural cards](../../rust/src/fits_header_copy.rs) |
| `fits.getval(path, "GRATING")` | [`accelerate_fits_getval()`](../fits-images.md#reading-one-keyword-from-each-exposure) | [Scan the primary header](../../rust/src/fits_getval.rs) and read a simple string directly |
| `fits.open(path)` | [`accelerate_fits_open()`](../fits-images.md#opening-an-image-once) | [Read image dimensions and offsets](../../rust/src/fits_getheader/info.rs) for [Astropy’s lazy HDUs](../../src/rastropy/_fits_open.py). Astropy owns the file and pixels. [Compare both calls](fits.md#should-i-open-the-file-once) |
| `ZScaleInterval().get_limits(image)` | [`accelerate_image_limits()`](../image-limits.md#zscale-display-limits) | [Select valid pixels](../../rust/src/zscale.rs) for [Astropy’s contrast fit](../../src/rastropy/_zscale.py). [Compare the fit and the full PNG job](images.md#how-fast-is-zscale) |
| `fits.getdata(path, ext=1)` | [`accelerate_fits_getdata()`](../fits-images.md#reading-image-arrays) | [Locate the image in Rust](../../rust/src/fits_getheader/info.rs) and let [Astropy map or copy its pixels](../../src/rastropy/_fits_getdata.py). [Compare both](fits.md#how-fast-is-reading-fits-images) |
| `fits.getdata(path)` on unsigned CCD data | [`accelerate_fits_getdata(unsigned=True)`](../fits-images.md#reading-unsigned-images) | [Check the FITS offset](../../rust/src/fits_getheader/info.rs) and [decode signed storage into unsigned pixels](../../rust/src/fits_image.rs). [Compare JWST, M13 and Palomar](fits.md#how-fast-is-reading-unsigned-fits-data) |
| `fits.getheader(path, ext=1)` | [`accelerate_fits_getheader()`](../fits-images.md#reading-editable-headers) | [Check file layout and scan the cards](../../rust/src/fits_getheader.rs) for [fresh, editable headers](fits.md#how-fast-is-reading-editable-fits-headers) |
| `fits.info(path)`, `fits.info(path, output=False)` | [`accelerate_fits_info()`](../fits-images.md#printing-fits-summaries) | [Count cards and read dimensions and formats](../../rust/src/fits_getheader/info.rs) for every HDU. Astropy prints the summary or returns tuples |
| `w.celestial`, `utils.proj_plane_pixel_scales(w)` | [`accelerate_wcs_axes()`](../benchmarks/development360/PROOF.md) | [Restore selected axis metadata or calculate column norms](../../rust/src/wcs_axes.rs) |
| `SkyCoord(ra, dec, unit="deg")` | [`accelerate_angle_lists()`](../benchmarks/development361/README.md) | [Collect two Python lists](../../rust/src/angle_lists.rs) before Astropy builds the frame |
| `EarthLocation.from_geodetic(lon, lat, h)` | [`accelerate_geodetic()`](../coordinates.md#earth-fixed-positions) | [Convert geographic coordinates and heights to Earth-fixed x, y, z](../../rust/src/geodetic.rs) |
| `m.lookback_time(z)`, `m.comoving_distance(z)`, `m.absorption_distance(z)` | [`accelerate_curved_distances()`](../cosmology.md#curved-lambdacdm-distances) | [Integrate a LambdaCDM model at catalog redshifts](../../rust/src/curved_distance.rs) |
| `stars.apply_space_motion(new_obstime=t)` | [`accelerate_space_motion()`](../coordinates.md#stellar-proper-motion) | [Convert positions and proper motions for ERFA](../../rust/src/space_motion.rs) |
| `WCS(header)` | [`accelerate_wcs_headers()`](../benchmarks/development304/README.md) | [Prepare the image header](../../rust/src/wcs_header.rs#L256) |
| `table.add_index("name")` | [`accelerate_column_sort()`](../benchmarks/development350/README.md) | [Order nearly sorted byte strings](../../rust/src/index_order.rs) |
| `hstack([photometry, redshifts])` | [`accelerate_hstack()`](../benchmarks/development362/README.md) | [Resolve duplicate names and copy row-matched columns](../../rust/src/hstack.rs) |
| `Table(records)`, `QTable(records)` | [`accelerate_table_records()`](../table.md#copying-columns-from-structured-arrays) | [Copy many fields at once](../../rust/src/hstack.rs#L128) from a structured NumPy array or FITS record |
| `hdus.close()` | [`accelerate_fits_close()`](../fits-columns.md#keeping-columns-after-a-fits-file-closes) | [Copy retained binary fields](../../rust/src/hstack.rs) when Astropy releases a mapped record |
| `Table.read(path)` | [`accelerate_fits_tables()`](../benchmarks/development349/README.md) | [Check packed fields for missing values](../../rust/src/fits_valid.rs) |
| `Table.read(path, hdu=…)` or `Table.read(path)` | [`accelerate_fits_tables(masks=True)`](../benchmarks/development377/README.md) | [Build numeric masks](../../rust/src/fits_masks.rs) even when a field contains NaNs |
| `rows.write(path)` | [`accelerate_fits_tables()`](../benchmarks/development346/README.md) | [Pack numeric and byte string columns into FITS records](../../rust/src/fits_pack.rs) |
| `table.loc_indices[names]` | [`accelerate_index_lookup()`](../benchmarks/development345/README.md) | [Find matching rows for ASCII catalog names](../../rust/src/index_lookup.rs#L267) |
| `table.loc[names]`, `table.loc[ids]` | [`accelerate_index_lookup()` and `accelerate_indexed_slicing()`](../benchmarks/development348/README.md) | Reuse the [Rust search result](../../rust/src/index_lookup.rs) for slicing |
| `table[positions]` | [`accelerate_indexed_slicing()`](../benchmarks/development347/README.md) | [Gather packed records](../../rust/src/record_gather.rs) and [update the copied index](../../rust/src/index_dense.rs) |
| `series.loc[keys]` | [`accelerate_index_lookup()`](../benchmarks/development303/README.md) | [Look up times in a prebuilt index](../../rust/src/index_lookup.rs#L475) |
| `Time(…).to_value(…)` | [`accelerate_time_scales()`](../time-scales.md#julian-dates-in-text-columns) | [Convert decimal MJD text to JD text](../../rust/src/time_text.rs#L290) |
| `stats.jackknife_stats(x, np.mean)` | [`accelerate_jackknife()`](../statistics.md#delete-one-jackknife) | [Compute leave-one-out means](../../rust/src/jackknife.rs#L44) |
| `SkyCoord(lines, unit="deg")` | [`accelerate_angle_parsing()`](../angle-parsing.md#combined-sky-positions) | Parse pairs of decimal coordinates |
| `SkyCoord(names, unit=(u.hourangle, u.deg))` | [`accelerate_angle_parsing()`](../benchmarks/development324/README.md#sdss-quasar-names) | Parse compact J-prefixed names |
| `TimeSeries(time=t)` | [`accelerate_time_order()`](../benchmarks/development303/ORDER.md) | Check whether times are already sorted |

To see which calls used Rust or fell back, add
`rastropy.capture_dispatch() as calls` to the `with` statement and
inspect `calls` afterward. See the [Kepler lookup example](../benchmarks.md#astropy-methods-and-rastropy-scopes).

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
searches for each time in a Python loop. [Rastropy](../../src/rastropy/table/_time_lookup.py)
sends all the times to [one Rust call](../../rust/src/index_lookup.rs#L475).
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
  <source media="(max-width: 640px)" srcset="../../assets/survey-speedups-mobile.svg">
  <img src="../../assets/survey-speedups.svg" alt="Rastropy speedups over Astropy for the call alone and a related file job. TESS WCS with accelerate_wcs_headers 10.23× and 2.73×. Kepler series.loc with accelerate_index_lookup 245.96× and 19.73×. NANOGrav Time with accelerate_time_scales 116.74× and 55.00×. SDSS jackknife mean with accelerate_jackknife 529.55× and 58.55×.">
</picture>

**Try the interactive charts.** Download [four surveys](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/quick-compare.html)
or [all 514 comparisons](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/compare.html)
and open the saved HTML in your browser. Both work offline. Search the
[full dashboard](../compare.html) by method, scope, survey or project.
Expand a row for its timing interval and source report. In 414 examples,
blue marks the original call and red marks the same call with Rastropy.

<details>
<summary>Compare the four jobs in seconds and milliseconds</summary>

### How long does each file job take?

Compare the bars within each row. Each pair reads the same local files
and writes the same output format.

<picture>
  <source media="(max-width: 640px)" srcset="../../assets/file-timings-mobile.svg">
  <img src="../../assets/file-timings.svg" alt="File-to-file speedups over stock Astropy. TESS sky footprints with accelerate_wcs_headers 2.73×, Kepler event selection with accelerate_index_lookup 19.73×, NANOGrav date conversion with accelerate_time_scales 55.00× and SDSS estimates with accelerate_jackknife 58.55×.">
</picture>

Each speedup is the median of paired runs after warm-up on one CPU.
The [benchmark guide](../benchmarks.md#astropy-methods-and-rastropy-scopes)
links the calls, input sizes, measured revisions and confidence intervals.
Explore [three SDSS sample sizes](catalogs.md#how-does-the-sdss-job-scale),
[smooth a radio cube](../benchmarks/development315/README.md) or
[compare a complete image mosaic with its final pass](images.md#where-does-the-time-go-in-an-image-mosaic).
For detector data, see [how 24 FITS frames become color images](images.md#how-fast-is-displaying-a-fits-image).

</details>

### Why does the same call have different speedups?

These are the **same 324,424 SDSS spectra**. Only the redshift column
changes. The visual estimates (`Z_VI`) have 4,835 distinct values. The
pipeline estimates (`Z_PIPE`) have 316,538. Rust can reuse an integral
when it sees exactly the same redshift again during a call.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development366/matched-mobile.svg">
  <img src="../benchmarks/development366/matched.svg" alt="Astropy versus Rastropy for 324,424 spectra. lookback_time took 1,619.111 vs 3.305 ms with visual redshifts, 490.29×, and 1,623.986 vs 91.147 ms with pipeline redshifts, 17.80×. The full file jobs sped up 50.77× and 10.66× respectively.">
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

[Compare all five samples](../benchmarks/development366/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development366/compare.html) ·
[See the measured calls](../../examples/sdss_cosmic_time.py)

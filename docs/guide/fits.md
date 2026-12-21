# FITS images, headers and tables

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

- [Read and write real observations](#read-and-write-real-observations)
- [Should I open the file once?](#should-i-open-the-file-once)
- [How fast is reading unsigned FITS data?](#how-fast-is-reading-unsigned-fits-data)
- [How fast is reading FITS images?](#how-fast-is-reading-fits-images)
- [How fast is listing FITS extensions?](#how-fast-is-listing-fits-extensions)
- [How fast is reading FITS keywords?](#how-fast-is-reading-fits-keywords)
- [How fast is reading editable FITS headers?](#how-fast-is-reading-editable-fits-headers)
- [How fast is importing every FITS column?](#how-fast-is-importing-every-fits-column)
- [How much do FITS reads and writes cost?](#how-much-do-fits-reads-and-writes-cost)
- [How fast is reading a catalog with missing values?](#how-fast-is-reading-a-catalog-with-missing-values)
- [How fast is writing a FITS table?](#how-fast-is-writing-a-fits-table)
- [How much faster is FITS metadata handling?](#how-much-faster-is-fits-metadata-handling)

## Read and write real observations

### Should I open the file once?

For science and error images from **15 JWST exposures**, the answer
depends on the reader. Astropy took **19.44 ms** opening each file once
and **35.14 ms** making separate `fits.getdata` calls. With Rastropy the
same two approaches took **8.37 ms** and **2.59 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development374/overview-mobile.svg">
  <img src="../benchmarks/development374/overview.svg" alt="Same-call speedups for 15 JWST files. With one, two and five planes per file, fits.open improved 2.18×, 2.33× and 2.19×. Separate fits.getdata calls improved 11.45×, 13.58× and 3.07×.">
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

[Rust](../../rust/src/fits_getheader/info.rs) reads the image dimensions and
offsets. [Rastropy](../../src/rastropy/_fits_open.py) passes them to Astropy's
own image constructors and can decode the header when requested. Astropy
still controls file lifetime and pixel conversion. On five scaled M13
frames the new scope fell back and took longer, **12.21 ms vs. 10.86 ms**.
The general `accelerate_fits()` scope took **7.16 ms**.

[Try both on Hubble data](../scripts.md#read-both-detectors-in-one-open-file) ·
[Charts for 15 tasks](../benchmarks/development374/README.md) ·
[All five methods and intervals](../benchmarks/development374/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development374/compare.html)

### How fast is reading unsigned FITS data?

Reading the quality flags from 15 JWST exposures took **22.48 ms with
Astropy** and **3.64 ms with Rastropy**. Reading all five image planes
from each file with separate `fits.getdata` calls went from **98.65 ms
to 8.81 ms**. That **11.21×** comparison keeps the same 75 calls in
both runs. The 60 unscaled planes can stay memory mapped.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development376/overview-mobile.svg">
  <img src="../benchmarks/development376/overview.svg" alt="Same getdata calls using Astropy and Rastropy. JWST quality flags 6.17×, all five planes 11.21×. The M13 sum and export failed the repeat check. Image levels across 24 Palomar files improved 1.26×.">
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
[Rust](../../rust/src/fits_image.rs) flips the sign bit and reverses byte
order in one pass. Both return writable unsigned arrays.

The extra work matters. Counting flagged JWST pixels ran **5.54×** as
fast. Reading and averaging six Palomar biases and saving the mean
ran **1.17×** as fast.

**15 of 16 tasks were faster on both hosted runners.** Reading the five
JWST planes per file ran **11.21×** as fast on AMD and **11.78×** on
Intel. The M13 export matched every byte but failed the first timing
repeat check, so we can’t count it as a replicated gain.
On a [shared development machine](../benchmarks/development376/SECOND.md),
only the nonmapped M13 read passed the repeat check for both methods.

[Try the same script both ways](../scripts.md#sum-unsigned-ccd-images) ·
[Compare the two hosted runs](../benchmarks/development376/CONFIRMATION.md) ·
[All 16 tasks](../benchmarks/development376/README.md) ·
[Times and intervals](../benchmarks/development376/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development376/compare.html)

### How fast is reading FITS images?

The same ten TESS frames illustrate why the next line of code matters.
Mapping the science images took **7.82 ms with Astropy** and **1.14 ms
with Rastropy**. Copying all 177.54 MB of science pixels took **63.68 ms**
and **54.71 ms**. Writing a 64 × 64 cutout from each frame to a new
FITS cube took **9.49 ms** and **2.96 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development373/overview-mobile.svg">
  <img src="../benchmarks/development373/overview.svg" alt="Astropy versus Rastropy on ten TESS files. The image scope maps the arrays 6.88× as fast, copies the full arrays 1.16× as fast and writes a cutout cube 3.20× as fast.">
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

[Try it on the Horsehead Nebula or TESS](../scripts.md#read-a-local-fits-image) ·
[Hubble, JWST, TESS and M13 charts](../benchmarks/development373/README.md) ·
[Times and intervals](../benchmarks/development373/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development373/compare.html)

### How fast is listing FITS extensions?

Writing one report for **56 FITS files** took **75.03 ms with Astropy**
and **2.76 ms with Rastropy**. The new reader ran **27.13×** as fast
and wrote identical text for all 222 headers.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development372/overview-mobile.svg">
  <img src="../benchmarks/development372/overview.svg" alt="Write a FITS inventory with Astropy in 75.03 ms, Rastropy card splitting in 62.50 ms or the dedicated Rastropy summary reader in 2.761 ms. Printing Hubble summaries ran 22.45× as fast and TESS ran 23.01× as fast.">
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

[Try 10 Hubble files](../scripts.md#list-the-extensions-in-a-directory) ·
[See all six archives](../benchmarks/development372/README.md) ·
[Timings and intervals](../benchmarks/development372/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development372/compare.html)

### How fast is reading FITS keywords?

For **15 JWST NIRSpec exposures**, the default Rust reader took
**0.81 ms** to select three matching files. The same 78
`fits.getval` calls in Astropy took **44.48 ms**. Both checked the
files on every lookup. Keeping each Astropy header in memory took
**10.40 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development369/overview-mobile.svg">
  <img src="../benchmarks/development369/overview.svg" alt="Three JWST tasks. Rastropy rereading headers ran 28.15×, 55.13× and 58.34× as fast as repeated Astropy getval calls. For all 15 groups, Astropy took 727.2 ms with getval or 14.73 ms with one read per header. Rastropy took 12.47 ms rereading or 5.67 ms with fixed files.">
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

[Compare against one read per file](../benchmarks/development369/README.md#what-if-i-already-read-each-header-once) ·
[Selection and grouping code](../../examples/jwst_exposure_groups.py) ·
[Intervals and repeat checks](../benchmarks/development369/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development369/compare.html)

### How fast is reading editable FITS headers?

The [Hubble COS example](../../examples/fits_exposure_inventory.py) reads two
association tables and four headers per exposure. Astropy took **39.25 ms**.
Rastropy took **15.29 ms** with the same calls, a **2.58×** speedup.
If you already open each file once, the gain was **1.46×**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development370/overview-mobile.svg">
  <img src="../benchmarks/development370/overview.svg" alt="Hubble exposure list with Astropy getheader, one open per file, Rastropy card scan and Rastropy direct reads. 39.25, 22.34, 30.23 and 15.29 ms. Reading 409 catalog column definitions took 14.39, 14.47, 13.34 and 10.42 ms.">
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

[Compare four sets of headers](../benchmarks/development370/README.md#how-much-time-goes-into-creating-the-headers) ·
[Run the Hubble example](../scripts.md#read-an-exposure-list-from-fits-headers) ·
[Intervals and repeat checks](../benchmarks/development370/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development370/compare.html)

### How fast is importing every FITS column?

A **1,440,615-row** SDSS catalog took **4.489 s with Astropy** and
**1.209 s with Rastropy** to become an independent Table. The **3.72×**
speedup includes opening the file, copying 97 fields and decoding
the seven text fields.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development367/overview-mobile.svg">
  <img src="../benchmarks/development367/overview.svg" alt="SDSS DR16 superset. File to Table 3.72× and Table(rows) 3.77×. File to retained FITS columns 2.18× and hdus.close() 2.19×.">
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

[Four catalogs and both code paths](../benchmarks/development367/README.md) ·
[Copying alone vs. decoding](../benchmarks/development367/catalog.svg) ·
[Intervals and three withheld ratios](../benchmarks/development367/REPORT.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development367/compare.html)

### How much do FITS reads and writes cost?

For **528,915 rows of SDSS photometry**, the full job took **3.087 s
with Astropy** and **124.446 ms with Rastropy**. Both produced the
same FITS bytes. The first three rows include building the index
and selecting quasars by name. The last row only reads and rewrites
a larger file made by repeating the five-band data eight times.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development349/job-mobile.svg">
  <img src="../benchmarks/development349/job.svg" alt="Astropy versus Rastropy. Full jobs at 10,000, 105,783 and 528,915 rows ran 27.65×, 87.33× and 26.53× as fast. Reading and rewriting 4,231,320 repeated rows ran 2.27× as fast.">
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

[Full code with selection](../benchmarks/development349/README.md) ·
[Read and write timings](../benchmarks/development349/REPORT.md) ·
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
  <source media="(max-width: 640px)" srcset="../benchmarks/development377/read-mobile.svg">
  <img src="../benchmarks/development377/read.svg" alt="FITS reads with masks=True. Fermi 1.14×, Legacy 1.99×, DR16 superset 1.23×, DR16Q 1.43× and DR12 superset 1.39×. The three smallest tables took slightly longer, all within 5%.">
</picture>

Including binning and writing a FITS sky map, the Legacy job took
**1.485 s vs. 795 ms**. The files matched byte for byte. See
[the whole jobs](../benchmarks/development377/README.md#reading-binning-and-writing-a-sky-map)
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
  <source media="(max-width: 640px)" srcset="../benchmarks/development346/write-mobile.svg">
  <img src="../benchmarks/development346/write.svg" alt="Writing FITS files. For 10,000 rows 1.54×, 105,783 rows 1.81×, 528,915 rows 1.70× and 4,231,320 rows of repeated measurements 2.10× as fast as Astropy.">
</picture>

The last row repeats the five-band data eight times to test a
317 MB file. These are repeated measurements of the same quasars.

**How much does that save in the full job?** For 105,783 rows, reading
FITS, building an index, selecting by name and writing the result took
**1.801 s with Astropy**, **33.339 ms with Rust selection** and
**27.640 ms with Rust selection and output**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development346/job-mobile.svg">
  <img src="../benchmarks/development346/job.svg" alt="SDSS FITS input to output. For 10,000 rows 24.52×, 105,783 rows 69.23× and 528,915 rows 13.61× as fast as Astropy.">
</picture>

**Selection** uses the earlier Rust lookup and row gathering. **Rastropy**
adds the new writer. On the same hosts that change gave another **1.24×**
at 105,783 rows. The 69.23× speedup over Astropy is the median of 32
paired ratios. It includes the lookup and slicing improvements.

[Full example and limits](../benchmarks/development346/README.md) ·
[Times and intervals](../benchmarks/development346/REPORT.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development346/compare.html)

### How much faster is FITS metadata handling?

**Copying 14 Palomar headers took 0.983 ms with Astropy and 0.326 ms
with Rastropy.** The improvement shrinks when Astropy also builds the
HDU lists. The final row reads the files, writes to memory and verifies
checksums and all 120,207,360 pixels.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development339/overview-mobile.svg">
  <img src="../benchmarks/development339/overview.svg" alt="FITS methods with Astropy and Rastropy. Card unpacking noisy repeat, Table reading noisy repeat, Header copying 3.05×, CCD export 1.20×, Verified round trip 1.37×.">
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

[Compare Kepler and SDSS](../benchmarks/development339/README.md) ·
[Compare three CCD sizes](../benchmarks/development340/README.md) ·
[Download the interactive FITS charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development339/compare.html)

For packed binary table flags such as Fermi LAT event classes, keep
Astropy imports and run `uv run python -m rastropy --scope fits-bits --audit script.py`.
The [Fermi example](../../examples/fermi_flags.py) reads the flags, selects
events and writes a new FITS binary table. See the [file benchmarks](../benchmarks/development288/README.md)
for read and export measurements and independent checks on the output bytes.

# Catalogs and tables

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

- [Join, index and select observations](#join-index-and-select-observations)
- [How fast is combining matched catalogs?](#how-fast-is-combining-matched-catalogs)
- [How fast is building a name index?](#how-fast-is-building-a-name-index)
- [How fast is Table.loc?](#how-fast-is-tableloc)
- [How fast is selecting rows from a FITS table?](#how-fast-is-selecting-rows-from-a-fits-table)
- [How fast is lookup by catalog name?](#how-fast-is-lookup-by-catalog-name)
- [How fast is Table construction from rows?](#how-fast-is-table-construction-from-rows)
- [Find variable stars](#find-variable-stars)
- [How fast is a variability search?](#how-fast-is-a-variability-search)
- [How fast is a peak-to-peak brightness measurement?](#how-fast-is-a-peak-to-peak-brightness-measurement)
- [Try a catalog calculation](#try-a-catalog-calculation)
- [Estimate uncertainty without a dense resampling table](#estimate-uncertainty-without-a-dense-resampling-table)
- [How does the SDSS job scale?](#how-does-the-sdss-job-scale)
- [How fast is bootstrap resampling?](#how-fast-is-bootstrap-resampling)

## Join, index and select observations

### How fast is combining matched catalogs?

For **2,014,996 Legacy Surveys DR9 objects**, `hstack` combined 129
columns in **1.552 s with Astropy** and **0.521 s with Rastropy**.
The full FITS job took **1.897 s** and **0.867 s** respectively,
including ID checks, a quality cut and saving 264,833 objects.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development362/overview-mobile.svg">
  <img src="../benchmarks/development362/overview.svg" alt="Rastropy compared with Astropy on 2,014,996 DR9 objects. hstack ran 2.99× as fast with 129 columns and 2.05× with 19. The complete FITS job ran 2.19× and 1.22× as fast respectively.">
</picture>

`hstack` aligns rows by position. The [example](../../examples/legacy_photoz.py)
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

[Compare three sizes](../benchmarks/development362/README.md) ·
[Open the interactive chart locally](../benchmarks/development362/compare.html) ·
[Run both versions with uv](../scripts.md#stacking-matched-fits-catalogs)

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
  <source media="(max-width: 640px)" srcset="../benchmarks/development350/large-mobile.svg">
  <img src="../benchmarks/development350/large.svg" alt="105,783 SDSS quasars in catalog order. Building the name index ran 1.61× as fast with Rastropy, selecting rows with Table.loc ran 257.71× as fast and the complete FITS job ran 105.37× as fast.">
</picture>

The **105.37×** result includes FITS input, indexing, selection and
output. Most of the time saved came from `Table.loc`. The median
speedup on each of four hosts was **93.23×, 87.82×, 113.74× and
148.12×**. Just two hosts cleared 100×. With the same input rows
already arranged by redshift, the sort fell back to Astropy and the
full job ran **59.65×** as fast. These are paired speedups, so dividing
the two median times can give a different number.

[Compare both input orders and see all four scopes](../benchmarks/development350/README.md) ·
[Host results](../benchmarks/development350/REPORT.md) ·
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
  <source media="(max-width: 640px)" srcset="../benchmarks/development348/large-mobile.svg">
  <img src="../benchmarks/development348/large.svg" alt="105,783 SDSS rows. Select by name 255.65× and run the corresponding FITS job 96.54× as fast as Astropy. Select by big-endian row ID 544.07× and run the corresponding FITS job 260.40× as fast.">
</picture>

**FITS to FITS** includes reading, indexing, selecting and writing.
Switching from List to direct transfer sped up the full name job by
**1.19×**. Its speedup over Astropy was **96.54×** across 32 paired
rounds on four hosts.

**Byte order matters.** The IDs above are big-endian integers read
from FITS. On a prepared index with native integers, selecting the same
105,783 targets ran **107.17×** as fast as Astropy in a separate
[byte-order study](../benchmarks/development348/ORDER-RESULTS.md).

[All sizes and code](../benchmarks/development348/README.md) ·
[Raw timings and intervals](../benchmarks/development348/REPORT.md) ·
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
  <source media="(max-width: 640px)" srcset="../benchmarks/development347/large-mobile.svg">
  <img src="../benchmarks/development347/large.svg" alt="SDSS DR7, 105,783 rows. Gather known positions 20.24×, select by name 186.48× and read, index, select and write FITS 89.26× as fast as Astropy.">
</picture>

**Select by name** includes the Rust name lookup. **FITS to FITS**
also includes reading, indexing and writing the result. The full job
ran **89.26×** as fast as Astropy across 32 paired rounds on four
hosts. All output files matched Astropy byte for byte.

With five bands per quasar, gathering 528,915 rows took **649.269 ms
with Astropy**, **97.333 ms with Columns** and **37.255 ms with
Rastropy**. That’s **2.61×** as fast as the previous gather.

[Compare all three sizes and see the code](../benchmarks/development347/README.md) ·
[Timings and intervals](../benchmarks/development347/REPORT.md) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development347/compare.html)

## How fast is lookup by catalog name?

This earlier study isolates the name search. It used Astropy for output
on a different set of hosts. The [FITS writer study](fits.md#how-fast-is-writing-a-fits-table)
compares the two output methods on the same machines.

Selecting **105,783 SDSS quasars** by name took **4.183 s with Astropy**
and **21.463 ms with Rastropy**. That’s **183.80×** for the returned
table. Including FITS input, index construction and output gives **75.21×**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development345/large-mobile.svg">
  <img src="../benchmarks/development345/large.svg" alt="SDSS DR7, one measurement per quasar. Look up row numbers 398.70×, return the table 183.80× and run the whole FITS job 75.21× as fast as Astropy.">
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

[Compare three sizes](../benchmarks/development345/README.md) ·
[Check parity](../benchmarks/development345/PROOF.md) ·
[Run the example](../table.md#batch-lookup-by-catalog-name) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development345/compare.html)

<details>
<summary>Earlier study of gathering rows after an ordered search</summary>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development336/large-mobile.svg">
  <img src="../benchmarks/development336/large.svg" alt="SDSS DR7, one measurement per quasar. Gathering rows 10.69×, selecting by name 62.73× and the whole FITS job 39.01× as fast as Astropy.">
</picture>

In this [earlier experiment](../benchmarks/development336/README.md),
**Lookup** used the ordered search alone. **Rastropy** also accelerated
row gathering. The [original search study](../benchmarks/development335/README.md)
shows the cost of searching separately. Use the new chart above for
a direct comparison between the search algorithms on the same hosts.

</details>

## How fast is Table construction from rows?

For 528,915 SDSS band measurements, `Table(rows=rows)` took **3.834 s
with Astropy** and **0.150 s with Rastropy**. The same FITS job,
including reading, sorting the Python rows by redshift and writing a
new table, took **4.727 s** and **1.052 s** respectively.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development334/super-mobile.svg">
  <img src="../benchmarks/development334/super.svg" alt="SDSS DR7, five bands on 105,783 quasars. Astropy Row input 24.73×, complete FITS job 4.50×, tuples 8.19× and dictionaries 14.40×.">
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
[Rust](../../rust/src/table_rows.rs) checks the indices in one pass and
NumPy gathers each column. Astropy builds the table. You can also use
`from rastropy.table import Table` to enable the same path directly.

[Compare three sizes](../benchmarks/development334/README.md) ·
[Try the example with uv](../table.md#constructing-tables-from-rows) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development334/compare.html)

## Find variable stars

## How fast is a variability search?

The [ZTF DR24 benchmark](../benchmarks/development321/README.md)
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
  <source media="(max-width: 640px)" srcset="../benchmarks/development321/ztf-scatter-mobile.svg">
  <img src="../benchmarks/development321/ztf-scatter.svg" alt="Grouped standard deviation with missing ZTF visits. For 5,138 sources 90.44×, for 28,089 sources 140.83×, for 195,600 sources 168.73×.">
</picture>

On 195,600 sources this call took **18.60 s with Astropy and 0.11 s
with Rastropy**. Including Parquet input, filtering, grouping, selection
and ECSV output, the same job took **26.83 s and 1.59 s**.
See [complete job times](../benchmarks/development321/README.md#parquet-to-ecsv)
and [six-hour Kepler bins](../benchmarks/development321/README.md#kepler-69).

### How fast is a peak-to-peak brightness measurement?

On the same survey region, use `grouped.groups.aggregate(np.nanmin)`
for the brightest magnitude and `np.nanmax` for the faintest. The file
job includes both calls. It reads the visits, groups them by source and
writes the 121,390 sources whose magnitudes span at least 0.5 mag.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development329/range-super-mobile.svg">
  <img src="../benchmarks/development329/range-super.svg" alt="Astropy and Rastropy for 15,944,659 ZTF visits. groups.aggregate(np.nanmin) 87.35×, groups.aggregate(np.nanmax) 87.43×, Parquet to ECSV 12.84×.">
</picture>

Across 15,944,659 visits, the complete job took **19.18 s with Astropy**
and **1.48 s with Rastropy**. The paired speedup was **12.84×**.
[Compare three input sizes](../benchmarks/development329/README.md)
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
use [metadata copying](../metadata-copies.md). The local `Table.copy()`
and `QTable.copy()` can batch these copies in Rust. Existing scripts
can keep Astropy imports and opt in with `--scope metadata-copies`.

For batches of integer catalog IDs, add an index with
`catalog.add_index("objectid")` and use `catalog.loc[ids]` or
`catalog.loc_indices[ids]` inside `with rastropy.accelerate_index_lookup():`.
The [indexing guide](../benchmarks/development258/PROOF.md) covers duplicate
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

The [sorter](../benchmarks/development259/PROOF.md) accelerates
explicitly stable numeric sorts and eligible index construction. Indexed
slicing can speed up copying an index to the reordered rows. Each scope
can delegate to Astropy when a call falls outside its supported domain.
If you plan to edit an indexed key after reordering, see the
[copy and reindex example](../benchmarks/development259/CHECKS.md#editing-a-reordered-table).
Astropy 7.2.4 can retain a reference to the earlier table's column.

## Estimate uncertainty without a dense resampling table

For a one-dimensional array of measurements, the
[jackknife implementation](../statistics.md#delete-one-jackknife)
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
matrix. The [SDSS example](../../examples/sdss_jackknife.py) and
[measurements](../benchmarks/development359/README.md) cover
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
  <source media="(max-width: 640px)" srcset="../../assets/sdss-files-mobile.svg">
  <img src="../../assets/sdss-files.svg" alt="SDSS FITS to ECSV. Astropy, prior and current Rastropy. Current vs Astropy. For 7,441 spectra 25.50×, 55,027 spectra 104.50× and 283,225 spectra 58.55×.">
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
  <source media="(max-width: 640px)" srcset="../../assets/sdss-stats-mobile.svg">
  <img src="../../assets/sdss-stats.svg" alt="Astropy, prior and current Rastropy on 7,441 prepared SDSS residuals. Current vs Astropy. Mean 529.55×, median 3172.07×, standard deviation 26.38×.">
</picture>

[Compare both Rust builds](../benchmarks/development359/README.md)
or inspect [paired timings, intervals and memory](../benchmarks/development359/REPORT.md).
All 283,225 leave-one-out variances matched independently materialized
NumPy rows. [Proof and limits](../benchmarks/development359/PROOF.md)
explain what this establishes. The
[earlier study](../benchmarks/development309/README.md) also includes
a streaming NumPy alternative.

### How fast is bootstrap resampling?

On 16 SDSS quasar spectra, `stats.bootstrap` took **171.138 ms in
Astropy and 1.315 ms in Rastropy** for 10,000 standard deviations.
That’s **129.81×** the speed of the original call. Vectorized NumPy
was much closer at **1.11×** the Rastropy time. Batching the draws
accounts for much of the gain.

<picture>
  <source media="(max-width: 640px)" srcset="../../assets/bootstrap-small-mobile.svg">
  <img src="../../assets/bootstrap-small.svg" alt="Astropy bootstrap versus accelerate_bootstrap on 16 spectra. Standard deviation 129.81× and mean 78.29×. The stock median repeat was too noisy to report a speedup.">
</picture>

Each pair uses the same initial random state. The dash means the two
Astropy timings varied beyond the [stability limit](../benchmarks/development319/METHOD.md).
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
with Rastropy**. See the [full comparison](../benchmarks/development319/README.md)
and [supported inputs](../statistics.md#bootstrap-resampling).

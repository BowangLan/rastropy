# How fast is selecting rows by name?

For 105,783 SDSS quasars, selecting a table by name took **2.218 s**
with Astropy, **141.647 ms** with the faster lookup and **34.146 ms**
with both Rastropy scopes. The full FITS job ran **39.01×** as fast
as Astropy and **2.88×** as fast as the same job
with only the name search accelerated.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development336/compare.html) ·
[Times and intervals](REPORT.md) · [Reproduce](METHOD.md) ·
[Scope and parity](PROOF.md) · [Run the example](../../table.md#batch-lookup-by-catalog-name)

## Which calls change?

This example uses the current switches for the algorithms measured
here. The [packed row comparison](../development347/README.md) uses
the new default for slicing.

```python
from astropy.table import Table
import rastropy

table = Table.read("photometry.fits")
table.add_index("name")

# Astropy
positions = table.loc_indices[names]
original = table[positions]

# Rastropy
with rastropy.accelerate_index_lookup(dense_names=False):
    positions = table.loc_indices[names]
with rastropy.accelerate_indexed_slicing(records=False):
    selected = table[positions]
```

Astropy searches a sorted index once for each name, then passes the
position list to each column. Rastropy [batches the searches](../../../rust/src/index_lookup.rs)
and [converts the list](../../../rust/src/index_dense.rs) once. Rust
also computes the new row numbers for a dense selection of distinct
rows. Astropy constructs the result, slices the columns and manages
metadata. This keeps the original list available to the caller.

## How to read the charts

* **Astropy** runs the original code. **Lookup** accelerates just
  `table.loc_indices[names]`. **Rastropy** also accelerates
  `table[positions]`. We measured all three on the same build.
* **Gather rows** starts with the list of positions. **Select by name**
  includes finding those positions. **FITS to FITS** also includes
  reading the table, building the index and writing the result.
* Shorter bars mean less elapsed time within a row. Each speedup
  compares Rastropy with Astropy. It uses the median of 40 paired
  ratios across four hosts, which can differ from the ratio of the
  two median times displayed.

### First 10,000 names in the g band

<picture>
  <source media="(max-width: 640px)" srcset="medium-mobile.svg">
  <img src="medium.svg" alt="10,000 rows. Gathering rows 8.76×, selecting by name 77.89× and the full FITS job 20.82× as fast as Astropy.">
</picture>

### All 105,783 names in the g band

<picture>
  <source media="(max-width: 640px)" srcset="large-mobile.svg">
  <img src="large.svg" alt="105,783 rows. Gathering rows 10.69×, selecting by name 62.73× and the full FITS job 39.01× as fast as Astropy.">
</picture>

### The same names in five bands

<picture>
  <source media="(max-width: 640px)" srcset="super-mobile.svg">
  <img src="super.svg" alt="528,915 rows. Gathering rows 6.74×, selecting by name 15.67× and the full FITS job 9.99× as fast as Astropy.">
</picture>

With five measurements per quasar, the lookup-only configuration spent
**649.428 ms** gathering rows. The slicing scope cut that to **99.754 ms**.
The full job ran **2.95×** as fast as the same job
with only the name search accelerated. The
[earlier study](../development335/README.md) explains why we measured
this step separately.

## What if I already pass a NumPy array?

The **Manual array** option in the interactive chart compares the new
list handling with an explicit conversion inside the older slicing scope.

```python
import numpy as np

with rastropy.accelerate_indexed_slicing(lists=False):
    selected = table[np.asarray(positions, dtype=np.intp)]
```

Both configurations use the same native index updates. The manual
comparison includes the cost of conversion. Direct list handling
improved the gathering step at all sizes. The full job showed **no
clear gain** over manual conversion at any size under the [specified
decision rule](METHOD.md#analysis).

## What we verified

All 660 visits, including 60 warmups, agreed with the earlier reference
at each size on positions, table and index observations and FITS bytes.
The stock repeat checks passed. The [report](REPORT.md) includes every
host, both elapsed and CPU time, and intervals conditional on these hosts.

This study uses a constructed selection on the real
[SDSS DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php).
The inputs return every row once, with warm local files. Other selection
densities and storage systems may behave differently. These timings add
no votes to the [ten-project comparison](../../workflow-mix.md).

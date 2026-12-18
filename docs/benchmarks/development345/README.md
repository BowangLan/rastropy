# Looking up SDSS quasars by name

For **105,783 quasars** from [SDSS DR7](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php),
`table.loc_indices[names]` took **4.012 s with Astropy** and **9.908 ms
with Rastropy**. Returning an indexed table took **4.183 s** and
**21.463 ms** respectively. The full FITS job took **4.217 s** and
**54.592 ms**.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development345/compare.html) ·
[All timings](REPORT.md) · [Method](METHOD.md) · [Parity and gaps](PROOF.md) ·
[Offline example](../../table.md#batch-lookup-by-catalog-name)

## What changes in my code?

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

# Same calls with Rastropy
with rastropy.accelerate_index_lookup():
    positions = table.loc_indices[names]
with rastropy.accelerate_indexed_slicing(records=False):
    selected = table[positions]
```

**Astropy** [searches the index for each target](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/index.py#L1155-L1207).
**Ordered** uses the earlier Rust binary search. Use
`accelerate_index_lookup(dense_names=False)` to select it.
**Rastropy** [groups matching names](../../../rust/src/index_lookup.rs#L267)
once per call. It checks the entire name on each hit. Both Rust versions
convert the row numbers once for all columns and update the copied index
for these dense selections. Astropy constructs and writes the result.

## How much time does each job take?

Each row includes the preceding work. **Look up names** returns row
numbers from a prepared index. **Select by name** also gathers rows.
**FITS to FITS** includes reading the catalog, building the index and
writing the selected table.

Shorter bars mean less time. Each row has its own scale. A dot marks
the end of a bar under two pixels. Speedups compare Rastropy with Astropy
using the median of 32 paired ratios on four hosts. Dividing the displayed
median times can give a different number.

### 10,000 names in the g band

<picture>
  <source media="(max-width: 640px)" srcset="medium-mobile.svg">
  <img src="medium.svg" alt="10,000 rows. Look up names 409.91×, select by name 160.19× and run the full FITS job 27.92× as fast as Astropy.">
</picture>

### All 105,783 names in the g band

<picture>
  <source media="(max-width: 640px)" srcset="large-mobile.svg">
  <img src="large.svg" alt="105,783 rows. Look up names 398.70×, select by name 183.80× and run the full FITS job 75.21× as fast as Astropy.">
</picture>

Against the **Ordered** Rust implementation on the same machines,
the new search ran **3.26×** as fast. That translated to **2.01×**
for table selection and **1.41×** for the full job. Switch the
interactive comparison to **Ordered** to see those differences.

### The same names in five bands

<picture>
  <source media="(max-width: 640px)" srcset="super-mobile.svg">
  <img src="super.svg" alt="528,915 rows. Look up names 143.42×, select by name 35.69× and run the full FITS job 16.45× as fast as Astropy.">
</picture>

With five rows per target, gathering the rows took **112.133 ms**
and looking up the names took **26.340 ms**. Faster search now affects
a smaller share of the job. The [earlier slicing study](../development336/README.md)
measured row gathering separately.

## How representative are these results?

The three samples overlap. Every request finds a match and all names
are requested in redshift order. This stresses dense batch lookup.
All four hosts exceeded 100× on prepared lookup at every size. For
the 105,783-row FITS job, [individual host medians](REPORT.md#results-on-individual-hosts)
ranged from 47.26× to 79.28×. No full FITS job reached 100×.

These are additional comparisons on one catalog. They do not change
the [ten-project score](../../../README.md#how-fast-are-the-ten-projects)
or measure how often astronomers perform this task.

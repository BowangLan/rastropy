# Importing a FITS catalog with Astropy and Rastropy

On **1,440,615 SDSS rows**, loading all 97 fields into an independent
Astropy Table took **4.489 s with Astropy** and **1.209 s with Rastropy**.
The median paired speedup was **3.72×** with a 95% interval of 3.69–3.78×.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="DR16 superset. FITS to Table 3.72× and Table(rows) 3.77×. Keeping FITS columns after closing the file 2.18× and hdus.close() alone 2.19×.">
</picture>

Compare the two bars within a row. Each method runs inside the file
operation directly above it. The two file operations produce different
types of objects. Pick the one your code uses.

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development367/compare.html)
· [Medians and intervals](REPORT.md) · [Reproduce](METHOD.md) · [Proof and limits](PROOF.md)

Open the downloaded HTML in a browser. Choose a catalog and turn on
**Copies only** to measure the contribution of text conversion. Open a
row to see the code, interval and repeat checks. All data is included.

## I want an Astropy Table

`path` points to a local SDSS FITS catalog. Use a fresh input each time
because Astropy may cache decoded fields on the record.

```python
from astropy.io import fits
from astropy.table import Table
import rastropy as rt

# Original Astropy
original = Table(fits.getdata(path, 1, memmap=True))

# Rastropy
with rt.accelerate_table_records(), rt.accelerate_fits_text():
    fast = Table(fits.getdata(path, 1, memmap=True))
```

Astropy normally copies each field from the structured array.
[Rastropy](../../../src/rastropy/table/_records.py) arranges the fields by
offset and [Rust copies several at once](../../../rust/src/hstack.rs)
while their input rows are close together in memory. The second scope
[decodes eligible text](../../../rust/src/fits_text.rs). Astropy still
builds the actual Table and owns the resulting columns.

The code above keeps both outputs in memory. Our timings release each
result before measuring the next worker. Budget several gigabytes for
the largest catalog. If FITS metadata, masks or units matter, see the
separate [`Table.read` comparison](../development349/README.md).

<picture>
  <source media="(max-width: 640px)" srcset="catalog-mobile.svg">
  <img src="catalog.svg" alt="Full Table imports on four SDSS inputs with Astropy, Rust copies only and Rastropy with text decoding. Paired speedups 1.65×, 3.69×, 3.27× and 3.72×.">
</picture>

For the DR16 superset, the copy scope alone took **3.850 s**. Adding
Rust decoding for seven text fields took that down to **1.209 s**.
Relative to copying alone that is **3.18×**. The smallest input shows
no clear gain for copying alone. The [constructor chart](table.svg)
isolates just `Table(rows)` after loading the record.

## I keep FITS column definitions after closing the file

```python
from astropy.io import fits
import rastropy as rt


def keep_columns(path):
    hdus = fits.open(path, memmap=True)
    try:
        hdu = hdus[1]
        hdu.data  # Load the record without retaining a separate reference.
        columns = hdu.columns
    finally:
        hdus.close()
    return columns


original = keep_columns(path)
with rt.accelerate_fits_close():
    fast = keep_columns(path)
```

Closing releases the mapped record. The column definitions in this
example outlive the file. Astropy normally copies the underlying fields
one by one. The [Rastropy scope](../../../src/rastropy/_fits_detach.py)
uses the same block copy as the Table constructor. This path preserves
raw ASCII storage. It does not create a Table or decode the strings.

<picture>
  <source media="(max-width: 640px)" srcset="retained-mobile.svg">
  <img src="retained.svg" alt="FITS column imports. DR12 prefix 1.13×, DR12 superset 2.34×, DR16 main speedup withheld, DR16 superset 2.18×.">
</picture>

On the largest input, opening, retaining fields and closing took
**1.764 s with Astropy** and **0.813 s with Rastropy**. See
[the close method alone](close.svg) and [all 183-field results](large-fields.svg).

## How reliable are the differences?

The [hosted run](https://github.com/BowangLan/rastropy/actions/runs/50603621224)
used one logical CPU and page-warmed files from the SDSS DR12 and DR16
quasar catalogs. Each of 336 timed visits and 16 warm-ups matched the
independent [field digests](reference.jsonl). The checks include
writability, retained identities, row edits, mapping release and warnings.

The original repeat interval must stay inside 0.95–1.05. Both native
workers use the same close path, so those rows also require a stable
native repeat. **Three speedups are withheld.** The DR12 superset close
interval reached 1.050016. The DR16 main file-to-columns and close
intervals dipped below 0.95. The raw elapsed times remain visible.
Medians of paired ratios can differ from ratios of displayed medians.

These measurements cover catalog imports with no network access,
cold-cache guarantee, downstream analysis or output file. They add no
votes to the [ten-project results](../../workflow-timings.md).

## Check the published figures

Use the [measured revision](https://github.com/BowangLan/rastropy/commit/861d69a89ccabfc5b131ae6164439a799e32fa96)
in the local Git history for `--git`, or omit that option in a shallow
checkout. Run these commands at the repository root with the uv project
installed and Node.js available.

```bash
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development367
uv run --locked --no-sync python "$study/verify.py" --git
uv run --locked --no-sync python "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python "$study/charts.py" --check
node "$study/check_chart.mjs"
```

The verifier checks the schedule, clocks, inputs, outputs and binary
identities. It rejects 43 deliberate corruptions per file. The chart
test reconstructs bar lengths, times, speedups, repeat labels and saved
fractions from the paired worker records.

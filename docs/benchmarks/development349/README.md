# From an SDSS FITS catalog to a new FITS file

On the five-band catalog, reading, indexing, selecting by name and
writing 528,915 rows took **3.087 seconds with Astropy** and
**124.446 milliseconds with Rastropy**. The median of the paired
speedups was **26.53×**. Selecting on an existing index alone was
**73.20×**. All files matched the reference bytes.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development349/compare.html) ·
[Measurements and intervals](REPORT.md) · [Method](METHOD.md) · [Parity and limits](PROOF.md)

## What changes in the code?

Keep the Astropy Table import. For a catalog with a `name` column and
a list or array of quasar names, these calls generate two new files.
Use paths that do not already exist.

```python
from astropy.table import Table
import rastropy as rt

# Astropy
catalog = Table.read("photometry.fits")
catalog.add_index("name")
selected = catalog.loc[names]
selected.write("stock.fits")

# Rastropy
with rt.accelerate_fits_tables():
    catalog = Table.read("photometry.fits")
catalog.add_index("name")
with rt.accelerate_index_lookup(), rt.accelerate_indexed_slicing():
    selected = catalog.loc[names]
with rt.accelerate_fits_tables():
    selected.write("fast.fits")
```

The **Astropy** bars use the original implementation. **Prior** uses
Rust for lookup, slicing and FITS packing. **Rastropy** adds a Rust
check for empty masks during input and avoids duplicate field copies
at the end of output. The index builder is unchanged in all three.

Compare bars within a row. The right column compares Rastropy with
Astropy. The times are medians and each speedup is the median of 32
paired ratios over four hosts. A ratio of the displayed times can
differ from the paired speedup. Each stage includes its scope overhead.

## Full job

<picture>
  <source media="(max-width: 640px)" srcset="job-mobile.svg">
  <img src="job.svg" alt="Full SDSS jobs ran 27.65×, 87.33× and 26.53× as fast as Astropy at 10,000, 105,783 and 528,915 rows. Reading and rewriting repeated records ran 2.27× as fast.">
</picture>

The first three cases use [SDSS DR7](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php)
photometry and request every quasar in redshift order. The last case
reads and rewrites eight copies of the five-band data without indexing
or selecting. It exercises 4,231,320 rows in a 317,355,840-byte file.
It adds no new objects.

The full five-band job reached **1.054×** over Prior, with a 95%
interval of **1.031–1.066×**. The repeated file reached **1.163×**
over Prior. The two smaller jobs fell short of the 5% gain threshold.

For 105,783 rows, building the same name index after the new read
took **2.716 ms**, up from **2.341 ms** with Prior. The paired ratio
was 0.904× [0.871, 0.922]. The experiment does not isolate the cause.
The complete job was 1.031× as fast as Prior on the same hosts.
Use these paired results for the effect of the I/O change. The
[earlier direct lookup comparison](../development348/README.md)
ran on a different set of hosts and isolated a different change.

## Reading the file

<picture>
  <source media="(max-width: 640px)" srcset="read-mobile.svg">
  <img src="read.svg" alt="Table.read ran 0.96×, 1.10×, 1.16× and 1.45× as fast as Astropy in increasing row order.">
</picture>

Astropy normally tests for missing values separately in each field.
[Rust](../../../rust/src/fits_valid.rs) reads the packed bytes in
tiles. For qualifying tables it can establish that all those masks
would be empty. A NaN, ambiguous string or unsupported layout keeps
Astropy's original masking. The smallest read took slightly longer
with the scope and failed the 5% test for a regression.

## Writing the result

<picture>
  <source media="(max-width: 640px)" srcset="write-mobile.svg">
  <img src="write.svg" alt="Table.write ran 1.59×, 2.74×, 2.36× and 2.42× as fast as Astropy in increasing row order.">
</picture>

The [writer](../../../src/rastropy/_fits_pack.py) packs scalar fields in
FITS byte order and leaves file handling to Astropy. The updated
writer lets the parent record preserve any surviving columns. This
avoids copying each field as the temporary view is released. On the
largest input, the median write time fell from 684.311 ms with Prior
to 619.697 ms.

## SDSS DR12Q and ZTF DR24

<picture>
  <source media="(max-width: 640px)" srcset="survey-mobile.svg">
  <img src="survey.svg" alt="Three Table.read comparisons have no reliable ratio because their stock repeats were unstable.">
</picture>

The [separate read study](SURVEY-RESULTS.md) compared every field
against its source bytes, including the original 23-column SDSS
superset. All 171 visits agreed with the reference, including 21
warnings on each full SDSS read. The stock repeat intervals exceeded
the 5% tolerance at every size, so the speedups are withheld.
[Inputs and reproduction](SURVEY.md)

## Reproduce the results

The [four measurement jobs](https://github.com/BowangLan/rastropy/actions/runs/50378364211)
ran at [901385d](https://github.com/BowangLan/rastropy/tree/901385d2516a529ca06146e35954ee4cfa1e6ae3).
The local survey reads used [1e3522d](https://github.com/BowangLan/rastropy/tree/1e3522d1f19d6751f18a0b47957a545029e7e29b).
Both use explicit scopes on the original Astropy class. The later
automatic route through `rastropy.table.Table` has separate parity tests.

From the repository root, verify the archived data and charts with
uv and a Rust toolchain. Omit `--git` in a shallow checkout. For the
independent survey byte checks, also pass `--inputs` with the
[prepared input directory](SURVEY.md) to survey_report.py.

```bash
uv sync --locked --extra benchmark-data --python 3.12.16 --no-install-project
uv run --locked --no-sync maturin develop --locked --release --skip-install
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development349
uv run --locked --no-sync python -B "$study/report.py" --git | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/survey_report.py" --git | cmp - "$study/SURVEY-RESULTS.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -m pytest -q tests/test_fits_valid.py tests/test_fits_pack.py tests/test_fits_io_charts.py
```

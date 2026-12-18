# Selecting rows from an SDSS FITS table

For 105,783 quasars in [SDSS DR7](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php),
gathering the rows with `table[positions]` took **117.330 ms in Astropy**
and **5.646 ms in Rastropy**. Including the name search brings the
times to 2.540 s and 13.103 ms. Including the entire FITS job brings
them to 2.563 s and 27.841 ms.

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development347/compare.html) ·
[Raw times and intervals](REPORT.md) · [Protocol](METHOD.md) · [Parity and limits](PROOF.md)

## What changes in Python?

Both examples use a FITS binary table with a name column and the same
list of requested quasar names. Use different output paths so both
files remain available for comparison.

```python
from astropy.table import Table
import rastropy as rt

# Astropy
table = Table.read("photometry.fits")
table.add_index("name")
positions = table.loc_indices[names]
original = table[positions]
original.write("original.fits")

# The same Astropy calls with Rastropy
table = Table.read("photometry.fits")
table.add_index("name")
with rt.accelerate_index_lookup():
    positions = table.loc_indices[names]
with rt.accelerate_indexed_slicing():
    selected = table[positions]
with rt.accelerate_fits_tables():
    selected.write("selected.fits")
```

**Astropy** [slices each column separately](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/table.py#L1525-L1568).
**Columns** is the previous Rastropy path. Rust looks up names, converts
the list once, updates the copied index and packs the FITS output.
Astropy gathers the data one column at a time. Use
`rt.accelerate_indexed_slicing(records=False)` to select this baseline.

**Rastropy** also [collects whole records in Rust](../../../rust/src/record_gather.rs).
The eight fields of one quasar measurement occupy 75 adjacent bytes.
Rust reads each requested row into a small buffer, then separates the
fields. Astropy assembles the table and manages the index. Both
accelerated settings use the same release build on the same hosts.

## How do the three measurements differ?

- **Gather rows** starts with row numbers. It includes index updates.
- **Select by name** starts with a prepared index. It includes lookup and gathering.
- **FITS to FITS** starts with a local file. It includes reading, building
  the index, selecting by name and writing the result.

Shorter bars indicate less time. Each row has its own scale. Speedups
compare Rastropy with Astropy across 32 paired rounds on four hosts.
They are medians of the individual ratios. Dividing the displayed
median times can give a different number. Switch the interactive chart
to **Columns** to isolate the effect of reading whole records.

### 10,000 quasars in the g band

<picture>
  <source media="(max-width: 640px)" srcset="medium-mobile.svg">
  <img src="medium.svg" alt="10,000 rows. Gather rows 10.18×, select by name 141.35× and run the full FITS job 29.52× as fast as Astropy.">
</picture>

Collecting whole rows made gathering 1.14× as fast as Columns. The
incremental gain on the full job was 1.02×, below the 5% threshold.

### 105,783 quasars in the g band

<picture>
  <source media="(max-width: 640px)" srcset="large-mobile.svg">
  <img src="large.svg" alt="105,783 rows. Gather rows 20.24×, select by name 186.48× and run the full FITS job 89.26× as fast as Astropy.">
</picture>

Relative to Columns, gathering ran 1.57× as fast, selection ran 1.25×
as fast and the full FITS job ran 1.11× as fast.

### 105,783 quasars in five bands

<picture>
  <source media="(max-width: 640px)" srcset="super-mobile.svg">
  <img src="super.svg" alt="528,915 rows. Gather rows 17.74×, select by name 52.45× and run the full FITS job 24.21× as fast as Astropy.">
</picture>

Here each request returns five consecutive records. The largest
incremental effect was on gathering, from 97.333 ms with Columns to
37.255 ms with Rastropy. The paired speedups over Columns were 2.61×
for gathering, 2.01× for selection and 1.45× for the full job.

## What can these results establish?

For this dense lookup, the 95% interval for the full 105,783-row job
was 87.07–91.01× versus Astropy. The other two full jobs also stayed
below 100×. These catalogs overlap and every name matches. They do
not estimate the frequency of this use case. Use the within-study
comparisons because the [earlier lookup](../development345/README.md)
and [writer](../development346/README.md) studies ran on different hosts.

## Reproduce from a checkout

Use the [workflow](../../../.github/workflows/sdss-record-gather.yml) at the
[measured commit](https://github.com/BowangLan/rastropy/tree/9e308a7270daaaf2482043f5ef4fb1de6d9f91e8)
to rerun the timings. From the current checkout, use a full history for
`--git` or omit it to verify the saved data without the source history.

```sh
uv sync --locked --extra benchmark-data --python 3.12.16 --no-install-project
uv run --locked --no-sync maturin develop --locked --release --skip-install
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development347
uv run --locked --no-sync python -B "$study/report.py" --git | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -m pytest -q tests/test_index_relabel.py tests/test_record_gather_charts.py
tmp=$(mktemp -d)
for mode in stock rust
do
    uv run --locked --no-sync python -B "$study/upstream.py" "$mode" "$tmp/$mode.json"
done
cmp "$tmp/stock.json" "$tmp/rust.json"
```

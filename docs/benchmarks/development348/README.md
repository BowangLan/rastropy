# Selecting SDSS quasars with Table.loc

For 105,783 quasars from [SDSS DR7](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php),
`table.loc[names]` took **2.484 s with Astropy** and **9.805 ms with
Rastropy**. Reading the file, building the index, selecting the rows
and writing the result took **2.512 s** and **26.414 ms** respectively.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development348/compare.html) ·
[Timings and intervals](REPORT.md) · [Method](METHOD.md) · [Parity and limits](PROOF.md)

## What changes in my code?

Use the same indexed Astropy Table and the same batch of targets.
For an existing name index, these are the two timed selection calls.

```python
import rastropy as rt

original = table.loc[names]

with rt.accelerate_index_lookup(), rt.accelerate_indexed_slicing():
    selected = table.loc[names]
```

For integer keys, build the index on `row_id` and use `table.loc[ids]`.
The integer keys here are source row numbers in the original quasar
catalog. The redshift order and returned photometry are identical to
those of the name query. Both methods keep all five bands together
when several rows match one key.

**Astropy** finds the positions for each target and selects with a
list of row numbers. **List** uses Rust for search, gathering, index
updates and FITS output. It still builds a list of NumPy integer
scalars and converts it back into an array. Use
`rt.accelerate_index_lookup(direct=False)` to select this baseline.

**Rastropy** passes the private [Rust row vector](../../../rust/src/index_lookup.rs)
straight to [table slicing](../../../src/rastropy/_index_scope.py).
`table.loc_indices[names]` still returns a list for this input.
Use that method if you need the row numbers for other calculations.

## How to read the measurements

Each size has two pairs of rows. For each key type, **Table.loc** starts
with the index prepared. **FITS to FITS** reads the catalog, builds the
index, selects the rows, then writes them inside `rt.accelerate_fits_tables()`.
All relevant scope costs are timed. The output must match the archived
Astropy file byte for byte.

Each row has its own time scale. Shorter bars are faster. The right
column compares Rastropy to Astropy. The speedup is the median of 32
paired ratios from four hosts. It can differ from the ratio of the
displayed median times. Select **List** in the offline comparison to
isolate the effect of removing the intermediate list on the same build.


### 10,000 quasars in the g band

<picture>
  <source media="(max-width: 640px)" srcset="medium-mobile.svg">
  <img src="medium.svg" alt="10,000 rows. By name, selection 171.59× and whole job 30.04×. By FITS row ID, selection 108.71× and whole job 23.63× as fast as Astropy.">
</picture>

Direct transfer sped up selection by name by 1.23× over List. Its
incremental effect on both complete jobs was below the 5% threshold.

### All 105,783 quasars in the g band

<picture>
  <source media="(max-width: 640px)" srcset="large-mobile.svg">
  <img src="large.svg" alt="105,783 rows. By name, selection 255.65× and whole job 96.54×. By FITS row ID, selection 544.07× and whole job 260.40× as fast as Astropy.">
</picture>

Relative to List, selecting by name ran 1.44× as fast and the complete
job ran 1.19× as fast. The 95% interval for the full name job versus
Astropy was 92.62–102.53×. It did not clear the 100× threshold.

### Five bands for each quasar

<picture>
  <source media="(max-width: 640px)" srcset="super-mobile.svg">
  <img src="super.svg" alt="528,915 rows. By name, selection 81.61× and whole job 28.38×. By FITS row ID, selection 737.84× and whole job 259.79× as fast as Astropy.">
</picture>

With 528,915 returned rows, the largest benefit of direct transfer
was for selection by name. The median time fell from 65.153 ms with
List to 38.281 ms with direct transfer. The median paired gain was
1.69× for selection and 1.23× for the whole job.

The full integer jobs for 105,783 and 528,915 rows cleared 100×.
The integer column in these files uses FITS byte order, which makes a
large difference to the baseline. The cases share data and request
every target. They count as variations of one catalog task and give no
estimate of the fraction of astronomers' workflows.

## How much does FITS byte order matter?

FITS stores these row IDs as big-endian integers. The benchmark hosts
use little-endian integers. **Use the native measurements below for a
prepared in-memory index with native row IDs.** Both stock Astropy
and Rastropy see the same representation in each comparison.

<picture>
  <source media="(max-width: 640px)" srcset="native-mobile.svg">
  <img src="native.svg" alt="Native integer selection on an existing index ran 77.82× as fast for 10,000 rows, 107.17× for 105,783 rows and 44.02× for 528,915 rows.">
</picture>

The same [control study](ORDER.md) also selected 2,048 targets from
each table. Only the byte order of the integer field changed within
each pair. The following ratios compare the time for FITS integers
with the time for native integers on the same host. A ratio above one
means that FITS order took longer.

| Catalog rows | Rows returned | Astropy | Rastropy |
|---:|---:|---:|---:|
| 10,000 | 2,048 | 1.27× | 1.00× |
| 105,783 | 2,048 | 4.00× | 1.05× |
| 528,915 | 10,240 | 13.29× | 1.10× |

Astropy's sorted index [searches for both endpoints](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/sorted_array.py#L151-L165)
of each match. The Rust route [converts integers to native order](../../../src/rastropy/table/_lookup.py)
once per batch. The matched experiment measures the effect of byte
order on selection. It does not isolate the time spent in any one
NumPy conversion.

The controls use four separate hosts and exclude data preparation,
indexing and file I/O. The [control report](ORDER-RESULTS.md) includes
all times, repeat checks and intervals. No ratio combines measurements
from the two studies.

## Try it with uv

The offline example uses a small generated FITS file and ordinary Astropy
imports. Both runs write the same selected rows. The audit should include
`table.index_lookup.rows` with reason `array` on the supported runtime.

```sh
uv sync --locked --extra benchmark-data --python 3.12.16 --no-install-project
uv run --locked --no-sync maturin develop --locked --release --skip-install
export PYTHONPATH="$PWD/src:$PWD"
tmp=$(mktemp -d)
uv run --locked --no-sync python examples/catalog_names.py "$tmp/stock.fits" --direct
uv run --locked --no-sync python -m rastropy --scope index-lookup --scope indexed-slicing \
    --audit examples/catalog_names.py "$tmp/fast.fits" --direct
cmp "$tmp/stock.fits" "$tmp/fast.fits"
```

Use the [measurement workflow](../../../.github/workflows/sdss-direct-loc.yml)
at the [measured revision](https://github.com/BowangLan/rastropy/tree/06a41f6214f255591b4ea085e6887c5f6ea9a969)
to repeat the SDSS timings. Verify the archive in a current checkout
with full history, or omit `--git` for a shallow checkout.

```sh
study=docs/benchmarks/development348
uv run --locked --no-sync python -B "$study/report.py" --git | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -m pytest -q tests/test_index_relabel.py tests/test_direct_loc_charts.py
for mode in stock rust
do
    uv run --locked --no-sync python -B "$study/upstream.py" "$mode" "$tmp/$mode.json"
done
cmp "$tmp/stock.json" "$tmp/rust.json"
```

To regenerate the integer oracle, pass the path to the hash-checked
SDSS DR7 `dr7qso.dat.gz` from the workflow.

```sh
uv run --locked --no-sync python -B "$study/oracle.py" "$archive" | cmp - "$study/oracle.json"
```

## Rebuild the control report

Use the same locked uv environment and `PYTHONPATH` as for the main
study. The measurement workflow used
[revision 6019f85](https://github.com/BowangLan/rastropy/tree/6019f858302ca9219265bd7e6877069dc6c03c25).
Run the following commands at the repository root with `archive` set
to the original SDSS DR7 gzip file. Omit `--git` if the historical
commits are unavailable.

```sh
study=docs/benchmarks/development348
uv run --locked --no-sync python -B "$study/order_report.py" --rebuild "$archive" | cmp - "$study/order-reference.json"
uv run --locked --no-sync python -B "$study/order_report.py" --git | cmp - "$study/ORDER-RESULTS.md"
```

The [control driver](control.py) hashes every prepared column at the
requested positions and checks the returned values and sorted index on
every visit. The [verification script](order_report.py) compares
these fixture hashes across hosts, checks the full-query ID and label
hashes against the independent source permutation, and verifies the
paired query, key representation, unmodified fields, dispatch and clocks.
The [results](ORDER-RESULTS.md) retain both clocks. Open the raw
job records for [host 0](order0.json), [host 1](order1.json),
[host 2](order2.json) and [host 3](order3.json).

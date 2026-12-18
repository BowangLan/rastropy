# How fast is Table construction from rows?

[Switch catalog sizes offline](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development334/compare.html) ·
[Four-host measurements](RESULTS.md) · [Original results](REPORT.md) ·
[What was checked](PROOF.md) · [Small example with uv](../../table.md#constructing-tables-from-rows)

Astropy accepts [records and lists of rows](https://docs.astropy.org/en/stable/table/construct_table.html#list-of-rows).
On the [SDSS DR7 quasar catalog](https://classic.sdss.org/dr7/products/value_added/qsocat_dr7.php),
the same call ran **24.73× as fast** for 528,915 prepared Astropy Row
objects. The job that reads FITS, sorts the rows by redshift, constructs
the result and writes a new FITS file ran **4.50× as fast**.

```python
from astropy.table import Table
import rastropy

original = Table(rows=rows)
with rastropy.accelerate_table_rows():
    accelerated = Table(rows=rows)
```

With a list of rows from one numeric table, stock Astropy reads scalar
values to discover the keys and assemble columns. Rastropy checks row
indices in Rust and gathers each column with NumPy. With Python tuples
or dictionaries, Rust separates fields into columns. Astropy handles
the resulting table, metadata and column names in all three cases.

## All five bands

The catalog contains **105,783 quasars**. The five measurements per
object give 528,915 rows. Blue shows stock Astropy and red shows the
same program with the scope enabled. Shorter bars are faster. Compare
within a row. The first call is included in the second row. The last
two use the same values prepared in different Python containers.

<picture>
  <source media="(max-width: 640px)" srcset="super-mobile.svg">
  <img src="super.svg" alt="528,915 rows. Astropy Row input 24.73×, whole FITS job 4.50×, tuples 8.19×, dictionaries 14.40×.">
</picture>

## One g-band measurement per quasar

<picture>
  <source media="(max-width: 640px)" srcset="large-mobile.svg">
  <img src="large.svg" alt="105,783 rows. Astropy Row input 28.01×, whole FITS job 5.83×, tuples 7.36×, dictionaries 13.98×.">
</picture>

## First 10,000 objects in the g band

<picture>
  <source media="(max-width: 640px)" srcset="medium-mobile.svg">
  <img src="medium.svg" alt="10,000 rows. Astropy Row input 35.46×, whole FITS job 4.32×, tuples 5.25×, dictionaries 10.25×.">
</picture>

## How reliable are the numbers?

Eight of twelve elapsed-time comparisons in the [initial experiment](REPORT.md)
had unstable stock repeats. We kept those results and specified a
[second experiment](CONFIRM.md) for every input and operation before
timing it. The charts use that second experiment alone. Each of four
hosts ran all three sizes. All twelve stock-repeat intervals fell
within the required 0.95 to 1.05 range. Bars show median elapsed time.
Speedups use the median of 48 paired ratios. Dividing the two bar labels
can yield a different number.

All 468 confirmation visits matched the corresponding first experiment
on the recorded outputs, including complete FITS bytes. This is evidence
for this version and these inputs. The intervals describe repeated
measurements on these four hosts. They cannot establish performance
on every system or the share of all astronomers' work. If you already
have a table and just need a different order, consider sorting it directly.
This study starts with a Python row workflow and does not compare
alternative sorting algorithms.

## Reproduce or check the results

The [first protocol](METHOD.md) and [confirmation protocol](CONFIRM.md)
include commands to run new measurements. To check the saved evidence
from a clone with Git history through the [confirmation revision](https://github.com/BowangLan/rastropy/tree/6aba050ee99bc4d296a64eb2ab02f04254404d1e),
run the following from the repository root.

```sh
uv sync --locked --python 3.12.16 --extra benchmark-data --no-install-project
uv run --locked --no-sync maturin develop --locked --release --skip-install
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development334
uv run --locked --no-sync python -B "$study/report.py" --git | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/confirmation.py" --git | cmp - "$study/RESULTS.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --locked --no-sync python -B -m scripts.compare_benchmarks --check
uv run --locked --no-sync python -B -m pytest -q tests/test_table_rows.py tests/test_benchmark_charts.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

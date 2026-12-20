# Does checking for missing values in Rust help?

For the **2,014,996-row Legacy Surveys sweep**, `Table.read(path)`
took **1.385 s with Astropy** and **696 ms with Rastropy**. Both
kept 47,688 NaNs in five columns masked. Including all the blank
entries, the returned table had 1,978,620 masked elements in seven
columns. A full job that read the table, counted sky positions and
wrote the resulting FITS image went from **1.485 s to 795 ms**.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development377/compare.html)
and open it locally to choose a baseline, show percent time saved
or compare the original and accelerated code. [All times and intervals](REPORT.md) ·
[Measurements](METHOD.md) · [Supported inputs and proof limits](PROOF.md)

## Reading the same file

Use an ordinary, local FITS file. For example, set `path` to the
Legacy Surveys [DR9 sweep](https://www.legacysurvey.org/dr9/catalogs/)
listed in the [input manifest](tasks.py). This snippet releases
the first table before allocating the next one.

```python
from astropy.table import Table
import rastropy as rt

original = Table.read(path)
names = original.colnames
size = len(original)
del original

with rt.accelerate_fits_tables(masks=True):
    fast = Table.read(path)

assert (fast.colnames, len(fast)) == (names, size)
```

The example is a quick check. The [benchmark](outcome.py) checks
the full columns, including values hidden under masks.

<picture>
  <source media="(max-width: 640px)" srcset="read-mobile.svg">
  <img src="read.svg" alt="Table.read speedups with masks=True. Fermi 1.14×, Legacy 1.99×, DR16 superset 1.23×, DR16Q 1.43×, DR12 superset 1.39×. The three smaller cases were inconclusive.">
</picture>

**Compare blue and red within each row.** Each pair has its own time
scale. Speedups use the median of paired ratios. The five larger
catalogs showed gains from **1.14× to 1.99×**. The three smaller
tables took slightly longer with the option. All three differences
fell inside the study’s 5% margin. No case reached 100×.

A higher row count alone doesn’t predict the speedup. Reading the
Fermi file includes expanding bit flags. Reading the wider Legacy
table includes checking 88 floating-point columns and handling
missing values. The Rust scan changes only part of those costs.

## What changes in the implementation?

| Run | Numeric checks | What still goes through Astropy |
|---|---|---|
| [Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/connect.py#L178-L342) | Tests floating-point fields separately with NumPy | All table loading and masking |
| [Rastropy default](../../../src/rastropy/_fits_valid.py) · `accelerate_fits_tables()` | [Rust checks completeness](../../../rust/src/fits_valid.rs) on eligible layouts, including the two DR12 inputs here | If a field needs a mask, Astropy checks the table |
| [Rastropy with `masks=True`](../../../src/rastropy/_fits_masks.py) | [Rust scans rows](../../../rust/src/fits_masks.rs) and supplies masks for eligible floating-point fields, including fields with NaNs | Text and integer masks, bit columns, unit handling, warnings and table construction |

All three runs use Astropy’s default missing-value policy. The option
changes how to find missing numbers. Setting `mask_invalid=False` or
`memmap=True` can change the result. Keep those at their defaults for
this comparison. The small DESI fiber table falls below 4,096 rows
and uses the original checks with either scope.

<picture>
  <source media="(max-width: 640px)" srcset="change-mobile.svg">
  <img src="change.svg" alt="Table.read with the default Rastropy scope compared to masks=True. On DR12 the full table gains 1.06× over the default. On Legacy the gain is 2.02×. The three smaller inputs are inconclusive.">
</picture>

Purple is the default scope. Red uses `masks=True`. For the full DR12
input, the default already reduced the median from **78.68 ms to
60.66 ms**. The new option reduced it to **56.93 ms**. The [common
calls comparison](../development378/README.md) times the default on
the same file in a separate run. Use the paired measurements here to
compare the two settings directly.

## Reading, binning and writing a sky map

<picture>
  <source media="(max-width: 640px)" srcset="map-mobile.svg">
  <img src="map.svg" alt="Astropy vs. Rastropy including map export. Gains for Fermi 1.13×, Legacy 1.87×, DR16 superset 1.22×, DR16Q 1.42× and DR12 superset 1.26×. Three smaller jobs were inconclusive.">
</picture>

Both timers start before the read. This chart stops after a new
[one-degree count map](../../../examples/catalog_counts.py) is
closed. All versions use the same NumPy binning and Astropy writer.
Every corresponding 521,280-byte FITS image matched exactly.
These are raw counts. They do not correct for survey coverage or
exposure. See [the launcher example](../../scripts.md#make-a-sky-map-from-a-fits-table)
to compare the output files yourself.

## How much can we conclude?

We chose the argument forms using [public notebooks](METHOD.md#why-these-calls).
Each of 258 randomized rounds compared all three settings with a
separate repeat worker for each. That produced 1,548 reads and as
many complete jobs on a single AMD EPYC 7763 logical CPU. Each
of the 48 pairwise comparisons passed the repeat checks. The
[report](REPORT.md) gives all intervals, including inconclusive
results, CPU time and peak memory. File data was warm. Both read
and write times can vary with storage and machine load.

The [proof](PROOF.md) covers the arithmetic model of the numeric
tests and layout. Exact equality of outputs, warnings and state is
an empirical result for the checked cases. This does not establish
parity for every possible FITS file. Some observations overlap, and
the complete job includes the read. These results add no votes to
the [ten-project comparison](../../workflow-timings.md).

## Reproduce the comparison

Use a checkout with the measured commit available for `--git`.
The [pinned files](pins.json) include the timing records, source
revision, job and wheel identities. The [first attempt](https://github.com/BowangLan/rastropy/actions/runs/50640061415/job/156258006232)
stopped while retrieving DESI data, before any trial. The report
uses the [complete retry](https://github.com/BowangLan/rastropy/actions/runs/50640061415/job/156262083058).
There are no timing records from the failed download.

```bash
uv sync --locked --python 3.12
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development377
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node scripts/check_method_comparison.mjs "$study"
uv run --locked --no-sync python -B -m pytest -q tests/test_common_charts.py tests/test_fits_masks.py
```

See [the measurement instructions](METHOD.md#reproduce) for a fresh
run with the original FITS files. After measuring, test both columns
of code from the chart and the default option with the downloaded
files in `$out/catalogs/inputs`.

```bash
uv run --locked --no-sync python -B "$study/check_examples.py" "$out/catalogs/inputs"
```

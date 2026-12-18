# How fast is a lookup by catalog name?

Find 105,783 quasars by their SDSS names and return the measurements
in target-list order. The name search ran **97.10×** as fast with
Rastropy. Gathering one row per target gave **17.23×** including the
lookup. Reading FITS, building the index and writing FITS brought
the overall speedup to **14.51×**.

[Download the interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development335/compare.html) ·
[Times and intervals](REPORT.md) · [Reproduce](METHOD.md) ·
[Scope and parity](PROOF.md) · [Offline example](../../../examples/catalog_names.py)

## Same call, different search

```python
from astropy.table import Table
import rastropy

table = Table.read("photometry.fits")
table.add_index("name")

original = table.loc_indices[names]
with rastropy.accelerate_index_lookup():
    accelerated = table.loc_indices[names]

assert original == accelerated
selected = table[accelerated]
```

Use a list of text names or a NumPy Unicode array. Astropy searches
the index separately for each request. [Rust](../../../rust/src/index_lookup.rs#L203)
checks and packs the names, then looks them up in one batch. Astropy
keeps responsibility for building the index and gathering the rows.
You can use `table.loc[names]` to select rows directly. The benchmark
uses the two-step form to time the search separately.

## How to read the bars

Blue is stock Astropy. Red is the same code with the lookup scope.
Compare bars within each pair. Each successive measurement includes
the work above it. A dot marks the end of a bar under two pixels.
Medians come from 48 timed rounds across four hosts. Each speedup is
the median of the paired ratios, so it can differ from the quotient
of the two displayed times.

### First 10,000 targets

<picture>
  <source media="(max-width: 640px)" srcset="medium-mobile.svg">
  <img src="medium.svg" alt="10,000 names in the g band. Name lookup 136.85×, row selection 22.00× and FITS job 12.43×.">
</picture>

### All 105,783 targets in one band

<picture>
  <source media="(max-width: 640px)" srcset="large-mobile.svg">
  <img src="large.svg" alt="105,783 names in the g band. Name lookup 97.10×, row selection 17.23× and FITS job 14.51×.">
</picture>

### Same targets in five bands

<picture>
  <source media="(max-width: 640px)" srcset="super-mobile.svg">
  <img src="super.svg" alt="105,783 names, 528,915 measurements. Name lookup 33.16×, row selection 4.33× and FITS job 3.73×.">
</picture>

The same list now returns five times as many rows. Astropy spent
**770 ms** gathering them in the accelerated job, compared with **144 ms**
in the one-band job. Gathering accounted for a median **76.3%** of
the accelerated five-band runtime. See the [time breakdown](REPORT.md#where-the-file-job-spends-its-time).

## What was checked

All 468 visits, including 36 warmup visits, agreed within each size
on row positions, table and index observations and FITS file bytes.
All nine elapsed-time comparisons passed the stock repeat control.
The repeated observations are empirical evidence. The
[conditional proofs](PROOF.md) cover specific properties of packing
and search. The survey supplies real measurements for this constructed
task. Its three sizes add no votes to the [ten projects](../../workflow-mix.md).

To regenerate the published report from the checked-in clocks in a
full clone, use the measured dependencies in [the protocol](METHOD.md).

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development335
uv run --locked --no-sync python "$study/report.py" --git | cmp - "$study/REPORT.md"
uv run --locked --no-sync python "$study/charts.py" --check
uv run --locked --no-sync python -m scripts.compare_benchmarks --check
```

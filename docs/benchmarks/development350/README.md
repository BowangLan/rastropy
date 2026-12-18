# Building the name index in a quasar catalog

For 105,783 SDSS DR7 quasars in catalog order, Rastropy reduced
the median index build time from **2.346 ms to 1.461 ms**.
Retrieving all quasars by name took **10.839 ms** on that index.
The full job took **27.754 ms**, including reading and writing FITS.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development350/compare.html) ·
[All measurements](REPORT.md) · [Protocol](METHOD.md) · [Parity and limitations](PROOF.md)

<picture>
  <source media="(max-width: 640px)" srcset="large-mobile.svg">
  <img src="large.svg" alt="105,783 rows in catalog order. The name index ran 1.61× as fast, selection ran 257.71× as fast and the FITS job ran 105.37× as fast as Astropy.">
</picture>

Blue shows unmodified Astropy. Red includes the Rastropy scopes.
Shorter bars mean less time. Compare within a row. A dot marks a
bar shorter than two pixels. Each speedup is the median of 32 paired
ratios. Dividing the two median times can give a different value.

## Same calls, different implementation

Both examples start from the same FITS file. Supply `names` as an array
of quasar names in the desired order and use fresh output paths.
The [driver](measure.py) enters and exits each scope inside the clocks.

```python
from astropy.table import Table
import rastropy as rt

# Astropy
table = Table.read(path)
table.add_index("name")
selected = table.loc[names]
selected.write("astropy.fits")

# Rastropy
with rt.accelerate_fits_tables():
    table = Table.read(path)
with rt.accelerate_column_sort():
    table.add_index("name")
with rt.accelerate_index_lookup(), rt.accelerate_indexed_slicing():
    selected = table.loc[names]
with rt.accelerate_fits_tables():
    selected.write("rastropy.fits")
```

| Operation | Astropy | Rastropy |
|---|---|---|
| Read FITS | Check fields for missing values | [Rust checks packed fields](../../../rust/src/fits_valid.rs) before Astropy builds columns |
| Build index | Stable Column sort followed by SortedArray construction | [Rust orders the names](../../../rust/src/index_order.rs) when the input is close to sorted. Astropy builds the same index |
| Select | Find each name and slice the table | [Rust finds matching positions](../../../rust/src/index_lookup.rs) and [gathers records](../../../rust/src/record_gather.rs) |
| Write FITS | Build and write FITS records | [Rust packs the fields](../../../rust/src/fits_pack.rs) for Astropy to write |

## What if the same file is in a different order?

<picture>
  <source media="(max-width: 640px)" srcset="index-mobile.svg">
  <img src="index.svg" alt="Index construction relative to Astropy. In catalog order 10,000 rows ran 1.00× as fast and 105,783 rows ran 1.61× as fast. The five-band ratio is withheld. In redshift order 105,783 rows ran 0.99× as fast.">
</picture>

The two 105,783-row inputs have identical measurements. In catalog
order only 614 adjacent pairs of names decrease. Rust shifts larger
keys past each new key and preserves the order of ties. In redshift
order 25,727 adjacent pairs decrease. The bounded attempt stops and
Astropy sorts the original column. That indexing stage took **20.878 ms**
with the scope and **20.609 ms** without it.

A dash means two stock runs disagreed too much to compare. For the
five-band index, the upper limit of the stock repeat interval was
1.05045, just beyond the predeclared 1.05 cutoff. The underlying
times remain visible.

## Selection on the prepared index

<picture>
  <source media="(max-width: 640px)" srcset="selection-mobile.svg">
  <img src="selection.svg" alt="Selecting by name ran 169.38×, 257.71× and 79.12× as fast as Astropy for 10,000, 105,783 and 528,915 catalog rows. The redshift-ordered control ran 262.63× as fast.">
</picture>

The same queries retrieve all objects in redshift order. The five-band
file returns five measurements per query. Selection accounts for most
of the time saved in the full job.

## From one FITS file to another

<picture>
  <source media="(max-width: 640px)" srcset="job-mobile.svg">
  <img src="job.svg" alt="Full FITS jobs ran 29.23×, 105.37× and 29.25× as fast as Astropy for 10,000, 105,783 and 528,915 catalog rows. The redshift-ordered control ran 59.65× as fast.">
</picture>

**Prior** uses the same FITS and selection scopes with Astropy sorting.
Adding the sort to the 105,783-row catalog job gave another **1.039×**
on these hosts, below the study's 5% threshold for an improvement.
The full speedup over stock Astropy was **105.37×** with a 95% interval
of **104.81–105.70×** conditional on the four hosts.

The [individual host medians](REPORT.md#host-medians) were 93.23×,
87.82×, 113.74× and 148.12×. Exactly 16 of the 32 pairs exceeded 100×.
The interval resamples within each host and does not measure variation
across new machines. These overlapping workloads add no votes to
the [ten-project comparison](../../workflow-mix.md).

## Reproduce the figures

From a release-built checkout with full Git history, run

```sh
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development350
uv run --locked --no-sync python -B "$study/report.py" --git | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --locked --no-sync python -m pytest -q tests/test_name_index_charts.py
```

Omit `--git` in a shallow checkout to verify the archived clocks,
controls, hashes and outputs without comparing the measured source
files with their commit. The [workflow](../../../.github/workflows/sdss-name-index.yml)
retrieves the catalog, checks its digest and runs the four comparisons.

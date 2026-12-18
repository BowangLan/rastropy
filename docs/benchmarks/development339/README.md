# What changes when Astropy unpacks FITS cards?

[Download the interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development339/compare.html) ·
[All timings](REPORT.md) · [Inputs and method](METHOD.md) ·
[Correctness and limits](PROOF.md) · [CCD export](../development340/README.md)

The Python call stays the same. For an eligible unparsed card, Rust
extracts the keyword, value spelling and comment. Python converts
numbers and handles subsequent reads of cached fields. Astropy handles
unusual inputs and the rest of the table construction.

```python
from astropy.table import Table
import rastropy as rt

original = [Table.read(p, hdu=1) for p in paths]

with rt.accelerate_unit_parsing(), rt.accelerate_fits(), rt.accelerate_fits_cards():
    accelerated = [Table.read(p, hdu=1) for p in paths]
```

## Card fields and table reads

Blue runs unmodified Astropy. Green uses the existing FITS and unit
parsing scopes on the same wheel. Red adds `accelerate_fits_cards()`.
Compare green with red to isolate the effect of that one change.

<picture>
  <source media="(max-width: 640px)" srcset="tables-mobile.svg">
  <img src="tables.svg" alt="Astropy versus Rastropy. Noisy repeats on all five tasks. Card unpacking took 381 and 199 milliseconds. Reading 17 quarters took 858 and 520 milliseconds.">
</picture>

**All five rows failed the repeat check.** The two unmodified Astropy
runs varied beyond the 5% tolerance in every case. For example, the
one-quarter read took 47.16 ms with Astropy and 59.01 ms with Rastropy.
The 17-quarter medians were 858.37 ms and 520.41 ms. Both directions
remain unresolved. We kept every timing, including the slower cases.

The first row unpacks 4,527 prepared cards from 17 Kepler files. It
excludes disk access and object construction. Each other row loads one
or more real files, including columns, metadata, units and masks. The
audited read of all quarters made 1,715 native card decodes and 8,103
Python accesses to cached fields. The [example](../../../examples/fits_metadata.py)
shows the two operations on a small header.

## Lightkurve transit search

<picture>
  <source media="(max-width: 640px)" srcset="kepler-mobile.svg">
  <img src="kepler.svg" alt="Rastropy runs the full Kepler-69 notebook 1.65× as fast as stock, loads the light curves 1.16× as fast and runs the transit search cells 4.49× as fast.">
</picture>

The entire 17-cell notebook went from **26.44 s to 16.08 s**. Here the
green bar already accelerates the transit search, clipping, binning,
slicing and unit parsing. Adding both FITS scopes took the median from
16.32 s to 16.08 s, a paired ratio of 1.010 with a 95% interval of
1.007 to 1.018. This falls below the 5% threshold for a gain.

The two smaller rows are included in the first. Only the full process
clock counts in the [project comparison](../../workflow-timings.md).
All 36 visits agreed on the recorded observations, including nine plots.
Their digest matches the [unit parsing replay](../development299/README.md).
The earliest [comparison](../development272/README.md) had a different
stock digest. Compare the two configurations within this run to control
for host differences. Unrecorded notebook state remains unverified.

## Reproduce the figures

The [notebook job](https://github.com/BowangLan/rastropy/actions/runs/50328852437)
ran on GitHub. The [table job](https://github.com/BowangLan/rastropy/actions/runs/50328852437/job/155250873759)
could not download SDSS and recorded no timings. We ran the unchanged
file protocol locally from a clean checkout of
[a190214](https://github.com/BowangLan/rastropy/tree/a1902145f7c2a3d7d568150ae40b428b8ebf2be7)
on one logical CPU. The table archive has a null GitHub run ID.
To reuse a download, put `Superset_DR12Q.fits` in the fresh output
directory before calling `measure.sh tables`. All FITS files and the
saved search result must match the original hashes. Both studies start
a fresh interpreter per visit and keep every measured round.

To check the saved data without fetching the astronomy files, use a
full Git clone with the locked dependencies. The same commands also
check the [Palomar study](../development340/README.md). A shallow clone
can omit `--git` to skip checking historical source bytes.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development339
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" --check
uv run --locked python -B "$study/charts.py" --check
uv run --locked python -B -m scripts.compare_benchmarks --check
```

The verifier checks archive digests, execution order, observations,
method restoration, dispatch, clocks and deliberate corruptions. The
[chart test](../../../tests/test_benchmark_charts.py) recomputes the
intervals from individual visits, independent of the report generator.
The 95% intervals describe variability on these machines. Other input
distributions and hardware can give different results.

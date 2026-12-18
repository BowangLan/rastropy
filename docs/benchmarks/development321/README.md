# Light curves with missing visits

[Timings and memory](REPORT.md) · [ZTF protocol](METHOD.md) ·
[Kepler protocol](BINNING.md) · [What is verified](PROOF.md)

Rastropy can now accelerate `np.nanstd` and `np.nanvar` inside Astropy's
grouped tables and time bins. The measurements below use `np.nanstd`.
Compare bars within one row. Each shows the median of twelve timed calls.
Speedups are medians of paired ratios. The timing tables include
95% bootstrap intervals, independent stock repeats and CPU clocks.

## Standard deviation by source

The ZTF DR24 sample contains irregular light curves. For each source with
at least 20 usable observations, the input retains rejected visits as NaNs.
The chart measures just the aggregation on a table grouped by object ID.

```python
import numpy as np
import rastropy

# visits is an Astropy Table with objectid and float32 mag columns.
grouped = visits.group_by("objectid")
original = grouped.groups.aggregate(np.nanstd)
with rastropy.accelerate_tables(aggregate=True):
    accelerated = grouped.groups.aggregate(np.nanstd)
```

<picture>
  <source media="(max-width: 640px)" srcset="ztf-scatter-mobile.svg">
  <img src="ztf-scatter.svg" alt="Standard deviation by source. 5,138 sources 90.44×, 28,089 sources 140.83×, 195,600 sources 168.73×.">
</picture>

The two larger samples cleared 100× for this operation. The medium
sample measured 90.44×. These cases use nested prefixes of one
sky region and do not estimate user frequencies.

## Parquet to ECSV

The complete job opens a local Parquet file, checks flags and errors,
builds a table, groups observations by source, computes the scatter
and writes an ECSV catalog of sources with scatter at least 0.1 mag.
The same scope encloses the entire job.

<picture>
  <source media="(max-width: 640px)" srcset="ztf-selection-mobile.svg">
  <img src="ztf-selection.svg" alt="ZTF variability from Parquet to ECSV. Medium 2.05×, large 8.02× and super 16.89×.">
</picture>

At the largest size, the **complete job went from 26.83 s to 1.59 s**.
Reading and filtering took 0.89 s and selecting and writing the 119,013
candidates took 0.43 s with Rastropy. The scatter calculation took
0.11 s. The [report](REPORT.md) also times an alternative packed API
that keeps each source ID once. Only the original table API appears
in these charts.

## Kepler-69

A second workflow measures six-hour scatter in a single prepared flux
column. Both calls use the original time series, bin edges and units.
The [17 FITS files](../development215/notebook/data.json) were read
before starting the clock.

```python
from astropy import units as u
from astropy.timeseries import aggregate_downsample

with rastropy.accelerate_downsampling():
    binned = aggregate_downsample(series, time_bin_size=6*u.hour, aggregate_func=np.nanstd)
```

<picture>
  <source media="(max-width: 640px)" srcset="kepler-scatter-mobile.svg">
  <img src="kepler-scatter.svg" alt="Hosted Kepler binning measured 2.26× with finite timestamps and 2.41× after quality filtering. Both local repeats were unstable.">
</picture>

Keeping finite timestamps leaves 57 occupied bins without valid flux.
Astropy handles their warnings. Quality zero requires both a zero
quality flag and finite flux. The dashes retain the two experiments
where the original timing controls varied too much. The [hosted run](REPLICATION.md)
used the identical code and inputs on a separate machine.

These two survey analyses supplement the existing
[ten-project comparison](../../workflow-timings.md). They add no votes.

## Recheck the results

Use a Linux x86-64 release build from the checkout.

```sh
uv sync --locked --extra benchmark-data --python 3.12.16
uv run --locked --no-sync maturin develop --release --locked
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development321
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B -m scripts.scatter_charts --check
uv run --locked --no-sync python -B "$study/numeric.py" | cmp - "$study/numeric.json"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync pytest -q tests/test_grouped_scatter.py tests/test_time_scatter.py
```

Use `verify.py --git` to additionally check the original ZTF source
blobs in a full clone. Run `audit.py` with the local Parquet path from
[the ZTF workflow](../../../.github/workflows/ztf-scatter.yml)
to regenerate the independent per-width comparison. Compare the
`results` field with [audit.json](audit.json). Native binary hashes
can differ across builds. Follow [the Kepler setup](BINNING.md) and
run `kepler.py` to compare the original and accelerated bins.

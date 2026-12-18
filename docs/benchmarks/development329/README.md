# Brightness ranges in ZTF DR24

Across 15,944,659 visits, the complete job took **19.18 s with Astropy**
and **1.48 s with Rastropy**. The paired speedup was **12.84×**.
Astropy and Rastropy selected the same 121,390 sources and wrote identical
ECSV bytes. This study uses 195,600 light curves in one survey region.
It contributes no extra votes to the [ten projects](../../workflow-timings.md).

[Timing tables](REPORT.md) · [Measurement plan](METHOD.md) ·
[Parity and assumptions](PROOF.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development329/compare.html)

## From visits to candidates

Reject bad flags, missing observations and invalid errors. Keep sources
with at least 20 usable visits. The complete job reads local Parquet,
builds and groups an Astropy Table, calls both reducers, subtracts the
magnitudes and exports sources spanning at least 0.5 mag. A single
outlier can exceed the threshold. Selection is a first pass for review.

<picture>
  <source media="(max-width: 640px)" srcset="range-total-mobile.svg">
  <img src="range-total.svg" alt="ZTF brightness range from Parquet to ECSV. 5,138 sources 2.02×, 28,089 sources 6.16×, 195,600 sources 12.84×.">
</picture>

Each pair compares the same inputs on one CPU. Shorter is faster.
The times are medians and the speedups are medians of twelve paired
ratios. A dash means an unstable stock repeat. A dot marks an elapsed
time too short to show as a two-pixel bar. The three sizes use overlapping
prefixes and different machines. Compare within a row.

Why did two roughly 87× calls produce a 12.84× job? On the largest
sample, Rastropy took 67 ms per call. Reading and filtering still took
827 ms and exporting the selected sources took 364 ms. See the
[stage timings](REPORT.md#where-the-scoped-job-spends-time).

## The same Astropy calls

The original callbacks operate on one group at a time. The scope lets
Rust walk a contiguous array of magnitudes using the existing group
boundaries. It skips NaNs and selects one observed value per source.
Astropy still supplies the table containers. The two clocks below start
after grouping. Each file job already contains both operations.

```python
import numpy as np
import rastropy

# visits is a Table with objectid and mag. Rejected visits have NaN magnitudes.
grouped = visits["objectid", "mag"].group_by("objectid")
bright = grouped.groups.aggregate(np.nanmin)
faint = grouped.groups.aggregate(np.nanmax)

with rastropy.accelerate_tables(aggregate=True):
    fast_bright = grouped.groups.aggregate(np.nanmin)
    fast_faint = grouped.groups.aggregate(np.nanmax)

for original, accelerated in [(bright, fast_bright), (faint, fast_faint)]:
    for key in ("objectid", "mag"):
        assert original[key].dtype == accelerated[key].dtype
        assert original[key].tobytes() == accelerated[key].tobytes()
```

### Brightest magnitude

A smaller magnitude means a brighter source.

<picture>
  <source media="(max-width: 640px)" srcset="range-minimum-mobile.svg">
  <img src="range-minimum.svg" alt="Grouped np.nanmin. 5,138 sources 57.53×, 28,089 sources 66.22×, 195,600 sources 87.35×.">
</picture>

### Faintest magnitude

The maximum uses the same group boundaries and always runs second.

<picture>
  <source media="(max-width: 640px)" srcset="range-maximum-mobile.svg">
  <img src="range-maximum.svg" alt="Grouped np.nanmax. 5,138 sources 72.84×, 28,089 sources 87.95×, 195,600 sources 87.43×.">
</picture>

## Reproduce the checks

Use the [hosted workflow](../../../.github/workflows/ztf-range.yml) at
[the measured revision](https://github.com/BowangLan/rastropy/tree/cbe299bcc30e920b47a2501d16acfe75b62f0939)
to rerun the paired benchmark. A later change reuses parsed declarations
on repeated scope entry. Each measured process enters the scope only once.

From the repository root on Linux x86-64 with a release build, verify the
archive and regenerate the report. Omit `--git` in a shallow clone.

```sh
uv sync --locked --extra benchmark-data --python 3.12.16
uv run --locked --no-sync maturin develop --locked --release --skip-install
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development329
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B -m scripts.range_charts --check
uv run --locked --no-sync python -B -m scripts.compare_benchmarks --check
uv run --locked --no-sync python -B "$study/prove.py"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/invariant.py"
uv run --locked --no-sync python -B -m pytest -q tests/test_grouped_scatter.py
for arm in stock scoped
do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm"
done
```

To independently rebuild [the per-width comparisons](audit.json), set
`ZTF` to the local DR24 Parquet path from the workflow and run
`uv run --locked --no-sync python -B "$study/check_sources.py" "$ZTF" | cmp - "$study/audit.json"`.

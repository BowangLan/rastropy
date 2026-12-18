# How much time does automatic legend placement take?

On a map with 899,259 positions, the original software took **1.166 s**
from opening the catalog to encoding a PNG. Turning on
`accelerate_plot_legends()` brought that to **0.667 s**. Both paths
produced the same bytes. On the Kepler-69 notebook this setting saved
another **3.25 s** on top of existing Rastropy acceleration.

[Download the interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development353/compare.html) ·
[Timing tables and raw measurements](REPORT.md) ·
[Parity checks and limits](PROOF.md) · [Try the example](../../scripts.md#plotting-a-sky-map)

Open the saved HTML locally. Pick a field size or the Kepler notebook.
On Kepler, switch from the original packages to prior Rastropy to isolate
the effect of enabling the plotting scope. The charts compare elapsed
times within a row. Each row has its own scale. Shorter bars are faster.
The speedup is the median of paired ratios, so it may differ slightly
from the ratio of the displayed times.

## One map, three sizes

The [ZTF DR24 test](sky/METHOD.md) uses two subsamples and the full
catalog tile. Blue shows stock Astropy 7.2.4 and Matplotlib 3.11.2.
Red adds only `accelerate_plot_legends()`. Each job reads the same
three columns into a Table, selects rows, builds SkyCoord and WCS,
plots with `scatter_coord`, places an automatic legend and encodes a PNG.
Twelve matched rounds follow a warmup at each size. The smaller samples
still pay to read the field. The full-field worker's peak memory across
all three tasks fell from 411 to 302 MiB.

<picture>
  <source media="(max-width: 640px)" srcset="job-mobile.svg">
  <img src="job.svg" alt="Whole map speedup over stock for 16,384 positions 1.07×, 131,072 positions 1.37× and 899,259 positions 1.75×.">
</picture>

### What changed in the drawing code?

```python
import rastropy as rt

# Original WCSAxes and Matplotlib
ax.legend(loc="best")
canvas.print_png(output)

# Same calls on a fresh figure with Rastropy
with rt.accelerate_plot_legends():
    ax.legend(loc="best")
    canvas.print_png(output)
```

Matplotlib tries different legend locations during the draw. Each
candidate receives a penalty for covering plotted points. Rastropy
keeps dense scatter positions in NumPy arrays and counts overlaps
in Rust. Matplotlib still transforms the positions, decides ties and
draws the figure. A fixed location such as `loc="upper right"` skips
this search. WCSAxes, SkyCoord and the coordinate transforms stay
in Astropy.

### Place a legend on a prepared figure

The following two charts investigate individual operations. They run
separately after drawing the map. Their times do not add up to the full
job. Here the call is `legend.get_window_extent(renderer)`, including
scope entry and exit.

<picture>
  <source media="(max-width: 640px)" srcset="legend-mobile.svg">
  <img src="legend.svg" alt="Legend placement speedup over stock for 16,384 positions 2.50×, 131,072 positions 3.24× and 899,259 positions 3.51×.">
</picture>

### Count points in ten rectangles

Here the input is already in display coordinates. This tests
`Bbox.count_contains` ten times inside an open scope. The largest
run took 199.94 ms with Matplotlib and 2.65 ms with Rust. The smallest
run's two stock measurements disagreed enough to withhold a speedup.
Its 95% interval extended to 1.056, beyond the 1.05 cutoff.

<picture>
  <source media="(max-width: 640px)" srcset="count-mobile.svg">
  <img src="count.svg" alt="Ten point counts. Noisy control for 16,384 positions. Speedup over stock for 131,072 positions 59.08× and 899,259 positions 75.35×.">
</picture>

<details>
<summary>See the 899,259-source WCSAxes plot</summary>

![ZTF DR24 catalog positions on a tangent projection with the automatically placed legend](sky/field.png)

The local stock PNG matches the hashes from every hosted full-field
visit. Both local versions emitted the same six NumPy formatting
warnings per size. Hosted runs emitted none. The reason for that
difference between environments is unresolved.

</details>

## Complete Kepler-69 transit notebook

[Eight matched rounds](METHOD.md) include startup, all 17 cells,
17 FITS products, the searches, nine plots and process exit.
The first row is the only time counted in the [ten-project comparison](../../workflow-timings.md).
The remaining rows overlap. Cell 25 is one of the five scatter cells.

<picture>
  <source media="(max-width: 640px)" srcset="kepler-mobile.svg">
  <img src="kepler.svg" alt="Kepler-69 with stock packages, prior Rastropy and the new legend scope. Full notebook 2.30×, five scatter cells 3.00×, masked transit cell 3.92× and search cells 6.33× relative to stock.">
</picture>

|Configuration|Full notebook|Five scatter cells|
|---|---:|---:|
|Original Lightkurve, Astropy and Matplotlib|32.50 s|5.60 s|
|Prior Rastropy with transit searches, clipping, binning, units and FITS|17.42 s|4.90 s|
|Same settings plus `accelerate_plot_legends()`|14.16 s|1.87 s|

Against the prior settings, the full notebook ran **1.23×** faster
and the five scatter cells ran **2.62×** faster. The additional effect
on the two search cells was inconclusive. All 36 interpreters agreed on
the selected notebook outputs, including the nine inline PNGs.
The [proof notes](PROOF.md) distinguish the arithmetic checks from
empirical comparisons and list unresolved cases.

## Verify without downloading the survey data

Run from the repository root with a Rust toolchain and uv. The optional
`--git` argument checks the source bytes against both timed commits.
Omit it in a shallow checkout without their history.

```sh
study=docs/benchmarks/development353
uv sync --locked --python 3.12
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -m pytest -q tests/test_plot_charts.py
```

The verifier checks hashes and the registered order, clocks, outputs
and dispatch records of 153 visits including warmups. It must also reject
19 altered notebook records and 22 alterations per sky map size.

## Run the original jobs again

Use Linux, Bash and a checkout with history. These jobs download the
pinned public inputs, build release wheels, use one logical CPU per
job and write into new directories. The scripts accept a fresh output
path. For a cached Parquet file set `ZTF_CATALOG` to its absolute
path. Its digest must match the study. Local runs have their own
host and timings. The published hashes identify the archived runs.

```bash
work=$(mktemp -d)
study=docs/benchmarks/development353
git worktree add --detach "$work/kepler-src" 5de84dd602294f40c19f33278c3dc3c340026ea1
git worktree add --detach "$work/sky-src" 0acf13490e6123a9d97e545b55cb5df3d1035db3
(cd "$work/kepler-src" && bash "$study/measure.sh" "$work/kepler")
for size in medium large super; do
  (cd "$work/sky-src" && bash "$study/sky/sky.sh" "$size" "$work/$size")
done
```

## Run the plotting checks

Use the locked plotting environment with a local release build. The
upstream test modules require the matching baseline images, which the
wheel omits. The boundary test allocates over 256 MiB.

```bash
work=$(mktemp -d)
study=docs/benchmarks/development353
consumer=docs/benchmarks/development269/consumer
uv sync --locked --python 3.12
uv run --locked --no-sync maturin develop --locked --release
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$PWD/src:$PWD" MPLBACKEND=Agg
uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 python -B -m pytest -q tests/test_plot_legends.py
uv run --locked --no-sync --project "$consumer" python -B "$study/boundaries.py"
git clone --depth 1 --single-branch --branch v3.11.2 --filter=blob:none --sparse https://github.com/matplotlib/matplotlib.git "$work/mpl-src"
git -C "$work/mpl-src" sparse-checkout set lib/matplotlib/tests/baseline_images/{test_legend,test_transforms}
for arm in stock current; do
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 python -Bs "$study/upstream.py" "$arm" "$work/$arm" "$work/mpl-src"
done
```
